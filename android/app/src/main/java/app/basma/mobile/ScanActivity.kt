package app.basma.mobile

import android.os.Bundle
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.journeyapps.barcodescanner.CaptureActivity

/** شاشة مسح الرمز، بالوضع العمودي مثل بقية التطبيق. */
class ScanActivity : CaptureActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // حتى لا يختفي النص الإرشادي خلف أزرار الجوال
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(android.R.id.content)) { v, i ->
            val b = i.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            WindowInsetsCompat.CONSUMED
        }
    }
}
