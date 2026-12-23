package app.basma.mobile.data

import android.app.*
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.os.*
import android.provider.Settings
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import app.basma.mobile.LockActivity
import app.basma.mobile.MainActivity
import app.basma.mobile.R

/** يقرر متى يُطلب القفل. العودة خلال مهلة قصيرة لا تطلبه، حتى لا يزعج عند اختيار صورة أو رد سريع. */
class LockPolicy(private val own: String, private val graceMs: Long = 15_000) {
    private val open = HashMap<String, Long>()
    private var current: String? = null

    /** يعيد اسم التطبيق إذا وجب قفله الآن. */
    fun onForeground(pkg: String, locked: Set<String>, now: Long): String? {
        if (pkg == own || pkg.endsWith("permissioncontroller")) return null
        val prev = current
        if (prev != null && prev != pkg && prev in open) open[prev] = now
        current = pkg
        if (pkg !in locked) return null
        val left = open[pkg] ?: return pkg
        if (prev == pkg || now - left <= graceMs) return null
        open.remove(pkg)
        return pkg
    }
    fun unlocked(pkg: String, now: Long) { open[pkg] = now; current = pkg }
    fun reset() { open.clear(); current = null }
}

class LockService : Service() {
    companion object {
        var running by mutableStateOf(false); private set
        private var policy: LockPolicy? = null
        private fun prefs(c: Context) = c.getSharedPreferences("applock", Context.MODE_PRIVATE)
        fun apps(c: Context): Set<String> = prefs(c).getStringSet("apps", emptySet())!!.toSet()
        fun saveApps(c: Context, s: Set<String>) = prefs(c).edit().putStringSet("apps", s).apply()
        fun wanted(c: Context) = prefs(c).getBoolean("on", false)
        fun ready(c: Context) = hasUsageAccess(c) && Settings.canDrawOverlays(c)
        fun start(c: Context) { prefs(c).edit().putBoolean("on", true).apply(); ContextCompat.startForegroundService(c, Intent(c, LockService::class.java)) }
        fun stop(c: Context) { prefs(c).edit().putBoolean("on", false).apply(); c.stopService(Intent(c, LockService::class.java)) }
        fun unlocked(pkg: String) { policy?.unlocked(pkg, SystemClock.elapsedRealtime()) }
    }

    private val h = Handler(Looper.getMainLooper())
    private var since = 0L
    private var screen: BroadcastReceiver? = null
    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel("lock", "قفل التطبيقات", NotificationManager.IMPORTANCE_MIN))
        val n = NotificationCompat.Builder(this, "lock").setSmallIcon(R.drawable.ic_note).setContentTitle("قفل التطبيقات يعمل").setOngoing(true)
            .setContentIntent(PendingIntent.getActivity(this, 2, Intent(this, MainActivity::class.java).putExtra("page", "LOCK"), PendingIntent.FLAG_IMMUTABLE)).build()
        ServiceCompat.startForeground(this, 2, n, if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0)
        if (running) return START_STICKY
        running = true
        policy = LockPolicy(packageName)
        since = System.currentTimeMillis() - 2000
        screen = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                h.removeCallbacks(loop)
                // إطفاء الشاشة يعيد قفل كل شيء ويوقف المراقبة لتوفير البطارية
                if (i.action == Intent.ACTION_SCREEN_OFF) policy?.reset() else { since = 0; h.post(loop) }
            }
        }
        registerReceiver(screen, IntentFilter().apply { addAction(Intent.ACTION_SCREEN_OFF); addAction(Intent.ACTION_USER_PRESENT); addAction(Intent.ACTION_SCREEN_ON) })
        h.post(loop)
        return START_STICKY
    }

    private val loop = object : Runnable {
        override fun run() { runCatching { look() }; h.postDelayed(this, 500) }
    }

    private fun look() {
        if (getSystemService(KeyguardManager::class.java).isKeyguardLocked) return
        val now = System.currentTimeMillis()
        // بعد فتح الشاشة نعرف التطبيق الظاهر من آخر حدث خلال ساعات، لا من آخر ثانية
        val ev = getSystemService(UsageStatsManager::class.java).queryEvents(if (since == 0L) now - 6 * 3600_000L else since, now)
        var top: String? = null
        val e = UsageEvents.Event()
        while (ev.hasNextEvent()) {
            ev.getNextEvent(e)
            // شاشة رمز الجوال نفسها تتبع تطبيق الإعدادات؛ لو حُسبت لَقُفلت بلا نهاية عند قفل الإعدادات
            if (e.eventType == 1 && !e.className.orEmpty().contains("ConfirmDeviceCredential") && !e.className.orEmpty().contains("ConfirmLock")) { top = e.packageName; since = maxOf(since, e.timeStamp + 1) }
        }
        val pkg = top ?: return
        if (since == 0L) since = now
        val need = policy?.onForeground(pkg, apps(this), SystemClock.elapsedRealtime()) ?: return
        startActivity(Intent(this, LockActivity::class.java).putExtra("pkg", need).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK or Intent.FLAG_ACTIVITY_NO_ANIMATION))
    }

    override fun onDestroy() {
        h.removeCallbacksAndMessages(null)
        screen?.let { unregisterReceiver(it) }
        running = false; policy = null
        super.onDestroy()
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        if (i.action == Intent.ACTION_BOOT_COMPLETED && LockService.wanted(c) && LockService.ready(c)) runCatching { LockService.start(c) }
    }
}
