package app.basma.mobile.data

import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyPermanentlyInvalidatedException
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.io.*
import java.security.DigestInputStream
import java.security.DigestOutputStream
import java.security.KeyStore
import java.security.MessageDigest
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

private object NullOut : OutputStream() {
    override fun write(b: Int) {}
    override fun write(b: ByteArray, off: Int, len: Int) {}
}

/** الخزنة: ملفات مشفّرة في مساحة التطبيق الخاصة. المفتاح في الذاكرة فقط، ويُمحى عند القفل. */
object Vault {
    private lateinit var dir: File
    private val meta get() = AtomicFile(File(dir, "vault.meta"))
    private val index get() = AtomicFile(File(dir, "index.bin"))
    private val bio get() = File(dir, "bio.bin")
    private val fails get() = File(dir, "fails")
    private const val ALIAS = "basma_vault_bio"

    private var master: ByteArray? = null
    var unlocked by mutableStateOf(false); private set
    var items by mutableStateOf<List<VaultItem>>(emptyList()); private set
    var busy by mutableStateOf(false); private set
    private var lockWhenDone = false

    fun init(c: Context) { dir = File(c.filesDir, "vault").apply { mkdirs() } }
    fun exists() = File(dir, "vault.meta").exists()
    val bioEnabled get() = bio.exists()

    private fun AtomicFile.put(b: ByteArray) {
        val o = startWrite()
        try { o.write(b); finishWrite(o) } catch (e: Exception) { failWrite(o); throw e }
    }

    fun create(password: CharArray) {
        check(!exists())
        val salt = VaultCrypto.random(16)
        val key = VaultCrypto.random(32)
        val wrapped = VaultCrypto.seal(VaultCrypto.derive(password, salt, VaultCrypto.ITERATIONS), key, "master")
        index.put(VaultCrypto.seal(key, VaultCrypto.packIndex(emptyList()), "index"))
        meta.put(ByteArrayOutputStream().also { DataOutputStream(it).run { writeInt(1); writeInt(VaultCrypto.ITERATIONS); write(salt); write(wrapped) } }.toByteArray())
        enter(key)
    }

    /** المدة المتبقية قبل السماح بمحاولة جديدة. */
    fun waitMs(): Long {
        val (n, at) = readFails()
        return (at + waitAfter(n) - System.currentTimeMillis()).coerceIn(0, 900_000)
    }

    private fun readFails(): Pair<Int, Long> = runCatching { fails.readText().split(" ").let { it[0].toInt() to it[1].toLong() } }.getOrDefault(0 to 0L)

    fun unlock(password: CharArray): Boolean {
        if (waitMs() > 0) return false
        val d = DataInputStream(meta.readFully().inputStream())
        check(d.readInt() == 1)
        val iter = d.readInt()
        val salt = ByteArray(16).also { d.readFully(it) }
        val key = try {
            VaultCrypto.open(VaultCrypto.derive(password, salt, iter), d.readBytes(), "master")
        } catch (_: AEADBadTagException) {
            fails.writeText("${readFails().first + 1} ${System.currentTimeMillis()}")
            return false
        }
        enter(key)
        return true
    }

    private fun enter(key: ByteArray) {
        val list = VaultCrypto.unpackIndex(VaultCrypto.open(key, index.readFully(), "index"))
        // بقايا إضافة انقطعت قبل اكتمالها، ولم تدخل الفهرس بعد
        dir.listFiles { f -> f.name.endsWith(".tmp") }?.forEach { it.delete() }
        fails.delete()
        master = key; items = list; unlocked = true
    }

    fun lock() {
        if (busy) { lockWhenDone = true; return }
        master?.fill(0); master = null
        items = emptyList(); unlocked = false; lockWhenDone = false
    }

    private fun <T> work(block: (ByteArray) -> T): T {
        val key = checkNotNull(master) { "locked" }
        busy = true
        try { return block(key) } finally {
            busy = false
            if (lockWhenDone) lock()
        }
    }

    // ——— القفل التلقائي ———
    private val main = Handler(Looper.getMainLooper())
    private val later = Runnable { lock() }
    /** true أثناء فتح نافذة اختيار الملفات؛ يبقى المفتاح دقيقتين فقط ثم تُقفل الخزنة. */
    var picking = false

    fun onBackground() { if (picking) main.postDelayed(later, 120_000) else lock() }
    fun onForeground() { main.removeCallbacks(later) }

    // ——— الملفات ———
    private fun save(key: ByteArray, list: List<VaultItem>) {
        index.put(VaultCrypto.seal(key, VaultCrypto.packIndex(list), "index"))
        items = list
    }

    /** يشفّر الملف ثم يفك النسخة المشفّرة ويقارنها بالأصل قبل إدخالها في الفهرس. */
    fun add(c: Context, uri: Uri): VaultItem = work { key ->
        val r = c.contentResolver
        var name = "ملف"
        r.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) name = it.getString(0) ?: name }
        val id = VaultCrypto.random(16).joinToString("") { "%02x".format(it) }
        val fk = VaultCrypto.random(32)
        val tmp = File(dir, "$id.tmp")
        try {
            val src = MessageDigest.getInstance("SHA-256")
            r.openInputStream(uri)!!.use { i ->
                FileOutputStream(tmp).use { f ->
                    val b = BufferedOutputStream(f)
                    VaultCrypto.encrypt(fk, DigestInputStream(i, src), b)
                    b.flush(); f.fd.sync()
                }
            }
            val back = MessageDigest.getInstance("SHA-256")
            val size = tmp.inputStream().buffered().use { VaultCrypto.decrypt(fk, it, DigestOutputStream(NullOut, back)) }
            check(MessageDigest.isEqual(src.digest(), back.digest())) { "verify" }
            check(tmp.renameTo(File(dir, "$id.enc")))
            VaultItem(id, name.take(200), r.getType(uri) ?: "application/octet-stream", size, System.currentTimeMillis(), fk)
                .also { save(key, listOf(it) + items) }
        } finally {
            tmp.delete()
        }
    }

    fun read(item: VaultItem, out: OutputStream) {
        File(dir, "${item.id}.enc").inputStream().buffered().use { VaultCrypto.decrypt(item.key, it, out) }
    }

    fun export(c: Context, item: VaultItem, to: Uri) = work {
        try {
            c.contentResolver.openOutputStream(to, "wt")!!.use { read(item, it) }
        } catch (e: Exception) {
            runCatching { DocumentsContract.deleteDocument(c.contentResolver, to) }
            throw e
        }
    }

    fun remove(item: VaultItem) = work { key ->
        save(key, items - item)
        File(dir, "${item.id}.enc").delete()
    }

    // ——— الفتح بالبصمة ———
    private fun store() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    fun bioEncryptCipher(): Cipher {
        check(Build.VERSION.SDK_INT >= 30)
        val g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        g.init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256)
            .setUserAuthenticationRequired(true).setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG)
            .setInvalidatedByBiometricEnrollment(true).build())
        return Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, g.generateKey()) }
    }

    fun enableBio(cipher: Cipher) {
        val ct = cipher.doFinal(checkNotNull(master))
        bio.writeBytes(cipher.iv + ct)
    }

    fun disableBio() { bio.delete(); runCatching { store().deleteEntry(ALIAS) } }

    /** null إذا تغيّرت البصمات المسجّلة على الجوال؛ عندها يلزم فتح الخزنة بكلمة المرور. */
    fun bioDecryptCipher(): Cipher? = try {
        val iv = bio.readBytes().copyOf(12)
        Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, store().getKey(ALIAS, null) as SecretKey, GCMParameterSpec(128, iv)) }
    } catch (_: KeyPermanentlyInvalidatedException) {
        disableBio(); null
    } catch (_: NullPointerException) {
        disableBio(); null
    }

    fun unlockBio(cipher: Cipher) = enter(cipher.doFinal(bio.readBytes().let { it.copyOfRange(12, it.size) }))
}
