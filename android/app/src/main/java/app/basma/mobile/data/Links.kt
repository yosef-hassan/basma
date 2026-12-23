package app.basma.mobile.data

import java.net.HttpURLConnection
import java.net.IDN
import java.net.URI
import java.net.URL
import java.net.URLEncoder
import javax.net.ssl.HttpsURLConnection

enum class LinkLevel { DANGER, CAREFUL, CLEAR }
data class LinkReport(val level: LinkLevel, val host: String, val reasons: List<String>, val checkedOnline: Boolean, val finalUrl: String?)

private val SHORT = setOf("bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "ow.ly", "rb.gy", "shorturl.at", "tiny.cc", "s.id", "buff.ly", "rebrand.ly")
private val RISKY_TLD = setOf("zip", "mov", "top", "xyz", "click", "tk", "ml", "ga", "cf", "gq", "icu", "cam", "rest", "sbs", "cfd", "monster", "buzz")
private val BRANDS = listOf(
    "paypal", "facebook", "instagram", "whatsapp", "google", "microsoft", "amazon", "netflix", "binance", "telegram",
    "snapchat", "tiktok", "aramex", "fedex", "coinbase", "icloud", "outlook", "linkedin", "steam", "spotify",
)
private val OFFICIAL = setOf(
    "googleapis.com", "googleusercontent.com", "googlevideo.com", "googleblog.com", "withgoogle.com", "facebookmail.com", "fbcdn.net",
    "amazonaws.com", "amazontrust.com", "media-amazon.com", "microsoftonline.com", "microsoftstore.com", "steampowered.com",
    "steamcommunity.com", "steamstatic.com", "tiktokcdn.com", "tiktokv.com", "cdninstagram.com", "paypalobjects.com",
    "icloud-content.com", "spotifycdn.com", "outlook.com", "linkedin.com",
)

/** يستخرج أول رابط من نص مشترك، ويقبل الرابط بلا http. */
fun findLink(text: String): String? {
    val m = Regex("""https?://[^\s<>"'«»]+""", RegexOption.IGNORE_CASE).find(text)?.value
        ?: Regex("""(?<![@\w.-])(?:[\w-]+\.)+[a-zA-Z]{2,}(?:[/?#][^\s<>"'«»]*)?""").find(text)?.value?.let { "https://$it" }
    return m?.trimEnd('.', ',', ')', '،', '؛', '!', '؟')
}

fun hostOf(url: String): String? {
    // نأخذ المضيف كما يفهمه المتصفح: ما بعد آخر @ وقبل المنفذ والمسار
    val rest = url.substringAfter("://", "").replace('\\', '/').takeWhile { it !in "/?#" }.substringAfterLast('@')
    val h = if (rest.startsWith("[")) rest.substringBefore(']') + "]" else rest.substringBefore(':')
    return runCatching { if (h.startsWith("[")) h else IDN.toASCII(h.trimEnd('.')).lowercase() }.getOrNull()?.takeIf { it.isNotEmpty() }
}

fun registrable(host: String): String {
    val p = host.split(".")
    if (p.size <= 2) return host
    val second = p[p.size - 2]
    val n = if (p.last().length == 2 && second in setOf("com", "co", "net", "org", "gov", "edu", "ac", "mil")) 3 else 2
    return p.takeLast(n).joinToString(".")
}

private fun plain(s: String) = s.replace('0', 'o').replace('1', 'l').replace('3', 'e').replace('5', 's').replace("rn", "m").replace("vv", "w")

fun localReasons(url: String, host: String): List<String> = buildList {
    if (host.startsWith("[") || Regex("""\d{1,3}(\.\d{1,3}){3}""").matches(host)) { add("عنوانه أرقام بدل اسم موقع"); return@buildList }
    val reg = registrable(host)
    val main = reg.substringBefore('.')
    if ("@" in url.substringAfter("://").takeWhile { it !in "/?#" }) add("يخفي العنوان الحقيقي بعد علامة @")
    if (host.split(".").any { it.startsWith("xn--") }) add("يستخدم حروفًا قد تشبه حروف موقع معروف")
    if (reg !in OFFICIAL) {
        val brand = BRANDS.firstOrNull { b -> host.split('.', '-').any { w -> plain(w) == plain(b) } || plain(main).contains(plain(b)) }
        if (brand != null && main != brand) add("يذكر اسم «$brand» لكنه ليس موقعه المعروف")
    }
    if (reg.substringAfterLast('.') in RISKY_TLD) add("ينتهي بـ .${reg.substringAfterLast('.')}، وهو شائع في الروابط الاحتيالية")
    if (host.count { it == '.' } >= 4) add("اسمه طويل بأجزاء كثيرة")
    val inner = Regex("""[?&=/](https?(?:://|%3A%2F%2F)[^&#\s]+)""", RegexOption.IGNORE_CASE).find(url.substringAfter("://"))?.groupValues?.get(1)
        ?.let { runCatching { java.net.URLDecoder.decode(it, "UTF-8") }.getOrNull() }?.let { hostOf(it) }
    if (inner != null && registrable(inner) != reg) add("قد يحوّلك إلى موقع آخر: $inner")
    if (url.startsWith("http://", true)) add("اتصاله غير مشفّر")
    if (Regex("""\.(apk|exe|scr|bat|msi|js)([?#]|$)""", RegexOption.IGNORE_CASE).containsMatchIn(url)) add("ينزّل ملفًا قابلًا للتشغيل")
}

/** الروابط المختصرة فقط: نسأل خدمة الاختصار عن وجهتها، ولا نفتح الوجهة نفسها. */
private fun expand(url: String): String {
    var u = url
    repeat(4) {
        if (hostOf(u) !in SHORT) return u
        val c = URL(u.replaceFirst(Regex("^http:", RegexOption.IGNORE_CASE), "https:")).openConnection() as HttpURLConnection
        try {
            c.instanceFollowRedirects = false; c.requestMethod = "HEAD"; c.connectTimeout = 7000; c.readTimeout = 7000
            c.setRequestProperty("User-Agent", "Basma")
            val next = c.getHeaderField("Location") ?: return u
            u = URI(u).resolve(next).toString()
        } finally { c.disconnect() }
    }
    return u
}

/** 0.0.0.0 يعني أن Cloudflare يصنّف النطاق ضارًا. يُرسل اسم الموقع فقط، لا الرابط كاملًا. */
fun dnsBlocked(json: String) = Regex(""""data"\s*:\s*"(0\.0\.0\.0|::)"""").containsMatchIn(json)

private fun blockedOnline(host: String): Boolean {
    val c = URL("https://security.cloudflare-dns.com/dns-query?type=A&name=" + URLEncoder.encode(host, "UTF-8")).openConnection() as HttpsURLConnection
    try {
        c.connectTimeout = 8000; c.readTimeout = 8000
        c.setRequestProperty("Accept", "application/dns-json"); c.setRequestProperty("User-Agent", "Basma")
        check(c.responseCode == 200)
        return dnsBlocked(c.inputStream.bufferedReader().readText())
    } finally { c.disconnect() }
}

fun checkLink(url: String): LinkReport? {
    val first = hostOf(url) ?: return null
    val target = runCatching { expand(url) }.getOrDefault(url)
    val host = hostOf(target) ?: first
    val reasons = localReasons(target, host).toMutableList()
    if (host in SHORT) reasons += "رابط مختصر تعذّرت معرفة وجهته"
    val online = if (host.startsWith("[")) null else runCatching { blockedOnline(host) }.getOrNull()
    if (online == true) reasons.add(0, "مدرج في قائمة Cloudflare للمواقع الضارة")
    val level = when { online == true -> LinkLevel.DANGER; reasons.isNotEmpty() -> LinkLevel.CAREFUL; else -> LinkLevel.CLEAR }
    return LinkReport(level, host, reasons, online != null, target.takeIf { it != url })
}
