package ai.abhify.android

import ai.abhify.android.agent.AgentTools
import ai.abhify.android.agent.PendingRun
import ai.abhify.android.agent.ProjectReview
import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.task.TaskStore
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** 9.7 dev.1: shared workflow rules (against backend/tests/data/workflow_cases.json), the catalogue asset, and the fixes C1, C2, C3, C5. */
class Workflow97Test {
    private val root: File = run {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/workflow_cases.json").isFile) d = d.parentFile
        d!!
    }
    private val cat = WorkflowCore.parseCatalog(File("src/main/assets/agents.json").readText())
    @Suppress("UNCHECKED_CAST")
    private val cases = WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/workflow_cases.json").readText())) as Map<String, List<Map<String, Any?>>>
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    private fun stepMap(s: WorkflowCore.Step) = mapOf("id" to s.id, "type" to s.type, "title" to s.title, "args" to s.args, "after" to s.after)
    private fun checkMap(r: WorkflowCore.PlanCheck) = mapOf("ok" to r.ok, "errors" to r.errors, "steps" to r.steps.map(::stepMap))
    private fun planMap(r: WorkflowCore.Plan) = mapOf("source" to r.source, "steps" to r.steps.map(::stepMap), "errors" to r.errors)
    private fun num(v: Any?): Double? = (v as? Number)?.toDouble()

    @Test fun theAssetIsTheSameFileAsTheOtherPlatforms() {
        assertTrue(File("src/main/assets/agents.json").readBytes().contentEquals(File(root, "backend/agents.json").readBytes()))
    }

    @Test fun plansMatchTheSharedCases() {
        for (c in cases.getValue("plans")) assertEquals(c.toString(), c["result"], checkMap(WorkflowCore.checkPlan(cat, c["agent"] as String, c["steps"], c["platform"] as String)))
        for (c in cases.getValue("templates")) assertEquals(c.toString(), c["result"], planMap(WorkflowCore.planOrTemplate(cat, c["agent"] as String, null, c["platform"] as String)))
        for (c in cases.getValue("fallback")) assertEquals(c.toString(), c["result"], planMap(WorkflowCore.planOrTemplate(cat, c["agent"] as String, c["steps"], c["platform"] as String)))
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun everythingElseMatchesTheSharedCases() {
        for (c in cases.getValue("risks")) {
            assertEquals(c["risk"], WorkflowCore.risk(cat, c["type"] as String)); assertEquals(c["approval"], WorkflowCore.needsApproval(cat, c["type"] as String))
        }
        for (c in cases.getValue("moves")) assertEquals(c.toString(), c["ok"], WorkflowCore.canMove(c["from"] as String, c["to"] as String))
        for (c in cases.getValue("parse")) assertEquals(c.toString(), c["steps"], WorkflowCore.parsePlan(c["text"] as String))
        for (c in cases.getValue("choose")) assertEquals(c.toString(), c["agent"], WorkflowCore.chooseAgent(cat, c["text"] as String, c["platform"] as String))
        for (c in cases.getValue("delegate")) assertEquals(c.toString(), c["result"],
            WorkflowCore.delegateCheck(cat, c["chain"] as List<String>, c["target"] as String, c["key"] as String, c["seen"] as List<String>, (c["used"] as Number).toInt()))
        for (c in cases.getValue("budget")) assertEquals(c.toString(), c["result"],
            WorkflowCore.budgetCheck(cat, num(c["started"])!!, num(c["step_started"]), (c["steps_run"] as Number).toInt(), num(c["now"])!!))
        for (c in cases.getValue("outcome")) {
            val steps = (c["steps"] as List<Map<String, Any?>>)
            assertEquals(c["resume"], WorkflowCore.resumePoint(steps.map { it["id"] as String to it["status"] as String }))
            assertEquals(c["outcome"], WorkflowCore.outcome(steps.map { it["status"] as String }))
            assertEquals(c["counts"], WorkflowCore.counts(steps.map { it["status"] as String }))
        }
        for (c in cases.getValue("model")) assertEquals(c.toString(), c["ok"], WorkflowCore.modelOk(cat, c["agent"] as String, num(c["params_b"])))
        for (c in cases.getValue("plan_prompts")) {
            val p = WorkflowCore.planPrompt(cat, c["agent"] as String, c["request"] as String, c["platform"] as String)
            assertEquals(c.toString(), c["prompt"], mapOf("system" to p.system, "user" to p.user))
        }
        for (c in cases.getValue("step_prompts")) {
            val st = c["step"] as Map<String, Any?>
            val step = WorkflowCore.Step(st["id"] as String, st["type"] as String, st["title"] as String, (st["args"] as Map<String, String>), emptyList())
            val p = WorkflowCore.stepPrompt(cat, c["request"] as String, step, (c["inputs"] as List<List<String>>).map { it[0] to it[1] }, (c["max_chars"] as Number).toInt())
            assertEquals(c["request"].toString(), c["prompt"], mapOf("system" to p.system, "user" to p.user))
        }
        // 9.7 dev.4: reading steps
        for (c in cases.getValue("words")) assertEquals(c.toString(), c["words"], WorkflowCore.queryWords(c["text"] as String))
        for (c in cases.getValue("rank")) {
            val items = (c["items"] as List<Map<String, Any?>>).map { WorkflowCore.Item(it["title"] as String, it["text"] as String) }
            assertEquals(c["query"].toString(), c["found"], WorkflowCore.foundText(WorkflowCore.rankItems(c["query"] as String, items, (c["k"] as Number).toInt())))
        }
        for (c in cases.getValue("records")) assertEquals(c["type"].toString(), c["text"], WorkflowCore.recordsText(c["sections"] as List<Map<String, Any?>>, c["type"] as String))
        for (c in cases.getValue("career")) assertEquals(c["text"].toString(), c["text"], WorkflowCore.careerText(c["skills"] as Map<String, Any?>?))
        for (c in cases.getValue("items")) {
            val r = WorkflowCore.parseItems(c["type"] as String, c["text"] as String, c["today"] as String)
            val want = c["result"] as Map<String, Any?>
            val norm = { l: List<Map<String, Any?>> -> l.map { m -> m.mapValues { (_, v) -> if (v is Number) v.toInt() else v } } }
            assertEquals(c["text"].toString(), norm(want["items"] as List<Map<String, Any?>>), norm(r.items))
            assertEquals(c["text"].toString(), (want["dropped"] as Number).toInt(), r.dropped)
            assertEquals(c["text"].toString(), want["unreadable"], r.unreadable)
            assertEquals(c["text"].toString(), c["approval"], if (r.items.isEmpty()) null else WorkflowCore.itemsText(c["type"] as String, r.items))
        }
        for (c in cases.getValue("offers")) {
            val o = WorkflowCore.workflowOffer(cat, c["text"] as String, c["platform"] as String)
            assertEquals(c["text"].toString(), c["offer"], o?.let { mapOf("agent" to it.agent, "request" to it.request) })
        }
        for (c in cases.getValue("available")) assertEquals(c.toString(), c["ok"], WorkflowCore.createAvailable(c["type"] as String, c["platform"] as String))
        for (c in cases.getValue("prepare_prompts")) {
            val st = c["step"] as Map<String, Any?>
            val step = WorkflowCore.Step(st["id"] as String, st["type"] as String, st["title"] as String, (st["args"] as Map<String, String>), emptyList())
            val p = WorkflowCore.preparePrompt(cat, c["request"] as String, step, (c["inputs"] as List<List<String>>).map { it[0] to it[1] }, (c["max_chars"] as Number).toInt(), c["today"] as String)
            assertEquals(c["request"].toString(), c["prompt"], mapOf("system" to p.system, "user" to p.user))
        }
    }

    @Test fun noAgentCanDoWhatNoAgentMayDo() {
        for (a in cat.agents) assertTrue(a.id, a.steps.none { it in cat.never })
        assertEquals(listOf("research"), cat.agents.filter { it.online != "never" }.map { it.id })
        assertTrue(cat.never.containsAll(listOf("delete_data", "change_settings", "send_message", "upload_personal", "spend_money", "run_code")))
    }

    // ---------------------------------------------------------------- C1 + C3: the task history file
    @Test fun aDamagedTasksFileIsKeptNotOverwritten() {
        val dir = Files.createTempDirectory("tasks97").toFile()
        val f = File(dir, "tasks.json"); val store = TaskStore(f)
        assertTrue(store.load().isEmpty()); assertTrue(dir.listFiles()!!.isEmpty())              // no file: nothing moved
        f.writeText("{not json")
        assertTrue(store.load().isEmpty())
        assertFalse(f.exists())                                                                  // moved aside, so the next save can't overwrite it
        val kept = dir.listFiles()!!.filter { it.name.startsWith("tasks.damaged-") }
        assertEquals(1, kept.size); assertEquals("{not json", kept[0].readText())
        store.save(emptyList()); assertEquals("{not json", kept[0].readText())
        dir.deleteRecursively()
    }

    @Test fun historyKeeps200AndSaysWhenFull() {
        assertEquals(200, TaskStore.MAX_TASKS)
        assertTrue(src("task/TaskRunner.kt").contains("tasks.takeLast(MAX_TASKS)"))
        assertTrue(src("ui/TaskScreens.kt").contains("if (ts.tasks.size >= ai.abhify.android.task.TaskStore.MAX_TASKS)"))
    }

    // ---------------------------------------------------------------- C2: no question whose "Online" answer can't happen
    @Test fun aTaskThatStaysOnThePhoneIsNotAskedAbout() {
        // a task's input is the user's own material: the firewall never approves it for online use, whatever the text says
        val d = ai.abhify.android.privacy.PrivacyFirewall.decide(listOf(ai.abhify.android.privacy.PrivacyFirewall.Item("system_generic", "Summarise."),
            ai.abhify.android.privacy.PrivacyFirewall.Item("document", "The sky is blue.")))
        assertFalse(d.allowed)
        val ai = src("ui/AppViewModel.kt").substringAfter("fun aiTask(").substringBefore("private data class Quad")
        assertTrue(ai.contains("if (keptLocal != null) { ai.abhify.android.privacy.PrivacyFirewall.record(\"(not sent)\", keptLocal); start(true) }"))
        assertTrue(ai.indexOf("if (keptLocal != null)") < ai.indexOf("consent.value = Consent("))          // decided before any question
    }

    // ---------------------------------------------------------------- C5: a run waiting for approval survives the app closing
    private fun snap(savedAt: Long, proposals: List<ProjectReview.Proposal> = listOf(ProjectReview.Proposal("Write tests", "next: write tests", true, null, "status"))) =
        PendingRun.Snapshot("run1", 1000, 7, "REVIEW", "Abhify", listOf(PendingRun.StepSnap("Read the project", "project.read", "done", "")),
            proposals, listOf(PendingRun.ItemSnap("Doc", "shares: rag", "link", 42, null, null), PendingRun.ItemSnap("Task", "due", "priority", 3, "HIGH", false)),
            listOf(0), listOf(AgentTools.Step("project.read", "done", "", 1001)), savedAt)

    @Test fun aWaitingRunIsSavedAndReadBack() {
        val now = 10_000_000L
        val s = snap(now - 1000)
        assertEquals(s, PendingRun.fromJson(JSONObject(PendingRun.toJson(s).toString()), now))
        assertNull(PendingRun.fromJson(PendingRun.toJson(snap(now - PendingRun.MAX_AGE_MS - 1)), now))       // too old
        assertNull(PendingRun.fromJson(PendingRun.toJson(s).put("schema", 2), now))                         // another schema
        assertNull(PendingRun.fromJson(PendingRun.toJson(snap(now, emptyList()).copy(items = emptyList())), now))   // nothing to approve
        val dir = Files.createTempDirectory("pending97").toFile(); val f = File(dir, "agent_pending.json")
        val store = PendingRun.Store(f)
        assertNull(store.load()); store.save(snap(System.currentTimeMillis())); assertEquals("run1", store.load()?.runId)
        f.writeText("{broken"); assertNull(store.load()); assertFalse(f.exists())
        dir.deleteRecursively()
    }

    @Test fun approvingClearsTheSavedCopyFirstAndProjectsOfferIt() {
        val a = src("ui/AgentState.kt")
        assertTrue(a.contains("phase.value = Phase.RUNNING; approvalStarted()"))
        assertEquals(2, Regex("phase\\.value = Phase\\.RUNNING; approvalStarted\\(\\)").findAll(a).count())       // both approve paths
        assertEquals(3, Regex("Phase\\.AWAITING_APPROVAL; savePending\\(\\)|Phase\\.AWAITING_APPROVAL; savePending\\(\\) \\}").findAll(a).count())
        assertTrue(a.contains("private fun finish(p: Phase, msg: String) { phase.value = p; report.value = msg; save(msg); pendingStore.clear(); waiting.value = null }"))
        val p = src("ui/ProjectScreens.kt")
        assertTrue(p.contains("OutlinedButton(vm.agent::resumeWaiting) { Text(\"Open it\") }") && p.contains("TextButton(vm.agent::discardWaiting) { Text(\"Discard\") }"))
        assertTrue(p.contains("val idle = !vm.agent.open && vm.agent.waiting.value == null"))
    }
}
