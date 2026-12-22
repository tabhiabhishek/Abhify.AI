package ai.abhify.android

import ai.abhify.android.hub.HomeLayout
import ai.abhify.android.hub.HomeLayout.Change
import ai.abhify.android.hub.HomeLayout.Kind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.6 dev.3 Android Home: hide/reorder every card, 7-day agenda (the app's own events), learning line, recently changed. */
class HomeLayout96Test {
    private val day = 86_400_000L
    private val ids = HomeLayout.CARDS.map { it.id }

    @Test fun defaultOrderIsThe930OrderWithTheNewCards() {
        assertEquals(ids, HomeLayout.order(null))
        assertEquals(listOf("today_abhi", "today_plan"), ids.take(2))                    // 9.3.0's first two cards stay first
    }

    @Test fun savedOrderSurvivesUnknownDuplicateAndMissingIds() {
        val o = HomeLayout.order("news,bogus,today_plan,news")
        assertTrue(o.indexOf("news") < o.indexOf("today_plan"))                         // the user's order is kept
        assertEquals("today_abhi", o[0])                                                 // a missing card goes back to its default place
        assertEquals(ids.toSet(), o.toSet()); assertEquals(ids.size, o.size)            // every card exactly once
        assertEquals(o, HomeLayout.order(HomeLayout.encode(o)))
    }

    @Test fun moveAndHide() {
        val o = HomeLayout.order(null)
        assertEquals(o, HomeLayout.move(o, o.first(), -1))                                // top stays top
        assertEquals(o, HomeLayout.move(o, o.last(), 1))
        val m = HomeLayout.move(o, "news", -1)
        assertTrue(m.indexOf("news") == o.indexOf("news") - 1)
        assertTrue("today_abhi" !in HomeLayout.visible(o, setOf("today_abhi")))
    }

    @Test fun weekAgendaUsesTheAppsOwnEventsAndSkipsEmptyDays() {
        val now = java.time.LocalDate.of(2026, 12, 21).atStartOfDay().toEpochSecond(java.time.ZoneOffset.UTC) * 1000 + 8 * 3_600_000L   // Mon 08:00
        val events = listOf(mapOf<String, Any?>("title" to "Standup", "start" to "2026-12-21T09:00:00", "end" to "2026-12-21T09:15:00", "all_day" to false, "location" to ""),
            mapOf<String, Any?>("title" to "Exam", "start" to "2026-12-24", "all_day" to true, "location" to ""),
            mapOf<String, Any?>("title" to "Too late", "start" to "2027-01-05T09:00:00", "all_day" to false, "location" to ""))
        val w = HomeLayout.weekAgenda(events, now)
        assertEquals(listOf("Today", "Thu 24"), w.map { it.label })
        assertEquals("Standup", w[0].items.single().title); assertTrue(w[1].items.single().allDay)
    }

    @Test fun learningLine() {
        assertNull(HomeLayout.learningLine(0, 0, emptyList(), 0, 0))
        assertEquals("GenAI: 30% (3/10) · 4 cards due · quiz 7/9",
            HomeLayout.learningLine(4, 2, listOf(HomeLayout.Plan("Old", 1, 2, 1), HomeLayout.Plan("GenAI", 3, 10, 5)), 7, 9))
        assertEquals("all cards reviewed", HomeLayout.learningLine(0, 3, emptyList(), 0, 0))
    }

    @Test fun recentChangesLastWeekNewestFirst() {
        val now = 100 * day
        val r = HomeLayout.recent(listOf(Change(Kind.MEMORY, "Remembered: a", now - day), Change(Kind.DOCUMENT, "Added: b.pdf", now - 2 * day),
            Change(Kind.PROJECT, "old", now - 9 * day), Change(Kind.STUDY, "Studied x", now - 3_600_000)), now)
        assertEquals(listOf("Studied x", "Remembered: a", "Added: b.pdf"), r.map { it.text })
        assertEquals(5, HomeLayout.recent((1..9).map { Change(Kind.MEMORY, "m$it", now - it * 1000L) }, now).size)
    }

    @Test fun noCalendarPermissionAndEveryCardIsRendered() {
        val manifest = File("src/main/AndroidManifest.xml").readText()
        assertTrue(!manifest.contains("READ_CALENDAR"))
        val home = File("src/main/java/ai/abhify/android/ui/V45Screens.kt").readText()
        for (id in ids) assertTrue(id, home.contains("\"$id\" ->"))
    }
}
