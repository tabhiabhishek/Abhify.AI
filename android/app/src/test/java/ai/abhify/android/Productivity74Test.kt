package ai.abhify.android

import ai.abhify.android.backup.AppFiles
import ai.abhify.android.productivity.FocusCore
import ai.abhify.android.productivity.ProductivityStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** 7.4 (Android): the calendar/focus store (preview never saves, selective import, duplicates skipped, edit/delete, a damaged
 *  file kept aside, a session survives a "restart" and completes at its real end) and the additive wiring. JVM tests, not a device. */
class Productivity74Test {
    private fun dir() = Files.createTempDirectory("abhify-74").toFile()
    private val ics = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:a@x
SUMMARY:Standup
DTSTART:20261201T090000Z
DTEND:20261201T091500Z
RRULE:FREQ=DAILY;COUNT=3
END:VEVENT
BEGIN:VEVENT
UID:b@x
SUMMARY:Dentist
DTSTART;VALUE=DATE:20261205
END:VEVENT
END:VCALENDAR
""".replace("\n", "\r\n")

    @Test fun previewSavesNothingAndImportIsSelectiveWithoutDuplicates() {
        val d = dir(); val s = ProductivityStore(d)
        val (r, dups) = s.preview(ics)
        assertEquals(2, r.events.size); assertEquals(listOf(false, false), dups); assertFalse(File(d, "calendar.json").exists())
        assertEquals(1 to 0, s.import(ics, setOf("uid:a@x"), "work.ics"))
        assertEquals(listOf("Standup"), s.events().map { it["title"] })
        assertEquals(listOf(true, false), s.preview(ics).second)                     // already imported → flagged
        assertEquals(1 to 1, s.import(ics, setOf("uid:a@x", "uid:b@x"), "work.ics"))
        assertEquals(2, s.events().size)
    }

    @Test fun allDayEventsSortByTheirDate() {
        val s = ProductivityStore(dir()); s.import(ics, setOf("uid:a@x", "uid:b@x"), "f.ics")
        val later = mapOf("start_utc" to 1_800_000_000_000L, "start" to "2027-01-15T08:00:00")
        assertEquals(listOf("Standup", "Dentist", null), (s.events() + later).sortedBy { ProductivityStore.sortKey(it) }.map { it["title"] })
    }

    @Test fun editDeleteAndDamagedFileKeptAside() {
        val d = dir(); val s = ProductivityStore(d); s.import(ics, setOf("uid:a@x", "uid:b@x"), "f.ics")
        val id = s.events().first { it["title"] == "Dentist" }["id"] as String
        assertTrue(s.editEvent(id, "Dentist (moved)", "Clinic", "bring card"))
        assertEquals("Clinic", s.events().first { it["id"] == id }["location"])
        assertTrue(s.deleteEvent(id)); assertFalse(s.deleteEvent(id)); assertEquals(1, s.events().size)
        File(d, "calendar.json").writeText("{broken")
        assertEquals(0, s.events().size)
        assertTrue(d.listFiles()!!.any { it.name.startsWith("calendar.corrupt-") })   // never overwritten or lost
    }

    @Test fun focusSurvivesRestartAndCompletesAtItsRealEnd() {
        val d = dir(); var t = 1_000_000L
        ProductivityStore(d) { t }.start("focus", 25, "write", FocusCore.Task("project_todo", "7", "Docs: outline"))
        t += 10 * FocusCore.MIN; ProductivityStore(d) { t }.act("pause")
        t += 5 * FocusCore.MIN; ProductivityStore(d) { t }.act("resume")
        t += 60 * FocusCore.MIN                                                         // "app closed" well past the end
        val f = ProductivityStore(d) { t }.focus()
        assertNull(f.current); val h = f.history.single()
        assertEquals("completed", h.state); assertEquals(1_000_000L + 30 * FocusCore.MIN, h.endedAt)
        assertEquals("Docs: outline", h.task!!.title)
        assertEquals("short_break", FocusCore.nextKind(f.history, f.settings))
    }

    @Test fun focusRulesAndSettingsAreValidated() {
        val s = ProductivityStore(dir())
        assertTrue(runCatching { s.act("pause") }.isFailure)                           // nothing running
        s.start("focus", null, "", null)
        assertTrue(runCatching { s.start("focus", 5, "", null) }.isFailure)            // one at a time
        assertEquals(null, s.act("cancel").current); assertEquals("cancelled", s.focus().history.single().state)
        assertTrue(runCatching { s.settings(mapOf("focus" to 0)) }.isFailure)
        assertEquals(50, s.settings(mapOf("focus" to 50)).settings["focus"])
    }

    @Test fun wiringIsAdditive() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("CONNECTION, TASKS, PROJECTS, CALENDAR, FOCUS, GOALS, SKILLS, RESEARCH, ACTIONS, OVERVIEW, IMAGE_TEXT, AGENTS, TRANSCRIPTS, CHART, RUNNING, INTEGRATIONS, RECOVERY_KIT }"))      // appended (GOALS: 7.5; SKILLS, RESEARCH, ACTIONS: 7.6-7.8); existing routes unchanged
        val more = File("src/main/java/ai/abhify/android/ui/V3Screens.kt").readText()
        val tasks = more.indexOf("\"AI tasks\""); val cal = more.indexOf("\"Calendar\""); val focus = more.indexOf("\"Focus\""); val hist = more.indexOf("\"Conversation history & export\"")
        assertTrue(tasks in 1 until cal && cal < focus && focus < hist)
        val main = File("src/main/java/ai/abhify/android/ui/MainActivity.kt").readText()
        assertTrue(main.contains("Route.TASKS -> TasksScreen(vm)") && main.contains("Route.CALENDAR -> CalendarScreen(vm)") && main.contains("Route.FOCUS -> FocusScreen(vm)"))
        assertTrue(AppFiles.NAMES.containsAll(listOf("tasks.json", "projects.json", "career_mcq.json", "career_questions.json", "calendar.json", "focus.json")))
    }
}
