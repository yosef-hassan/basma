package app.basma.mobile.ui

import android.provider.Settings
import android.view.WindowManager
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.LifecycleResumeEffect
import app.basma.mobile.BuildConfig
import app.basma.mobile.data.*
import app.basma.mobile.openSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

enum class Page(val tab: Tab) {
    HOME(Tab.HOME), CLEAN(Tab.CLEAN), NET(Tab.NET), SECURITY(Tab.SECURITY), SPY(Tab.SECURITY), PERMS(Tab.SECURITY),
    ALARM(Tab.SECURITY), VAULT(Tab.SECURITY), LEAKS(Tab.SECURITY), LINK(Tab.SECURITY), LOCK(Tab.SECURITY),
    WALL(Tab.NET), SETTINGS(Tab.HOME), PC(Tab.HOME)
}

enum class Tab(val label: String, val icon: String) {
    HOME("الرئيسية", "home"), CLEAN("التنظيف", "trash"), NET("الإنترنت", "net"), SECURITY("الأمان", "shield")
}

private fun Tab.root() = Page.valueOf(name)

@Composable
fun App(requested: Page?, shared: String?, onRequested: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    var page by rememberSaveable { mutableStateOf(Page.HOME) }
    LaunchedEffect(requested) { if (requested != null) { page = requested; onRequested() } }
    var period by rememberSaveable { mutableStateOf(Period.TODAY) }
    var via by rememberSaveable { mutableStateOf(Via.ALL) }
    // الرجوع من إعدادات أندرويد يعيد القراءة، فتظهر الأذونات المعدّلة مباشرة
    var tick by remember { mutableIntStateOf(0) }
    LifecycleResumeEffect(Unit) { tick++; onPauseOrDispose { } }

    var health by remember { mutableStateOf<Health?>(null) }
    var scan by remember { mutableStateOf<Scan?>(null) }
    var access by remember { mutableStateOf(hasUsageAccess(ctx)) }
    var traffic by remember { mutableStateOf<List<AppTraffic>?>(null) }
    LaunchedEffect(tick) {
        access = hasUsageAccess(ctx)
        health = withContext(Dispatchers.IO) { readHealth(ctx) }
        scan = withContext(Dispatchers.IO) { scanApps(ctx) }
    }
    LaunchedEffect(tick, period, via, access, page == Page.NET) {
        if (access && page == Page.NET) traffic = withContext(Dispatchers.IO) { readTraffic(ctx, period, via) }
    }

    val openApp = { pkg: String -> ctx.openSettings(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkg) }
    val grant = { ctx.openSettings(Settings.ACTION_USAGE_ACCESS_SETTINGS, ctx.packageName) }
    val back = { page = if (page == page.tab.root()) Page.HOME else page.tab.root() }
    val secret = page == Page.VAULT || page == Page.LEAKS
    // يمنع تصوير الشاشة وظهور المحتوى في قائمة التطبيقات الأخيرة
    LaunchedEffect(secret) {
        val w = (ctx as android.app.Activity).window
        if (secret && !BuildConfig.DEBUG) w.addFlags(WindowManager.LayoutParams.FLAG_SECURE) else w.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
    }
    BackHandler(page != Page.HOME) { back() }

    Column(Modifier.fillMaxSize().background(c.bg).windowInsetsPadding(WindowInsets.safeDrawing)) {
        Box(Modifier.weight(1f)) {
            // مفتاح لكل صفحة حتى لا تنتقل وضعية التمرير من شاشة إلى أخرى
            key(page) {
                when (page) {
                    Page.HOME -> HomeScreen(health, scan) { page = it }
                    Page.CLEAN -> CleanScreen(tick)
                    Page.NET -> NetScreen(access, traffic, period, via, { if (it != period) { traffic = null; period = it } }, { if (it != via) { traffic = null; via = it } }, grant, openApp) { page = Page.WALL }
                    Page.SECURITY -> SecurityScreen(scan) { page = it }
                    Page.SPY -> SpyScreen(scan, back, openApp) { ctx.openSettings(it) }
                    Page.ALARM -> AlarmScreen(back)
                    Page.VAULT -> VaultScreen(back)
                    Page.LEAKS -> LeaksScreen(back)
                    Page.LINK -> LinkScreen(shared, back)
                    Page.LOCK -> LockScreen(tick, back)
                    Page.WALL -> WallScreen(back)
                    Page.SETTINGS -> SettingsScreen(tick, back) { page = it }
                    Page.PC -> PcScreen(tick, back)
                    Page.PERMS -> PermsScreen(scan, back, openApp, grant)
                }
            }
        }
        HorizontalDivider(color = c.line)
        Row(Modifier.fillMaxWidth().height(64.dp)) {
            Tab.entries.forEach { t ->
                val on = t == page.tab
                Column(
                    Modifier.weight(1f).fillMaxHeight().clickable(role = Role.Tab) { page = t.root() }.semantics { selected = on },
                    Arrangement.Center, Alignment.CenterHorizontally,
                ) {
                    Ic(t.icon, if (on) c.a1 else c.mut)
                    Text(t.label, color = if (on) c.a1 else c.mut, fontSize = 12.sp, lineHeight = 18.sp, fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal)
                }
            }
        }
    }
}
