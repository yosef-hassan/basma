package app.basma.mobile.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.basma.mobile.R
import app.basma.mobile.data.*
import java.util.Locale

@Composable
fun HomeScreen(h: Health?, scan: Scan?, open: (Page) -> Unit) = Screen("بصمة", action = {
    Box(Modifier.size(48.dp).tap { open(Page.SETTINGS) }, Alignment.Center) { Ic("settings", desc = "الإعدادات") }
}) {
    if (Update.found != null) item { UpdatePanel() }
    if (h == null || scan == null) { loading("جارٍ فحص الجوال"); return@Screen }
    val issues = healthIssues(h, scan.high.size)
    val score = healthScore(issues)
    item {
        val c = LocalColors.current
        Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
            Box(
                Modifier.size(170.dp).clearAndSetSemantics { contentDescription = "حالة الجوال $score من 100" },
                Alignment.Center,
            ) {
                Canvas(Modifier.fillMaxSize().padding(8.dp)) {
                    val s = Stroke(12.dp.toPx(), cap = StrokeCap.Round)
                    drawArc(c.track, 0f, 360f, false, Offset.Zero, Size(size.width, size.height), style = s)
                    if (score > 0) drawArc(Brush.linearGradient(listOf(c.a1, c.a2)), -90f, -360f * score / 100, false, Offset.Zero, Size(size.width, size.height), style = s)
                }
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Image(painterResource(R.drawable.logo), null, Modifier.size(34.dp))
                    Text("$score", fontSize = 42.sp, lineHeight = 48.sp, fontWeight = FontWeight.SemiBold)
                }
            }
            Text(
                when { score >= 85 -> "حالة الجوال جيدة"; score >= 60 -> "حالة الجوال تحتاج إلى انتباه"; else -> "حالة الجوال تحتاج إلى مراجعة" },
                Modifier.padding(top = 6.dp), fontSize = 17.sp, fontWeight = FontWeight.SemiBold,
            )
        }
    }
    if (issues.isNotEmpty()) item {
        val c = LocalColors.current
        Panel(onClick = if (scan.high.isNotEmpty()) ({ open(Page.SPY) }) else null, border = c.amber.copy(alpha = .5f)) {
            issues.forEach { i ->
                Row(Modifier.padding(vertical = 4.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
                    Ic("alert", c.amber, 19.dp)
                    Text(i.text, Modifier.weight(1f))
                    Mut("−${i.points}")
                }
            }
        }
    }
    item {
        val c = LocalColors.current
        Panel {
            RowLine({ Tile("drive") }, "المساحة", "متاح ${fmtDisk(h.freeBytes)} من ${fmtDisk(h.totalBytes)}")
            Bar(h.storageUsed to if (h.storageUsed >= .85f) c.amber else c.a1)
        }
    }
    item {
        val c = LocalColors.current
        val sub = buildList {
            add("${h.battery}%")
            if (h.charging) add("قيد الشحن")
            add("الحرارة ${String.format(Locale.US, "%.0f", h.tempC)}°")
            h.cycles?.let { add("دورات الشحن: $it") }
        }.joinToString(" · ")
        Panel {
            RowLine({ Tile("battery") }, "البطارية", sub)
            Bar(h.battery / 100f to if (h.battery <= 15) c.red else c.green)
        }
    }
    item {
        val c = LocalColors.current
        Panel {
            RowLine({ Tile("ram") }, "الذاكرة", "متاح ${fmtSize(h.ramFree)} من ${fmtSize(h.ramTotal)}")
            Bar(h.ramUsed to c.a2)
        }
    }
    item {
        Panel(onClick = { open(Page.PC) }) {
            RowLine({ Tile("desktop") }, "الربط مع الكمبيوتر", Pc.name?.let { "مربوط مع $it" } ?: "انسخ صورك وملفاتك إليه") { Ic("chev", LocalColors.current.mut, 18.dp) }
        }
    }
    item { Panel { RowLine({ Tile("calendar") }, "آخر تحديث أمني", h.patch.ifBlank { "غير معروف" }) } }
    item {
        val c = LocalColors.current
        Panel {
            RowLine({ Tile("lock") }, "قفل الشاشة", if (h.screenLock) "مفعّل" else "غير مفعّل") {
                Ic(if (h.screenLock) "check" else "alert", if (h.screenLock) c.green else c.amber)
            }
        }
    }
}
