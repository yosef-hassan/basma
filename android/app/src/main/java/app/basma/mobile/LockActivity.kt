package app.basma.mobile

import android.app.Activity
import android.app.KeyguardManager
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.basma.mobile.data.LockService
import app.basma.mobile.data.Prefs
import app.basma.mobile.data.appLabel
import app.basma.mobile.ui.*

/** تغطي التطبيق المقفل حتى يؤكد صاحب الجوال هويته ببصمته أو رمز الشاشة. */
class LockActivity : ComponentActivity() {
    private val auth = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (it.resultCode == Activity.RESULT_OK) { LockService.unlocked(pkg()); finish() }
    }
    private fun pkg() = intent.getStringExtra("pkg").orEmpty()

    @Suppress("DEPRECATION")
    private fun ask() {
        val i = getSystemService(KeyguardManager::class.java).createConfirmDeviceCredentialIntent("تطبيق مقفل", appLabel(this, pkg()))
        // أُزيل قفل الشاشة بعد تفعيل القفل: لا توجد هوية نتحقق منها
        if (i == null) { LockService.unlocked(pkg()); finish() } else auth.launch(i)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        Prefs.init(applicationContext)
        onBackPressedDispatcher.addCallback(this, object : androidx.activity.OnBackPressedCallback(true) { override fun handleOnBackPressed() = home() })
        setContent {
            BasmaTheme {
                Column(Modifier.fillMaxSize().background(LocalColors.current.bg).padding(32.dp), Arrangement.spacedBy(14.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
                    AppIcon(pkg())
                    Text(appLabel(this@LockActivity, pkg()), fontWeight = FontWeight.SemiBold)
                    Mut("هذا التطبيق مقفل ببصمة")
                    Btn("فتح", Modifier.fillMaxWidth()) { ask() }
                    Btn("رجوع", Modifier.fillMaxWidth(), primary = false) { home() }
                }
            }
        }
        if (savedInstanceState == null) ask()
    }

    private fun home() {
        startActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        finish()
    }
}
