package app.basma.mobile.data

import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.usage.StorageStatsManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.storage.StorageManager
import java.time.LocalDate
import java.time.temporal.ChronoUnit

data class Health(
    val totalBytes: Long,
    val freeBytes: Long,
    val battery: Int,
    val charging: Boolean,
    val tempC: Float,
    val batteryGood: Boolean,
    val cycles: Int?,
    val ramTotal: Long,
    val ramFree: Long,
    val lowMemory: Boolean,
    val patch: String,
    val patchAgeDays: Long?,
    val screenLock: Boolean,
) {
    val storageUsed: Float get() = if (totalBytes <= 0) 0f else 1f - freeBytes.toFloat() / totalBytes
    val ramUsed: Float get() = if (ramTotal <= 0) 0f else 1f - ramFree.toFloat() / ramTotal
}

data class Issue(val text: String, val points: Int)

/** النتيجة = 100 ناقص نقاط كل ملاحظة، والملاحظات كلها ظاهرة للمستخدم. */
fun healthIssues(h: Health, highRiskApps: Int): List<Issue> = buildList {
    if (highRiskApps > 0) add(Issue("توجد تطبيقات مرتفعة الخطورة: $highRiskApps", 30))
    if (!h.screenLock) add(Issue("قفل الشاشة غير مفعّل", 25))
    when {
        h.storageUsed >= .95f -> add(Issue("المساحة شبه ممتلئة", 20))
        h.storageUsed >= .85f -> add(Issue("المساحة المتاحة قليلة", 10))
    }
    when {
        h.tempC >= 45f -> add(Issue("حرارة البطارية مرتفعة جدًا", 20))
        h.tempC >= 40f -> add(Issue("حرارة البطارية مرتفعة", 10))
    }
    if (!h.batteryGood) add(Issue("يُبلغ النظام عن مشكلة في البطارية", 15))
    val age = h.patchAgeDays
    if (age != null) when {
        age >= 365 -> add(Issue("مضى أكثر من سنة على آخر تحديث أمني", 15))
        age >= 180 -> add(Issue("مضى أكثر من ستة أشهر على آخر تحديث أمني", 8))
    }
    if (h.lowMemory) add(Issue("الذاكرة المتاحة منخفضة", 5))
}

fun healthScore(issues: List<Issue>): Int = (100 - issues.sumOf { it.points }).coerceIn(0, 100)

fun patchAge(patch: String, today: LocalDate): Long? =
    runCatching { ChronoUnit.DAYS.between(LocalDate.parse(patch), today).coerceAtLeast(0) }.getOrNull()

fun readHealth(c: Context): Health {
    val ssm = c.getSystemService(StorageStatsManager::class.java)
    val total = ssm.getTotalBytes(StorageManager.UUID_DEFAULT)
    val free = ssm.getFreeBytes(StorageManager.UUID_DEFAULT)
    val b = c.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
    val level = b?.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) ?: 0
    val scale = (b?.getIntExtra(BatteryManager.EXTRA_SCALE, 100) ?: 100).coerceAtLeast(1)
    val bad = setOf(
        BatteryManager.BATTERY_HEALTH_DEAD,
        BatteryManager.BATTERY_HEALTH_OVER_VOLTAGE,
        BatteryManager.BATTERY_HEALTH_UNSPECIFIED_FAILURE,
    )
    val cycles = if (Build.VERSION.SDK_INT >= 34) {
        b?.getIntExtra(BatteryManager.EXTRA_CYCLE_COUNT, -1)?.takeIf { it > 0 }
    } else null
    val mem = ActivityManager.MemoryInfo()
    c.getSystemService(ActivityManager::class.java).getMemoryInfo(mem)
    return Health(
        totalBytes = total,
        freeBytes = free,
        battery = level * 100 / scale,
        charging = (b?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0) != 0,
        tempC = (b?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) ?: 0) / 10f,
        batteryGood = (b?.getIntExtra(BatteryManager.EXTRA_HEALTH, 1) ?: 1) !in bad,
        cycles = cycles,
        ramTotal = mem.totalMem,
        ramFree = mem.availMem,
        lowMemory = mem.lowMemory,
        patch = Build.VERSION.SECURITY_PATCH,
        patchAgeDays = patchAge(Build.VERSION.SECURITY_PATCH, LocalDate.now()),
        screenLock = c.getSystemService(KeyguardManager::class.java).isDeviceSecure,
    )
}
