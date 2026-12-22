package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.agent.WorkflowEngine
import ai.abhify.android.agent.WorkspaceView
import ai.abhify.android.ui.AppViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.7 dev.3: what the phone's Agents screen shows (the same rules as frontend/workspace-ui.js), and its wiring. */
class WorkspaceView97Test {
    private val root = generateSequence(File("").absoluteFile) { it.parentFile }.first { File(it, "backend/agents.json").exists() }
    private val cat = WorkflowCore.parseCatalog(File(root, "android/app/src/main/assets/agents.json").readText())
    private fun src(p: String) = File(root, "android/app/src/main/java/ai/abhify/android/$p").readText()

    private fun wf(id: String, status: String, outcome: String? = null, finished: Long? = null, updated: Long = 2) =
        WorkflowEngine.Workflow(id, "coding", id, "r", "", "", status, "template", emptyList(), null, mutableListOf(), 1, updated,
            finishedAt = finished, chain = listOf("coding"), outcome = outcome)

    @Test fun sizes() {
        assertEquals(1.5, WorkspaceView.paramsFromName("1.5B")!!, 0.0)
        assertEquals(1.5, WorkspaceView.paramsFromName("Qwen2.5-1.5B-Instruct")!!, 0.0)
        assertEquals(3.0, WorkspaceView.paramsFromName("Llama 3.2 3B")!!, 0.0)
        assertNull(WorkspaceView.paramsFromName("Gemma")); assertNull(WorkspaceView.paramsFromName(null))
        assertEquals(false, WorkflowCore.modelOk(cat, "coding", WorkspaceView.paramsFromName("1B")))
        assertEquals(true, WorkflowCore.modelOk(cat, "learning", WorkspaceView.paramsFromName("1B")))
    }

    @Test fun buttons() {
        assertEquals(listOf("start", "cancel", "delete"), WorkspaceView.buttons("planned", false))
        assertEquals(listOf("pause", "cancel"), WorkspaceView.buttons("running", true))
        assertEquals(listOf("resume", "cancel", "delete"), WorkspaceView.buttons("paused", false))
        assertEquals(listOf("resume", "cancel", "delete"), WorkspaceView.buttons("failed", false))
        assertEquals(listOf("cancel", "delete"), WorkspaceView.buttons("waiting_approval", false))
        assertEquals(listOf("delete"), WorkspaceView.buttons("completed", false))
        assertFalse(WorkspaceView.buttons("running", true).contains("delete"))
    }

    @Test fun historyMergesNewestFirstAndKeepsActiveOut() {
        val list = listOf(wf("a", "running"), wf("c", "completed", "partial", finished = 50), wf("d", "cancelled", finished = 40), wf("e", "failed", updated = 45))
        val rows = WorkspaceView.history(list, listOf(WorkspaceView.Row("task", "t", "Summary", "completed", 48)),
            listOf(WorkspaceView.Row("agent_run", "r", "Project X", "done", 47)), listOf(WorkspaceView.Row("action", "x", "Add a goal", "done", 60)))
        assertEquals(listOf("x", "c", "t", "r", "e", "d"), rows.map { it.id })
        assertEquals("partial", rows[1].status)
        assertTrue(WorkspaceView.statusWords("partial").contains("skipped"))
        assertEquals("Waiting for your answer", WorkspaceView.statusWords("waiting_approval"))
        assertTrue(cat.never.all { WorkspaceView.NEVER_WORDS.containsKey(it) })
    }

    @Test fun readingHelpers() {                                   // 9.7 dev.4
        val doc = "Intro. " + "x".repeat(300) + " The RAG pipeline chunks documents."
        val ex = WorkspaceView.around(doc, "how does rag chunk")
        assertTrue(ex.startsWith("… ") && ex.contains("The RAG pipeline") && ex.length < doc.length)
        assertEquals("short text", WorkspaceView.around("short text", "nothing matches"))
        assertTrue(WorkspaceView.readOff("Your documents").contains("\"Your documents\"") && WorkspaceView.readOff("x").contains("stays on this phone"))
        val ws = src("ui/WorkspaceState.kt")
        for (cell in listOf("assistant.documents.local", "assistant.memories.local", "search.semantic.local", "assistant.records.local"))
            assertTrue(cell, ws.contains("\"$cell\""))                                                   // every read behind its permission
        assertFalse(ws.contains("isn't available on this phone yet.\")\n\n        override suspend fun web"))   // reads are wired now
    }

    @Test fun approvedItemsBecomeAbhiActions() {                    // 9.7 dev.4
        assertEquals("calendar.add" to mapOf("title" to "Exam", "date" to "2099-01-05", "start_min" to 570, "minutes" to 120),
            WorkspaceView.actionFor("event", mapOf("title" to "Exam", "date" to "2099-01-05", "start" to "09:30", "minutes" to 120)))
        assertEquals(null, WorkspaceView.actionFor("event", mapOf("title" to "Holiday", "date" to "2099-01-06", "start" to null, "minutes" to null))!!.second["start_min"])
        assertEquals("task.create", WorkspaceView.actionFor("task", mapOf("title" to "Buy milk", "due" to null))!!.first)
        assertEquals("goal.create", WorkspaceView.actionFor("goal", mapOf("title" to "RAG", "target_date" to "2099-01-31"))!!.first)
        assertNull(WorkspaceView.actionFor("note", mapOf("title" to "n", "text" to "t")))
        val store = src("agent/ActionsStore.kt")
        val run = store.substringAfter("fun runForAgent(").substringBefore("fun decline(")
        assertFalse(run.contains("enabled()"))                                       // owner: the workflow yes is the permission
        assertTrue(run.contains("append(action, \"done\", ref)"))                     // logged with Undo like any action
    }

    @Test fun chatOffersAWorkflowAndNeverStartsOne() {               // 9.7 dev.4
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.indexOf("proposeAction(text)) return") < vm.indexOf("offerWorkflow(text)) return"))   // actions first, as before
        val accept = vm.substringAfter("fun acceptAgentOffer()").substringBefore("\n")
        assertTrue(accept.contains("workspace.plan(") && !accept.contains("start("))                            // planned, never started
        assertTrue(vm.substringAfter("fun declineAgentOffer()").substringBefore("\n").contains("send(t, skipActions = true)"))
        assertTrue(src("ui/V3Screens.kt").contains("AgentOfferDialog(vm)"))
        assertEquals("research", WorkflowCore.workflowOffer(cat, "Ask the research agent to compare local LLMs", "android")!!.agent)
        assertNull(WorkflowCore.workflowOffer(cat, "How do agents work?", "android"))
    }

    @Test fun searchByMeaningWhenInstalledElseWords() {              // 9.7 dev.5
        assertEquals("(Found by meaning, on this phone.)\n- a: b", WorkspaceView.byMeaning("- a: b"))
        assertTrue(WorkspaceView.byWords("x").startsWith("(Found by matching words.)"))
        val rank = src("ui/WorkspaceState.kt").substringAfter("private fun rank(").substringBefore("/** 9.7 dev.3")
        assertTrue(rank.contains("if (!g.consent.allows(\"search.semantic.local\")) return words()"))   // permission first
        assertTrue(rank.contains("g.embedder() ?: return words()"))                                    // never downloads: installed model only
        assertTrue(rank.contains(".getOrElse") && rank.contains("words()"))                            // any failure: word matching
    }

    @Test fun wiring() {
        assertTrue(AppViewModel.Route.entries.any { it.name == "AGENTS" })
        assertTrue(src("ui/MainActivity.kt").contains("AppViewModel.Route.AGENTS -> AgentsScreen(vm)"))
        assertTrue(src("ui/V3Screens.kt").contains("vm.go(AppViewModel.Route.AGENTS)"))
        assertTrue(src("ui/Aurora.kt").contains("route = AppViewModel.Route.AGENTS"))
        val screen = src("ui/WorkspaceScreens.kt")
        assertTrue(screen.contains("Cancel this workflow?") && screen.contains("Delete this workflow?"))   // both ask first
        assertTrue(screen.contains("vm.agent.resumeWaiting()"))                                          // the project agent's approval, in the same inbox
        assertFalse(screen.contains("Dispatchers") || screen.contains("HttpURLConnection"))               // no I/O of its own
    }
}
