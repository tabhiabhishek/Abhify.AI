package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.agent.WorkflowEngine
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.util.concurrent.Executors

/** 9.7 dev.2: the phone's Agent Workspace engine with a scripted model and fake data (no real AI, no network). */
class WorkflowEngine97Test {
    private val cat = WorkflowCore.parseCatalog(File("src/main/assets/agents.json").readText())

    private class FakeHost : WorkflowEngine.Host {
        var plan: String? = null; var delayMs = 5L; var failOn: String? = null; var privateWords = false
        var items: String? = null; val created = mutableListOf<Pair<String, List<Map<String, Any?>>>>()
        val prompts = mutableListOf<Pair<String, String>>(); val searched = mutableListOf<String>(); val saved = mutableListOf<Pair<String, String>>()
        override suspend fun model(system: String, user: String): String {
            prompts += system to user; delay(delayMs)
            if (system == WorkflowCore.PLAN_SYSTEM) return plan ?: "Sorry, no plan."
            if (system == WorkflowCore.PREPARE_SYSTEM) return items ?: "I can't list anything."
            val step = user.lines().first { it.startsWith("THIS STEP: ") }.removePrefix("THIS STEP: ")
            if (failOn != null && step.startsWith(failOn!!)) error("model crashed")
            return "result for: $step"
        }
        override suspend fun read(type: String, query: String): String = throw WorkflowEngine.Refused("not on this phone yet")
        override suspend fun web(query: String): Pair<String, Boolean> { searched += query; return "<<<NEWS\n[1] Small models on phones\n>>>" to true }
        override suspend fun saveReport(title: String, body: String): String { saved += title to body; return "Saved to Knowledge." }
        override fun wordsArePrivate(query: String) = privateWords
        override suspend fun create(kind: String, items: List<Map<String, Any?>>): String { created += kind to items; return "Done: ${items.size}" }
    }

    private fun test(catalog: WorkflowCore.Catalog = cat, body: suspend (WorkflowEngine, FakeHost, File) -> Unit) {
        val exec = Executors.newSingleThreadExecutor(); val single = exec.asCoroutineDispatcher()
        val dir = Files.createTempDirectory("wf97").toFile(); val f = File(dir, "workflows.json")
        val scope = CoroutineScope(SupervisorJob() + single)
        try {
            runBlocking(single) {
                val host = FakeHost()
                body(WorkflowEngine(catalog, WorkflowEngine.Store(f), host, scope, io = single), host, f)
            }
        } finally { scope.cancel(); exec.shutdownNow(); dir.deleteRecursively() }
    }

    private suspend fun WorkflowEngine.waitFor(id: String, vararg st: String = arrayOf("completed", "failed", "cancelled", "waiting_approval", "paused")): WorkflowEngine.Workflow {
        repeat(400) { val w = get(id)!!; if (w.status in st && !isRunning(id)) return w; delay(10) }
        error("still ${get(id)?.status}")
    }

    @Test fun aValidAiPlanIsUsedAndNothingRunsBeforeStart() = test { e, h, _ ->
        h.plan = """{"steps": [{"id": "r", "type": "read_source", "title": "Read the code"}, {"id": "x", "type": "explain_code", "after": ["r"]}]}"""
        val w = e.create("explain this python function", sourceText = "def f(x): return x")
        assertEquals("coding", w.agent); assertEquals("ai", w.planSource); assertEquals("planned", w.status); assertNull(w.note)
        assertEquals(1, h.prompts.size)
        h.plan = """{"steps": [{"id": "x", "type": "run_code"}]}"""
        val t = e.create("review this python function", sourceText = "x")
        assertEquals("template", t.planSource); assertTrue(t.note!!.contains("NEVER:run_code"))
        assertEquals(listOf("read_source", "review_code", "write_code"), t.steps.map { it.type })
        assertTrue(runCatching { e.create("tell me a joke") }.exceptionOrNull()!!.message!!.contains("No agent matches"))
        assertTrue(runCatching { e.create("summarise my contract pdf", "documents") }.isSuccess)          // Documents runs on the phone
    }

    @Test fun aWorkflowRunsToAnHonestReport() = test { e, h, f ->
        val w = e.create("review this python function", sourceText = "def add(a, b): return a - b", useAiPlan = false)
        e.start(w.id)
        val done = e.waitFor(w.id)
        assertEquals("completed", done.status); assertEquals("result for: Write the improved version", done.report)
        val review = h.prompts.first { it.second.contains("THIS STEP: Review it") }
        assertEquals(WorkflowCore.STEP_SYSTEM, review.first)
        assertTrue(review.second.contains("<<<Read the code\ndef add(a, b): return a - b\n>>>"))
        assertTrue(h.searched.isEmpty() && done.sent.isEmpty())
        val reread = WorkflowEngine.Store(f).load().single()                                    // saved after every step
        assertEquals("completed", reread.status); assertEquals(done.report, reread.report)
    }

    @Test fun aFailedStepIsNeverReportedCompleteAndRetryContinues() = test { e, h, _ ->
        h.failOn = "Review it"
        val w = e.create("review this python function", sourceText = "x = 1", useAiPlan = false)
        e.start(w.id)
        var r = e.waitFor(w.id)
        assertEquals("failed", r.status); assertEquals("failed", r.outcome); assertEquals("model crashed", r.steps[1].error); assertNull(r.report)
        h.failOn = null
        e.start(w.id); r = e.waitFor(w.id)
        assertEquals("completed", r.status)
        e.retry(w.id, "v"); r = e.waitFor(w.id)
        assertEquals("completed", r.status); assertEquals(3, h.prompts.count { it.second.contains("THIS STEP: Review it") })
    }

    @Test fun researchAsksWithTheExactWordsAndSayingNoSendsNothing() = test { e, h, _ ->
        val w = e.create("Research local LLMs for my phone", useAiPlan = false)
        val s = w.steps.first { it.type == "web_search" }
        assertEquals("Research local LLMs for my phone", s.query); assertTrue(s.approvalText!!.contains("Only these words leave this phone"))
        e.start(w.id)
        var r = e.waitFor(w.id)
        assertEquals("waiting_approval", r.status); assertEquals("s", r.waitingFor); assertTrue(h.searched.isEmpty())
        assertTrue(runCatching { e.approve(w.id, "q", true) }.isFailure)
        e.approve(w.id, "s", true); r = e.waitFor(w.id)
        assertEquals("completed", r.status); assertEquals(listOf(s.query), h.searched); assertEquals(listOf(s.query), r.sent)
        val no = e.create("Research local LLMs for my phone", useAiPlan = false)
        e.start(no.id); e.waitFor(no.id); e.approve(no.id, "s", false); r = e.waitFor(no.id)
        assertEquals("skipped", r.steps.first { it.id == "s" }.status); assertEquals(1, h.searched.size); assertTrue(r.sent.isEmpty())
        h.privateWords = true
        val p = e.create("Research jobs for me", "research", useAiPlan = false)
        e.start(p.id); e.waitFor(p.id); e.approve(p.id, "s", true); r = e.waitFor(p.id)
        assertTrue(r.steps.first { it.id == "s" }.error!!.contains("look personal")); assertEquals(1, h.searched.size)
    }

    @Test fun aStepNoAgentMayDoIsRefusedNeverOfferedForApproval() = test { e, h, _ ->
        val w = e.create("review this python function", sourceText = "x", useAiPlan = false)
        w.steps[1].type = "run_code"; w.steps[2].type = "web_search"; w.steps[2].approval = "approved"     // as if the file were edited
        e.start(w.id)
        val r = e.waitFor(w.id)
        assertEquals("No agent may do this.", r.steps[1].error); assertEquals("skipped", r.steps[2].status)
        assertFalse(r.audit.any { it.event == "waiting_approval" }); assertTrue(h.searched.isEmpty())
    }

    @Test fun savingAsksFirst() = test { e, h, _ ->
        h.plan = """{"steps": [{"id": "r", "type": "read_source"}, {"id": "w", "type": "write_code", "after": ["r"]}, {"id": "k", "type": "save_report", "after": ["w"]}]}"""
        val w = e.create("write a python script to rename files", sourceText = "rename *.txt")
        e.start(w.id)
        assertEquals("waiting_approval", e.waitFor(w.id).status); assertTrue(h.saved.isEmpty())
        e.approve(w.id, "k", true)
        val r = e.waitFor(w.id)
        assertEquals("completed", r.status); assertEquals(1, h.saved.size)
        assertTrue(h.saved[0].second.startsWith("result for: Write code (as text)") && h.saved[0].second.contains("Nothing was sent online."))
    }

    @Test fun pauseResumeAndCancel() = test { e, h, _ ->
        h.delayMs = 300
        val w = e.create("review this python function", sourceText = "x", useAiPlan = false)
        e.start(w.id); delay(100); e.pause(w.id)
        var r = e.waitFor(w.id, "paused")
        assertTrue(r.steps.any { it.status == "pending" })
        h.delayMs = 5; e.start(w.id); assertEquals("completed", e.waitFor(w.id).status)
        h.delayMs = 2000
        val c = e.create("review this python function", sourceText = "x", useAiPlan = false)
        e.start(c.id); delay(100)
        r = e.cancel(c.id)
        assertEquals("cancelled", r.status); assertTrue(r.steps.any { it.status == "cancelled" })
        assertTrue(runCatching { e.start(c.id) }.isFailure)
        assertTrue(runCatching { e.delete(c.id) }.getOrThrow())
    }

    @Test fun aStepOverItsTimeLimitFailsAndWaitingTimeDoesNotCount() = test(cat.copy(limits = cat.limits.copy(stepTimeoutS = 1))) { e, h, _ ->
        h.delayMs = 1500
        val w = e.create("review this python function", sourceText = "x", useAiPlan = false)
        e.start(w.id)
        val r = e.waitFor(w.id)
        assertEquals("failed", r.status); assertTrue(r.steps[1].error!!.contains("took longer than"))
        h.delayMs = 5
        val old = e.create("review this python function", sourceText = "x", useAiPlan = false)
        val sat = e.get(old.id)!!; sat.activeMs = 1_801_000
        e.start(old.id)
        assertEquals("The workflow ran out of time (30 minutes).", e.waitFor(old.id).steps[0].error)
    }

    @Test fun careerAsksLearningOnceWithOnlyItsOwnText() = test { e, h, _ ->
        h.plan = """{"steps": [{"id": "j", "type": "read_source"}, {"id": "g", "type": "skill_gap", "after": ["j"]},
            {"id": "d", "type": "delegate", "title": "Ask Learning", "after": ["g"], "args": {"agent": "learning"}}]}"""
        val w = e.create("compare this job description with my skills", sourceText = "Wanted: RAG, MCP")
        e.start(w.id)
        val r = e.waitFor(w.id)
        val d = r.steps.first { it.id == "d" }
        assertEquals("completed", r.status); assertTrue(d.result!!.startsWith("From the Learning agent:\nresult for: "))
        assertEquals(1, r.delegations); assertEquals(1, r.seen.size); assertTrue(r.audit.any { it.event == "delegated" })
        val child = h.prompts.filter { it.second.startsWith("TASK: result for: Find skill gaps") }
        assertTrue(child.isNotEmpty() && child.none { it.second.substringBefore("INPUTS").contains("Wanted: RAG") })
        val again = e.create("compare this job description with my skills", sourceText = "x")
        e.get(again.id)!!.delegations = 3
        e.start(again.id)
        assertEquals("The limit of agents asked for help was reached.", e.waitFor(again.id).steps.first { it.type == "delegate" }.error)
    }

    @Test fun aRunningWorkflowIsPausedAfterARestartAndADamagedFileIsKept() = test { e, h, f ->
        val w = e.create("review this python function", sourceText = "x = 1", useAiPlan = false)
        val stored = WorkflowEngine.Store(f)
        val list = stored.load(); list[0].status = "running"; list[0].steps[0].status = "done"; list[0].steps[0].result = "x = 1"; list[0].steps[1].status = "running"
        stored.save(list)
        val dispatcher = Executors.newSingleThreadExecutor().asCoroutineDispatcher()
        val scope = CoroutineScope(SupervisorJob() + dispatcher)
        try {
            val e2 = WorkflowEngine(cat, stored, h, scope)
            val r = e2.get(w.id)!!
            assertEquals("paused", r.status); assertTrue(r.note!!.contains("the app was closed")); assertEquals("pending", r.steps[1].status)
        } finally { scope.cancel(); dispatcher.close() }
        f.writeText("{broken")
        assertTrue(stored.load().isEmpty()); assertFalse(f.exists())
        assertEquals(listOf("{broken"), f.parentFile.listFiles()!!.filter { it.name.startsWith("workflows.damaged-") }.map { it.readText() })
    }

    @Test fun thePhoneUsesTheFirewallAndTheModelThroughAiTask() {
        val s = File("src/main/java/ai/abhify/android/ui/WorkspaceState.kt").readText()
        assertTrue(s.contains("vm.aiTask(\"Agent step\", system, user, sensitive = null"))
        assertTrue(s.contains("ai.abhify.android.privacy.PrivacyFirewall.Item(\"public_live\", query)"))
        assertTrue(s.contains("setOf(ai.abhify.android.intel.Realtime.Category.NEWS)"))
        assertFalse(s.contains("GuardedHttp") || s.contains("HttpURLConnection"))                       // no network of its own
        assertTrue(File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText().contains("val workspace by lazy { WorkspaceState(this) }"))
    }

    // ---------------------------------------------------------------- 9.7 dev.4: creating things (owner: exact list first)
    @Test fun creatingShowsTheExactListFirstAndCreatesOnlyThat() = test { e, h, f ->
        h.plan = """{"steps": [{"id": "p", "type": "plan_day"}, {"id": "t", "type": "create_task", "after": ["p"]}, {"id": "g", "type": "create_goal"}]}"""
        h.items = """{"items": [{"title": "Buy milk", "due": "2099-01-02"}, {"title": "Old", "due": "2000-01-01"}]}"""
        val w = e.create("plan my week with to-dos", "productivity")
        e.start(w.id)
        var r = e.waitFor(w.id)
        val t = r.steps[1]
        assertEquals("waiting_approval", r.status); assertEquals("t", r.waitingFor); assertTrue(h.created.isEmpty())
        assertEquals("Add 1 to-do:\n- \"Buy milk\" (due 2099-01-02)\nNothing else is created.\n(1 unusable items were left out.)", t.approvalText)
        assertTrue(f.readText().contains("Buy milk"))                                                    // the drafted list is saved (resumes after a restart)
        val reloaded = WorkflowEngine.Store(f).load().first { it.id == w.id }.steps[1]
        assertEquals(t.items, reloaded.items); assertEquals(t.approvalText, reloaded.approvalText)
        e.approve(w.id, "t", true)
        r = e.waitFor(w.id)
        assertEquals("task", h.created[0].first); assertEquals(listOf("Buy milk"), h.created[0].second.map { it["title"] })
        assertEquals("waiting_approval", r.status); assertEquals("g", r.waitingFor)                    // the next list is asked on its own
        e.approve(w.id, "g", false)
        r = e.waitFor(w.id)
        assertEquals(1, h.created.size); assertEquals("skipped", r.steps[2].status)
        h.items = """{"items": [{"title": "Buy bread"}]}"""
        e.retry(w.id, "t")
        r = e.waitFor(w.id)
        assertTrue(r.steps[1].approvalText!!.contains("Buy bread") && !r.steps[1].approvalText!!.contains("milk"))
    }

    @Test fun nothingDraftedIsSkippedAndNeverAsked() = test { e, h, _ ->
        h.plan = """{"steps": [{"id": "g", "type": "create_goal"}]}"""
        h.items = null
        val w = e.create("set goals", "productivity")
        e.start(w.id)
        val r = e.waitFor(w.id)
        assertEquals("skipped", r.steps[0].status); assertTrue(r.steps[0].error!!.contains("couldn't be read"))
        assertFalse(r.audit.any { it.event == "waiting_approval" }); assertTrue(h.created.isEmpty())
    }
}
