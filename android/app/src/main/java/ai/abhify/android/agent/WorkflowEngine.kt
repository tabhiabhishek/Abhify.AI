package ai.abhify.android.agent

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

/**
 * 9.7 dev.2 Agent Workspace on the phone: runs an agent's plan step by step, with the same rules as Windows
 * (backend/workflow_runner.py) and the shared [WorkflowCore].
 *
 * - A request is matched to an agent (or chosen); the phone's model writes a short plan that must pass
 *   [WorkflowCore.checkPlan], otherwise the agent's own template is used. Nothing runs until Start.
 * - Every step goes through [gate] (the AgentGate): risk from the read-only catalogue, approval when the catalogue says
 *   so, the Privacy Firewall for online words ([Host.wordsArePrivate]), and a plain refusal for anything no agent may do
 *   (never offered for approval).
 * - One workflow at a time; progress saved after every step (filesDir/workflows.json, atomic, a damaged file is kept
 *   aside). Pause stops after the current step. A workflow running when the app closed is "paused" on the next start
 *   and resumes from its last finished step (D7: no background service).
 * - Time limits count running time only (waiting for you doesn't). A helping agent (depth 1, at most 3) gets only the
 *   asking step's own text and can't ask for approval. The outcome is never "completed" when a step failed.
 */
class WorkflowEngine(
    private val cat: WorkflowCore.Catalog,
    private val store: Store,
    private val host: Host,
    private val scope: CoroutineScope,
    private val io: CoroutineDispatcher = Dispatchers.IO,
    private val clock: () -> Long = System::currentTimeMillis,
    private val onChange: (List<Workflow>) -> Unit = {},
) {
    companion object {
        const val PLATFORM = "android"
        const val MAX_WORKFLOWS = 200
        const val INPUT_CHARS = 2400              // what fits the phone model with its answer (as AI tasks)
        const val SOURCE_CHARS = 20_000
        const val RESULT_CHARS = 20_000
    }

    /** What the phone provides: its model, its data (with the existing consent checks), news search and saving. */
    interface Host {
        suspend fun model(system: String, user: String): String
        /** read_source is handled here; other read types: the matching text, or throw [Refused]. */
        suspend fun read(type: String, query: String): String
        /** The approved words only; returns (text, whether anything left the phone). */
        suspend fun web(query: String): Pair<String, Boolean>
        suspend fun saveReport(title: String, body: String): String
        fun wordsArePrivate(query: String): Boolean
        /** 9.7 dev.4: creates exactly the approved items; returns what was done (each item said). */
        suspend fun create(kind: String, items: List<Map<String, Any?>>): String = throw Refused("Creating things isn't available here.")
    }

    class Refused(message: String) : Exception(message)

    class Step(val id: String, var type: String, val title: String, val args: Map<String, String>, val after: List<String>,
               var status: String = "pending", var result: String? = null, var error: String? = null, val risk: String = "",
               var approval: String? = null, var approvalText: String? = null, val query: String? = null,
               var startedAt: Long? = null, var finishedAt: Long? = null,
               var items: List<Map<String, Any?>>? = null)     // 9.7 dev.4: the drafted list you approve (creating steps)

    data class Event(val at: Long, val event: String, val step: String?, val detail: String)

    class Workflow(val id: String, val agent: String, val title: String, val request: String, val sourceLabel: String, val sourceText: String,
                   var status: String, val planSource: String, val planErrors: List<String>, var note: String?, val steps: MutableList<Step>,
                   val createdAt: Long, var updatedAt: Long, var startedAt: Long? = null, var finishedAt: Long? = null,
                   val chain: List<String>, var delegations: Int = 0, val seen: MutableList<String> = mutableListOf(), var stepsRun: Int = 0,
                   var activeMs: Long = 0, val sent: MutableList<String> = mutableListOf(), var report: String? = null, var outcome: String? = null,
                   var waitingFor: String? = null, val audit: MutableList<Event> = mutableListOf())

    // ------------------------------------------------------------------ storage (JSON file, schema 1; no database change)
    class Store(private val file: File) {
        @Synchronized fun load(): List<Workflow> {
            if (!file.isFile) return emptyList()
            val parsed = runCatching {
                val o = JSONObject(file.readText())
                require(o.optInt("schema") == 1)
                val a = o.getJSONArray("workflows")
                (0 until a.length()).map { fromJson(a.getJSONObject(it)) }
            }
            return parsed.getOrElse {
                file.renameTo(File(file.parentFile, "workflows.damaged-${System.currentTimeMillis()}.json")); emptyList()
            }
        }
        @Synchronized fun save(items: List<Workflow>) {
            file.parentFile?.mkdirs()
            val tmp = File(file.parentFile, file.name + ".tmp")
            tmp.writeText(JSONObject().put("schema", 1).put("workflows", JSONArray(items.takeLast(MAX_WORKFLOWS).map(::toJson))).toString())
            if (!tmp.renameTo(file)) { file.delete(); tmp.renameTo(file) }
        }

        companion object {
            private fun n(v: Any?): Any = v ?: JSONObject.NULL
            private fun JSONObject.s(k: String): String? = if (!has(k) || isNull(k)) null else optString(k)
            private fun JSONObject.l(k: String): Long? = if (!has(k) || isNull(k)) null else optLong(k)
            private fun strs(a: JSONArray?): List<String> = if (a == null) emptyList() else (0 until a.length()).map { a.getString(it) }

            fun toJson(w: Workflow): JSONObject = JSONObject().put("id", w.id).put("agent", w.agent).put("title", w.title).put("request", w.request)
                .put("source_label", w.sourceLabel).put("source_text", w.sourceText).put("status", w.status).put("plan_source", w.planSource)
                .put("plan_errors", JSONArray(w.planErrors)).put("note", n(w.note)).put("created_at", w.createdAt).put("updated_at", w.updatedAt)
                .put("started_at", n(w.startedAt)).put("finished_at", n(w.finishedAt)).put("chain", JSONArray(w.chain)).put("delegations", w.delegations)
                .put("seen", JSONArray(w.seen)).put("steps_run", w.stepsRun).put("active_ms", w.activeMs).put("sent", JSONArray(w.sent))
                .put("report", n(w.report)).put("outcome", n(w.outcome)).put("waiting_for", n(w.waitingFor))
                .put("audit", JSONArray(w.audit.takeLast(200).map { JSONObject().put("at", it.at).put("event", it.event).put("step", n(it.step)).put("detail", it.detail) }))
                .put("steps", JSONArray(w.steps.map { s -> JSONObject().put("id", s.id).put("type", s.type).put("title", s.title)
                    .put("args", JSONObject(s.args)).put("after", JSONArray(s.after)).put("status", s.status).put("result", n(s.result))
                    .put("error", n(s.error)).put("risk", s.risk).put("approval", n(s.approval)).put("approval_text", n(s.approvalText))
                    .put("query", n(s.query)).put("started_at", n(s.startedAt)).put("finished_at", n(s.finishedAt))
                    .put("items", s.items?.let { l -> JSONArray(l.map { m -> JSONObject().apply { m.forEach { (k, v) -> put(k, n(v)) } } }) } ?: JSONObject.NULL) }))

            fun fromJson(o: JSONObject): Workflow {
                val sa = o.getJSONArray("steps")
                val steps = (0 until sa.length()).map { sa.getJSONObject(it) }.map { s ->
                    val args = s.optJSONObject("args")
                    Step(s.getString("id"), s.getString("type"), s.getString("title"),
                        args?.keys()?.asSequence()?.associateWith { args.getString(it) }.orEmpty(), strs(s.optJSONArray("after")),
                        s.getString("status"), s.s("result"), s.s("error"), s.optString("risk"), s.s("approval"), s.s("approval_text"), s.s("query"),
                        s.l("started_at"), s.l("finished_at"),
                        @Suppress("UNCHECKED_CAST") (s.optJSONArray("items")?.let { WorkflowCore.plain(it) as List<Map<String, Any?>> }))
                }.toMutableList()
                val au = o.optJSONArray("audit")
                return Workflow(o.getString("id"), o.getString("agent"), o.getString("title"), o.getString("request"), o.optString("source_label"),
                    o.optString("source_text"), o.getString("status"), o.optString("plan_source"), strs(o.optJSONArray("plan_errors")), o.s("note"),
                    steps, o.getLong("created_at"), o.optLong("updated_at"), o.l("started_at"), o.l("finished_at"), strs(o.optJSONArray("chain")),
                    o.optInt("delegations"), strs(o.optJSONArray("seen")).toMutableList(), o.optInt("steps_run"), o.optLong("active_ms"),
                    strs(o.optJSONArray("sent")).toMutableList(), o.s("report"), o.s("outcome"), o.s("waiting_for"),
                    (0 until (au?.length() ?: 0)).map { au!!.getJSONObject(it) }.map { Event(it.getLong("at"), it.getString("event"), it.s("step"), it.optString("detail")) }.toMutableList())
            }
        }
    }

    // ------------------------------------------------------------------ state
    private val items: MutableList<Workflow> = store.load().onEach { w ->
        if (w.status == "running") {                       // the app closed while it ran: paused, resumable from the last finished step
            w.status = "paused"; w.note = "Paused: the app was closed while this ran. Resume continues from the last finished step."
            w.steps.filter { it.status == "running" }.forEach { it.status = "pending" }
        }
    }.toMutableList()
    private val runLock = Mutex()
    private val saveLock = Mutex()
    private val jobs = mutableMapOf<String, Job>()
    private val pauseAsked = mutableSetOf<String>()

    fun all(): List<Workflow> = items.toList()
    fun get(id: String): Workflow? = items.firstOrNull { it.id == id }
    val full get() = items.size >= MAX_WORKFLOWS
    fun isRunning(id: String) = jobs[id]?.isActive == true

    private suspend fun persist(w: Workflow? = null) {
        w?.updatedAt = clock()
        val snapshot = items.toList()
        onChange(snapshot)
        saveLock.withLock { withContext(io) { store.save(snapshot) } }
    }

    private fun audit(w: Workflow, event: String, step: String? = null, detail: String = "") {
        w.audit += Event(clock(), event, step, detail.take(300)); while (w.audit.size > 200) w.audit.removeAt(0)
    }

    // ------------------------------------------------------------------ planning
    private fun query(s: WorkflowCore.Step, request: String) = (s.args["query"] ?: request).replace(Regex("\\s+"), " ").trim().take(200)

    private fun approvalText(s: WorkflowCore.Step, request: String): String? = when {
        !WorkflowCore.needsApproval(cat, s.type) -> null
        s.type == "web_search" -> "Search online for these words: \"${query(s, request)}\". Only these words leave this phone."
        s.type == "save_report" -> "Save the report to Knowledge on this phone (you can delete it there later)."
        else -> "${cat.stepTypes[s.type]?.label ?: s.type} (asks you first)."
    }

    private fun record(s: WorkflowCore.Step, request: String) = Step(s.id, s.type, s.title, s.args, s.after, risk = WorkflowCore.risk(cat, s.type),
        approvalText = approvalText(s, request), query = if (s.type == "web_search") query(s, request) else null)

    /** Plans a workflow (the AI's plan if it passes the checks, else the agent's template). Throws IllegalArgumentException with a reason. */
    suspend fun create(request: String, agentId: String? = null, sourceText: String = "", sourceLabel: String = "", useAiPlan: Boolean = true): Workflow {
        val req = request.replace(Regex("[ \\t]+"), " ").trim().take(2000)
        require(req.length >= 3) { "Say what the agent should do." }
        val aid = agentId ?: WorkflowCore.chooseAgent(cat, req, PLATFORM)
        val a = aid?.let { WorkflowCore.agent(cat, it) } ?: throw IllegalArgumentException("No agent matches this request. Choose one from the list.")
        require(PLATFORM in a.platforms) { "The ${a.name} agent isn't available on this phone." }
        var raw: Any? = null; var note: String? = null
        if (useAiPlan) {
            try {
                val p = WorkflowCore.planPrompt(cat, a.id, req, PLATFORM)
                raw = runLock.withLock { withTimeout(cat.limits.stepTimeoutS * 1000) { WorkflowCore.parsePlan(host.model(p.system, p.user)) } }
            } catch (e: CancellationException) { if (e !is TimeoutCancellationException) throw e; note = "The AI took too long to plan this, so the ${a.name} agent's usual steps are used."
            } catch (e: Exception) { note = "The AI couldn't plan this (${e.message?.take(80) ?: e.javaClass.simpleName}), so the ${a.name} agent's usual steps are used." }
        }
        val plan = WorkflowCore.planOrTemplate(cat, a.id, raw, PLATFORM)
        if (plan.source == "template" && useAiPlan && note == null)
            note = "The AI's plan didn't pass the checks (${plan.errors.take(3).joinToString().ifEmpty { "no steps" }}), so the ${a.name} agent's usual steps are used."
        val now = clock()
        val w = Workflow(java.util.UUID.randomUUID().toString().replace("-", "").take(12), a.id, req.take(80), req, sourceLabel.take(120),
            sourceText.take(SOURCE_CHARS), "planned", plan.source, plan.errors, note, plan.steps.map { record(it, req) }.toMutableList(),
            now, now, chain = listOf(a.id))
        audit(w, "planned", detail = "${plan.source} plan, ${w.steps.size} steps")
        items += w; while (items.size > MAX_WORKFLOWS) items.removeAt(0)
        persist(w)
        return w
    }

    // ------------------------------------------------------------------ the gate and the steps
    private fun inputs(w: Workflow, steps: List<Step>, s: Step): List<Pair<String, String>> {
        val done = steps.filter { it.status == "done" && !it.result.isNullOrBlank() }.associateBy { it.id }
        val ids = s.after.ifEmpty { steps.takeWhile { it !== s }.map { it.id } }
        return ids.mapNotNull { done[it]?.let { d -> d.title to d.result!! } }
    }

    /** AgentGate: the only way a step runs. Returns the step's text, or throws [Refused]. */
    private suspend fun gate(w: Workflow, chain: List<String>, steps: List<Step>, s: Step, request: String, source: String): String {
        val a = WorkflowCore.agent(cat, chain.last())
        val risk = WorkflowCore.risk(cat, s.type)
        if (risk == "not_available" || a == null || s.type !in a.steps) throw Refused("No agent may do this.")
        if (WorkflowCore.needsApproval(cat, s.type) && s.approval != "approved") throw Refused("This step needs your approval, and it wasn't given.")
        return when {
            s.type == "read_source" -> source.ifBlank { throw Refused("No source was given for this workflow.") }
            risk == "read" -> host.read(s.type, (s.args["query"] ?: request).take(300))
            risk == "online" -> {
                if (a.online != "ask_each_time") throw Refused("This agent never goes online.")
                val q = s.query ?: request.take(200)
                if (host.wordsArePrivate(q)) throw Refused("The search words look personal, so nothing was sent.")
                val (out, left) = host.web(q)
                if (left) w.sent += q
                out
            }
            s.type == "delegate" -> delegate(w, chain, steps, s)
            WorkflowCore.createKind(s.type) != null -> host.create(WorkflowCore.createKind(s.type)!!, s.items?.takeIf { it.isNotEmpty() } ?: throw Refused("There was no approved list to create."))
            s.type == "save_report" -> {
                val rep = report(steps) ?: throw Refused("There is no finished report to save yet.")
                host.saveReport(w.title, rep + "\n\n---\nWritten by the ${WorkflowCore.agent(cat, w.agent)?.name} agent in Abhify.AI. " +
                    if (w.sent.isEmpty()) "Nothing was sent online." else "Searched online for: ${w.sent.joinToString("; ")}.")
            }
            risk == "draft" -> {
                val p = WorkflowCore.stepPrompt(cat, request, WorkflowCore.Step(s.id, s.type, s.title, s.args, s.after), inputs(w, steps, s), INPUT_CHARS)
                host.model(p.system, p.user)
            }
            else -> throw Refused("\"${cat.stepTypes[s.type]?.label ?: s.type}\" isn't available on this phone yet.")
        }
    }

    private suspend fun delegate(w: Workflow, chain: List<String>, steps: List<Step>, s: Step): String {
        val target = s.args["agent"].orEmpty()
        val text = WorkflowCore.narrow(cat, inputs(w, steps, s).joinToString("\n\n") { it.second }.ifBlank { w.request })
        val key = MessageDigest.getInstance("SHA-256").digest(text.toByteArray()).joinToString("") { "%02x".format(it) }.take(16)
        WorkflowCore.delegateCheck(cat, chain, target, key, w.seen, w.delegations)?.let { why ->
            throw Refused(mapOf("BUDGET" to "The limit of agents asked for help was reached.", "DEPTH" to "A helping agent can't ask another agent.",
                "LOOP" to "That would ask an agent already working on this.", "REPEAT" to "That agent was already asked the same thing.",
                "NOT_ALLOWED" to "This agent may not ask that one.")[why] ?: why)
        }
        w.delegations++; w.seen += "$target|$key"
        val child = WorkflowCore.agent(cat, target)!!
        audit(w, "delegated", s.id, "to ${child.name} with ${text.length} characters")
        val sub = WorkflowCore.planOrTemplate(cat, target, null, PLATFORM).steps.map { record(it, text) }
        for (c in sub) {
            if (WorkflowCore.budgetCheck(cat, 0.0, null, w.stepsRun, activeNow(w) / 1000.0) != null) throw Refused("The time or step limit was reached while the other agent worked.")
            if (WorkflowCore.needsApproval(cat, c.type)) { c.status = "skipped"; c.error = "A helping agent can't ask for approval."; continue }
            w.stepsRun++
            try { c.result = gate(w, chain + target, sub, c, text, text).take(RESULT_CHARS); c.status = "done" }
            catch (e: Refused) { c.status = "skipped"; c.error = e.message }
            audit(w, "delegate:${c.status}", s.id, "${child.name}: ${c.title}")
        }
        val last = sub.lastOrNull { it.status == "done" && !it.result.isNullOrBlank() }?.result ?: throw Refused("The ${child.name} agent couldn't produce anything for this.")
        return "From the ${child.name} agent:\n$last"
    }

    private fun report(steps: List<Step>): String? =
        steps.lastOrNull { it.status == "done" && !it.result.isNullOrBlank() && WorkflowCore.risk(cat, it.type) in setOf("draft", "delegate") }?.result

    private var runningStepSince: Long? = null
    private fun activeNow(w: Workflow) = w.activeMs + (runningStepSince?.let { clock() - it } ?: 0)

    // ------------------------------------------------------------------ running
    private fun finish(w: Workflow) {
        val oc = WorkflowCore.outcome(w.steps.map { it.status })
        w.outcome = oc; w.status = when (oc) { "completed" -> "completed"; "cancelled" -> "cancelled"; else -> "failed" }
        w.report = report(w.steps); w.finishedAt = clock(); w.waitingFor = null
        val c = WorkflowCore.counts(w.steps.map { it.status })
        audit(w, w.status, detail = "${c["done"]} done, ${c["skipped"]} skipped, ${c["failed"]} failed of ${c["total"]}")
    }

    private suspend fun execute(w: Workflow) = runLock.withLock {
        val lim = cat.limits
        w.status = "running"; w.note = null; if (w.startedAt == null) w.startedAt = clock()
        persist(w)
        var step: Step? = null
        try {
            while (true) {
                if (pauseAsked.remove(w.id)) { w.status = "paused"; audit(w, "paused"); persist(w); return@withLock }
                val sid = WorkflowCore.resumePoint(w.steps.map { it.id to it.status }) ?: break
                val s = w.steps.first { it.id == sid }; step = s
                val why = WorkflowCore.budgetCheck(cat, 0.0, null, w.stepsRun, w.activeMs / 1000.0)
                if (why != null) {
                    s.status = "failed"; s.error = if (why == "WORKFLOW_TIME") "The workflow ran out of time (30 minutes)." else "Too many steps were run (including retries)."
                    break
                }
                if (s.status == "failed" || s.status == "cancelled") { s.status = "pending"; s.error = null }
                val owner = WorkflowCore.agent(cat, w.chain.last())
                if (WorkflowCore.risk(cat, s.type) == "not_available" || owner == null || s.type !in owner.steps) {
                    s.status = "skipped"; s.error = "No agent may do this."; audit(w, "refused", sid, s.type); persist(w); continue   // never offered for approval
                }
                if (WorkflowCore.needsApproval(cat, s.type) && s.approval == null && WorkflowCore.createKind(s.type) != null && s.items == null) {
                    when (prepare(w, s)) { "failed" -> break; "skipped" -> { persist(w); continue } }    // 9.7 dev.4: exact list first
                }
                if (WorkflowCore.needsApproval(cat, s.type) && s.approval == null) {
                    w.status = "waiting_approval"; w.waitingFor = sid; audit(w, "waiting_approval", sid, s.approvalText.orEmpty()); persist(w); return@withLock
                }
                if (s.approval == "declined") { s.status = "skipped"; s.error = "You said no, so this step was skipped."; persist(w); continue }
                s.status = "running"; s.startedAt = clock(); s.error = null; w.stepsRun++; runningStepSince = s.startedAt
                persist(w)
                var stop = false
                try {
                    s.result = withTimeout(lim.stepTimeoutS * 1000) { gate(w, w.chain, w.steps, s, w.request, w.sourceText) }.take(RESULT_CHARS)
                    s.status = "done"; audit(w, "done", sid)
                } catch (e: Refused) { s.status = "skipped"; s.error = e.message?.take(400); audit(w, "skipped", sid, e.message.orEmpty())
                } catch (e: TimeoutCancellationException) { s.status = "failed"; s.error = "This step took longer than ${lim.stepTimeoutS / 60} minutes."; audit(w, "failed", sid, "time limit"); stop = true
                } catch (e: CancellationException) { throw e
                } catch (e: Exception) { s.status = "failed"; s.error = (e.message ?: e.javaClass.simpleName).take(400); audit(w, "failed", sid, e.javaClass.simpleName); stop = true
                } finally { s.finishedAt = clock(); w.activeMs += s.finishedAt!! - (s.startedAt ?: s.finishedAt!!); runningStepSince = null }
                persist(w)
                if (stop) break
            }
            finish(w); persist(w)
        } catch (e: CancellationException) {
            if (step?.status == "running") { step.status = "cancelled"; step.error = "Cancelled." }
            finish(w); w.status = "cancelled"; w.outcome = "cancelled"
            withContext(kotlinx.coroutines.NonCancellable) { persist(w) }
            throw e
        } finally { pauseAsked.remove(w.id); runningStepSince = null }
    }

    private fun today(): String = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date(clock()))

    /** Drafts a creating step's items (one model call, running time); null: the exact list is ready to approve. */
    private suspend fun prepare(w: Workflow, s: Step): String? {
        if (!WorkflowCore.createAvailable(s.type, PLATFORM)) {
            s.status = "skipped"; s.error = "\"${cat.stepTypes[s.type]?.label ?: s.type}\" isn't available on this phone."; audit(w, "skipped", s.id, "not on this platform"); return "skipped"
        }
        s.status = "running"; s.startedAt = clock(); s.error = null; w.stepsRun++; runningStepSince = s.startedAt
        persist(w)
        val r: WorkflowCore.Items
        try {
            val p = WorkflowCore.preparePrompt(cat, w.request, WorkflowCore.Step(s.id, s.type, s.title, s.args, s.after), inputs(w, w.steps, s), INPUT_CHARS, today())
            r = WorkflowCore.parseItems(s.type, withTimeout(cat.limits.stepTimeoutS * 1000) { host.model(p.system, p.user) }, today())
        } catch (e: TimeoutCancellationException) { s.status = "failed"; s.error = "This step took longer than ${cat.limits.stepTimeoutS / 60} minutes."; return "failed"
        } catch (e: CancellationException) { throw e
        } catch (e: Exception) { s.status = "failed"; s.error = (e.message ?: e.javaClass.simpleName).take(400); return "failed"
        } finally { s.finishedAt = clock(); w.activeMs += s.finishedAt!! - (s.startedAt ?: s.finishedAt!!); runningStepSince = null }
        if (r.items.isEmpty()) {
            s.status = "skipped"
            s.error = if (r.unreadable) "The agent's answer couldn't be read as a list, so nothing was created."
                else "The agent found nothing it could create from this" + (if (r.dropped > 0) " (${r.dropped} unusable items left out)." else ".")
            audit(w, "skipped", s.id, "nothing to create"); return "skipped"
        }
        s.items = r.items; s.status = "pending"
        s.approvalText = WorkflowCore.itemsText(s.type, r.items) + (if (r.dropped > 0) "\n(${r.dropped} unusable items were left out.)" else "")
        audit(w, "prepared", s.id, "${r.items.size} items")
        return null
    }

    private fun launch(w: Workflow): Workflow {
        check(!isRunning(w.id)) { "This workflow is already running." }
        jobs[w.id] = scope.launch { try { execute(w) } finally { jobs.remove(w.id) } }
        return w
    }

    /** Start (planned), resume (paused) or retry (failed) from the last finished step. */
    suspend fun start(id: String): Workflow {
        val w = get(id) ?: throw NoSuchElementException(id)
        check(w.status != "waiting_approval") { "Answer the approval question first." }
        check(WorkflowCore.canMove(w.status, "running")) { "A ${w.status.replace('_', ' ')} workflow can't be started." }
        audit(w, when (w.status) { "paused" -> "resumed"; "failed" -> "retried"; else -> "started" }); persist(w)
        return launch(w)
    }

    suspend fun approve(id: String, stepId: String, approved: Boolean): Workflow {
        val w = get(id) ?: throw NoSuchElementException(id)
        check(w.status == "waiting_approval" && w.waitingFor == stepId) { "Nothing is waiting for your approval here." }
        val s = w.steps.first { it.id == stepId }
        s.approval = if (approved) "approved" else "declined"; w.waitingFor = null
        audit(w, if (approved) "approved" else "declined", stepId, s.approvalText.orEmpty()); persist(w)
        return launch(w)
    }

    fun pause(id: String) { check(isRunning(id)) { "Only a running workflow can be paused." }; pauseAsked += id }

    suspend fun cancel(id: String): Workflow {
        jobs[id]?.let { it.cancel(); it.join() }
        val w = get(id) ?: throw NoSuchElementException(id)
        if (w.status != "cancelled" && w.status != "completed") {
            check(WorkflowCore.canMove(w.status, "cancelled")) { "A ${w.status} workflow can't be cancelled." }
            w.steps.filter { it.status == "running" }.forEach { it.status = "cancelled"; it.error = "Cancelled." }
            w.status = "cancelled"; w.outcome = "cancelled"; w.waitingFor = null; w.finishedAt = clock(); audit(w, "cancelled"); persist(w)
        }
        return w
    }

    /** Runs [stepId] and every later step again (asking again for approvals); earlier results are kept. */
    suspend fun retry(id: String, stepId: String): Workflow {
        val w = get(id) ?: throw NoSuchElementException(id)
        check(w.status in setOf("failed", "completed", "paused")) { "Only a finished, failed or paused workflow can be retried." }
        val i = w.steps.indexOfFirst { it.id == stepId }
        require(i >= 0) { "No such step." }
        w.steps.drop(i).forEach {
            it.status = "pending"; it.result = null; it.error = null; it.startedAt = null; it.finishedAt = null; it.approval = null
            if (WorkflowCore.createKind(it.type) != null) { it.items = null; it.approvalText = approvalText(WorkflowCore.Step(it.id, it.type, it.title, it.args, it.after), w.request) }
        }
        if (w.status == "completed") w.status = "failed"
        w.report = null; w.outcome = null; w.finishedAt = null; w.stepsRun = 0; w.activeMs = 0; w.startedAt = null
        audit(w, "retry", stepId)
        return start(id)
    }

    suspend fun delete(id: String): Boolean {
        check(!isRunning(id)) { "Cancel the workflow before deleting it." }
        val removed = items.removeAll { it.id == id }
        persist()
        return removed
    }
}
