package app.basma.mobile.data

import android.Manifest.permission as P
import android.app.*
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.provider.MediaStore
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import app.basma.mobile.MainActivity
import app.basma.mobile.R
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.Inet4Address
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL
import java.net.URLDecoder
import java.net.URLEncoder
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Base64
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

data class PairCode(val hosts: List<String>, val port: Int, val print: String, val token: String, val name: String)

private val IPV4 = Regex("""(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})""")

/** عناوين الشبكات المحلية فقط، فلا يستطيع رمز مزوّر توجيه ملفاتك إلى خادم على الإنترنت. */
fun isLocalIp(s: String): Boolean {
    val p = IPV4.matchEntire(s)?.groupValues?.drop(1)?.map { it.toInt() } ?: return false
    return p.all { it <= 255 } && (p[0] == 10 || (p[0] == 172 && p[1] in 16..31) || (p[0] == 192 && p[1] == 168))
}

fun parsePair(text: String): PairCode? = runCatching {
    val t = text.trim()
    require(t.startsWith("basma://pair?") && t.length < 1000)
    val q = t.substringAfter('?').split('&').associate { it.substringBefore('=') to it.substringAfter('=', "") }
    val hosts = q.getValue("h").split(',').filter(::isLocalIp).take(4)
    val port = q.getValue("p").toInt()
    require(hosts.isNotEmpty() && port in 1024..65535)
    require(Base64.getUrlDecoder().decode(q.getValue("f")).size == 32 && Base64.getUrlDecoder().decode(q.getValue("t")).size == 16)
    PairCode(hosts, port, q.getValue("f"), q.getValue("t"), URLDecoder.decode(q["n"].orEmpty(), "UTF-8").take(40).ifBlank { "الكمبيوتر" })
}.getOrNull()

fun certPrint(der: ByteArray): String =
    Base64.getUrlEncoder().withoutPadding().encodeToString(MessageDigest.getInstance("SHA-256").digest(der))

class PcError(val code: Int, message: String) : IOException(message)

/** اتصال لا يقبل إلا شهادة الكمبيوتر الذي مُسح رمزه، مهما كان عنوانه. */
class PcClient(private val print: String) {
    private val tls = SSLContext.getInstance("TLS").apply {
        init(null, arrayOf(object : X509TrustManager {
            override fun checkClientTrusted(c: Array<X509Certificate>, a: String) = throw CertificateException()
            override fun checkServerTrusted(c: Array<X509Certificate>, a: String) {
                if (c.isEmpty() || certPrint(c[0].encoded) != print) throw CertificateException("شهادة مختلفة")
            }
            override fun getAcceptedIssuers() = emptyArray<X509Certificate>()
        }), null)
    }.socketFactory

    fun post(host: String, port: Int, path: String, head: Map<String, String>, size: Long, read: Int = 60_000, write: (java.io.OutputStream) -> Unit): JSONObject {
        val c = URL("https", host, port, path).openConnection() as HttpsURLConnection
        c.sslSocketFactory = tls
        // الاسم لا معنى له في شهادة ذاتية على شبكة محلية؛ التحقق كله ببصمة الشهادة أعلاه
        c.setHostnameVerifier { _, s -> runCatching { certPrint(s.peerCertificates[0].encoded) == print }.getOrDefault(false) }
        c.connectTimeout = 4000; c.readTimeout = read
        c.instanceFollowRedirects = false; c.useCaches = false
        c.requestMethod = "POST"; c.doOutput = true
        c.setFixedLengthStreamingMode(size)
        head.forEach { (k, v) -> c.setRequestProperty(k, v) }
        var ok = false
        try {
            c.outputStream.use(write)
            val code = c.responseCode
            val body = (if (code < 400) c.inputStream else c.errorStream)?.use { it.readBytes().decodeToString() }.orEmpty()
            if (code != HttpURLConnection.HTTP_OK) throw PcError(code, runCatching { JSONObject(body).getString("error") }.getOrDefault("HTTP $code"))
            ok = true
            return JSONObject(body)
        } finally { if (!ok) c.disconnect() }
    }

    fun json(host: String, port: Int, path: String, head: Map<String, String>, body: JSONObject): JSONObject {
        val b = body.toString().toByteArray()
        return post(host, port, path, head, b.size.toLong()) { it.write(b) }
    }
}

/** الكمبيوتر المربوط. يُحفظ في مساحة التطبيق الخاصة، ولا يدخل في النسخ الاحتياطي لأندرويد. */
object Pc {
    private lateinit var p: SharedPreferences
    var name by mutableStateOf<String?>(null); private set
    var last by mutableStateOf(0L); private set
    var photos by mutableStateOf(true); private set
    var videos by mutableStateOf(true); private set
    var files by mutableStateOf(false); private set
    private var client: PcClient? = null
    private var host = ""
    private val port get() = p.getInt("port", 0)
    private val head get() = mapOf("X-Basma-Device" to p.getString("id", "")!!, "X-Basma-Secret" to p.getString("secret", "")!!)

    fun init(c: Context) {
        p = c.getSharedPreferences("pc", Context.MODE_PRIVATE)
        name = p.getString("name", null); last = p.getLong("last", 0)
        photos = p.getBoolean("photos", true); videos = p.getBoolean("videos", true); files = p.getBoolean("files", false)
        host = p.getString("host", "")!!
        client = p.getString("print", null)?.let(::PcClient)
    }
    fun choose(photos: Boolean = this.photos, videos: Boolean = this.videos, files: Boolean = this.files) {
        this.photos = photos; this.videos = videos; this.files = files
        p.edit().putBoolean("photos", photos).putBoolean("videos", videos).putBoolean("files", files).apply()
    }

    fun pair(code: PairCode) {
        val cl = PcClient(code.print)
        val body = JSONObject().put("token", code.token).put("name", Build.MODEL)
        var err: IOException? = null
        for (h in code.hosts) try {
            val r = cl.json(h, code.port, "/pair", emptyMap(), body)
            p.edit().putString("id", r.getString("id")).putString("secret", r.getString("secret")).putString("host", h).putInt("port", code.port)
                .putString("print", code.print).putString("name", code.name).putLong("last", 0).commit()
            host = h; client = cl; name = code.name; last = 0
            return
        } catch (e: PcError) { throw e } catch (e: IOException) { err = e }
        throw err ?: IOException()
    }

    fun forget() {
        p.edit().remove("id").remove("secret").remove("host").remove("port").remove("print").remove("name").remove("last").commit()
        client = null; name = null; last = 0; host = ""
    }
    fun done() { last = System.currentTimeMillis(); p.edit().putLong("last", last).apply() }

    fun call(path: String, body: JSONObject) = client!!.json(host, port, path, head, body)
    fun file(path: String, date: Long, size: Long, write: (java.io.OutputStream) -> Unit) = client!!.post(
        host, port, "/file", head + mapOf("X-Path" to URLEncoder.encode(path, "UTF-8").replace("+", "%20"), "X-Time" to "$date", "Content-Type" to "application/octet-stream"), size, write = write,
    )

    /** يوزّع الراوتر عناوين جديدة أحيانًا: إن لم يرد العنوان المحفوظ، نبحث في الشبكة نفسها عن الشهادة ذاتها. */
    fun reach(c: Context, status: JSONObject) {
        try { call("/status", status); return } catch (e: PcError) { throw e } catch (e: IOException) {
            val found = findHost(c) ?: throw e
            host = found; p.edit().putString("host", found).apply()
            call("/status", status)
        }
    }

    private fun findHost(c: Context): String? {
        val cm = c.getSystemService(ConnectivityManager::class.java)
        val mine = @Suppress("DEPRECATION") cm.allNetworks.flatMap { cm.getLinkProperties(it)?.linkAddresses.orEmpty() }
            .filter { it.address is Inet4Address && it.prefixLength >= 16 }.mapNotNull { it.address.hostAddress }.filter(::isLocalIp).distinct().take(2)
        val hit = AtomicReference<String?>()
        val pool = Executors.newFixedThreadPool(48)
        for (me in mine) for (i in 1..254) {
            val h = me.substringBeforeLast('.') + ".$i"
            if (h != me && h != host) pool.execute {
                if (hit.get() == null) runCatching {
                    Socket().use { it.connect(InetSocketAddress(h, port), 700) }
                    // الشهادة تُفحص قبل إرسال السر، فلا يصل إلى جهاز آخر
                    client!!.json(h, port, "/status", head, JSONObject())
                    hit.compareAndSet(null, h)
                }
            }
        }
        pool.shutdown(); pool.awaitTermination(20, TimeUnit.SECONDS); pool.shutdownNow()
        return hit.get()
    }
}

fun phoneStatus(c: Context): JSONObject {
    val h = readHealth(c)
    return JSONObject().put("battery", h.battery).put("charging", h.charging).put("temp", h.tempC.toDouble()).put("free", h.freeBytes).put("total", h.totalBytes)
        .put("patch", h.patch).put("model", Build.MODEL).put("score", healthScore(healthIssues(h, scanApps(c).high.size)))
}

/** الملفات العامة تؤخذ من مجلدي التنزيلات والمستندات فقط، لا من ملفات التطبيقات. */
fun wanted(f: MFile, photos: Boolean, videos: Boolean, files: Boolean): Boolean = when (f.kind) {
    Kind.IMAGE -> photos
    Kind.VIDEO -> videos
    else -> files && f.folder.substringBefore('/') in setOf("Download", "Documents")
}

fun pcMessage(e: Throwable): String = when {
    e is PcError && e.code == 401 -> "أُلغي ربط هذا الجوال من الكمبيوتر. اربطه من جديد."
    e is PcError && e.code == 403 -> "انتهت صلاحية الرمز أو استُخدم من قبل. أنشئ رمزًا جديدًا على الكمبيوتر."
    e is PcError && e.message == "space" -> "المساحة المتاحة على الكمبيوتر لا تكفي."
    e is PcError -> "تعذّر على الكمبيوتر حفظ الملفات."
    e is javax.net.ssl.SSLException && generateSequence<Throwable>(e) { it.cause }.any { it is CertificateException } -> "الجهاز الذي ردّ ليس الكمبيوتر المربوط، فأُوقف الاتصال."
    else -> "تعذّر الوصول إلى الكمبيوتر. تأكد أن بصمة مفتوح عليه، وأن الجهازين على الشبكة نفسها."
}

/** حالة النسخ الجارية أو نتيجة آخر نسخ. */
data class PcJob(val running: Boolean, val done: Int = 0, val total: Int = 0, val bytes: Long = 0, val size: Long = 0, val skipped: Int = 0, val error: String? = null)

class PcService : Service() {
    companion object {
        private const val CHANNEL = "pc"
        private const val NOTE = 4
        var job by mutableStateOf<PcJob?>(null); private set
        fun start(c: Context) = ContextCompat.startForegroundService(c, Intent(c, PcService::class.java))
        fun stop(c: Context) { c.stopService(Intent(c, PcService::class.java)) }
        fun clear() { if (job?.running != true) job = null }
    }

    @Volatile private var stopped = false
    @Volatile private var worker: Thread? = null
    private var wake: PowerManager.WakeLock? = null
    private var shown = 0L

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel(CHANNEL, "النسخ إلى الكمبيوتر", NotificationManager.IMPORTANCE_LOW))
        val type = if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC else 0
        ServiceCompat.startForeground(this, NOTE, note("جارٍ التحضير", 0, 0), type)
        if (worker != null) return START_NOT_STICKY
        Pc.init(applicationContext)
        job = PcJob(true)
        wake = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "basma:pc").apply { acquire(6 * 3600_000L) }
        worker = Thread {
            val r = try { run() } catch (e: Exception) { (job ?: PcJob(false)).copy(running = false, error = if (stopped) "أُوقف النسخ. تُستكمل الملفات الباقية في المرة التالية." else pcMessage(e)) }
            android.os.Handler(mainLooper).post { job = r.copy(running = false); stopSelf() }
        }.apply { start() }
        return START_NOT_STICKY
    }

    /** أندرويد 15 وما بعده يحدد مدة لهذا النوع من الخدمات، ويجب الإيقاف فور انتهائها. */
    override fun onTimeout(startId: Int, fgsType: Int) { stopped = true; stopSelf() }

    override fun onDestroy() {
        stopped = true
        wake?.takeIf { it.isHeld }?.release()
        super.onDestroy()
    }

    private fun note(text: String, done: Int, total: Int) = NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_note)
        .setContentTitle("النسخ إلى الكمبيوتر").setContentText(text).setOngoing(true).setProgress(total, done, total == 0)
        .setContentIntent(PendingIntent.getActivity(this, NOTE, Intent(this, MainActivity::class.java).putExtra("page", "PC").addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
        .build()

    private fun show(j: PcJob) {
        val now = android.os.SystemClock.elapsedRealtime()
        if (now - shown < 500 && j.done < j.total) return
        shown = now
        android.os.Handler(mainLooper).post { if (job?.running == true) job = j }
        if (!stopped) getSystemService(NotificationManager::class.java).notify(NOTE, note("${j.done} من ${j.total}", j.done, j.total))
    }

    private fun check() { if (stopped) throw IOException("stopped") }

    private fun need(list: List<Triple<String, Long, Long>>): Pair<List<Int>, Long> {
        val a = JSONArray(); list.forEach { (p, s, d) -> a.put(JSONArray().put(p).put(s).put(d)) }
        val r = Pc.call("/have", JSONObject().put("files", a))
        val n = r.getJSONArray("need")
        return List(n.length()) { n.getInt(it) } to r.getLong("free")
    }

    private fun run(): PcJob {
        Pc.reach(this, phoneStatus(this))
        val all = listFiles(this).filter { wanted(it, Pc.photos, Pc.videos, Pc.files) }
        fun key(f: MFile, size: Long = f.size) = Triple(if (f.folder.isEmpty()) f.name else "${f.folder}/${f.name}", size, f.date)
        check()
        val (idx, free) = need(all.map { key(it) })
        val todo = idx.map { all[it] }
        var j = PcJob(true, total = todo.size, size = todo.sumOf { it.size })
        if (j.size > free) throw PcError(507, "space")
        val place = Build.VERSION.SDK_INT >= 29 && checkSelfPermission(P.ACCESS_MEDIA_LOCATION) == PackageManager.PERMISSION_GRANTED
        for (f in todo) {
            check()
            show(j)
            val sent = send(f, place, { size -> key(f, size) }) { n -> show(j.copy(bytes = j.bytes + n)) }
            j = if (sent) j.copy(done = j.done + 1, bytes = j.bytes + f.size) else j.copy(skipped = j.skipped + 1, bytes = j.bytes + f.size)
        }
        Pc.call("/finish", JSONObject().put("ok", j.skipped == 0))
        Pc.done()
        return j
    }

    /** خطأ إذا كان الملف نفسه غير قابل للقراءة؛ أما انقطاع الشبكة فيعاد مرتين ثم يوقف النسخ. */
    private fun send(f: MFile, place: Boolean, key: (Long) -> Triple<String, Long, Long>, progress: (Long) -> Unit): Boolean {
        val uri = Uri.parse(f.uri)
        // أندرويد يحذف موقع التصوير من الصور المقروءة ما لم نطلب الأصل
        val src = if (place && f.kind == Kind.IMAGE && Build.VERSION.SDK_INT >= 29) MediaStore.setRequireOriginal(uri) else uri
        var tries = 0
        while (true) {
            val fd = try { contentResolver.openAssetFileDescriptor(src, "r") ?: return false } catch (_: Exception) { return false }
            var bad = false
            try {
                fd.use {
                    val size = it.length
                    if (size < 0) return false
                    val k = key(size)
                    // تغيّر الحجم بعد الفهرسة: قد يكون الكمبيوتر يملك هذه النسخة أصلًا
                    if (size != f.size && need(listOf(k)).first.isEmpty()) return true
                    it.createInputStream().use { input ->
                        Pc.file(k.first, k.third, size) { out ->
                            val buf = ByteArray(256 * 1024)
                            var left = size
                            while (left > 0) {
                                check()
                                val n = try { input.read(buf, 0, minOf(buf.size.toLong(), left).toInt()) } catch (e: IOException) { bad = true; throw e }
                                if (n <= 0) { bad = true; throw IOException("changed") }
                                out.write(buf, 0, n)
                                left -= n
                                progress(size - left)
                            }
                        }
                    }
                }
                return true
            } catch (e: PcError) { throw e } catch (e: IOException) {
                check()
                if (bad) return false
                if (++tries > 2) throw e
                Thread.sleep(1500L * tries)
            }
        }
    }
}
