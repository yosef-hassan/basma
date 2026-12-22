package app.basma.mobile

import app.basma.mobile.data.*
import org.junit.Assert.*
import org.junit.Test
import java.io.ByteArrayOutputStream
import kotlin.random.Random

class PhaseTwoTest {
    private fun f(u: String, size: Long, date: Long) = MFile(u, u, size, date, Kind.IMAGE, "")

    @Test fun duplicatesNeedFullMatch() {
        val files = listOf(f("a", 10, 3), f("b", 10, 1), f("c", 10, 2), f("d", 11, 1), f("e", 10, 9))
        val g = findDuplicates(files, { "h" }, { if (it.uri == "c") "x" else if (it.uri == "e") null else "y" })
        assertEquals(1, g.size)
        assertEquals(listOf("b", "a"), g[0].files.map { it.uri })
        assertEquals(10, g[0].wasted)
    }

    @Test fun unreadableFilesAreNeverDuplicates() =
        assertTrue(findDuplicates(listOf(f("a", 1, 1), f("b", 1, 1)), { null }, { null }).isEmpty())

    @Test fun oneCopyAlwaysStays() {
        val g = DupGroup(listOf(f("a", 1, 1), f("b", 1, 2)))
        val s = toggle(emptySet(), g.files[1], g)
        assertEquals(setOf("b"), s)
        assertEquals(s, toggle(s, g.files[0], g))
        assertEquals(setOf("a"), toggle(toggle(s, g.files[1], g), g.files[0], g))
    }

    @Test fun totalCountsBigDuplicateOnce() {
        val a = f("a", 100, 1); val b = f("b", 100, 2)
        assertEquals(200, CleanScan(listOf(DupGroup(listOf(a, b))), emptyList(), listOf(a, b)).total)
    }

    @Test fun leakParsing() {
        assertEquals("5BAA61E4C9B93F3F0682250B6CF8331B7EE68FD8", sha1Hex("password"))
        assertEquals(7, leakCount("AAA:0\r\nBBB:7\r\n", "bbb"))
        assertEquals(0, leakCount("AAA:0\r\nBBB:7", "AAA"))
        assertEquals(0, leakCount("", "AAA"))
    }

    private fun enc(k: ByteArray, d: ByteArray) = ByteArrayOutputStream().also { VaultCrypto.encrypt(k, d.inputStream(), it) }.toByteArray()
    private fun dec(k: ByteArray, d: ByteArray) = ByteArrayOutputStream().also { VaultCrypto.decrypt(k, d.inputStream(), it) }.toByteArray()

    @Test fun fileRoundTripAtEveryBoundary() {
        val k = VaultCrypto.random(32); val c = 256 * 1024
        for (n in listOf(0, 1, c - 1, c, c + 1, 2 * c, 3 * c + 7)) {
            val d = Random(n).nextBytes(n)
            assertArrayEquals("size $n", d, dec(k, enc(k, d)))
        }
    }

    @Test fun tamperingIsDetected() {
        val k = VaultCrypto.random(32); val c = 256 * 1024
        val e = enc(k, Random(1).nextBytes(2 * c + 5))
        fun bad(b: ByteArray, key: ByteArray = k) = assertThrows(Exception::class.java) { dec(key, b) }
        bad(e.copyOf().also { it[5000] = (it[5000] + 1).toByte() })
        bad(e.copyOf(11 + c + 16))
        bad(e.copyOf(11 + 2 * (c + 16)))
        bad(e.copyOf(e.size - 1))
        bad(e.copyOf(11))
        bad(e, VaultCrypto.random(32))
        val s = c + 16
        bad(e.copyOf(11) + e.copyOfRange(11 + s, 11 + 2 * s) + e.copyOfRange(11, 11 + s) + e.copyOfRange(11 + 2 * s, e.size))
    }

    @Test fun passwordWrapsMasterKey() {
        val salt = VaultCrypto.random(16); val m = VaultCrypto.random(32)
        val w = VaultCrypto.seal(VaultCrypto.derive("صحيحة 123".toCharArray(), salt, 1000), m, "master")
        assertArrayEquals(m, VaultCrypto.open(VaultCrypto.derive("صحيحة 123".toCharArray(), salt, 1000), w, "master"))
        assertThrows(Exception::class.java) { VaultCrypto.open(VaultCrypto.derive("خاطئة 123".toCharArray(), salt, 1000), w, "master") }
        assertThrows(Exception::class.java) { VaultCrypto.open(VaultCrypto.derive("صحيحة 123".toCharArray(), salt, 1000), w, "index") }
    }

    @Test fun indexRoundTrip() {
        val i = VaultItem("id", "صورة.jpg", "image/jpeg", 5, 9, VaultCrypto.random(32))
        val o = VaultCrypto.unpackIndex(VaultCrypto.packIndex(listOf(i))).single()
        assertEquals(i.name, o.name); assertEquals(5, o.size); assertArrayEquals(i.key, o.key)
    }

    @Test fun waitGrows() {
        assertEquals(0, waitAfter(4)); assertEquals(30_000, waitAfter(5)); assertEquals(0, waitAfter(6))
        assertEquals(60_000, waitAfter(10)); assertEquals(900_000, waitAfter(500))
    }

    @Test fun motionIgnoresNoiseAndSingleBump() {
        val m = MotionDetector(); val r = Random(3)
        fun n() = (r.nextFloat() - .5f) * .3f
        repeat(500) { assertFalse(m.add(n(), n(), 9.8f + n())) }
        assertFalse(m.add(5f, 0f, 9.8f)); assertFalse(m.add(0f, 0f, 9.8f))
        repeat(3) { assertFalse(m.add(4f, 0f, 8.9f)) }
        assertTrue(m.add(4f, 0f, 8.9f))
    }

    @Test fun pocketNeedsNearFirst() {
        val p = PocketDetector()
        assertFalse(p.add(false)); assertFalse(p.add(true)); assertTrue(p.add(false))
    }
}
