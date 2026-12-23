package app.basma.mobile.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.basma.mobile.data.*

@Composable
fun NetScreen(
    access: Boolean, rows: List<AppTraffic>?, period: Period, via: Via,
    setPeriod: (Period) -> Unit, setVia: (Via) -> Unit, grant: () -> Unit, openApp: (String) -> Unit, wall: () -> Unit,
) = Screen("استهلاك الإنترنت") {
    item {
        val c = LocalColors.current
        val m = FirewallService.mode
        Panel(onClick = wall) {
            RowLine({ Tile("shield") }, "جدار الحماية", when (m) { WallMode.OFF -> "منع التطبيقات وحجب المتتبّعات"; WallMode.APPS -> "يمنع التطبيقات المختارة"; WallMode.TRACKERS -> "يحجب المتتبّعات" }) {
                if (m == WallMode.OFF) Ic("chev", c.mut) else Badge("يعمل", c.green)
            }
        }
    }
    if (!access) { item { AccessCard("لعرض ما ينزّله كل تطبيق وما يرفعه، يحتاج بصمة إلى إذن «الوصول إلى الاستخدام».", grant) }; return@Screen }
    item {
        Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
            Period.entries.forEach { Chip(it.label, it == period) { setPeriod(it) } }
        }
    }
    item {
        Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
            Via.entries.forEach { Chip(it.label, it == via) { setVia(it) } }
        }
    }
    if (rows == null) { loading("جارٍ قراءة الاستهلاك"); return@Screen }
    val total = rows.fold(Traffic(0, 0)) { a, r -> a + r.traffic }
    item {
        val c = LocalColors.current
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            TotalCard("التنزيل", "arrdn", total.down, c.a2, Modifier.weight(1f))
            TotalCard("الرفع", "arrup", total.up, c.a1, Modifier.weight(1f))
        }
    }
    if (rows.isEmpty()) item { Mut("لا يوجد استهلاك مسجّل في هذه المدة.", Modifier.padding(top = 20.dp)) }
    val top = rows.firstOrNull()?.traffic?.sum?.coerceAtLeast(1) ?: 1
    items(rows, key = { it.key }) { r ->
        val c = LocalColors.current
        Panel(onClick = r.pkg?.let { p -> { openApp(p) } }) {
            RowLine(
                { AppIcon(r.pkg, when (r.key) { KEY_REMOVED -> "trash"; KEY_TETHER -> "net"; else -> "settings" }) },
                r.label, "تنزيل ${fmtSize(r.traffic.down)} · رفع ${fmtSize(r.traffic.up)}",
            )
            Bar(r.traffic.down.toFloat() / top to c.a2, r.traffic.up.toFloat() / top to c.a1)
        }
    }
    item { Mut("الأرقام من سجل أندرويد، وقد تتأخر قليلًا عن الاستهلاك الحالي.", Modifier.padding(top = 6.dp)) }
}

@Composable
private fun TotalCard(label: String, icon: String, bytes: Long, color: Color, modifier: Modifier) = Panel(modifier) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) { Ic(icon, color, 18.dp); Mut(label) }
    Text(fmtSize(bytes), fontSize = 20.sp, lineHeight = 28.sp, fontWeight = FontWeight.SemiBold)
}

@Composable
fun AccessCard(text: String, grant: () -> Unit) = Panel {
    RowLine({ Tile("key") }, "إذن مطلوب", text)
    Mut("سيفتح أندرويد صفحة الإعدادات. اختر «بصمة» ثم فعّل الإذن. تبقى هذه المعلومات على جوالك.", Modifier.padding(vertical = 10.dp))
    Btn("فتح الإعدادات", Modifier.fillMaxWidth(), onClick = grant)
}
