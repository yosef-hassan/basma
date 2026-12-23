package app.basma.mobile.ui

import android.Manifest.permission as P
import android.content.Context
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import app.basma.mobile.ScanActivity
import app.basma.mobile.data.*
import app.basma.mobile.openSettings
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** نص عربي دائمًا، حتى لو كانت لغة الجوال غيرها. */
internal fun since(t: Long, now: Long = System.currentTimeMillis()): String {
    fun n(v: Long, one: String, two: String, few: String, many: String) = "قبل " + when { v == 1L -> one; v == 2L -> two; v <= 10 -> "$v $few"; else -> "$v $many" }
    val m = (now - t).coerceAtLeast(0) / 60_000
    return when {
        m < 1 -> "قبل لحظات"
        m < 60 -> n(m, "دقيقة", "دقيقتين", "دقائق", "دقيقة")
        m < 1440 -> n(m / 60, "ساعة", "ساعتين", "ساعات", "ساعة")
        else -> n(m / 1440, "يوم", "يومين", "أيام", "يومًا")
    }
}

@Composable
fun PcScreen(tick: Int, back: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var manual by remember { mutableStateOf(false) }
    var text by remember { mutableStateOf("") }
    var unpair by remember { mutableStateOf(false) }
    val job = PcService.job
    val name = Pc.name

    fun pair(raw: String) {
        if (busy) return
        val code = parsePair(raw)
        if (code == null) { error = "هذا ليس رمز ربط من بصمة."; return }
        busy = true; error = null
        scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { Pc.pair(code); runCatching { Pc.call("/status", phoneStatus(ctx)) } } }
            busy = false
            r.onSuccess { text = ""; manual = false; PcService.clear() }.onFailure { error = pcMessage(it) }
        }
    }
    val scan = rememberLauncherForActivityResult(ScanContract()) { it.contents?.let(::pair) }
    val openScan = {
        scan.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE).setCaptureActivity(ScanActivity::class.java)
            .setOrientationLocked(false).setBeepEnabled(false).setPrompt("وجّه الكاميرا إلى الرمز على شاشة الكمبيوتر"))
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) openScan() else { manual = true; error = "لم يُسمح باستخدام الكاميرا. الصق الرمز نصًا، أو اسمح بها من إعدادات التطبيق." }
    }
    val media = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (mediaAccess(ctx) == MediaAccess.NONE) ctx.openSettings(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, ctx.packageName) else PcService.start(ctx)
    }
    fun begin() {
        error = null
        val ask = buildList {
            if (mediaAccess(ctx) == MediaAccess.NONE) addAll(mediaPermissions())
            // موقع التصوير داخل الصورة، والإشعار الذي يعرض التقدم
            if (Build.VERSION.SDK_INT >= 29) add(P.ACCESS_MEDIA_LOCATION)
            if (Build.VERSION.SDK_INT >= 33) add(P.POST_NOTIFICATIONS)
        }.filter { ctx.checkSelfPermission(it) != android.content.pm.PackageManager.PERMISSION_GRANTED }
        val seen = ctx.getSharedPreferences("pc", Context.MODE_PRIVATE)
        // الأذونات الاختيارية تُطلب مرة واحدة فقط
        if (ask.isEmpty() || (mediaAccess(ctx) != MediaAccess.NONE && seen.getBoolean("asked", false))) PcService.start(ctx)
        else { seen.edit().putBoolean("asked", true).apply(); media.launch(ask.toTypedArray()) }
    }

    if (unpair) Ask("إلغاء الربط؟", "يتوقف النسخ إلى «$name». تبقى الملفات المنسوخة على الكمبيوتر.", "إلغاء الربط", { unpair = false }, "رجوع") {
        unpair = false; PcService.stop(ctx); Pc.forget(); PcService.clear()
    }

    Screen("الربط مع الكمبيوتر", back) {
        error?.let { item { Panel(border = c.red.copy(alpha = .5f)) { Mut(it, color = c.red) } } }
        if (name == null) {
            item {
                Panel {
                    RowLine({ Tile("desktop") }, "انسخ صورك وملفاتك إلى الكمبيوتر", "عبر الشبكة المحلية مباشرة، دون المرور بالإنترنت")
                    Spacer(Modifier.height(12.dp))
                    Mut("1. افتح بصمة على الكمبيوتر، ثم «الربط مع الجوال»، وانقر «ربط جوال».")
                    Mut("2. تأكد أن الجوال والكمبيوتر على الشبكة نفسها.")
                    Mut("3. امسح الرمز الظاهر على شاشة الكمبيوتر.")
                }
            }
            item {
                if (busy) Panel { Mut("جارٍ الربط...") } else Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Btn("مسح الرمز", Modifier.fillMaxWidth()) {
                        error = null
                        if (ctx.checkSelfPermission(P.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED) openScan() else camera.launch(P.CAMERA)
                    }
                    if (!manual) Btn("إدخال الرمز نصًا", Modifier.fillMaxWidth(), primary = false) { manual = true }
                    else {
                        OutlinedTextField(
                            text, { text = it }, Modifier.fillMaxWidth(), label = { Text("الرمز", color = c.mut) }, maxLines = 4,
                            keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Uri), shape = RoundedCornerShape(14.dp),
                            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = c.a1, unfocusedBorderColor = c.mut, focusedContainerColor = c.card, unfocusedContainerColor = c.card),
                        )
                        Btn("ربط", Modifier.fillMaxWidth(), primary = false) { pair(text) }
                    }
                }
            }
            item { Mut("يحتوي الرمز على مفتاح الربط، ويُستخدم مرة واحدة. تُستخدم الكاميرا لقراءة الرمز فقط.") }
            return@Screen
        }
        val run = job?.running == true
        item {
            Panel {
                RowLine({ Tile("desktop") }, name, if (Pc.last > 0) "آخر نسخ ${since(Pc.last)}" else "مربوط. لم تُنسخ أي ملفات بعد") { if (!run) Text("إلغاء الربط", Modifier.tap { unpair = true }.padding(8.dp), color = c.red, fontWeight = FontWeight.Medium) }
            }
        }
        if (job != null) item {
            Panel(border = when { run -> c.line; job.error != null || job.skipped > 0 -> c.amber.copy(alpha = .5f); else -> c.green.copy(alpha = .5f) }) {
                when {
                    run && job.total == 0 -> Text("جارٍ البحث عن الملفات الجديدة...", fontWeight = FontWeight.Medium)
                    run -> {
                        Text("جارٍ النسخ: ${job.done} من ${job.total}", fontWeight = FontWeight.Medium)
                        Bar((if (job.size > 0) (job.bytes.toFloat() / job.size).coerceIn(0f, 1f) else 0f) to c.a1)
                        Mut("${fmtSize(job.bytes)} من ${fmtSize(job.size)}. يمكنك مغادرة بصمة، ويستمر النسخ.", Modifier.padding(top = 8.dp))
                    }
                    job.error != null -> { Text(job.error, fontWeight = FontWeight.Medium); if (job.done > 0) Mut("نُسخ قبل ذلك: ${job.done}") }
                    job.total == 0 -> Text("كل ملفاتك موجودة على الكمبيوتر.", fontWeight = FontWeight.Medium)
                    else -> { Text("اكتمل النسخ: ${job.done} (${fmtSize(job.size)})", fontWeight = FontWeight.Medium); if (job.skipped > 0) Mut("تعذّرت قراءة: ${job.skipped}. تُعاد المحاولة في المرة التالية.") }
                }
            }
        }
        item {
            if (run) Btn("إيقاف", Modifier.fillMaxWidth(), primary = false) { PcService.stop(ctx) }
            else Btn("نسخ الجديد الآن", Modifier.fillMaxWidth()) {
                if (!Pc.photos && !Pc.videos && !Pc.files) error = "اختر نوعًا واحدًا على الأقل." else begin()
            }
        }
        if (!run) {
            item { Head("ما يُنسخ") }
            item {
                val access = remember(tick, job) { mediaAccess(ctx) }
                Panel {
                    Switch("الصور", Pc.photos) { Pc.choose(photos = it) }
                    Switch("الفيديوهات", Pc.videos) { Pc.choose(videos = it) }
                    Switch("ملفات التنزيلات والمستندات", Pc.files) { on ->
                        if (on && access != MediaAccess.ALL && Build.VERSION.SDK_INT >= 30) {
                            toast(ctx, "يحتاج هذا إلى إذن الوصول إلى كل الملفات")
                            ctx.openSettings(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, ctx.packageName)
                        }
                        Pc.choose(files = on)
                    }
                    if (Pc.files && access != MediaAccess.ALL) Mut("لم يُمنح إذن الوصول إلى كل الملفات، فلن تُنسخ التنزيلات والمستندات كاملة.", color = c.amber)
                    if (access == MediaAccess.PARTIAL) Mut("سمحت لبصمة ببعض الصور فقط، فلن يُنسخ غيرها.", color = c.amber)
                }
            }
            item { Mut("النسخ في اتجاه واحد: لا يُحذف شيء من الجوال، ولا يُستبدل ملف على الكمبيوتر. تُرسل أيضًا حالة الجوال (البطارية والمساحة والنتيجة) لتظهر في بصمة على الكمبيوتر.") }
        }
    }
}
