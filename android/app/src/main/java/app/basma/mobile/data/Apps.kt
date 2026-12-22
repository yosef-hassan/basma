package app.basma.mobile.data

import android.Manifest.permission as P
import android.accessibilityservice.AccessibilityServiceInfo
import android.app.admin.DevicePolicyManager
import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Build
import android.view.accessibility.AccessibilityManager
import android.view.inputmethod.InputMethodManager
import androidx.core.app.NotificationManagerCompat

enum class Group(val label: String, val icon: String, val perms: Set<String>) {
    CAMERA("الكاميرا", "camera", setOf(P.CAMERA)),
    MIC("الميكروفون", "mic", setOf(P.RECORD_AUDIO)),
    LOCATION("الموقع", "pin", setOf(P.ACCESS_FINE_LOCATION, P.ACCESS_COARSE_LOCATION)),
    CONTACTS("جهات الاتصال", "user", setOf(P.READ_CONTACTS)),
    SMS("الرسائل النصية", "msg", setOf(P.READ_SMS, P.RECEIVE_SMS)),
    CALLS("سجل المكالمات", "call", setOf(P.READ_CALL_LOG)),
}

enum class Signal(val label: String, val icon: String, val weight: Int, val power: Boolean) {
    SCREEN("يستطيع قراءة محتوى الشاشة", "eye", 3, true),
    ADMIN("مسؤول عن الجهاز", "shield", 3, true),
    NOTIFICATIONS("يقرأ الإشعارات", "bell", 2, true),
    KEYBOARD("لوحة مفاتيح مفعّلة", "keyboard", 2, true),
    SIDELOADED("مثبّت من خارج المتاجر المعروفة", "download", 2, false),
    HIDDEN("بلا أيقونة في قائمة التطبيقات", "hidden", 2, false),
    SENSITIVE("يملك ثلاثة أذونات حساسة أو أكثر", "key", 1, false),
}

enum class Risk { NONE, REVIEW, HIGH }

/**
 * مؤشرات وليست حكمًا: الخطر المرتفع يحتاج قدرة مراقبة فعلية مع مصدر غير معروف
 * ومؤشر ثالث، حتى لا يُتهم تطبيق عادي بسبب ميزة واحدة.
 */
fun riskOf(s: Set<Signal>): Risk {
    val powers = s.count { it.power }
    val high = powers >= 1 && Signal.SIDELOADED in s &&
        (Signal.HIDDEN in s || Signal.SENSITIVE in s || powers >= 2)
    val covert = Signal.HIDDEN in s && Signal.SIDELOADED in s && Signal.SENSITIVE in s
    return when {
        high || covert -> Risk.HIGH
        powers >= 1 -> Risk.REVIEW
        Signal.SIDELOADED in s && (Signal.SENSITIVE in s || Signal.HIDDEN in s) -> Risk.REVIEW
        else -> Risk.NONE
    }
}

/** أسباب مراجعة الأذونات. unusedDays تساوي null عندما لا نعرف آخر استخدام. */
fun reviewReasons(groups: Set<Group>, bgLocation: Boolean, game: Boolean, unusedDays: Long?): List<String> = buildList {
    if (groups.isEmpty()) return@buildList
    if (bgLocation) add("يصل إلى الموقع في الخلفية")
    val odd = groups - Group.CAMERA
    if (game && odd.isNotEmpty()) add("لعبة تصل إلى: " + odd.joinToString("، ") { it.label })
    if (unusedDays != null && unusedDays >= 30) add("لم يُستخدم منذ 30 يومًا أو أكثر")
}

data class AppScan(
    val pkg: String,
    val label: String,
    val groups: Set<Group>,
    val signals: Set<Signal>,
    val reasons: List<String>,
) {
    val risk = riskOf(signals)
}

data class Scan(val apps: List<AppScan>, val usageKnown: Boolean) {
    val high = apps.filter { it.risk == Risk.HIGH }
    val suspects = apps.filter { it.risk != Risk.NONE }
        .sortedWith(compareByDescending<AppScan> { it.risk }.thenByDescending { a -> a.signals.sumOf { it.weight } })
    val review = apps.filter { it.reasons.isNotEmpty() }.sortedByDescending { it.reasons.size }
    fun with(g: Group) = apps.filter { g in it.groups }
}

private val STORES = setOf(
    "com.android.vending", "com.google.android.feedback", "com.sec.android.app.samsungapps",
    "com.huawei.appmarket", "com.hihonor.appmarket", "com.xiaomi.mipicks", "com.xiaomi.market",
    "com.heytap.market", "com.oppo.market", "com.vivo.appstore", "com.amazon.venezia", "org.fdroid.fdroid",
)

@Suppress("DEPRECATION")
private fun installer(pm: PackageManager, pkg: String): String? = runCatching {
    if (Build.VERSION.SDK_INT >= 30) pm.getInstallSourceInfo(pkg).installingPackageName
    else pm.getInstallerPackageName(pkg)
}.getOrNull()

private fun isSystem(ai: ApplicationInfo) = ai.flags and ApplicationInfo.FLAG_SYSTEM != 0

private fun granted(p: PackageInfo): Set<String> {
    val names = p.requestedPermissions ?: return emptySet()
    val flags = p.requestedPermissionsFlags ?: return emptySet()
    return names.filterIndexed { i, _ -> flags[i] and PackageInfo.REQUESTED_PERMISSION_GRANTED != 0 }.toSet()
}

/** يفحص التطبيقات التي ثبّتها المستخدم. تطبيقات الشركة المصنّعة خارج الفحص. */
fun scanApps(c: Context): Scan {
    val pm = c.packageManager
    val now = System.currentTimeMillis()
    val screen = c.getSystemService(AccessibilityManager::class.java)
        .getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)
        .filter { it.capabilities and AccessibilityServiceInfo.CAPABILITY_CAN_RETRIEVE_WINDOW_CONTENT != 0 }
        .mapNotNull { it.resolveInfo?.serviceInfo?.packageName }.toSet()
    val admins = c.getSystemService(DevicePolicyManager::class.java).activeAdmins.orEmpty().map { it.packageName }.toSet()
    val listeners = NotificationManagerCompat.getEnabledListenerPackages(c)
    val keyboards = c.getSystemService(InputMethodManager::class.java).enabledInputMethodList.map { it.packageName }.toSet()
    val lastUsed = readLastUsed(c)

    val apps = pm.getInstalledPackages(PackageManager.GET_PERMISSIONS).mapNotNull { p ->
        val ai = p.applicationInfo ?: return@mapNotNull null
        val pkg = p.packageName
        if (isSystem(ai) || pkg == c.packageName) return@mapNotNull null
        val g = granted(p)
        val groups = Group.entries.filter { grp -> grp.perms.any { it in g } }.toSet()
        val signals = buildSet {
            if (pkg in screen) add(Signal.SCREEN)
            if (pkg in admins) add(Signal.ADMIN)
            if (pkg in listeners) add(Signal.NOTIFICATIONS)
            if (pkg in keyboards) add(Signal.KEYBOARD)
            if (installer(pm, pkg) !in STORES) add(Signal.SIDELOADED)
            if (pm.getLaunchIntentForPackage(pkg) == null) add(Signal.HIDDEN)
            if (groups.size >= 3) add(Signal.SENSITIVE)
        }
        val unused = lastUsed?.let { m -> (now - maxOf(m[pkg] ?: 0L, p.firstInstallTime)) / DAY_MS }
        AppScan(
            pkg = pkg,
            label = ai.loadLabel(pm).toString(),
            groups = groups,
            signals = signals,
            reasons = reviewReasons(
                groups,
                bgLocation = Build.VERSION.SDK_INT >= 29 && P.ACCESS_BACKGROUND_LOCATION in g,
                game = ai.category == ApplicationInfo.CATEGORY_GAME,
                unusedDays = unused,
            ),
        )
    }.sortedBy { it.label }
    return Scan(apps, lastUsed != null)
}
