package app.basma.mobile.data

import java.io.*
import java.security.SecureRandom
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

data class VaultItem(val id: String, val name: String, val mime: String, val size: Long, val added: Long, val key: ByteArray) {
    override fun equals(other: Any?) = other is VaultItem && other.id == id
    override fun hashCode() = id.hashCode()
}

/**
 * AES-256-GCM. الملف مقسّم إلى قطع، ورقم القطعة وعلامة الأخيرة جزء من nonce،
 * فيُكشف أي تعديل أو قص أو تبديل ترتيب. لكل ملف مفتاح عشوائي خاص به.
 */
object VaultCrypto {
    const val ITERATIONS = 600_000
    private const val CHUNK = 256 * 1024
    private const val TAG = 16
    private val MAGIC = "BSV1".toByteArray()
    private val rnd = SecureRandom()

    fun random(n: Int) = ByteArray(n).also { rnd.nextBytes(it) }

    fun derive(password: CharArray, salt: ByteArray, iterations: Int): ByteArray {
        val spec = PBEKeySpec(password, salt, iterations, 256)
        try { return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded } finally { spec.clearPassword() }
    }

    private fun cipher(mode: Int, key: ByteArray, nonce: ByteArray, aad: ByteArray) =
        Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(mode, SecretKeySpec(key, "AES"), GCMParameterSpec(TAG * 8, nonce))
            updateAAD(aad)
        }

    fun seal(key: ByteArray, data: ByteArray, label: String): ByteArray {
        val iv = random(12)
        return iv + cipher(Cipher.ENCRYPT_MODE, key, iv, label.toByteArray()).doFinal(data)
    }

    fun open(key: ByteArray, blob: ByteArray, label: String): ByteArray {
        if (blob.size < 12 + TAG) throw AEADBadTagException("short")
        return cipher(Cipher.DECRYPT_MODE, key, blob.copyOf(12), label.toByteArray()).doFinal(blob, 12, blob.size - 12)
    }

    private fun nonce(prefix: ByteArray, i: Int, last: Boolean) =
        prefix + byteArrayOf((i ushr 24).toByte(), (i ushr 16).toByte(), (i ushr 8).toByte(), i.toByte(), if (last) 1 else 0)

    private fun InputStream.fill(buf: ByteArray): Int {
        var n = 0
        while (n < buf.size) { val r = read(buf, n, buf.size - n); if (r < 0) break; n += r }
        return n
    }

    private fun run(mode: Int, key: ByteArray, prefix: ByteArray, input: InputStream, out: OutputStream, chunk: Int): Long {
        var cur = ByteArray(chunk); var next = ByteArray(chunk)
        var n = input.fill(cur)
        var i = 0; var total = 0L
        while (true) {
            val m = if (n == chunk) input.fill(next) else 0
            val r = cipher(mode, key, nonce(prefix, i, m == 0), MAGIC).doFinal(cur, 0, n)
            out.write(r); total += r.size
            if (m == 0) return total
            val t = cur; cur = next; next = t; n = m; i = Math.addExact(i, 1)
        }
    }

    fun encrypt(key: ByteArray, input: InputStream, out: OutputStream) {
        val prefix = random(7)
        out.write(MAGIC); out.write(prefix)
        run(Cipher.ENCRYPT_MODE, key, prefix, input, out, CHUNK)
    }

    fun decrypt(key: ByteArray, input: InputStream, out: OutputStream): Long {
        val head = ByteArray(MAGIC.size + 7)
        if (input.fill(head) != head.size || !head.copyOf(MAGIC.size).contentEquals(MAGIC)) throw IOException("bad header")
        return run(Cipher.DECRYPT_MODE, key, head.copyOfRange(MAGIC.size, head.size), input, out, CHUNK + TAG)
    }

    fun packIndex(items: List<VaultItem>): ByteArray = ByteArrayOutputStream().also { b ->
        DataOutputStream(b).run {
            writeInt(1); writeInt(items.size)
            items.forEach { writeUTF(it.id); writeUTF(it.name); writeUTF(it.mime); writeLong(it.size); writeLong(it.added); write(it.key) }
        }
    }.toByteArray()

    fun unpackIndex(b: ByteArray): List<VaultItem> = DataInputStream(b.inputStream()).run {
        check(readInt() == 1)
        List(readInt()) { VaultItem(readUTF(), readUTF(), readUTF(), readLong(), readLong(), ByteArray(32).also { readFully(it) }) }
    }
}

/** انتظار متزايد بعد كل خمس محاولات خاطئة: 30 ثانية ثم الضعف، بحد أقصى 15 دقيقة. */
fun waitAfter(fails: Int): Long =
    if (fails < 5 || fails % 5 != 0) 0 else minOf(30_000L shl (fails / 5 - 1).coerceAtMost(10), 900_000L)
