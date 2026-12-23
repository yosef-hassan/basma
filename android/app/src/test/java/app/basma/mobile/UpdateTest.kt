package app.basma.mobile

import app.basma.mobile.data.*
import org.junit.Assert.*
import org.junit.Test

class UpdateTest {
    private val sum = "a".repeat(64)
    private fun rel(tag: String, name: String = "x.apk", digest: String = "sha256:$sum", draft: Boolean = false) =
        """{"tag_name":"$tag","draft":$draft,"prerelease":true,"body":"## ع\n### ب\n- **أ:** ب\n- ج\n\n- د","assets":[{"name":"x.sha256","size":5,"digest":"$digest","browser_download_url":"u"},{"name":"$name","size":9,"digest":"$digest","browser_download_url":"https://github.com/$tag"}]}"""
    private fun find(cur: String, vararg r: String) = findUpdate("[${r.joinToString()}]", cur)?.version

    @Test fun order() {
        assertTrue(isNewer("0.2.0-beta3", "0.2.0-beta2")); assertTrue(isNewer("0.2.0", "0.2.0-beta9")); assertTrue(isNewer("0.2.0-beta10", "0.2.0-beta9")); assertTrue(isNewer("0.10.0", "0.9.9"))
        assertFalse(isNewer("0.2.0-beta2", "0.2.0-beta2")); assertFalse(isNewer("0.2.0-beta2", "0.2.0")); assertFalse(isNewer("x", "0.1.0"))
    }
    @Test fun picks() {
        assertEquals("0.3.0-beta1", find("0.2.0-beta2", rel("v9.0.0"), rel("android-v0.2.1"), rel("android-v0.3.0-beta1"), rel("android-v0.2.0")))
        assertNull(find("0.2.0-beta2", rel("android-v0.2.0-beta2"), rel("v1.5.0"))); assertNull(find("0.2.0", rel("android-v0.3.0-beta1")))
        assertNull(find("0.1.0", rel("android-v0.2.0", draft = true), rel("android-v0.2.0", digest = ""), rel("android-v0.2.0", name = "x.exe")))
        assertEquals("• أ: ب\n• ج", findUpdate("[${rel("android-v0.2.0")}]", "0.1.0")!!.notes)
    }
}
