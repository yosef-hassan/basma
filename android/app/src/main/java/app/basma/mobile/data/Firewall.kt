package app.basma.mobile.data

import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.VpnService
import android.os.Build
import android.os.ParcelFileDescriptor
import android.system.OsConstants
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.io.FileInputStream
import java.io.FileOutputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

enum class WallMode { OFF, APPS, TRACKERS }

/**
 * VPN محلي: لا يخرج شيء إلى خادم خارجي.
 * منع التطبيقات: تدخل التطبيقات المختارة وحدها وتُهمل حزمها، ولا يمر غيرها عبر بصمة.
 * حجب المتتبّعات: تدخل استعلامات DNS وحدها، ويبقى باقي الاتصال على مساره المعتاد.
 */
class FirewallService : VpnService() {
    companion object {
        var mode by mutableStateOf(WallMode.OFF); private set
        var blockedCount by mutableIntStateOf(0); private set
        private const val DNS_IP = "10.111.222.2"

        private fun prefs(c: Context) = c.getSharedPreferences("wall", Context.MODE_PRIVATE)
        fun apps(c: Context): Set<String> = prefs(c).getStringSet("apps", emptySet())!!.toSet()
        fun saveApps(c: Context, s: Set<String>) = prefs(c).edit().putStringSet("apps", s).apply()

        fun start(c: Context, m: WallMode) {
            prefs(c).edit().putString("mode", m.name).apply()
            c.startService(Intent(c, FirewallService::class.java))
        }
        fun stop(c: Context) {
            prefs(c).edit().putString("mode", WallMode.OFF.name).apply()
            c.startService(Intent(c, FirewallService::class.java))
        }
    }

    private var tun: ParcelFileDescriptor? = null
    private var pool: ThreadPoolExecutor? = null
    @Volatile private var upstream: List<InetAddress> = emptyList()
    private var watcher: ConnectivityManager.NetworkCallback? = null

    // «دائم التشغيل» في إعدادات أندرويد يبدأ الخدمة بلا أوامر، فنقرأ آخر وضع محفوظ
    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        close()
        val m = runCatching { WallMode.valueOf(prefs(this).getString("mode", null)!!) }.getOrDefault(WallMode.OFF)
        val ok = when (m) { WallMode.OFF -> false; WallMode.APPS -> blockApps(); WallMode.TRACKERS -> blockTrackers() }
        mode = if (ok) m else WallMode.OFF
        if (!ok) stopSelf()
        return if (ok) START_STICKY else START_NOT_STICKY
    }

    private fun builder() = Builder().setSession("بصمة").addAddress("10.111.222.1", 24).setBlocking(true)
        .apply { if (Build.VERSION.SDK_INT >= 29) setMetered(false) }

    private fun blockApps(): Boolean {
        val b = builder().addAddress("fd6d:2673:6d61::1", 64).addRoute("0.0.0.0", 0).addRoute("::", 0)
        // بلا أي تطبيق مسموح تدخل كل التطبيقات إلى الـ VPN، وهذا عكس المطلوب
        val n = apps(this).count { p -> p != packageName && runCatching { b.addAllowedApplication(p) }.isSuccess }
        if (n == 0) return false
        val t = b.establish() ?: return false
        tun = t
        Thread({
            val buf = ByteArray(32 * 1024)
            runCatching { FileInputStream(t.fileDescriptor).use { while (it.read(buf) >= 0) Unit } }
        }, "wall-drop").start()
        return true
    }

    private fun blockTrackers(): Boolean {
        val cm = getSystemService(ConnectivityManager::class.java)
        fun take(p: LinkProperties?) { p?.dnsServers?.takeIf { it.isNotEmpty() }?.let { upstream = it } }
        take(cm.getLinkProperties(cm.activeNetwork))
        watcher = object : ConnectivityManager.NetworkCallback() {
            override fun onLinkPropertiesChanged(n: Network, p: LinkProperties) { if (n == best(cm)) take(p) }
        }.also {
            cm.registerNetworkCallback(NetworkRequest.Builder().addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN).build(), it)
        }
        val t = builder().addDnsServer(DNS_IP).addRoute(DNS_IP, 32)
            .allowFamily(OsConstants.AF_INET).allowFamily(OsConstants.AF_INET6).allowBypass().establish() ?: return false
        tun = t; blockedCount = 0
        val out = FileOutputStream(t.fileDescriptor)
        val ex = ThreadPoolExecutor(4, 24, 30, TimeUnit.SECONDS, ArrayBlockingQueue(64), ThreadPoolExecutor.DiscardPolicy())
        pool = ex
        Thread({
            val buf = ByteArray(32 * 1024)
            runCatching {
                FileInputStream(t.fileDescriptor).use { input ->
                    while (true) {
                        val n = input.read(buf)
                        if (n < 0) break
                        val q = Dns.parse(buf, n) ?: continue
                        if (isTracker(q.name)) {
                            blockedCount++
                            send(out, Dns.reply(q, Dns.nxdomain(q.dns)))
                        } else ex.execute { forward(q)?.let { send(out, Dns.reply(q, it)) } }
                    }
                }
            }
        }, "wall-dns").start()
        return true
    }

    @Suppress("DEPRECATION")
    private fun best(cm: ConnectivityManager): Network? = cm.allNetworks.filter { n ->
        val c = cm.getNetworkCapabilities(n)
        c != null && !c.hasTransport(NetworkCapabilities.TRANSPORT_VPN) && c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }.minByOrNull { n -> if (cm.getNetworkCapabilities(n)!!.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) 1 else 0 }

    private fun send(out: FileOutputStream, p: ByteArray) { runCatching { synchronized(out) { out.write(p) } } }

    private fun forward(q: Dns.Query): ByteArray? {
        for (server in upstream.take(2)) runCatching {
            DatagramSocket().use { s ->
                protect(s)
                s.soTimeout = 4000
                s.connect(server, 53)
                s.send(DatagramPacket(q.dns, q.dns.size))
                val r = DatagramPacket(ByteArray(4096), 4096)
                s.receive(r)
                if (r.length >= 12 && r.data[0] == q.dns[0] && r.data[1] == q.dns[1]) return r.data.copyOf(r.length)
            }
        }
        return null
    }

    private fun close() {
        watcher?.let { runCatching { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(it) } }; watcher = null
        runCatching { tun?.close() }; tun = null
        pool?.shutdownNow(); pool = null
    }

    // يستدعيها أندرويد عندما يشغّل المستخدم VPN آخر أو يفصل بصمة من الإعدادات
    override fun onRevoke() { prefs(this).edit().putString("mode", WallMode.OFF.name).apply(); super.onRevoke() }
    override fun onDestroy() { close(); mode = WallMode.OFF; super.onDestroy() }
}
