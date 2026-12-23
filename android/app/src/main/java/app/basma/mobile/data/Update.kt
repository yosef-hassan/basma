package app.basma.mobile.data

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageInstaller
import android.os.Build
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.basma.mobile.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import java.io.File
import java.io.IOException
import java.net.URL
import java.security.MessageDigest
import javax.net.ssl.HttpsURLConnection

private const val TAG = "android-v"
private const val API = "https://api.github.com/repos/yosef-hassan/basma/releases?per_page=100"
private const val DAY = 24 * 3600_000L
private const val MAX_APK = 200L * 1024 * 1024
private val HOSTS = setOf("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")

/** 0.2.0-beta2 أقدم من 0.2.0-beta3، وكلاهما أقدم من 0.2.0. */
fun versionKey(v: String): List<Int>? {
    val m = Regex("""(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:-beta(\d{1,4}))?""").matchEntire(v) ?: return null
    return m.groupValues.subList(1, 4).map { it.toInt() } + (m.groupValues[4].toIntOrNull() ?: Int.MAX_VALUE)
}

fun isNewer(a: String, b: String): Boolean {
    val x = versionKey(a) ?: return false
    val y = versionKey(b) ?: return false
    return x.zip(y).firstOrNull { it.first != it.second }?.let { it.first > it.second } ?: false
}

data class NewVersion(val version: String, val url: String, val size: Long, val sha256: String, val notes: String)

/** أحدث إصدار أندرويد في صفحة الإصدارات. إصدارات ويندوز في الصفحة نفسها تُتجاهل. */
fun findUpdate(json: String, current: String): NewVersion? {
    val all = JSONArray(json)
    var best: NewVersion? = null
    for (i in 0 until all.length()) {
        val r = all.getJSONObject(i)
        val tag = r.optString("tag_name")
        if (r.optBoolean("draft") || !tag.startsWith(TAG)) continue
        val v = tag.removePrefix(TAG)
        // النسخة النهائية لا تُعرض عليها النسخ التجريبية
        if (!isNewer(v, best?.version ?: current) || ("-beta" in v && "-beta" !in current)) continue
        val assets = r.getJSONArray("assets")
        for (k in 0 until assets.length()) {
            val a = assets.getJSONObject(k)
            val sum = a.optString("digest").removePrefix("sha256:")
            if (a.optString("name").endsWith(".apk") && sum.length == 64 && a.optLong("size") in 1..MAX_APK) {
                best = NewVersion(v, a.getString("browser_download_url"), a.getLong("size"), sum.lowercase(), plainNotes(r.optString("body")))
                break
            }
        }
    }
    return best
}

/** أول قسم من ملاحظات الإصدار دون رموز التنسيق. */
fun plainNotes(md: String): String = md.lineSequence().map { it.trim() }
    .dropWhile { !it.startsWith("- ") }.takeWhile { it.startsWith("- ") }
    .joinToString("\n") { "• " + it.removePrefix("- ").replace("**", "").replace("`", "") }.take(700)

enum class UpStage { IDLE, CHECKING, LATEST, AVAILABLE, DOWNLOADING, INSTALLING }

object Update {
    private lateinit var p: SharedPreferences
    private val scope = MainScope()
    var stage by mutableStateOf(UpStage.IDLE); private set
    var found by mutableStateOf<NewVersion?>(null); private set
    var progress by mutableStateOf(0f); private set
    var error by mutableStateOf<String?>(null); private set
    var auto by mutableStateOf(true); private set

    fun init(c: Context) {
        p = c.getSharedPreferences("update", Context.MODE_PRIVATE)
        auto = p.getBoolean("auto", true)
        if (stage == UpStage.IDLE) File(c.cacheDir, "update").deleteRecursively()
        if (auto && System.currentTimeMillis() - p.getLong("last", 0) !in 0 until DAY) check(true)
    }
    fun chooseAuto(v: Boolean) { auto = v; p.edit().putBoolean("auto", v).apply() }

    fun check(quiet: Boolean = false) {
        if (stage in setOf(UpStage.CHECKING, UpStage.DOWNLOADING, UpStage.INSTALLING)) return
        stage = UpStage.CHECKING; error = null
        scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { findUpdate(fetch(), BuildConfig.VERSION_NAME) } }
            r.onSuccess {
                // إن وُجد تحديث يُعاد البحث عند الفتح التالي، حتى لا يختفي بعد إغلاق التطبيق
                p.edit().putLong("last", if (it == null) System.currentTimeMillis() else 0).apply()
                found = it; stage = if (it != null) UpStage.AVAILABLE else UpStage.LATEST
            }.onFailure { found = null; stage = UpStage.IDLE; if (!quiet) error = "تعذّر البحث عن تحديث. تأكد من اتصالك بالإنترنت." }
        }
    }

    private fun open(url: String): HttpsURLConnection = (URL(url).openConnection() as HttpsURLConnection).apply {
        connectTimeout = 15_000; readTimeout = 30_000
        setRequestProperty("User-Agent", "Basma")
    }

    private fun fetch(): String {
        val c = open(API)
        try {
            c.setRequestProperty("Accept", "application/vnd.github+json")
            if (c.responseCode != 200) throw IOException("HTTP ${c.responseCode}")
            return c.inputStream.bufferedReader().readText()
        } finally { c.disconnect() }
    }

    fun install(ctx: Context) {
        val v = found ?: return
        if (stage != UpStage.AVAILABLE) return
        val c = ctx.applicationContext
        stage = UpStage.DOWNLOADING; progress = 0f; error = null
        scope.launch {
            val r = withContext(Dispatchers.IO) {
                runCatching {
                    val f = download(c, v)
                    val info = c.packageManager.getPackageArchiveInfo(f.path, 0) ?: throw IOException("apk")
                    if (info.packageName != c.packageName) throw IOException("package")
                    withContext(Dispatchers.Main) { stage = UpStage.INSTALLING }
                    commit(c, f)
                }
            }
            r.onFailure { fail(if (it.message == "sha") "الملف الذي نُزّل لا يطابق الأصل، فأُلغي التحديث." else "تعذّر تنزيل التحديث. حاول مرة أخرى.") }
        }
    }

    fun fail(text: String?) { error = text; stage = if (found != null) UpStage.AVAILABLE else UpStage.IDLE }

    private fun download(c: Context, v: NewVersion): File {
        var url = v.url
        repeat(5) {
            // كل تحويل يُفحص، فلا يُنزّل الملف إلا من خوادم GitHub
            val u = URL(url)
            if (u.protocol != "https" || u.host !in HOSTS) throw IOException("host")
            val con = open(url).apply { instanceFollowRedirects = false }
            try {
                val code = con.responseCode
                if (code in 300..399) { url = URL(u, con.getHeaderField("Location") ?: throw IOException("redirect")).toString(); return@repeat }
                if (code != 200) throw IOException("HTTP $code")
                val f = File(File(c.cacheDir, "update").apply { mkdirs() }, "basma.apk")
                val md = MessageDigest.getInstance("SHA-256")
                var n = 0L
                con.inputStream.use { i -> f.outputStream().use { o ->
                    val b = ByteArray(64 * 1024)
                    while (true) {
                        val k = i.read(b); if (k < 0) break
                        n += k; if (n > v.size) throw IOException("sha")
                        md.update(b, 0, k); o.write(b, 0, k)
                        val done = n.toFloat() / v.size
                        if (done - progress > .01f) scope.launch { progress = done }
                    }
                } }
                if (md.digest().joinToString("") { "%02x".format(it) } != v.sha256) { f.delete(); throw IOException("sha") }
                return f
            } finally { con.disconnect() }
        }
        throw IOException("redirect")
    }

    /** أندرويد نفسه يعرض نافذة الموافقة، ويرفض أي ملف بتوقيع مختلف عن النسخة المثبتة. */
    private fun commit(c: Context, f: File) {
        val pi = c.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply { setAppPackageName(c.packageName); setSize(f.length()) }
        val id = pi.createSession(params)
        pi.openSession(id).use { s ->
            s.openWrite("basma", 0, f.length()).use { o -> f.inputStream().use { it.copyTo(o) }; s.fsync(o) }
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
            s.commit(PendingIntent.getBroadcast(c, id, Intent(c, InstallReceiver::class.java), flags).intentSender)
        }
    }
}

class InstallReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        when (i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION") val ask = i.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                runCatching { c.startActivity(ask!!.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.onFailure { Update.fail("تعذّر فتح نافذة التثبيت. حاول مرة أخرى.") }
            }
            PackageInstaller.STATUS_SUCCESS -> {}
            PackageInstaller.STATUS_FAILURE_ABORTED -> Update.fail(null)
            PackageInstaller.STATUS_FAILURE_CONFLICT, PackageInstaller.STATUS_FAILURE_INCOMPATIBLE -> Update.fail("هذا الإصدار لا يتوافق مع النسخة المثبتة.")
            PackageInstaller.STATUS_FAILURE_STORAGE -> Update.fail("المساحة المتاحة على الجوال لا تكفي.")
            else -> Update.fail("لم يكتمل تثبيت التحديث.")
        }
    }
}
