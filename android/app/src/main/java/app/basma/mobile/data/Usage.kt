package app.basma.mobile.data

import android.app.AppOpsManager
import android.app.usage.NetworkStats
import android.app.usage.NetworkStatsManager
import android.app.usage.UsageStatsManager
import android.content.Context
import android.net.ConnectivityManager
import android.os.Build
import android.os.Process
import java.time.LocalDate
import java.time.ZoneId

enum class Period(val label: String, val days: Long) { TODAY("اليوم", 0), WEEK("7 أيام", 6), MONTH("30 يومًا", 29) }
enum class Via(val label: String) { ALL("الكل"), WIFI("الواي فاي"), MOBILE("بيانات الجوال") }

data class Traffic(val down: Long, val up: Long) {
    val sum get() = down + up
    operator fun plus(o: Traffic) = Traffic(down + o.down, up + o.up)
}

data class AppTraffic(val key: String, val label: String, val pkg: String?, val traffic: Traffic)

const val KEY_SYSTEM = "system"
const val KEY_REMOVED = "removed"
const val KEY_TETHER = "tether"

/** تجميع أرقام المستخدمين (UID) في صفوف العرض. خدمات النظام كلها بصف واحد. */
fun groupKey(uid: Int): String = when {
    uid == NetworkStats.Bucket.UID_REMOVED -> KEY_REMOVED
    uid == NetworkStats.Bucket.UID_TETHERING -> KEY_TETHER
    uid < 0 || uid % 100_000 < Process.FIRST_APPLICATION_UID -> KEY_SYSTEM
    else -> "uid:$uid"
}

@Suppress("DEPRECATION")
fun hasUsageAccess(c: Context): Boolean {
    val ops = c.getSystemService(AppOpsManager::class.java)
    val op = AppOpsManager.OPSTR_GET_USAGE_STATS
    val mode = if (Build.VERSION.SDK_INT >= 29) ops.unsafeCheckOpNoThrow(op, Process.myUid(), c.packageName)
    else ops.checkOpNoThrow(op, Process.myUid(), c.packageName)
    return mode == AppOpsManager.MODE_ALLOWED
}

@Suppress("DEPRECATION")
fun readTraffic(c: Context, period: Period, via: Via): List<AppTraffic> {
    val nsm = c.getSystemService(NetworkStatsManager::class.java)
    val start = LocalDate.now().minusDays(period.days).atStartOfDay(ZoneId.systemDefault()).toInstant().toEpochMilli()
    val end = System.currentTimeMillis()
    val types = buildList {
        if (via != Via.MOBILE) add(ConnectivityManager.TYPE_WIFI)
        if (via != Via.WIFI) add(ConnectivityManager.TYPE_MOBILE)
    }
    val sums = HashMap<String, Traffic>()
    for (type in types) {
        // جوال بلا شريحة قد يرفض الاستعلام عن بيانات الجوال، ولا يمنع ذلك عرض الواي فاي
        val stats = runCatching { nsm.querySummary(type, null, start, end) }.getOrNull() ?: continue
        val bucket = NetworkStats.Bucket()
        try {
            while (stats.hasNextBucket()) {
                stats.getNextBucket(bucket)
                val k = groupKey(bucket.uid)
                sums[k] = (sums[k] ?: Traffic(0, 0)) + Traffic(bucket.rxBytes, bucket.txBytes)
            }
        } finally {
            stats.close()
        }
    }
    val pm = c.packageManager
    return sums.filterValues { it.sum > 0 }.map { (k, t) ->
        when (k) {
            KEY_SYSTEM -> AppTraffic(k, "نظام أندرويد", null, t)
            KEY_REMOVED -> AppTraffic(k, "تطبيقات أزيلت", null, t)
            KEY_TETHER -> AppTraffic(k, "نقطة الاتصال", null, t)
            else -> {
                val pkg = pm.getPackagesForUid(k.removePrefix("uid:").toInt())?.minOrNull()
                AppTraffic(k, pkg?.let { appLabel(c, it) } ?: "تطبيق غير معروف", pkg, t)
            }
        }
    }.sortedByDescending { it.traffic.sum }
}

/** آخر استخدام لكل تطبيق خلال 90 يومًا، أو null إذا لم يُمنح إذن الوصول. */
fun readLastUsed(c: Context): Map<String, Long>? {
    if (!hasUsageAccess(c)) return null
    val now = System.currentTimeMillis()
    return c.getSystemService(UsageStatsManager::class.java)
        .queryAndAggregateUsageStats(now - 90 * DAY_MS, now)
        .mapValues { it.value.lastTimeUsed }
}

const val DAY_MS = 86_400_000L

fun appLabel(c: Context, pkg: String): String = runCatching {
    val pm = c.packageManager
    pm.getApplicationInfo(pkg, 0).loadLabel(pm).toString()
}.getOrDefault(pkg)
