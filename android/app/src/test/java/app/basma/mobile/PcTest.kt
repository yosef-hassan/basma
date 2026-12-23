package app.basma.mobile

import app.basma.mobile.data.*
import org.junit.Assert.*
import org.junit.Test

class PcTest {
    private val f = "A".repeat(43); private val t = "A".repeat(22)
    private fun uri(h: String = "192.168.1.5", p: String = "8830", f: String = this.f) = "basma://pair?h=$h&p=$p&f=$f&t=$t&n=%D8%AC%D9%87%D8%A7%D8%B2"

    @Test fun pairCode() {
        val c = parsePair("  " + uri("192.168.1.5,8.8.8.8,10.0.0.2") + "\n")!!
        assertEquals(listOf("192.168.1.5", "10.0.0.2"), c.hosts); assertEquals(8830, c.port); assertEquals("جهاز", c.name)
        listOf(uri("8.8.8.8"), uri("evil.com"), uri(p = "80"), uri(p = "x"), uri(f = "abc"), "https://x.com", "", "basma://pair?").forEach { assertNull(it, parsePair(it)) }
    }
    @Test fun localOnly() {
        listOf("10.1.1.1", "172.16.0.1", "172.31.9.9", "192.168.0.255").forEach { assertTrue(it, isLocalIp(it)) }
        listOf("172.32.0.1", "192.169.1.1", "10.0.0.999", "10.0.0", "127.0.0.1", "a.b.c.d").forEach { assertFalse(it, isLocalIp(it)) }
    }
    @Test fun wantedFiles() {
        fun m(k: Kind, d: String) = MFile("u", "n", 1, 1, k, d)
        assertTrue(wanted(m(Kind.IMAGE, "DCIM/Camera"), true, false, false)); assertFalse(wanted(m(Kind.IMAGE, "Download"), false, true, true))
        assertTrue(wanted(m(Kind.OTHER, "Download/x"), false, false, true)); assertFalse(wanted(m(Kind.OTHER, "Android/media"), true, true, true)); assertFalse(wanted(m(Kind.OTHER, "Downloads2"), true, true, true))
    }
    @Test fun messages() {
        assertTrue(pcMessage(PcError(401, "auth")).contains("أُلغي")); assertTrue(pcMessage(PcError(507, "space")).contains("المساحة"))
        assertTrue(pcMessage(javax.net.ssl.SSLHandshakeException("x").apply { initCause(java.security.cert.CertificateException()) }).contains("ليس الكمبيوتر"))
    }
    @Test fun sinceText() {
        val m = 60_000L
        assertEquals("قبل لحظات", app.basma.mobile.ui.since(0, 30_000)); assertEquals("قبل دقيقتين", app.basma.mobile.ui.since(0, 2 * m))
        assertEquals("قبل 15 دقيقة", app.basma.mobile.ui.since(0, 15 * m)); assertEquals("قبل 3 ساعات", app.basma.mobile.ui.since(0, 185 * m)); assertEquals("قبل 12 يومًا", app.basma.mobile.ui.since(0, 12 * 1440 * m))
    }
}
