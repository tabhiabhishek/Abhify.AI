package ai.abhify.android

import ai.abhify.android.backup.AppFiles
import ai.abhify.android.hub.HubStore
import ai.abhify.android.intel.Briefing
import ai.abhify.android.ui.withHubSections
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** 7.5 (Android): goals and habits store (files on this phone), the check-in window, corrupt files kept aside, backups, and the
 *  briefing extension (existing sections kept, new ones appended, skipped items hidden). JVM tests (no device). */
class Hub75Test {
    private val now = 1796191200000L                                        // 2026-12-02 06:00 UTC
    private fun store(dir: File = Files.createTempDirectory("hub75").toFile()) = HubStore(dir, { now }, { 330 })

    @Test fun goals() {
        val s = store()
        val g = s.saveGoal(mapOf("title" to "  Learn Spanish ", "target_date" to "2027-03-01",
            "milestones" to listOf(mapOf("title" to "A1", "done" to true), mapOf("title" to "A2"), mapOf("title" to " ")),
            "links" to listOf(mapOf("kind" to "study_course", "ref" to "c-1", "label" to "Spanish"))))
        assertEquals("Learn Spanish", g["title"]); assertEquals(2, (g["milestones"] as List<*>).size)
        val id = g["id"] as String
        assertEquals(null, s.saveGoal(mapOf("target_date" to ""), id)["target_date"])
        s.saveGoal(mapOf("status" to "done"), id)
        assertEquals("done", s.goals().single()["status"])
        assertEquals(g["created_at"], s.goals().single()["created_at"])
        assertThrows(IllegalArgumentException::class.java) { s.saveGoal(mapOf("title" to "x", "target_date" to "2026-02-30")) }
        assertThrows(IllegalArgumentException::class.java) { s.saveGoal(mapOf("links" to listOf(mapOf("kind" to "website"))), id) }
        assertThrows(IllegalArgumentException::class.java) { s.saveGoal(mapOf("title" to "x"), "g-missing") }
        assertTrue(s.deleteGoal(id)); assertFalse(s.deleteGoal(id)); assertTrue(s.goals().isEmpty())
    }

    @Test fun habitsAndTheCheckInWindow() {
        val s = store()
        val h = s.saveHabit(mapOf("title" to "Read", "schedule" to mapOf("type" to "daily")))
        assertEquals("2026-12-02", h["created"])
        val id = h["id"] as String
        assertEquals(listOf("2026-12-02"), s.check(id)["checkins"])
        assertEquals(listOf("2026-11-25", "2026-12-02"), s.check(id, "2026-11-25")["checkins"])
        assertThrows(IllegalArgumentException::class.java) { s.check(id, "2026-11-24") }
        assertThrows(IllegalArgumentException::class.java) { s.check(id, "2026-12-03") }
        assertEquals(listOf("2026-11-25"), s.check(id)["checkins"])          // unchecking today
        assertEquals(true, s.saveHabit(mapOf("archived" to true), id)["archived"])
        assertThrows(IllegalArgumentException::class.java) { s.saveHabit(mapOf("title" to "x", "schedule" to mapOf("type" to "weekly", "times" to 9))) }
        assertTrue(s.deleteHabit(id)); assertTrue(s.habits().isEmpty())
    }

    @Test fun survivesARestartAndKeepsCorruptFilesAside() {
        val dir = Files.createTempDirectory("hub75r").toFile()
        val id = store(dir).saveGoal(mapOf("title" to "Ship 7.5", "progress" to 40))["id"]
        assertEquals(id, store(dir).goals().single()["id"])                  // a new store (app restart) reads it back
        File(dir, "habits.json").writeText("{bad")
        assertTrue(store(dir).habits().isEmpty())
        assertTrue(dir.listFiles()!!.any { it.name.startsWith("habits.corrupt-") })
    }

    @Test fun wiringIsAdditive() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("CALENDAR, FOCUS, GOALS, SKILLS, RESEARCH, ACTIONS, OVERVIEW, IMAGE_TEXT, AGENTS, TRANSCRIPTS, CHART, RUNNING, INTEGRATIONS, RECOVERY_KIT }"))        // appended (9.7: AGENTS) (7.6-7.8 after GOALS; 8.0 after ACTIONS)
        assertTrue(vm.contains("val hub by lazy { WorkspaceHub(this) }") && vm.contains("val personalHub by lazy"))   // the existing workspace hub is kept
        val more = File("src/main/java/ai/abhify/android/ui/V3Screens.kt").readText()
        val focus = more.indexOf("\"Focus\""); val goals = more.indexOf("\"Goals & habits\""); val hist = more.indexOf("\"Conversation history & export\"")
        assertTrue(focus in 1 until goals && goals < hist)
        assertTrue(File("src/main/java/ai/abhify/android/ui/MainActivity.kt").readText().contains("Route.GOALS -> GoalsScreen(vm)"))
        val home = File("src/main/java/ai/abhify/android/ui/V45Screens.kt").readText()
        val hero = home.indexOf("HeroCard(vm, onModels)"); val today = home.indexOf("TodayWithAbhiCard(vm)"); val plan = home.indexOf("TodayCard(vm)")
        assertTrue(hero in 1 until today && today < plan)                                      // above the existing cards, nothing removed
        assertTrue(home.contains("WeeklyMemoryCard(vm)"))
    }

    @Test fun backupsIncludeTheNewFiles() {
        assertTrue("goals.json" in AppFiles.NAMES && "habits.json" in AppFiles.NAMES)
        assertTrue("calendar.json" in AppFiles.NAMES && "focus.json" in AppFiles.NAMES)          // 7.4 kept
    }

    @Test fun briefingKeepsItsSectionsAndAppends() {
        val old = Briefing.Brief(Briefing.Kind.MORNING, listOf(Briefing.Section("Today's priorities", listOf(Briefing.Item("plan:1", "Write report", "to-dos")))))
        val empty = mapOf<String, Any?>("now" to now, "offset_min" to 330, "events" to emptyList<Any>(), "focus" to null, "goals" to emptyList<Any>(),
            "habits" to emptyList<Any>(), "study" to emptyList<Any>(), "memories" to null)
        assertEquals(old, withHubSections(old, empty, emptySet()))
        val inp = empty + ("goals" to listOf(mapOf("id" to "g1", "title" to "Ship 7.5", "status" to "active", "progress" to 40)))
        val b = withHubSections(old, inp, emptySet())
        assertEquals(old.sections[0], b.sections[0])
        assertEquals("Goals", b.sections[1].title); assertEquals("Ship 7.5 — 40%", b.sections[1].items.single().text)
        val key = b.sections[1].items.single().key
        assertTrue(withHubSections(old, inp, setOf(key)).sections[1].items.isEmpty())          // a skipped line stays hidden
    }
}
