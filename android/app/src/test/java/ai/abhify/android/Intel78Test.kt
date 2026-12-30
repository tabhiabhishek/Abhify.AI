package ai.abhify.android

import ai.abhify.android.agent.ActionOps
import ai.abhify.android.agent.ActionsStore
import ai.abhify.android.backup.AppFiles
import ai.abhify.android.brain.ConsentPolicy
import ai.abhify.android.workspace.ResearchStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** 7.6-7.8 (Android): research notebooks store, Abhi actions (off by default, preview, confirm, log without content, undo),
 *  backups and additive wiring. JVM tests (no device). */
class Intel78Test {
    private val now = 1796191200000L                                        // 2026-12-02 06:00 UTC

    /** In-memory stand-ins for the features' stores. */
    private class FakeOps : ActionOps {
        val goals = mutableMapOf<String, String>(); val habits = mutableListOf<MutableMap<String, Any?>>(); val events = mutableMapOf<String, String>()
        val tasks = mutableMapOf<String, String>(); val memories = mutableMapOf<String, String>(); var focus: String? = null; var memoryOn = true; var n = 0
        override fun goalCreate(title: String, targetDate: String?) = "g${++n}".also { goals[it] = title }
        override fun goalDelete(id: String) = goals.remove(id) != null
        override fun habits(): List<Map<String, Any?>> = habits.map { it.toMap() }
        override fun habitCreate(title: String) = "h${++n}".also { habits += mutableMapOf("id" to it, "title" to title, "checkins" to emptyList<String>()) }
        override fun habitDelete(id: String) = habits.removeIf { it["id"] == id }
        override fun habitToggle(id: String, day: String) { val h = habits.first { it["id"] == id }; val c = (h["checkins"] as List<*>).map { it as String }
            h["checkins"] = if (day in c) c - day else c + day }
        override fun focusStart(minutes: Int, label: String) = "f${++n}".also { focus = it }
        override fun focusCurrentId() = focus
        override fun focusCancel() { focus = null }
        override fun calendarImport(ics: String, key: String, uid: String) = "e${++n}".also { events[it] = ics }
        override fun calendarDelete(id: String) = events.remove(id) != null
        override fun taskCreate(title: String, due: String?) = "${++n}".also { tasks[it] = title }
        override fun taskDelete(id: String) = tasks.remove(id) != null
        override fun memoryEnabled() = memoryOn
        override fun memorySave(text: String) = "${++n}".also { memories[it] = text }
        override fun memoryDelete(id: String) = memories.remove(id) != null
    }

    @Test fun notebooks() {
        val dir = Files.createTempDirectory("nb78").toFile()
        val s = ResearchStore(dir, { now }, { 330 })
        val nb = s.save(mapOf("title" to "  Q3 ", "question" to "What changed?"))
        val id = nb["id"] as String
        assertEquals("Q3", nb["title"])
        val p = s.pin(id, mapOf("kind" to "memory", "ref" to "memory:7", "title" to "Goal", "excerpt" to "Ship it", "day" to 20788L))
        @Suppress("UNCHECKED_CAST") val pin = (p["pins"] as List<Map<String, Any?>>).single()
        assertEquals(listOf(1, "yesterday"), listOf(pin["n"], pin["freshness"]))
        assertEquals(1, (s.pin(id, mapOf("kind" to "memory", "ref" to "memory:7"))["pins"] as List<*>).size)          // the same source once
        assertThrows(IllegalArgumentException::class.java) { s.pin(id, mapOf("kind" to "website", "ref" to "x")) }
        @Suppress("UNCHECKED_CAST") val check = s.setBrief(id, "The goal is to ship it soon [S1]. Nobody knows the budget yet.")["brief"] as Map<String, Any?>
        @Suppress("UNCHECKED_CAST") assertEquals(listOf(1), (check["check"] as Map<String, Any?>)["uncited"])
        @Suppress("UNCHECKED_CAST") assertEquals(true, (s.unpin(id, 0)["brief"] as Map<String, Any?>)["stale"])
        assertEquals(id, ResearchStore(dir, { now }, { 330 }).notebooks().single()["id"])                            // survives a restart
        File(dir, "notebooks.json").writeText("{bad")
        assertTrue(s.notebooks().isEmpty()); assertTrue(dir.listFiles()!!.any { it.name.startsWith("notebooks.corrupt-") })
    }

    @Test fun actionsAreOffByDefaultAndNeedBothSwitches() {
        val ops = FakeOps(); var allowed = false
        val s = ActionsStore(Files.createTempDirectory("act78").toFile(), ops, { allowed }, { now }, { 330 })
        assertTrue(s.settings().enabled.values.none { it })                                       // every switch starts off
        assertNull(s.propose("add goal Ship 7.8"))                                               // no permission
        allowed = true
        assertNull(s.propose("add goal Ship 7.8"))                                               // permission, but the switch is off
        s.setEnabled("goal.create", true)
        val p = s.propose("add goal Ship 7.8 by 2026-12-31")!!
        assertEquals("Create the goal \"Ship 7.8\" with target date 2026-12-31", p["preview"])
        assertTrue(ops.goals.isEmpty())                                                         // nothing done before "Do it"
        assertThrows(IllegalArgumentException::class.java) { s.apply(p["id"] as String, approved = false) }
        allowed = false
        assertThrows(IllegalStateException::class.java) { s.apply(p["id"] as String, approved = true) }   // revoked in between
        assertTrue(ops.goals.isEmpty())
        assertNull(s.propose("remember that I like tea"))                                        // never an action
    }

    @Test fun everyActionIsLoggedWithoutContentAndCanBeUndone() {
        val ops = FakeOps(); val dir = Files.createTempDirectory("act78b").toFile()
        val s = ActionsStore(dir, ops, { true }, { now }, { 330 })
        listOf("goal.create", "habit.create", "habit.check", "focus.start", "calendar.add", "task.create", "memory.save").forEach { s.setEnabled(it, true) }
        for (t in listOf("add goal Ship it", "add habit Read", "check off habit read", "start focus 25 min", "add event Dentist tomorrow at 9am",
                "add to-do buy milk", "save memory: locker is blue")) {
            val p = s.propose(t)!!; assertNull(t, p["blocked"]); s.apply(p["id"] as String, approved = true)
        }
        assertEquals("\"Read\" is already checked off for today.", s.propose("check off habit read")!!["blocked"])
        val raw = File(dir, "actions.json").readText()
        listOf("Ship it", "Read", "Dentist", "milk", "locker").forEach { assertFalse(it, raw.contains(it)) }   // no content in the log
        assertEquals(7, s.log().count { it.status == "done" && it.canUndo })
        s.log().forEach { s.undo(it.id) }
        assertTrue(ops.goals.isEmpty() && ops.habits.isEmpty() && ops.events.isEmpty() && ops.tasks.isEmpty() && ops.memories.isEmpty() && ops.focus == null)
        assertTrue(s.log().all { it.status == "undone" && !it.canUndo })
        val d = s.propose("add goal Again")!!; s.decline(d["id"] as String)
        assertEquals("declined", s.log().first().status)
        ops.memoryOn = false
        val m = s.propose("save memory: x y z")!!
        assertThrows(IllegalStateException::class.java) { s.apply(m["id"] as String, approved = true) }
        assertEquals("failed", s.log().first().status)
    }

    @Test fun consentHasTheNewPermissionUndecided() {
        assertEquals(listOf("windows", "android", "web"), ConsentPolicy.CELLS["actions.propose.local"])
    }

    @Test fun backupsAndWiringAreAdditive() {
        assertTrue("notebooks.json" in AppFiles.NAMES && "actions.json" in AppFiles.NAMES && "goals.json" in AppFiles.NAMES)
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("CALENDAR, FOCUS, GOALS, SKILLS, RESEARCH, ACTIONS, OVERVIEW, IMAGE_TEXT, AGENTS, TRANSCRIPTS, CHART, RUNNING, INTEGRATIONS, RECOVERY_KIT }"))   // 8.0 appended (9.7: AGENTS)
        assertTrue(vm.contains("val hub by lazy { WorkspaceHub(this) }") && vm.contains("val personalHub by lazy"))
        val send = vm.substring(vm.indexOf("    fun send(textIn: String) {"))
        assertTrue(send.indexOf("proposeAction(text)") in 1 until send.indexOf("Identity.answer"))
        val more = File("src/main/java/ai/abhify/android/ui/V3Screens.kt").readText()
        val order = listOf("\"Focus\"", "\"Goals & habits\"", "\"My skills\"", "\"Research\"", "\"Abhi actions\"", "\"Conversation history & export\"").map { more.indexOf(it) }
        assertTrue(order.all { it > 0 } && order == order.sorted())
        val main = File("src/main/java/ai/abhify/android/ui/MainActivity.kt").readText()
        assertTrue(main.contains("Route.SKILLS -> SkillsScreen(vm)") && main.contains("Route.RESEARCH -> ResearchScreen(vm)") && main.contains("Route.ACTIONS -> ActionsScreen(vm)"))
        val voice = File("src/main/java/ai/abhify/android/voice/AppActions.kt").readText()
        assertFalse(voice.contains("ActionsCore"))                                               // voice actions unchanged
    }
}
