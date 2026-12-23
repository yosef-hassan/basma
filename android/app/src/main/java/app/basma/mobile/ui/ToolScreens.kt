package app.basma.mobile.ui

import android.Manifest
import android.app.Activity
import android.app.KeyguardManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.basma.mobile.BuildConfig
import app.basma.mobile.data.*
import app.basma.mobile.openSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun LeaksScreen(back: () -> Unit) {
    val c = LocalColors.current
    val scope = rememberCoroutineScope()
    var pw by remember { mutableStateOf("") }
    var result by remember { mutableStateOf<Result<Int>?>(null) }
    var working by remember { mutableStateOf(false) }
    fun check() {
        if (pw.isEmpty() || working) return
        working = true; result = null
        val p = pw
        scope.launch { val r = withContext(Dispatchers.IO) { runCatching { checkLeak(p) } }; if (p == pw) result = r; working = false }
    }
    Screen("كلمات المرور المسرّبة", back) {
        item { Mut("أدخل كلمة مرور لمعرفة ظهورها في تسريبات سابقة.") }
        item { Secret(pw, "كلمة المرور", { check() }) { pw = it; result = null } }
        item { Btn(if (working) "جارٍ الفحص" else "فحص", Modifier.fillMaxWidth()) { check() } }
        result?.let { r ->
            item {
                val n = r.getOrNull()
                val (color, title, text) = when {
                    n == null -> Triple(c.amber, "تعذّر الفحص", "تحقق من اتصال الإنترنت ثم أعد المحاولة.")
                    n > 0 -> Triple(c.red, "ظهرت في التسريبات", "عدد المرات: ${"%,d".format(java.util.Locale.US, n)}. غيّرها في كل حساب يستخدمها.")
                    else -> Triple(c.green, "لم تظهر في التسريبات المعروفة", "هذا لا يعني أنها قوية. استخدم كلمة طويلة ومختلفة لكل حساب.")
                }
                Panel(border = color.copy(alpha = .5f)) { RowLine({ Tile(if (n == 0) "check" else "alert", color) }, title, text) }
            }
        }
        item {
            Panel { RowLine({ Tile("shield") }, "خصوصيتك محفوظة", "لا تُرسل كلمة المرور ولا تُحفظ. تُرسل أول 5 خانات من بصمتها المشفّرة إلى خدمة Have I Been Pwned، وتجري المقارنة على جوالك.") }
        }
    }
}

private fun Context.secure() = getSystemService(KeyguardManager::class.java).isDeviceSecure

@Composable
fun AlarmScreen(back: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    val state = AlarmService.state
    val begin = { AlarmService.start(ctx, Prefs.motion, Prefs.charger, Prefs.pocket, Prefs.delay) }
    val notify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { begin() }
    val auth = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { if (it.resultCode == Activity.RESULT_OK) AlarmService.stop(ctx) }
    Screen("إنذار السرقة", back) {
        item {
            val color = when (state) { AlarmState.RINGING -> c.red; AlarmState.ARMED -> c.green; else -> c.a1 }
            Column(Modifier.fillMaxWidth().padding(vertical = 18.dp), Arrangement.spacedBy(6.dp), Alignment.CenterHorizontally) {
                Ic("bell", color, 54.dp)
                Text(
                    when (state) { AlarmState.OFF -> "الإنذار متوقف"; AlarmState.COUNTDOWN -> "${AlarmService.left}"; AlarmState.ARMED -> "الإنذار يعمل"; AlarmState.RINGING -> AlarmService.reason },
                    fontWeight = FontWeight.SemiBold, fontSize = if (state == AlarmState.COUNTDOWN) 34.sp else 18.sp, lineHeight = 42.sp,
                )
                Mut(when (state) {
                    AlarmState.OFF -> "يصدر صوتًا عاليًا إذا لمس أحد جوالك"
                    AlarmState.COUNTDOWN -> "ضع الجوال في مكانه"
                    AlarmState.ARMED -> "يمكنك قفل الشاشة الآن"
                    AlarmState.RINGING -> "أكّد هويتك لإيقاف الصوت"
                })
            }
        }
        if (state == AlarmState.OFF) {
            alarmOptions()
            item {
                Btn("تشغيل الإنذار", Modifier.fillMaxWidth()) {
                    when {
                        !ctx.secure() -> toast(ctx, "فعّل قفل الشاشة أولًا حتى لا يوقف غيرك الإنذار")
                        !Prefs.motion && !Prefs.charger && !Prefs.pocket -> toast(ctx, "فعّل خيارًا واحدًا على الأقل")
                        Build.VERSION.SDK_INT >= 33 && ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED -> notify.launch(Manifest.permission.POST_NOTIFICATIONS)
                        else -> begin()
                    }
                }
            }
            item { Mut("لا يمنع الإنذار إطفاء الجوال. وإذا انقطع الشاحن بسبب الكهرباء فسيعمل أيضًا.") }
        } else item {
            Btn(if (state == AlarmState.COUNTDOWN) "إلغاء" else "إيقاف الإنذار", Modifier.fillMaxWidth()) {
                if (state == AlarmState.COUNTDOWN || !ctx.secure()) AlarmService.stop(ctx)
                else @Suppress("DEPRECATION") ctx.getSystemService(KeyguardManager::class.java)
                    .createConfirmDeviceCredentialIntent("إيقاف الإنذار", "أكّد أنك صاحب الجوال")?.let { auth.launch(it) }
            }
        }
    }
}

private fun androidx.compose.foundation.lazy.LazyListScope.alarmOptions() {
    item { Panel { Switch("عند تحريك الجوال", Prefs.motion) { Prefs.chooseMotion(it) } } }
    item { Panel { Switch("عند فصل الشاحن", Prefs.charger) { Prefs.chooseCharger(it) } } }
    item { Panel { Switch("عند إخراجه من الجيب", Prefs.pocket) { Prefs.choosePocket(it) } } }
    item {
        Panel {
            Text("مهلة البدء", fontWeight = FontWeight.Medium)
            Row(Modifier.padding(top = 8.dp), Arrangement.spacedBy(8.dp)) { listOf(5, 10, 30).forEach { d -> Chip("$d ثوانٍ".replace("30 ثوانٍ", "30 ثانية"), Prefs.delay == d) { Prefs.chooseDelay(d) } } }
        }
    }
}

@Composable
fun SettingsScreen(tick: Int, back: () -> Unit, open: (Page) -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    var bio by remember(tick) { mutableStateOf(Vault.bioEnabled) }
    Screen("الإعدادات", back) {
        item { Head("التحديثات") }
        item { UpdatePanel() }
        item { Panel { Switch("البحث التلقائي مرة كل يوم", Update.auto) { Update.chooseAuto(it) } } }
        item { Head("المظهر") }
        item { Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { Look.entries.forEach { Chip(it.label, Prefs.look == it) { Prefs.chooseLook(it) } } } }
        item { Head("الأذونات") }
        item {
            // tick يعيد القراءة بعد العودة من إعدادات أندرويد
            val usage = remember(tick) { hasUsageAccess(ctx) }
            val media = remember(tick) { mediaAccess(ctx) }
            val notes = remember(tick) { ctx.getSystemService(android.app.NotificationManager::class.java).areNotificationsEnabled() }
            Panel {
                Perm("الوصول إلى الاستخدام", "استهلاك الإنترنت والتطبيقات المهملة", if (usage) "مفعّل" else "غير مفعّل", usage) { ctx.openSettings(Settings.ACTION_USAGE_ACCESS_SETTINGS, ctx.packageName) }
                Perm("الصور والملفات", "التنظيف والنسخ إلى الكمبيوتر", when (media) { MediaAccess.NONE -> "غير مفعّل"; MediaAccess.PARTIAL -> "جزئي"; MediaAccess.MEDIA -> "الصور والفيديو"; MediaAccess.ALL -> "كل الملفات" }, media != MediaAccess.NONE) { ctx.openSettings(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, ctx.packageName) }
                Perm("الإشعارات", "إنذار السرقة وتقدّم النسخ", if (notes) "مفعّل" else "غير مفعّل", notes) { ctx.openSettings(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, ctx.packageName) }
            }
        }
        item { Head("خزنة الملفات") }
        item {
            Panel {
                Switch("الفتح بالبصمة", bio) { on ->
                    when {
                        !on -> { Vault.disableBio(); bio = false }
                        !canBio(ctx) -> toast(ctx, "لا توجد بصمة مسجّلة على الجوال، أو أنه لا يدعمها")
                        !Vault.unlocked -> { toast(ctx, "افتح الخزنة بكلمة المرور أولًا"); open(Page.VAULT) }
                        else -> enableVaultBio(ctx) { bio = true }
                    }
                }
            }
        }
        item { Head("إنذار السرقة") }
        alarmOptions()
        item { Head("حول بصمة") }
        item {
            Panel {
                RowLine({ androidx.compose.foundation.Image(androidx.compose.ui.res.painterResource(app.basma.mobile.R.drawable.logo), null, Modifier.size(38.dp)) }, "بصمة للأندرويد", "الإصدار ${ltr(BuildConfig.VERSION_NAME)}")
                Mut("يستخدم بصمة الإنترنت لفحص كلمات المرور المسرّبة والروابط عندما تطلب ذلك، والبحث عن التحديثات في GitHub، والشبكة المحلية للنسخ إلى كمبيوترك. لا يجمع معلومات عنك.", Modifier.padding(top = 10.dp))
                Mut("الخط: IBM Plex Sans Arabic برخصة SIL OFL 1.1", Modifier.padding(top = 6.dp))
            }
        }
    }
}

@Composable
private fun Perm(title: String, sub: String, state: String, ok: Boolean, onClick: () -> Unit) {
    val c = LocalColors.current
    Row(Modifier.fillMaxWidth().tap(onClick).padding(vertical = 8.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) { Text(title, fontWeight = FontWeight.Medium); Mut(sub) }
        Badge(state, if (ok) c.green else c.amber)
    }
}
