package app.basma.mobile.data

import java.net.URL
import java.security.MessageDigest
import javax.net.ssl.HttpsURLConnection

fun sha1Hex(s: String): String =
    MessageDigest.getInstance("SHA-1").digest(s.toByteArray()).joinToString("") { "%02X".format(it) }

/** سطور الرد بالشكل SUFFIX:COUNT. سطور الحشو عددها صفر. */
fun leakCount(body: String, suffix: String): Int =
    body.lineSequence().map { it.trim().split(":") }
        .firstOrNull { it.size == 2 && it[0].equals(suffix, true) }?.get(1)?.toIntOrNull() ?: 0

/** يُرسل أول 5 خانات من بصمة SHA-1 فقط، وتجري المقارنة على الجوال. */
fun checkLeak(password: String): Int {
    val h = sha1Hex(password)
    val c = URL("https://api.pwnedpasswords.com/range/" + h.take(5)).openConnection() as HttpsURLConnection
    c.connectTimeout = 10_000
    c.readTimeout = 10_000
    c.setRequestProperty("Add-Padding", "true")
    c.setRequestProperty("User-Agent", "Basma")
    try {
        check(c.responseCode == 200) { "HTTP ${c.responseCode}" }
        return leakCount(c.inputStream.bufferedReader().readText(), h.drop(5))
    } finally {
        c.disconnect()
    }
}
