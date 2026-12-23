package app.basma.mobile.ui

import android.provider.Settings
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.basma.mobile.BuildConfig
import app.basma.mobile.data.UpStage
import app.basma.mobile.data.Update
import app.basma.mobile.openSettings

/** يثبّت اتجاه رقم الإصدار داخل النص العربي. */
internal fun ltr(s: String?) = "\u2066${s.orEmpty()}\u2069"

@Composable
fun UpdatePanel() {
    val ctx = LocalContext.current
    val c = LocalColors.current
    val v = Update.found
    val title = when (Update.stage) {
        UpStage.CHECKING -> "جارٍ البحث عن تحديث..."
        UpStage.LATEST -> "لديك أحدث إصدار"
        UpStage.AVAILABLE -> "يتوفر الإصدار ${ltr(v?.version)}"
        UpStage.DOWNLOADING -> "جارٍ تنزيل الإصدار ${ltr(v?.version)}"
        UpStage.INSTALLING -> "بانتظار موافقتك على التثبيت"
        UpStage.IDLE -> "تحديث بصمة"
    }
    Panel(border = if (v != null) c.a1.copy(alpha = .5f) else c.line) {
        RowLine({ Tile("download") }, title, if (v != null) "حجمه ${fmtSize(v.size)} · المثبت ${ltr(BuildConfig.VERSION_NAME)}" else "الإصدار المثبت ${ltr(BuildConfig.VERSION_NAME)}")
        if (Update.stage == UpStage.DOWNLOADING) Bar(Update.progress.coerceIn(0f, 1f) to c.a1)
        if (Update.stage == UpStage.AVAILABLE && !v?.notes.isNullOrEmpty()) Mut(v!!.notes, Modifier.padding(top = 10.dp))
        Update.error?.let { Mut(it, Modifier.padding(top = 10.dp), c.red) }
        when (Update.stage) {
            UpStage.AVAILABLE -> Btn("تنزيل وتثبيت", Modifier.fillMaxWidth().padding(top = 12.dp)) {
                if (ctx.packageManager.canRequestPackageInstalls()) Update.install(ctx)
                else { toast(ctx, "اسمح لبصمة بتثبيت التحديثات، ثم ارجع وانقر مرة أخرى"); ctx.openSettings(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, ctx.packageName) }
            }
            UpStage.IDLE, UpStage.LATEST -> Btn("البحث عن تحديث", Modifier.fillMaxWidth().padding(top = 12.dp), primary = false) { Update.check() }
            else -> {}
        }
    }
}
