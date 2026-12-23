package app.basma.mobile.data

/** أدوات صغيرة لقراءة حزم DNS عبر IPv4/UDP وبناء ردودها. */
object Dns {
    class Query(val src: ByteArray, val dst: ByteArray, val srcPort: Int, val dstPort: Int, val dns: ByteArray, val name: String)

    private fun u16(b: ByteArray, i: Int) = ((b[i].toInt() and 255) shl 8) or (b[i + 1].toInt() and 255)

    /** null لكل ما ليس استعلام DNS سليمًا. */
    fun parse(p: ByteArray, n: Int): Query? {
        if (n < 28 || (p[0].toInt() and 0xF0) != 0x40) return null
        val ihl = (p[0].toInt() and 15) * 4
        if (ihl < 20 || p[9].toInt() != 17 || n < ihl + 8 + 12) return null
        if (u16(p, 6) and 0x3FFF != 0) return null
        if (u16(p, ihl + 2) != 53) return null
        val len = u16(p, ihl + 4) - 8
        if (len < 12 || ihl + 8 + len > n) return null
        val dns = p.copyOfRange(ihl + 8, ihl + 8 + len)
        val name = question(dns) ?: return null
        return Query(p.copyOfRange(12, 16), p.copyOfRange(16, 20), u16(p, ihl), 53, dns, name)
    }

    fun question(d: ByteArray): String? {
        if (d.size < 17 || u16(d, 4) != 1) return null
        val sb = StringBuilder(); var i = 12
        while (i < d.size) {
            val l = d[i].toInt() and 255
            if (l == 0) return if (i + 5 <= d.size) sb.toString().lowercase() else null
            if (l > 63 || i + 1 + l >= d.size) return null
            if (sb.isNotEmpty()) sb.append('.')
            for (k in 1..l) sb.append((d[i + k].toInt() and 255).toChar())
            i += l + 1
        }
        return null
    }

    /** رد «الاسم غير موجود»، بالسؤال نفسه وبلا سجلات. */
    fun nxdomain(q: ByteArray): ByteArray {
        var i = 12
        while (q[i].toInt() != 0) i += (q[i].toInt() and 255) + 1
        val r = q.copyOf(i + 5)
        r[2] = (0x80 or (q[2].toInt() and 0x79)).toByte()
        r[3] = 0x83.toByte()
        for (k in 6..11) r[k] = 0
        return r
    }

    fun reply(q: Query, dns: ByteArray): ByteArray {
        val n = 28 + dns.size
        val p = ByteArray(n)
        fun put(i: Int, v: Int) { p[i] = (v ushr 8).toByte(); p[i + 1] = v.toByte() }
        p[0] = 0x45; put(2, n); p[8] = 64; p[9] = 17
        q.dst.copyInto(p, 12); q.src.copyInto(p, 16)
        put(10, checksum(p, 0, 20, 0))
        put(20, q.dstPort); put(22, q.srcPort); put(24, 8 + dns.size)
        dns.copyInto(p, 28)
        var pseudo = 17 + 8 + dns.size
        for (i in 12 until 20 step 2) pseudo += u16(p, i)
        put(26, checksum(p, 20, n, pseudo).let { if (it == 0) 0xFFFF else it })
        return p
    }

    fun checksum(b: ByteArray, from: Int, to: Int, start: Int): Int {
        var s = start.toLong(); var i = from
        while (i + 1 < to) { s += u16(b, i); i += 2 }
        if (i < to) s += (b[i].toInt() and 255) shl 8
        while (s ushr 16 != 0L) s = (s and 0xFFFF) + (s ushr 16)
        return s.toInt().inv() and 0xFFFF
    }
}

/** قائمة مختصرة لأشهر خدمات الإعلانات والتتبّع. تشمل كل نطاق فرعي تحتها. */
val TRACKERS = """
doubleclick.net googlesyndication.com googletagservices.com google-analytics.com googletagmanager.com app-measurement.com
adservice.google.com admob.com adsrvr.org adnxs.com adform.net adcolony.com applovin.com applvn.com unityads.unity3d.com
vungle.com chartboost.com ironsrc.com ironsrc.mobi supersonicads.com inmobi.com inner-active.mobi fyber.com mopub.com
startappservice.com tapjoy.com tapjoyads.com smaato.net pubmatic.com rubiconproject.com openx.net casalemedia.com
criteo.com criteo.net taboola.com outbrain.com moatads.com scorecardresearch.com quantserve.com quantcount.com
adjust.com appsflyer.com appsflyersdk.com kochava.com singular.net flurry.com mixpanel.com amplitude.com segment.io
hotjar.com fullstory.com mouseflow.com crazyegg.com chartbeat.com chartbeat.net newrelic.com nr-data.net
an.facebook.com pixel.facebook.com analytics.tiktok.com ads.tiktok.com ads-api.tiktok.com ads.twitter.com
analytics.twitter.com ads.linkedin.com ads.pinterest.com analytics.yahoo.com ads.yahoo.com bluekai.com demdex.net
everesttech.net omtrdc.net rlcdn.com agkn.com bidswitch.net contextweb.com gumgum.com liftoff.io mintegral.com
mobvista.com pangle.io pangleglobal.com propellerads.com popads.net popcash.net zedo.com yieldmo.com sharethrough.com
teads.tv triplelift.com 3lift.com indexww.com lijit.com adroll.com
""".split(Regex("\\s+")).filter { it.isNotEmpty() }.toHashSet()

fun isTracker(host: String): Boolean {
    var h = host.trimEnd('.')
    while (true) {
        if (h in TRACKERS) return true
        h = h.substringAfter('.', "")
        if ('.' !in h) return false
    }
}
