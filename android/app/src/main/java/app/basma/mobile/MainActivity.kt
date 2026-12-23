package app.basma.mobile

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.basma.mobile.data.Pc
import app.basma.mobile.data.Prefs
import app.basma.mobile.data.Update
import app.basma.mobile.data.Vault
import app.basma.mobile.ui.App
import app.basma.mobile.ui.BasmaTheme
import app.basma.mobile.ui.Page

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        Prefs.init(applicationContext)
        Vault.init(applicationContext)
        Pc.init(applicationContext)
        Update.init(applicationContext)
        if (savedInstanceState == null) requested = pageOf(intent)
        setContent { BasmaTheme { App(requested, shared) { requested = null } } }
    }

    private var requested by mutableStateOf<Page?>(null)
    private var shared by mutableStateOf<String?>(null)
    private fun pageOf(i: Intent?): Page? {
        if (i?.action == Intent.ACTION_SEND) {
            shared = i.getStringExtra(Intent.EXTRA_TEXT)?.take(5000)
            return Page.LINK
        }
        // قائمة مغلقة: النشاط متاح لتطبيقات أخرى، فلا نفتح أي صفحة تُطلب بالاسم
        return when (i?.getStringExtra("page")) { "ALARM" -> Page.ALARM; "LOCK" -> Page.LOCK; "PC" -> Page.PC; else -> null }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        requested = pageOf(intent)
    }

    override fun onStart() { super.onStart(); Vault.onForeground() }
    override fun onStop() { super.onStop(); if (!isChangingConfigurations) Vault.onBackground() }
}

fun Context.openSettings(action: String, pkg: String? = null) {
    // مهمة مستقلة: فتح بصمة من أيقونته يعيدك إليه، لا إلى صفحة إعدادات تُركت مفتوحة
    val i = Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    if (pkg != null) i.data = Uri.fromParts("package", pkg, null)
    try {
        startActivity(i)
    } catch (_: ActivityNotFoundException) {
        // بعض الأجهزة لا تفتح صفحة تطبيق محدد مباشرة، فنفتح القائمة العامة
        if (pkg != null && action != Settings.ACTION_APPLICATION_DETAILS_SETTINGS) openSettings(action)
        else Toast.makeText(this, "تعذّر فتح هذه الصفحة من الإعدادات", Toast.LENGTH_LONG).show()
    }
}
