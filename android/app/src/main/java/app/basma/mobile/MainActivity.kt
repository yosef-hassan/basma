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
import app.basma.mobile.ui.App
import app.basma.mobile.ui.BasmaTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContent { BasmaTheme { App() } }
    }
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
