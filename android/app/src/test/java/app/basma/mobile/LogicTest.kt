package app.basma.mobile

import app.basma.mobile.data.*
import app.basma.mobile.ui.fmtSize
import org.junit.Assert.*
import org.junit.Test
import java.time.LocalDate

class LogicTest {
    private val ok = Health(100, 50, 80, false, 30f, true, null, 8, 4, false, "2026-12-05", 17, true)

    @Test fun healthyPhoneScores100() = assertEquals(100, healthScore(healthIssues(ok, 0)))

    @Test fun issuesLowerTheScore() {
        val bad = ok.copy(freeBytes = 3, tempC = 46f, screenLock = false, patchAgeDays = 400, lowMemory = true)
        val i = healthIssues(bad, 1)
        assertEquals(6, i.size)
        assertEquals(0, healthScore(i))
        assertEquals(90, healthScore(healthIssues(ok.copy(freeBytes = 12), 0)))
    }

    @Test fun patchAgeHandlesBadDates() {
        assertEquals(17L, patchAge("2026-12-05", LocalDate.of(2026, 12, 22)))
        assertNull(patchAge("", LocalDate.of(2026, 12, 22)))
    }

    @Test fun ordinaryAppsAreNotAccused() {
        assertEquals(Risk.NONE, riskOf(emptySet()))
        assertEquals(Risk.NONE, riskOf(setOf(Signal.SENSITIVE)))
        assertEquals(Risk.NONE, riskOf(setOf(Signal.SIDELOADED)))
        assertEquals(Risk.REVIEW, riskOf(setOf(Signal.KEYBOARD, Signal.SENSITIVE)))
        assertEquals(Risk.REVIEW, riskOf(setOf(Signal.ADMIN, Signal.NOTIFICATIONS)))
        assertEquals(Risk.REVIEW, riskOf(setOf(Signal.SCREEN, Signal.SIDELOADED)))
    }

    @Test fun spyPatternIsHigh() {
        assertEquals(Risk.HIGH, riskOf(setOf(Signal.SCREEN, Signal.SIDELOADED, Signal.HIDDEN)))
        assertEquals(Risk.HIGH, riskOf(setOf(Signal.SCREEN, Signal.ADMIN, Signal.SIDELOADED)))
        assertEquals(Risk.HIGH, riskOf(setOf(Signal.SIDELOADED, Signal.HIDDEN, Signal.SENSITIVE)))
    }

    @Test fun permissionReasons() {
        assertTrue(reviewReasons(emptySet(), true, true, 90).isEmpty())
        assertTrue(reviewReasons(setOf(Group.CAMERA), false, true, null).isEmpty())
        assertEquals(3, reviewReasons(setOf(Group.LOCATION), true, true, 30).size)
        assertTrue(reviewReasons(setOf(Group.MIC), false, false, 29).isEmpty())
    }

    @Test fun uidGrouping() {
        assertEquals(KEY_SYSTEM, groupKey(1000))
        assertEquals(KEY_REMOVED, groupKey(-4))
        assertEquals(KEY_TETHER, groupKey(-5))
        assertEquals("uid:10123", groupKey(10123))
        assertEquals("uid:1010123", groupKey(1010123))
    }

    @Test fun sizes() {
        assertEquals("0 بايت", fmtSize(0))
        assertEquals("1.5 ك.ب", fmtSize(1536))
        assertEquals("128 ج.ب", fmtSize(128L shl 30))
    }
}
