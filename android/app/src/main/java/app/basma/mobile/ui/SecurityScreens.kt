package app.basma.mobile.ui

import android.provider.Settings
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.basma.mobile.data.*

@Composable
fun SecurityScreen(scan: Scan?, open: (Page) -> Unit) = Screen("الأمان") {
    if (scan == null) { loading("جارٍ فحص التطبيقات"); return@Screen }
    item {
        val c = LocalColors.current
        val n = scan.suspects.size
        Panel(onClick = { open(Page.SPY) }) {
            RowLine({ Tile("eye") }, "كشف التجسس", if (n == 0) "لا توجد مؤشرات" else "تطبيقات تستحق المراجعة: $n") {
                if (n == 0) Ic("check", c.green) else Badge("$n", if (scan.high.isNotEmpty()) c.red else c.amber)
            }
        }
    }
    item {
        val c = LocalColors.current
        val n = scan.review.size
        Panel(onClick = { open(Page.PERMS) }) {
            RowLine({ Tile("key") }, "أذونات التطبيقات", if (n == 0) "الكاميرا والميكروفون والموقع وغيرها" else "تطبيقات تستحق المراجعة: $n") {
                if (n == 0) Ic("chev", c.mut) else Badge("$n", c.amber)
            }
        }
    }
    item {
        val c = LocalColors.current
        val on = AlarmService.state != AlarmState.OFF
        Panel(onClick = { open(Page.ALARM) }) { RowLine({ Tile("bell") }, "إنذار السرقة", if (on) "يعمل" else "متوقف") { if (on) Badge("يعمل", c.green) else Ic("chev", c.mut) } }
    }
    item {
        val c = LocalColors.current
        Panel(onClick = { open(Page.VAULT) }) { RowLine({ Tile("lock") }, "خزنة الملفات", if (Vault.unlocked) "مفتوحة" else if (Vault.exists()) "مقفلة" else "شفّر صورك ومستنداتك") { Ic("chev", c.mut) } }
    }
    item {
        val c = LocalColors.current
        val on = LockService.running
        Panel(onClick = { open(Page.LOCK) }) { RowLine({ Tile("apps") }, "قفل التطبيقات", if (on) "يعمل" else "افتح تطبيقات تختارها ببصمتك") { if (on) Badge("يعمل", c.green) else Ic("chev", c.mut) } }
    }
    item {
        val c = LocalColors.current
        Panel(onClick = { open(Page.LINK) }) { RowLine({ Tile("search") }, "فحص الروابط", "تحقق من الرابط قبل فتحه") { Ic("chev", c.mut) } }
    }
    item {
        val c = LocalColors.current
        Panel(onClick = { open(Page.LEAKS) }) { RowLine({ Tile("shield") }, "كلمات المرور المسرّبة", "فحص كلمة مرور في التسريبات المعروفة") { Ic("chev", c.mut) } }
    }
}

@Composable
fun SpyScreen(scan: Scan?, back: () -> Unit, openApp: (String) -> Unit, openSettings: (String) -> Unit) = Screen("كشف التجسس", back) {
    if (scan == null) { loading("جارٍ فحص التطبيقات"); return@Screen }
    val n = scan.suspects.size
    item {
        val c = LocalColors.current
        val color = when { scan.high.isNotEmpty() -> c.red; n > 0 -> c.amber; else -> c.green }
        Panel(border = color.copy(alpha = .5f)) {
            RowLine(
                { Tile(if (n == 0) "check" else "alert", color) },
                if (n == 0) "لا توجد مؤشرات تجسس" else "تطبيقات تستحق المراجعة: $n",
                "التطبيقات المفحوصة: ${scan.apps.size}",
            )
        }
    }
    items(scan.suspects, key = { it.pkg }) { a ->
        val c = LocalColors.current
        val high = a.risk == Risk.HIGH
        Panel(border = if (high) c.red.copy(alpha = .5f) else c.line) {
            RowLine({ AppIcon(a.pkg) }, a.label, a.pkg) { Badge(if (high) "خطر مرتفع" else "راجعه", if (high) c.red else c.amber) }
            Spacer(Modifier.height(8.dp))
            a.signals.sortedByDescending { it.weight }.forEach { s ->
                Row(Modifier.padding(vertical = 3.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) { Ic(s.icon, c.mut, 18.dp); Mut(s.label) }
            }
            Spacer(Modifier.height(10.dp))
            Btn("إعدادات التطبيق", Modifier.fillMaxWidth(), primary = high) { openApp(a.pkg) }
            if (Signal.SCREEN in a.signals) Btn("خدمات إمكانية الوصول", Modifier.fillMaxWidth().padding(top = 8.dp), primary = false) { openSettings(Settings.ACTION_ACCESSIBILITY_SETTINGS) }
            if (Signal.NOTIFICATIONS in a.signals) Btn("الوصول إلى الإشعارات", Modifier.fillMaxWidth().padding(top = 8.dp), primary = false) { openSettings(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS) }
            if (Signal.ADMIN in a.signals) Btn("إعدادات الأمان", Modifier.fillMaxWidth().padding(top = 8.dp), primary = false) { openSettings(Settings.ACTION_SECURITY_SETTINGS) }
        }
    }
    item {
        Panel {
            Text("كيف تقرأ النتيجة؟", fontWeight = FontWeight.Medium)
            Mut("هذه مؤشرات وليست حكمًا. قد تظهر تطبيقات تثق بها، مثل لوحة المفاتيح أو تطبيق الساعة. لا يحذف بصمة أي تطبيق.", Modifier.padding(top = 4.dp))
            if (n > 0) Mut("إذا كنت تشك في أن شخصًا يراقبك، فقد يُنبّهه حذف التطبيق. فكّر في سلامتك واطلب المساعدة من جهة تثق بها أولًا.", Modifier.padding(top = 8.dp))
            Mut("لا يشمل الفحص التطبيقات التي ثبّتتها الشركة المصنّعة.", Modifier.padding(top = 8.dp))
        }
    }
}

@Composable
fun PermsScreen(scan: Scan?, back: () -> Unit, openApp: (String) -> Unit, grant: () -> Unit) {
    var group by rememberSaveable { mutableStateOf<Group?>(null) }
    Screen("أذونات التطبيقات", back) {
        if (scan == null) { loading("جارٍ فحص التطبيقات"); return@Screen }
        item {
            Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
                Chip("للمراجعة ${scan.review.size}", group == null, "alert") { group = null }
                Group.entries.forEach { g -> Chip("${g.label} ${scan.with(g).size}", group == g, g.icon) { group = g } }
            }
        }
        val g = group
        val list = if (g == null) scan.review else scan.with(g)
        if (g == null && !scan.usageKnown) item { AccessCard("لمعرفة التطبيقات التي لم تستخدمها منذ مدة، يحتاج بصمة إلى إذن «الوصول إلى الاستخدام».", grant) }
        if (list.isEmpty()) item {
            Mut(if (g == null) "لا توجد تطبيقات تستحق المراجعة." else "لا يملك أي تطبيق مثبّت هذا الإذن.", Modifier.padding(top = 16.dp))
        }
        items(list, key = { it.pkg }) { a ->
            val c = LocalColors.current
            Panel(onClick = { openApp(a.pkg) }) {
                RowLine({ AppIcon(a.pkg) }, a.label, a.groups.joinToString("، ") { it.label }) { Ic("chev", c.mut) }
                if (g == null) a.reasons.forEach { Mut("• $it", Modifier.padding(top = 6.dp), c.amber) }
            }
        }
        if (list.isNotEmpty()) item { Mut("اضغط على التطبيق لفتح إعداداته، ثم اختر «الأذونات» لإيقاف ما لا يحتاج إليه.", Modifier.padding(top = 6.dp)) }
    }
}
