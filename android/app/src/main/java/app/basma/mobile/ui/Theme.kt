package app.basma.mobile.ui

import android.app.Activity
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import app.basma.mobile.R
import app.basma.mobile.data.Look
import app.basma.mobile.data.Prefs
import java.util.Locale

data class Colors(
    val bg: Color, val card: Color, val line: Color, val track: Color,
    val text: Color, val mut: Color,
    val a1: Color, val a2: Color, val button: Color,
    val red: Color, val green: Color, val amber: Color,
)

private val Dark = Colors(
    bg = Color(0xFF07080F), card = Color(0xFF11131F), line = Color(0xFF242738), track = Color(0xFF1E2133),
    text = Color(0xFFEEF0FF), mut = Color(0xFFA3A8C6),
    a1 = Color(0xFFA18BFF), a2 = Color(0xFF22D3EE), button = Color(0xFF6846E8),
    red = Color(0xFFFF7488), green = Color(0xFF34E3A1), amber = Color(0xFFFFB547),
)
private val Light = Colors(
    bg = Color(0xFFF4F5FB), card = Color(0xFFFFFFFF), line = Color(0xFFDDDFEC), track = Color(0xFFE6E8F3),
    text = Color(0xFF0A0C1F), mut = Color(0xFF444A6B),
    a1 = Color(0xFF5B36F2), a2 = Color(0xFF0891B2), button = Color(0xFF5B36F2),
    red = Color(0xFFC4233D), green = Color(0xFF08774F), amber = Color(0xFF8F5600),
)

val LocalColors = staticCompositionLocalOf { Dark }

private val Plex = FontFamily(
    Font(R.font.plex_regular, FontWeight.Normal),
    Font(R.font.plex_medium, FontWeight.Medium),
    Font(R.font.plex_semibold, FontWeight.SemiBold),
)

@Composable
fun BasmaTheme(content: @Composable () -> Unit) {
    val dark = when (Prefs.look) { Look.SYSTEM -> isSystemInDarkTheme(); Look.LIGHT -> false; Look.DARK -> true }
    val window = (LocalContext.current as? Activity)?.window
    val view = LocalView.current
    SideEffect {
        if (window != null) WindowCompat.getInsetsController(window, view).run { isAppearanceLightStatusBars = !dark; isAppearanceLightNavigationBars = !dark }
    }
    val c = if (dark) Dark else Light
    val scheme = if (dark) darkColorScheme(primary = c.a1, background = c.bg, surface = c.bg, onBackground = c.text, onSurface = c.text)
    else lightColorScheme(primary = c.a1, background = c.bg, surface = c.bg, onBackground = c.text, onSurface = c.text)
    MaterialTheme(colorScheme = scheme) {
        CompositionLocalProvider(
            LocalColors provides c,
            // الواجهة عربية بالكامل، فاتجاهها ثابت مهما كانت لغة الجوال
            LocalLayoutDirection provides LayoutDirection.Rtl,
            LocalTextStyle provides TextStyle(fontFamily = Plex, fontSize = 14.sp, lineHeight = 21.sp, color = c.text),
            content = content,
        )
    }
}

fun fmtSize(bytes: Long): String {
    if (bytes < 1024) return "$bytes بايت"
    val units = listOf("ك.ب", "م.ب", "ج.ب", "ت.ب")
    var v = bytes.toDouble()
    var i = -1
    do { v /= 1024; i++ } while (v >= 1024 && i < units.lastIndex)
    return String.format(Locale.US, if (v >= 100) "%.0f" else "%.1f", v) + " " + units[i]
}

/** سعة التخزين تُباع بوحدات عشرية (128 غيغا = 128 مليار بايت)، فنعرضها كما تعرضها إعدادات الجوال. */
fun fmtDisk(bytes: Long): String =
    String.format(Locale.US, if (bytes >= 100_000_000_000) "%.0f" else "%.1f", bytes / 1e9) + " ج.ب"
