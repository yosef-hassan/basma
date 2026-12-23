package app.basma.mobile.ui

import android.app.Activity
import android.app.KeyguardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.net.VpnService
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.unit.dp
import app.basma.mobile.data.*
import app.basma.mobile.openSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class Choice(val pkg: String, val label: String, val system: Boolean)

/** التطبيقات التي لها أيقونة، ومعها تطبيقات المستخدم المخفية (تهم جدار الحماية). */
fun choices(c: Context, needInternet: Boolean): List<Choice> {
    val pm = c.packageManager
    val shown = pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0).map { it.activityInfo.packageName }.toSet()
    return pm.getInstalledApplications(0).filter { a ->
        a.packageName != c.packageName && (a.packageName in shown || (needInternet && a.flags and android.content.pm.ApplicationInfo.FLAG_SYSTEM == 0)) &&
            (!needInternet || pm.checkPermission(android.Manifest.permission.INTERNET, a.packageName) == 0)
    }.map { Choice(it.packageName, it.loadLabel(pm).toString(), it.flags and android.content.pm.ApplicationInfo.FLAG_SYSTEM != 0) }
        // تطبيقات المستخدم قبل تطبيقات النظام
        .sortedWith(compareBy({ it.system }, { it.label }))
}

@Composable
private fun Field(value: String, label: String, onChange: (String) -> Unit) {
    val c = LocalColors.current
    OutlinedTextField(
        value, onChange, Modifier.fillMaxWidth(), singleLine = true, label = { Text(label, color = c.mut) },
        textStyle = LocalTextStyle.current.copy(textDirection = TextDirection.Content), shape = RoundedCornerShape(14.dp),
        colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = c.a1, unfocusedBorderColor = c.mut, focusedContainerColor = c.card, unfocusedContainerColor = c.card),
    )
}

private fun LazyListScope.picker(all: List<Choice>?, on: Set<String>, search: String, setSearch: (String) -> Unit, toggle: (String) -> Unit) {
    if (all == null) { loading("جارٍ قراءة التطبيقات"); return }
    if (all.size > 8) item { Field(search, "بحث عن تطبيق", setSearch) }
    val list = all.filter { search.isBlank() || it.label.contains(search.trim(), true) }.sortedByDescending { it.pkg in on }
    if (list.isEmpty()) item { Mut("لا توجد تطبيقات مطابقة.") }
    items(list, key = { it.pkg }) { a ->
        Panel { Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) { AppIcon(a.pkg); Switch(a.label, a.pkg in on) { toggle(a.pkg) } } }
    }
}

@Composable
fun WallScreen(back: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    val mode = FirewallService.mode
    var on by remember { mutableStateOf(FirewallService.apps(ctx)) }
    var search by remember { mutableStateOf("") }
    var want by remember { mutableStateOf(WallMode.OFF) }
    val all by produceState<List<Choice>?>(null) { value = withContext(Dispatchers.IO) { choices(ctx, true) } }
    val consent = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { if (it.resultCode == Activity.RESULT_OK) FirewallService.start(ctx, want) }
    fun set(m: WallMode) {
        if (m == WallMode.OFF) return FirewallService.stop(ctx)
        if (m == WallMode.APPS && on.isEmpty()) return toast(ctx, "اختر تطبيقًا واحدًا على الأقل من القائمة")
        want = m
        val i = VpnService.prepare(ctx)
        if (i == null) FirewallService.start(ctx, m) else consent.launch(i)
    }
    Screen("جدار الحماية", back) {
        item {
            Panel {
                Switch("منع التطبيقات المختارة", mode == WallMode.APPS) { set(if (it) WallMode.APPS else WallMode.OFF) }
                Mut("تُمنع من الإنترنت عبر الواي فاي وبيانات الجوال.", Modifier.padding(top = 4.dp))
            }
        }
        item {
            Panel {
                Switch("حجب المتتبّعات والإعلانات", mode == WallMode.TRACKERS) { set(if (it) WallMode.TRACKERS else WallMode.OFF) }
                Mut(if (mode == WallMode.TRACKERS) "طلبات محجوبة منذ التشغيل: ${FirewallService.blockedCount}" else "يحجب أشهر خدمات الإعلانات والتتبّع في كل التطبيقات.", Modifier.padding(top = 4.dp))
            }
        }
        item { Mut("يعمل خيار واحد في كل مرة، ولا يعمل أي منهما مع تطبيق VPN آخر. تبقى بياناتك على الجوال ولا تمر بخادم خارجي.") }
        item { Head("التطبيقات الممنوعة: ${on.size}") }
        picker(all, on, search, { search = it }) { p ->
            on = if (p in on) on - p else on + p
            FirewallService.saveApps(ctx, on)
            if (mode == WallMode.APPS) if (on.isEmpty()) FirewallService.stop(ctx) else FirewallService.start(ctx, WallMode.APPS)
        }
        item { Mut("لا يشمل الحجب التطبيقات التي تستخدم DNS خاصًا بها. وإذا كان «DNS الخاص» مفعّلًا في إعدادات الجوال فقد لا يعمل.", color = c.mut) }
    }
}

@Composable
fun LockScreen(tick: Int, back: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    var on by remember { mutableStateOf(LockService.apps(ctx)) }
    var search by remember { mutableStateOf("") }
    val usage = remember(tick) { hasUsageAccess(ctx) }
    val overlay = remember(tick) { Settings.canDrawOverlays(ctx) }
    val all by produceState<List<Choice>?>(null) { value = withContext(Dispatchers.IO) { choices(ctx, false) } }
    // تعديل القائمة أو إيقاف القفل يحتاج إلى تأكيد الهوية ما دام القفل يعمل
    var trusted by remember { mutableStateOf(!LockService.running) }
    var then by remember { mutableStateOf<(() -> Unit)?>(null) }
    val auth = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { if (it.resultCode == Activity.RESULT_OK) { trusted = true; then?.invoke() }; then = null }
    val km = ctx.getSystemService(KeyguardManager::class.java)
    fun guard(block: () -> Unit) {
        if (trusted || !LockService.running) return block()
        @Suppress("DEPRECATION") val i = km.createConfirmDeviceCredentialIntent("قفل التطبيقات", "أكّد أنك صاحب الجوال")
        if (i == null) block() else { then = block; auth.launch(i) }
    }
    Screen("قفل التطبيقات", back) {
        if (!usage) item { AccessCard("لمعرفة التطبيق المفتوح الآن، يحتاج بصمة إلى إذن «الوصول إلى الاستخدام».") { ctx.openSettings(Settings.ACTION_USAGE_ACCESS_SETTINGS, ctx.packageName) } }
        if (!overlay) item {
            Panel {
                RowLine({ Tile("key") }, "إذن مطلوب", "لإظهار شاشة القفل فوق التطبيق، يحتاج بصمة إلى إذن «الظهور فوق التطبيقات».")
                Btn("فتح الإعدادات", Modifier.fillMaxWidth().padding(top = 10.dp)) { ctx.openSettings(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, ctx.packageName) }
            }
        }
        item {
            Panel {
                Switch("قفل التطبيقات المختارة", LockService.running) { v ->
                    when {
                        !v -> guard { LockService.stop(ctx) }
                        !km.isDeviceSecure -> toast(ctx, "فعّل قفل الشاشة أولًا")
                        !LockService.ready(ctx) -> toast(ctx, "فعّل الأذونات المطلوبة أولًا")
                        on.isEmpty() -> toast(ctx, "اختر تطبيقًا واحدًا على الأقل من القائمة")
                        else -> { LockService.start(ctx); trusted = true }
                    }
                }
                Mut("تُفتح ببصمتك أو رمز قفل الشاشة.", Modifier.padding(top = 4.dp))
            }
        }
        item { Mut("قد يظهر محتوى التطبيق لأقل من ثانية قبل شاشة القفل. ومن يعرف رمز جوالك يستطيع تجاوزه، فضع الملفات المهمة في الخزنة.") }
        item { Head("التطبيقات المقفلة: ${on.size}") }
        picker(all, on, search, { search = it }) { p ->
            guard {
                on = if (p in on) on - p else on + p
                LockService.saveApps(ctx, on)
                if (on.isEmpty() && LockService.running) LockService.stop(ctx)
            }
        }
    }
}

@Composable
fun LinkScreen(shared: String?, back: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    val scope = rememberCoroutineScope()
    var text by remember { mutableStateOf(shared.orEmpty()) }
    var working by remember { mutableStateOf(false) }
    var url by remember { mutableStateOf<String?>(null) }
    var report by remember { mutableStateOf<LinkReport?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    fun check() {
        val u = findLink(text)
        report = null; error = null; url = u
        if (u == null) { error = "لم نجد رابطًا في النص"; return }
        working = true
        scope.launch { val r = withContext(Dispatchers.IO) { checkLink(u) }; if (url == u) { report = r; if (r == null) error = "الرابط غير صالح" }; working = false }
    }
    LaunchedEffect(shared) { if (!shared.isNullOrBlank()) { text = shared; check() } }
    Screen("فحص الروابط", back) {
        item { Mut("ألصق رابطًا، أو شارك الرسالة مع بصمة من أي تطبيق.") }
        item { Field(text, "الرابط") { text = it; report = null; error = null } }
        item { Btn(if (working) "جارٍ الفحص" else "فحص", Modifier.fillMaxWidth()) { if (!working) check() } }
        error?.let { item { Mut(it, color = c.red) } }
        report?.let { r ->
            item {
                val (color, title) = when (r.level) {
                    LinkLevel.DANGER -> c.red to "رابط خطر، لا تفتحه"
                    LinkLevel.CAREFUL -> c.amber to "احذر من هذا الرابط"
                    LinkLevel.CLEAR -> c.green to if (r.checkedOnline) "لم نجد علامات خطر" else "لم نجد علامات في شكل الرابط"
                }
                Panel(border = color.copy(alpha = .5f)) {
                    RowLine({ Tile(if (r.level == LinkLevel.CLEAR) "check" else "alert", color) }, title, "الموقع: ${r.host}")
                    r.reasons.forEach { Mut("• $it", Modifier.padding(top = 6.dp)) }
                    if (r.finalUrl != null) Mut("الوجهة: ${r.finalUrl.take(120)}", Modifier.padding(top = 6.dp))
                    if (!r.checkedOnline) Mut("تعذّر فحص قائمة المواقع الضارة. تحقق من الإنترنت.", Modifier.padding(top = 6.dp), c.amber)
                    if (r.level == LinkLevel.CLEAR) Mut("قد يكون الرابط احتياليًا وجديدًا لم يُكتشف بعد. لا تدخل كلمة مرورك إلا في موقع تعرفه.", Modifier.padding(top = 6.dp))
                }
            }
            if (r.level != LinkLevel.DANGER) item {
                Btn("فتح الرابط", Modifier.fillMaxWidth(), primary = false) {
                    runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.onFailure { toast(ctx, "لا يوجد تطبيق يفتح هذا الرابط") }
                }
            }
        }
        item { Panel { RowLine({ Tile("shield") }, "ما الذي يُرسل؟", "اسم الموقع فقط إلى Cloudflare للمقارنة بقائمة المواقع الضارة. وتُسأل خدمة الاختصار عن وجهة الرابط المختصر.") } }
    }
}
