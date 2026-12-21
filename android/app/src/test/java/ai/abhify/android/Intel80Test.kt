package ai.abhify.android

import ai.abhify.android.agent.ActionOps
import ai.abhify.android.agent.ActionsStore
import ai.abhify.android.brain.ConsentPolicy
import ai.abhify.android.hub.HabitReminders
import ai.abhify.android.hub.HubStore
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** 7.9 / 8.0 (Android): multi-step plans and AI-suggested actions in the actions store (permissions, strict validation, each
 *  step its own proposal and undo), habit reminder times, and the additive wiring (routes, menu rows, voice-first mode,
 *  image text, consent). JVM tests (no device). */
class Intel80Test {
    private val now = 1796191200000L                                        // 2026-12-02 06:00 UTC (11:30 at +05:30)

    private class FakeOps : ActionOps {
        val goals = mutableMapOf<String, String>(); val habits = mutableListOf<MutableMap<String, Any?>>(); val events = mutableMapOf<String, String>()
        val tasks = mutableMapOf<String, String>(); var focus: String? = null; var n = 0
        override fun goalCreate(title: String, targetDate: String?) = "g${++n}".also { goals[it] = title }
        override fun goalDelete(id: String) = goals.remove(id) != null
        override fun habits(): List<Map<String, Any?>> = habits.map { it.toMap() }
        override fun habitCreate(title: String) = "h${++n}".also { habits += mutableMapOf("id" to it, "title" to title, "checkins" to emptyList<String>()) }
        override fun habitDelete(id: String) = habits.removeIf { it["id"] == id }
        override fun habitToggle(id: String, day: String) {}
        override fun focusStart(minutes: Int, label: String) = "f${++n}".also { focus = it }
        override fun focusCurrentId() = focus
        override fun focusCancel() { focus = null }
        override fun calendarImport(ics: String, key: String, uid: String) = "e${++n}".also { events[it] = ics }
        override fun calendarDelete(id: String) = events.remove(id) != null
        override fun taskCreate(title: String, due: String?) = "${++n}".also { tasks[it] = title }
        override fun taskDelete(id: String) = tasks.remove(id) != null
        override fun memoryEnabled() = true
        override fun memorySave(text: String) = "m"
        override fun memoryDelete(id: String) = true
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun plansAreOrdinaryProposalsEachApprovedAndUndone() {
        val ops = FakeOps(); var allowed = false
        val s = ActionsStore(Files.createTempDirectory("act80").toFile(), ops, { allowed }, { now }, { 330 })
        s.setEnabled("goal.create", true); s.setEnabled("calendar.add", true)
        assertNull(s.plan("plan study for SQL by 2026-12-12"))                                     // no permission
        allowed = true
        val pl = s.plan("plan study for SQL by 2026-12-12")!!
        val steps = pl["steps"] as List<Map<String, Any?>>
        assertEquals(listOf("goal.create", "habit.create") + List(5) { "calendar.add" }, steps.map { it["action"] })
        assertEquals(listOf(true, false) + List(5) { true }, steps.map { it["id"] != null })     // habits are switched off: shown, not doable
        assertTrue(ops.goals.isEmpty() && ops.events.isEmpty())                                    // nothing done yet
        steps.mapNotNull { it["id"] as String? }.forEach { s.apply(it, approved = true) }
        assertEquals(listOf("Learn SQL"), ops.goals.values.toList()); assertEquals(5, ops.events.size)
        assertEquals(6, s.log().count { it.status == "done" && it.canUndo })
        s.undo(s.log().first().id); assertEquals(4, ops.events.size)                             // one step undone on its own
        assertNull(s.plan("plan a trip"))
    }

    @Test fun suggestionsNeedTheExtraPermissionAndAreValidatedStrictly() = runBlocking {
        val ops = FakeOps(); var suggest = false; val prompts = mutableListOf<String>()
        val s = ActionsStore(Files.createTempDirectory("act80s").toFile(), ops, { true }, { now }, { 330 }, suggestPermission = { suggest })
        s.setEnabled("calendar.add", true); s.setEnabled("memory.save", true)
        var reply = """{"action":"calendar.add","title":"Dentist","date":"2026-12-03","time":"09:30","minutes":30}"""
        val model: suspend (String) -> String = { p -> prompts += p; reply }
        val text = "remind me about the dentist tomorrow at half past nine"
        assertFalse(s.wantsSuggestion(text)); assertNull(s.suggest(text, model)); assertTrue(prompts.isEmpty())   // permission off: model never asked
        suggest = true
        val p = s.suggest(text, model)!!
        assertEquals("ai", p["source"]); assertEquals("Add the event \"Dentist\" on 2026-12-03 at 09:30 for 30 min", p["preview"])
        assertFalse(prompts.single().contains("memory.save"))                                      // the model is never offered memories
        assertTrue(ops.events.isEmpty()); s.apply(p["id"] as String, approved = true); assertEquals(1, ops.events.size)
        reply = """{"action":"calendar.add","title":"Board meeting","date":"2026-12-03"}"""; assertNull(s.suggest(text, model))   // not the user's words
        reply = """{"action":"memory.save","text":"pin 1234"}"""; assertNull(s.suggest("save that my pin is 1234 now", model))
        val n = prompts.size
        listOf("what is on tomorrow?", "tell me a joke", "add event Lunch tomorrow at 1pm", "plan my week").forEach { assertNull(s.suggest(it, model)) }
        assertEquals(n, prompts.size)                                                               // questions, chat, phrases and plans never reach it
        assertNull(s.suggest(text) { throw IllegalStateException("No AI model is on this phone.") })   // no model: no suggestion
        assertTrue(s.settings().suggest)
    }

    @Test fun habitReminderTimes() {
        val dir = Files.createTempDirectory("hub80").toFile()
        val hub = HubStore(dir, { now })
        val h = hub.saveHabit(mapOf("title" to "Walk", "remind" to "6:30"))
        assertEquals("06:30", h["remind"])
        assertThrows(IllegalArgumentException::class.java) { hub.saveHabit(mapOf("title" to "x", "remind" to "8am")) }
        assertFalse(hub.saveHabit(mapOf("title" to "Read")).containsKey("remind"))                // unchanged for habits without one
        assertTrue(HabitReminders.hasAny(hub.habits()))
        assertNull(hub.saveHabit(mapOf("remind" to null), h["id"] as String)["remind"])
        assertEquals("06:30", hub.saveHabit(mapOf("remind" to "06:30"), h["id"] as String)["remind"])
        assertEquals("06:30", hub.saveHabit(mapOf("title" to "Walk more"), h["id"] as String)["remind"])   // kept when not changed
        hub.saveHabit(mapOf("archived" to true), h["id"] as String)
        assertFalse(HabitReminders.hasAny(hub.habits()))                                           // archived: no reminders
    }

    @Test fun consentAndWiringAreAdditive() {
        assertEquals(listOf("windows", "android", "web"), ConsentPolicy.CELLS["actions.suggest.local"])
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("suggestPermission = { g.consent.allows(\"actions.suggest.local\") }"))
        assertTrue(vm.contains("StudyAndroid.backgroundAi(g).complete(prompt, true, 160)"))       // the phone's own model only
        val main = File("src/main/java/ai/abhify/android/ui/MainActivity.kt").readText()
        assertTrue(main.contains("Route.OVERVIEW -> OverviewScreen(vm, withMic)") && main.contains("Route.IMAGE_TEXT -> ImageTextScreen(vm)"))
        assertTrue(main.contains("HabitReminders.EXTRA_OPEN_GOALS"))
        val more = File("src/main/java/ai/abhify/android/ui/V3Screens.kt").readText()
        val order = listOf("\"Abhi actions\"", "\"Abhi overview\"", "\"Text from an image\"", "\"Conversation history & export\"").map { more.indexOf(it) }
        assertTrue(order.all { it > 0 } && order == order.sorted())
        assertTrue(more.contains("ActionPlanDialog(vm); ActionCheckingDialog(vm)"))
        val voice = File("src/main/java/ai/abhify/android/ui/VoiceState.kt").readText()
        assertTrue(voice.contains("(vm.voiceSettings.value.autoListen || firstMode.value)") && voice.contains("OsCore.isStop(text)"))
        val manifest = File("src/main/AndroidManifest.xml").readText()
        assertFalse(manifest.contains("android.permission.CAMERA"))                                 // no camera permission (owner decision)
        assertEquals(7, Regex("<uses-permission ").findAll(manifest).count())                       // 7.8's + 9.2.0-dev.5 FOREGROUND_SERVICE_MICROPHONE (owner-approved)
    }
}
