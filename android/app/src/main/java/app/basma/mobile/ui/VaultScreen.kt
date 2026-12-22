package app.basma.mobile.ui

import android.content.Context
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.net.Uri
import android.os.Build
import android.os.CancellationSignal
import android.provider.DocumentsContract
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.basma.mobile.data.*
import kotlinx.coroutines.*
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import javax.crypto.Cipher

// التشفير يكتمل حتى لو غادر المستخدم الشاشة، ثم تُقفل الخزنة
private val vaultScope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

fun canBio(c: Context) = Build.VERSION.SDK_INT >= 30 &&
    c.getSystemService(BiometricManager::class.java).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS

private fun askBio(c: Context, title: String, cipher: Cipher, done: (Cipher) -> Unit) {
    if (Build.VERSION.SDK_INT < 30) return
    BiometricPrompt.Builder(c).setTitle(title).setNegativeButton("إلغاء", c.mainExecutor) { _, _ -> }
        .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG).build()
        .authenticate(BiometricPrompt.CryptoObject(cipher), CancellationSignal(), c.mainExecutor, object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(r: BiometricPrompt.AuthenticationResult) { r.cryptoObject?.cipher?.let(done) }
            override fun onAuthenticationError(code: Int, msg: CharSequence) { if (code != 5 && code != 10 && code != 13) toast(c, msg.toString()) }
        })
}

fun toast(c: Context, s: String) = Toast.makeText(c, s, Toast.LENGTH_LONG).show()

fun enableVaultBio(c: Context, done: () -> Unit) = runCatching {
    askBio(c, "تفعيل الفتح بالبصمة", Vault.bioEncryptCipher()) { if (runCatching { Vault.enableBio(it) }.isSuccess) done() else toast(c, "تعذّر تفعيل البصمة") }
}.onFailure { toast(c, "تعذّر تفعيل البصمة") }

@Composable
fun VaultScreen(back: () -> Unit) {
    if (Vault.unlocked) OpenVault(back) else LockedVault(back)
}

@Composable
private fun LockedVault(back: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    val scope = rememberCoroutineScope()
    val exists = remember { Vault.exists() }
    var pw by remember { mutableStateOf("") }
    var again by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }
    var bioOn by remember { mutableStateOf(Vault.bioEnabled && canBio(ctx)) }

    fun submit() {
        if (working) return
        error = when {
            !exists && pw.length < 8 -> "استخدم 8 أحرف على الأقل"
            !exists && pw != again -> "كلمتا المرور غير متطابقتين"
            pw.isEmpty() -> "أدخل كلمة المرور"
            Vault.waitMs() > 0 -> "محاولات خاطئة كثيرة. انتظر ${Vault.waitMs() / 1000 + 1} ثانية."
            else -> null
        }
        if (error != null) return
        working = true
        scope.launch {
            val r = runCatching {
                withContext(Dispatchers.Default) { if (exists) Vault.unlock(pw.toCharArray()) else { Vault.create(pw.toCharArray()); true } }
            }
            working = false
            if (r.getOrNull() == false) { pw = ""; error = "كلمة المرور غير صحيحة" }
            if (r.isFailure) error = "تعذّر فتح الخزنة"
        }
    }

    Screen("خزنة الملفات", back) {
        item {
            Column(Modifier.fillMaxWidth().padding(vertical = 18.dp), Arrangement.spacedBy(6.dp), Alignment.CenterHorizontally) {
                Ic(if (exists) "lock" else "shield", c.a1, 54.dp)
                Text(if (exists) "الخزنة مقفلة" else "إنشاء الخزنة", fontWeight = FontWeight.SemiBold)
                Mut(if (exists) "ملفاتك مشفّرة على هذا الجوال" else "اختر كلمة مرور لتشفير ملفاتك")
            }
        }
        if (exists && bioOn) item {
            Btn("فتح بالبصمة", Modifier.fillMaxWidth()) {
                val cipher = runCatching { Vault.bioDecryptCipher() }.getOrNull()
                if (cipher == null) { bioOn = false; error = "تغيّرت البصمات المسجّلة. افتح الخزنة بكلمة المرور ثم أعد تفعيل البصمة." }
                else askBio(ctx, "فتح الخزنة", cipher) { if (runCatching { Vault.unlockBio(it) }.isFailure) error = "تعذّر الفتح بالبصمة" }
            }
        }
        item { Secret(pw, "كلمة المرور", onDone = { if (exists) submit() }) { pw = it; error = null } }
        if (!exists) item { Secret(again, "تأكيد كلمة المرور", onDone = { submit() }) { again = it; error = null } }
        error?.let { e -> item { Mut(e, color = c.red) } }
        item { Btn(if (working) "لحظة من فضلك" else if (exists) "فتح" else "إنشاء الخزنة", Modifier.fillMaxWidth(), primary = !(exists && bioOn)) { submit() } }
        if (!exists) item {
            Panel(border = c.amber.copy(alpha = .5f)) {
                Text("قبل أن تبدأ", fontWeight = FontWeight.Medium)
                Mut("• لا يمكن استعادة كلمة المرور إذا نسيتها.", Modifier.padding(top = 4.dp))
                Mut("• حذف تطبيق بصمة أو مسح بياناته يحذف الخزنة وما فيها. أخرج ملفاتك منها أولًا.", Modifier.padding(top = 4.dp))
            }
        }
    }
}

@Composable
private fun OpenVault(back: () -> Unit) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    var open by remember { mutableStateOf<VaultItem?>(null) }
    var toDelete by remember { mutableStateOf<VaultItem?>(null) }
    var originals by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var progress by remember { mutableStateOf<String?>(null) }
    var bioOn by remember { mutableStateOf(Vault.bioEnabled) }

    val add = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        Vault.picking = false
        if (uris.isNotEmpty()) vaultScope.launch {
            val ok = ArrayList<Uri>()
            uris.forEachIndexed { i, u ->
                progress = "تشفير ${i + 1} من ${uris.size}"
                if (withContext(Dispatchers.IO) { runCatching { Vault.add(ctx.applicationContext, u) } }.isSuccess) ok += u
            }
            progress = null
            originals = ok
            if (ok.size < uris.size) toast(ctx, "تعذّر تشفير: ${uris.size - ok.size}")
        }
    }
    var exporting by remember { mutableStateOf<VaultItem?>(null) }
    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { to ->
        Vault.picking = false
        val item = exporting; exporting = null
        if (to != null && item != null) vaultScope.launch {
            val ok = withContext(Dispatchers.IO) { runCatching { Vault.export(ctx.applicationContext, item, to) } }.isSuccess
            toast(ctx, if (ok) "حُفظت نسخة غير مشفّرة في المكان الذي اخترته" else "تعذّر إخراج الملف")
        }
    }

    if (originals.isNotEmpty()) Ask(
        "حذف النسخ الأصلية؟",
        "شُفّر في الخزنة: ${originals.size}. ما زالت النسخ الأصلية ظاهرة على الجوال. حذفها نهائي، وتبقى النسخ المشفّرة في الخزنة فقط.",
        "حذف الأصلية", { originals = emptyList() }, "إبقاؤها",
    ) {
        val list = originals; originals = emptyList()
        vaultScope.launch {
            val n = withContext(Dispatchers.IO) { list.count { u -> runCatching { DocumentsContract.deleteDocument(ctx.contentResolver, u) }.getOrDefault(false) } }
            toast(ctx, if (n == list.size) "حُذفت النسخ الأصلية" else "حُذف $n من ${list.size}. احذف الباقي من تطبيق الملفات.")
        }
    }
    toDelete?.let { d ->
        Ask("حذف نهائي من الخزنة؟", "${d.name}\nلا يمكن استعادة الملف بعد حذفه.", "حذف نهائي", { toDelete = null }) {
            toDelete = null; open = null
            vaultScope.launch { withContext(Dispatchers.IO) { runCatching { Vault.remove(d) } } }
        }
    }

    val cur = open
    BackHandler(cur != null) { open = null }
    if (cur != null) {
        ItemScreen(cur, { open = null }, { exporting = cur; Vault.picking = true; export.launch(cur.name) }, { toDelete = cur })
        return
    }
    Screen("خزنة الملفات", back) {
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Btn(progress ?: "إضافة ملفات", Modifier.weight(1f)) { if (progress == null) { Vault.picking = true; add.launch(arrayOf("*/*")) } }
                Btn("قفل", primary = false) { Vault.lock() }
            }
        }
        if (!bioOn && canBio(ctx)) item {
            Panel(onClick = { enableVaultBio(ctx) { bioOn = true } }) { RowLine({ Tile("finger") }, "الفتح بالبصمة", "افتح الخزنة ببصمة إصبعك بدل كلمة المرور") { Ic("chev", c.mut) } }
        }
        if (Vault.items.isEmpty()) item { Mut("الخزنة فارغة. أضف صورًا أو مستندات لتشفيرها.", Modifier.padding(top = 12.dp)) }
        items(Vault.items, key = { it.id }) { i ->
            Panel(onClick = { open = i }) {
                RowLine({ Tile(if (i.mime.startsWith("image/")) "photo" else if (i.mime.startsWith("video/")) "video" else "file") }, i.name, fmtSize(i.size)) { Ic("chev", c.mut) }
            }
        }
        item { Mut("تُقفل الخزنة تلقائيًا عند مغادرة التطبيق.", Modifier.padding(top = 6.dp)) }
    }
}

@Composable
private fun ItemScreen(i: VaultItem, back: () -> Unit, export: () -> Unit, delete: () -> Unit) {
    val image = i.mime.startsWith("image/") && i.size < 40L * 1024 * 1024
    // تُفك الصورة في الذاكرة فقط، ولا تُكتب على التخزين
    val bmp by produceState<Result<ImageBitmap>?>(null, i.id) {
        if (image) value = withContext(Dispatchers.IO) { runCatching { decode(ByteArrayOutputStream(i.size.toInt()).also { Vault.read(i, it) }.toByteArray()) } }
    }
    Screen(i.name.take(28), back) {
        if (image) {
            val r = bmp
            if (r == null) loading("جارٍ فك التشفير")
            else item { r.getOrNull()?.let { Image(it, i.name, Modifier.fillMaxWidth()) } ?: Mut("تعذّر عرض الصورة.") }
        } else item { Panel { RowLine({ Tile("file") }, i.name, fmtSize(i.size)); Mut("لفتح هذا الملف، أخرج نسخة منه إلى مكان تختاره.", Modifier.padding(top = 8.dp)) } }
        item { Btn("إخراج نسخة غير مشفّرة", Modifier.fillMaxWidth(), onClick = export) }
        item { Btn("حذف من الخزنة", Modifier.fillMaxWidth(), primary = false, onClick = delete) }
    }
}

private fun decode(b: ByteArray): ImageBitmap {
    val max = 2048
    if (Build.VERSION.SDK_INT >= 28) return ImageDecoder.decodeBitmap(ImageDecoder.createSource(ByteBuffer.wrap(b))) { d, info, _ ->
        val f = maxOf(info.size.width, info.size.height).toFloat() / max
        if (f > 1) d.setTargetSize((info.size.width / f).toInt().coerceAtLeast(1), (info.size.height / f).toInt().coerceAtLeast(1))
    }.asImageBitmap()
    val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(b, 0, b.size, o)
    var s = 1; while (maxOf(o.outWidth, o.outHeight) / s > max) s *= 2
    return BitmapFactory.decodeByteArray(b, 0, b.size, BitmapFactory.Options().apply { inSampleSize = s }).asImageBitmap()
}
