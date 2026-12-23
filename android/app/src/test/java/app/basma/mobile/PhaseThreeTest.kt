package app.basma.mobile

import app.basma.mobile.data.*
import org.junit.Assert.*
import org.junit.Test

class PhaseThreeTest {
    private fun dns(name: String): ByteArray {
        val q = name.split(".").flatMap { listOf(it.length.toByte()) + it.toByteArray().toList() } + 0.toByte()
        return byteArrayOf(0x12, 0x34, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0) + q.toByteArray() + byteArrayOf(0, 1, 0, 1)
    }
    private fun packet(d: ByteArray): ByteArray {
        val h = ByteArray(28); val n = 28 + d.size
        h[0] = 0x45; h[2] = (n shr 8).toByte(); h[3] = n.toByte(); h[9] = 17
        byteArrayOf(10, 0, 0, 1).copyInto(h, 12); byteArrayOf(10, 0, 0, 2).copyInto(h, 16)
        h[20] = 0x30; h[21] = 0x39; h[23] = 53; h[24] = ((8 + d.size) shr 8).toByte(); h[25] = (8 + d.size).toByte()
        return h + d
    }

    @Test fun dnsRoundTrip() {
        val p = packet(dns("Ads.Example.com"))
        val q = Dns.parse(p, p.size)!!
        assertEquals("ads.example.com", q.name); assertEquals(12345, q.srcPort)
        val r = Dns.reply(q, Dns.nxdomain(q.dns))
        assertEquals(0, Dns.checksum(r, 0, 20, 0))
        var pseudo = 17 + r.size - 20
        for (i in 12 until 20 step 2) pseudo += ((r[i].toInt() and 255) shl 8) or (r[i + 1].toInt() and 255)
        assertEquals(0, Dns.checksum(r, 20, r.size, pseudo))
        assertEquals(3, r[31].toInt() and 15); assertTrue(r[30].toInt() and 0x80 != 0)
        assertArrayEquals(byteArrayOf(10, 0, 0, 2), r.copyOfRange(12, 16))
    }

    @Test fun brokenPacketsAreIgnored() {
        val p = packet(dns("a.com"))
        for (n in 0 until p.size) assertNull("len $n", Dns.parse(p, n))
        val r = kotlin.random.Random(5)
        repeat(20_000) { val b = r.nextBytes(r.nextInt(120)); if (b.isNotEmpty()) b[0] = 0x45; Dns.parse(b, b.size) }
    }

    @Test fun trackersMatchWholeLabels() {
        assertTrue(isTracker("doubleclick.net")); assertTrue(isTracker("ad.g.doubleclick.net."))
        assertFalse(isTracker("notdoubleclick.net")); assertFalse(isTracker("net")); assertFalse(isTracker("www.google.com"))
        assertFalse(isTracker("www.facebook.com")); assertTrue(isTracker("an.facebook.com"))
    }

    @Test fun linkExtraction() {
        assertEquals("https://a.com/x?y=1", findLink("شوف https://a.com/x?y=1، بسرعة"))
        assertEquals("https://bit.ly/abc", findLink("ادخل bit.ly/abc"))
        assertNull(findLink("ما في رابط")); assertNull(findLink("راسلني me@mail.com"))
        assertEquals("evil.com", hostOf("https://google.com@evil.com/a@b"))
        assertEquals("evil.com", hostOf("https://evil.com\\@google.com"))
        assertEquals("a.com", hostOf("HTTPS://A.com:8080/x"))
    }

    private fun why(u: String) = localReasons(u, hostOf(u)!!)
    @Test fun ordinaryLinksAreClear() {
        for (u in listOf("https://www.google.com/search?q=paypal", "https://maps.google.jo/x", "https://www.amazon.sa/dp/1", "https://amazon.co.uk/a",
            "https://github.com/a/b", "https://accounts.google.com/x", "https://login.microsoftonline.com/x", "https://s3.amazonaws.com/x", "https://www.bbc.com/news", "https://store.steampowered.com/app/1", "https://a.com/login?next=https%3A%2F%2Fwww.a.com%2Fhome"))
            assertEquals(u, emptyList<String>(), why(u))
    }

    @Test fun scamLinksAreFlagged() {
        for (u in listOf("https://paypal-login.com/a", "https://paypa1.com", "https://facebook.com.verify-user.net/x", "http://192.168.4.4/a", "https://google.com@evil.com/",
            "https://xn--pypal-4ve.com", "https://free-gift.top", "https://site.com/update.apk", "https://secure-arnazon.com", "https://r.site.com?u=https%3A%2F%2Fwww.other.com%2Fx", "https://a.com/go/https://b.com")) assertTrue(u, why(u).isNotEmpty())
    }

    @Test fun cloudflareAnswer() {
        assertTrue(dnsBlocked("""{"Answer":[{"name":"x","type":1,"data":"0.0.0.0"}]}"""))
        assertFalse(dnsBlocked("""{"Answer":[{"name":"x","type":1,"data":"10.0.0.0"}]}"""))
    }

    @Test fun lockPolicy() {
        val p = LockPolicy("me"); val l = setOf("bank")
        assertNull(p.onForeground("home", l, 0))
        assertEquals("bank", p.onForeground("bank", l, 1))
        assertNull(p.onForeground("me", l, 2))
        assertEquals("إلغاء ثم فتح من جديد", "bank", p.onForeground("bank", l, 3))
        p.unlocked("bank", 10)
        assertNull(p.onForeground("bank", l, 60_000))
        assertNull(p.onForeground("home", l, 70_000))
        assertNull("خلال المهلة", p.onForeground("bank", l, 80_000))
        p.onForeground("home", l, 90_000)
        assertEquals("bank", p.onForeground("bank", l, 110_000))
        p.unlocked("bank", 120_000); p.reset()
        assertEquals("bank", p.onForeground("bank", l, 121_000))
    }
}
