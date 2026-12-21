package ai.abhify.android

import ai.abhify.android.chat.addTasks
import ai.abhify.android.chat.addWorkspace
import ai.abhify.android.chat.linkToWorkspace
import ai.abhify.android.chat.tasks
import ai.abhify.android.ui.AppViewModel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

/**
 * 9.2 Phase 3 (Android): the knowledge graph on this phone: links the app records (chat linked to a project, to-do in a
 * project, to-do linked to a goal), your corrections (kept in their own preferences file, cleaned when an item is deleted),
 * the 8.9 hidden links moved in, and the Privacy Center switch for projects, to-dos and goals.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class Graph92AndroidTest {
    @Suppress("UNCHECKED_CAST")
    private fun links(r: Map<String, Any?>) = r["links"] as List<Map<String, Any?>>
    private fun pair(l: Map<String, Any?>) = setOf(l["a"], l["b"])

    @Test fun recordedLinksCorrectionsAndPruning() = runBlocking {
        val vm = AppViewModel(RuntimeEnvironment.getApplication())
        val g = vm.g
        g.consent.set("assistant.records.local", true)
        val w = g.db.addWorkspace("Solar pump", "project")
        val chat = g.db.newConversation("Pump sizing"); g.db.addMessage(chat, "user", "How many panels for a two horsepower solar pump?")
        val other = g.db.newConversation("Bread"); g.db.addMessage(other, "user", "A simple bread recipe please")
        g.db.linkToWorkspace(w, "chat", chat)
        g.db.addTasks(w, listOf("Order the panels"))
        val task = g.db.tasks(w).first().id
        val goal = vm.personalHub.saveGoal(mapOf("title" to "Finish the pilot", "links" to listOf(mapOf("kind" to "project_todo", "ref" to task.toString(), "label" to "panels"))))
        val P = "project:$w"; val C = "conversation:$chat"; val O = "conversation:$other"; val T = "task:$task"; val G = "goal:${goal["id"]}"

        val r = vm.hub.graph()
        val by = links(r).associateBy { pair(it) }
        assertEquals("recorded", by.getValue(setOf(C, P))["kind"]); assertEquals("Pump sizing is part of Project: Solar pump", by.getValue(setOf(C, P))["reason"])
        assertEquals("To-do: Order the panels is part of Project: Solar pump", by.getValue(setOf(T, P))["reason"])
        assertEquals("To-do: Order the panels belongs to Goal: Finish the pilot", by.getValue(setOf(T, G))["reason"])
        assertFalse(links(r).any { pair(it) == setOf(O, P) })

        // corrections: your own link, a hidden recorded link; then the chat is deleted and its correction goes with it
        vm.hub.correct("add", O, G, "weekend baking plan")
        vm.hub.correct("hide", T, P)
        val r2 = vm.hub.graph()
        assertEquals("yours", links(r2).first()["kind"]); assertEquals("Linked by you: weekend baking plan", links(r2).first()["reason"])
        assertFalse(links(r2).any { pair(it) == setOf(T, P) })
        assertTrue(runCatching { vm.hub.correct("add", O, "conversation:999999") }.isFailure)
        g.db.deleteConversation(other)
        val r3 = vm.hub.graph()
        assertEquals(1, r3["pruned"]); assertTrue((vm.hub.graphCorrections()["added"] as List<*>).isEmpty())
        assertEquals(listOf(ai.abhify.android.agent.OsCore.pairKey(T, P)), vm.hub.graphCorrections()["hidden"])
        // stored in its own preferences file, never in the backed-up settings
        assertTrue(g.context.getSharedPreferences("abhify_graph", 0).contains("corrections_v1"))
        assertFalse(ai.abhify.android.backup.Backup.SETTINGS_WHITELIST.any { it.contains("graph") || it.contains("connections") })
        // filters
        assertTrue(links(vm.hub.graph(focus = G)).all { G == it["a"] || G == it["b"] })
        assertTrue(links(vm.hub.graph(kinds = listOf("goal"))).isNotEmpty())

        // records switch off: no projects, to-dos or goals
        g.consent.set("assistant.records.local", false)
        @Suppress("UNCHECKED_CAST") val src = vm.hub.graph()["sources"] as Map<String, Int>
        assertFalse("project" in src || "task" in src || "goal" in src)
    }

    @Test fun linksHiddenIn89MoveInOnce() = runBlocking {
        val vm = AppViewModel(RuntimeEnvironment.getApplication())
        vm.g.context.getSharedPreferences("abhify_graph", 0).edit().clear().commit()
        vm.g.prefs.edit().putStringSet("connections_hidden_v1", setOf("note:2|conversation:1")).commit()
        assertEquals(listOf("conversation:1|note:2"), vm.hub.graphCorrections()["hidden"])
        vm.g.prefs.edit().putStringSet("connections_hidden_v1", setOf("x:1|y:2")).commit()
        assertEquals(listOf("conversation:1|note:2"), vm.hub.graphCorrections()["hidden"])   // once
    }
}
