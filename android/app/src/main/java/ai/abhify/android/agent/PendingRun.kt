package ai.abhify.android.agent

import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * 9.7 dev.1 (C5): a project-agent run that is waiting for your approval is saved (filesDir/agent_pending.json), so closing
 * the app doesn't lose it. Only one run waits at a time. It is offered again on its project's page; nothing is applied
 * until you approve, and approving re-checks everything as before (each tool call is validated and read back).
 * A snapshot older than [MAX_AGE_MS] is dropped (the project may have changed a lot since). No database change.
 */
object PendingRun {
    const val MAX_AGE_MS = 7L * 24 * 60 * 60 * 1000
    data class StepSnap(val title: String, val tool: String?, val status: String, val detail: String)
    data class ItemSnap(val title: String, val detail: String, val kind: String, val refId: Long, val priority: String?, val blocked: Boolean?)
    data class Snapshot(
        val runId: String, val startedAt: Long, val projectId: Long, val workflow: String, val subject: String,
        val steps: List<StepSnap>, val proposals: List<ProjectReview.Proposal>, val items: List<ItemSnap>, val selected: List<Int>,
        val log: List<AgentTools.Step>, val savedAt: Long,
    )

    fun toJson(s: Snapshot): JSONObject = JSONObject().put("schema", 1).put("runId", s.runId).put("startedAt", s.startedAt).put("projectId", s.projectId)
        .put("workflow", s.workflow).put("subject", s.subject).put("savedAt", s.savedAt)
        .put("steps", JSONArray(s.steps.map { JSONObject().put("title", it.title).put("tool", it.tool ?: JSONObject.NULL).put("status", it.status).put("detail", it.detail) }))
        .put("proposals", JSONArray(s.proposals.map { JSONObject().put("title", it.title).put("evidence", it.evidence ?: JSONObject.NULL).put("verified", it.verified)
            .put("duplicateOf", it.duplicateOf ?: JSONObject.NULL).put("origin", it.origin) }))
        .put("items", JSONArray(s.items.map { JSONObject().put("title", it.title).put("detail", it.detail).put("kind", it.kind).put("refId", it.refId)
            .put("priority", it.priority ?: JSONObject.NULL).put("blocked", it.blocked ?: JSONObject.NULL) }))
        .put("selected", JSONArray(s.selected))
        .put("log", JSONArray(s.log.map { JSONObject().put("tool", it.tool).put("status", it.status).put("detail", it.detail.take(300)).put("at", it.at) }))

    private fun JSONObject.str(k: String): String? = if (isNull(k)) null else optString(k)
    private fun <T> JSONArray?.list(f: (JSONObject) -> T): List<T> = if (this == null) emptyList() else (0 until length()).map { f(getJSONObject(it)) }

    /** Null for anything unreadable, from another schema, or too old. */
    fun fromJson(o: JSONObject, now: Long): Snapshot? = runCatching {
        if (o.optInt("schema") != 1) return null
        val s = Snapshot(o.getString("runId"), o.getLong("startedAt"), o.getLong("projectId"), o.getString("workflow"), o.optString("subject"),
            o.optJSONArray("steps").list { StepSnap(it.getString("title"), it.str("tool"), it.getString("status"), it.optString("detail")) },
            o.optJSONArray("proposals").list { ProjectReview.Proposal(it.getString("title"), it.str("evidence"), it.optBoolean("verified"), it.str("duplicateOf"), it.optString("origin")) },
            o.optJSONArray("items").list { ItemSnap(it.getString("title"), it.optString("detail"), it.getString("kind"), it.getLong("refId"), it.str("priority"),
                if (it.isNull("blocked")) null else it.optBoolean("blocked")) },
            o.optJSONArray("selected")?.let { a -> (0 until a.length()).map { a.getInt(it) } }.orEmpty(),
            o.optJSONArray("log").list { AgentTools.Step(it.getString("tool"), it.getString("status"), it.optString("detail"), it.getLong("at")) },
            o.getLong("savedAt"))
        s.takeIf { now - it.savedAt in 0..MAX_AGE_MS && (it.proposals.isNotEmpty() || it.items.isNotEmpty()) }
    }.getOrNull()

    class Store(private val file: File) {
        fun load(now: Long = System.currentTimeMillis()): Snapshot? =
            if (!file.isFile) null else runCatching { fromJson(JSONObject(file.readText()), now) }.getOrNull().also { if (it == null) clear() }
        fun save(s: Snapshot) = runCatching {
            file.parentFile?.mkdirs()
            val tmp = File(file.parentFile, file.name + ".tmp"); tmp.writeText(toJson(s).toString())
            if (!tmp.renameTo(file)) { file.delete(); tmp.renameTo(file) }
        }
        fun clear() { runCatching { file.delete() } }
    }
}
