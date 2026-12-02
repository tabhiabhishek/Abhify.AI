package ai.abhify.android

import ai.abhify.android.chat.MemoryItem
import ai.abhify.android.memory.MemoryReview
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 7.3.3 (Android): the weekly "What Abhi learned about you" card (at most once in 7 days, only with something to show), and
 *  the additive memory details. The existing edit/expiry behaviour is unchanged (owner decision: the "keep forever" change was reverted). */
class MemoryWeekly733Test {
    private val day = 86_400_000L
    private val now = 1_764_100_000_000L
    private fun item(id: Long, created: Long, expires: Long? = null, lastUsed: Long? = null) =
        MemoryItem(id, "u$id", "memory $id", "General", 2, true, "manual", expires, created, created, lastUsed, 0, null)

    @Test fun dueOnlyAfterSevenDaysAndWithSomethingToShow() {
        val fresh = item(1, now - day)
        assertFalse(MemoryReview.weekly(listOf(fresh), lastClosedAt = now - 2 * day, reviewCount = 0, now = now).due)   // closed 2 days ago
        val w = MemoryReview.weekly(listOf(fresh), lastClosedAt = now - 8 * day, reviewCount = 0, now = now)
        assertTrue(w.due); assertEquals(listOf(1L), w.learned.map { it.id })
        val old = item(2, now - 30 * day, lastUsed = now - day)
        assertFalse(MemoryReview.weekly(listOf(old), lastClosedAt = 0, reviewCount = 0, now = now).due)                 // nothing to show
    }

    @Test fun countsExpiringExpiredAndStale() {
        val w = MemoryReview.weekly(listOf(item(3, now - 100 * day, expires = now - day), item(4, now - 100 * day, expires = now + 5 * day, lastUsed = now - day),
            item(5, now - 200 * day)), lastClosedAt = 0, reviewCount = 2, now = now)
        assertEquals(1, w.expired); assertEquals(1, w.expiring); assertEquals(1, w.stale); assertEquals(2, w.needsReview); assertTrue(w.due)
    }

    @Test fun existingEditBehaviourIsUnchangedAndCardIsAdditive() {
        val st = File("src/main/java/ai/abhify/android/ui/V34State.kt").readText()
        assertTrue(st.contains("val exp = expiresInDays?.let { if (it > 0) System.currentTimeMillis() + it * 86_400_000L else null } ?: m.expiresAt"))
        val sc = File("src/main/java/ai/abhify/android/ui/V34Screens.kt").readText()
        assertTrue(sc.contains("label = { Text(\"Expires after N days (optional)\") }") && !sc.contains("Keep forever"))
        assertTrue(sc.contains("WeeklyMemoryCard(vm)") && File("src/main/java/ai/abhify/android/ui/V45Screens.kt").readText().contains("WeeklyMemoryCard(vm) { vm.go(AppViewModel.Route.MEMORIES) }"))
    }
}
