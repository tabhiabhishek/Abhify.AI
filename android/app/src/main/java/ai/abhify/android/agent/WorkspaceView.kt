package ai.abhify.android.agent

/**
 * 9.7 dev.3: what the Agents screen shows, as plain functions (the same rules as frontend/workspace-ui.js):
 * which workflows are active or waiting for an answer, which buttons a workflow offers, the status in words, and the one
 * History list that merges finished workflows with AI tasks, the project agent's runs and Abhi actions (read from their
 * own stores; nothing is copied or deleted).
 */
object WorkspaceView {
    val ACTIVE = setOf("planned", "running", "paused", "waiting_approval", "failed")
    val NEVER_WORDS = mapOf("delete_data" to "Delete your data", "change_settings" to "Change your settings",
        "change_privacy" to "Change your privacy choices", "send_message" to "Send messages or e-mail",
        "upload_personal" to "Upload your personal data", "spend_money" to "Spend money", "run_code" to "Run code")
    private val STATUS = mapOf("planned" to "Planned, not started", "running" to "Running", "paused" to "Paused",
        "waiting_approval" to "Waiting for your answer", "completed" to "Completed", "failed" to "Stopped: a step failed",
        "cancelled" to "Cancelled", "partial" to "Finished, with skipped steps", "draft" to "Draft")

    fun statusWords(s: String?): String = STATUS[s] ?: (s ?: "").replace('_', ' ')

    /** Billions of parameters from a model's size label or name ("1.5B", "Qwen2.5-1.5B-Instruct"); null when not shown. */
    fun paramsFromName(name: String?): Double? =
        Regex("""(?<![\d.])(\d+(?:\.\d+)?)\s*b\b""").find((name ?: "").lowercase())?.groupValues?.get(1)?.toDoubleOrNull()

    fun isActive(status: String) = status in ACTIVE

    /** The buttons, from the state alone: Start/Resume, Pause, Cancel, Delete (never while running). */
    fun buttons(status: String, running: Boolean): List<String> {
        val b = mutableListOf<String>()
        when {
            running -> b += listOf("pause", "cancel")
            status == "planned" -> b += listOf("start", "cancel")
            status == "paused" || status == "failed" -> b += listOf("resume", "cancel")
            status == "waiting_approval" -> b += "cancel"
        }
        if (!running) b += "delete"
        return b
    }

    data class Row(val kind: String, val id: String, val title: String, val status: String, val at: Long)

    /** Newest first. Workflows still going (other than failed ones) are under Active, not History. */
    fun history(workflows: List<WorkflowEngine.Workflow>, tasks: List<Row> = emptyList(), agentRuns: List<Row> = emptyList(),
                actions: List<Row> = emptyList()): List<Row> {
        val rows = workflows.filter { !isActive(it.status) || it.status == "failed" }
            .map { Row("workflow", it.id, it.title, it.outcome ?: it.status, it.finishedAt ?: it.updatedAt) }
        return (rows + tasks + agentRuns + actions).sortedByDescending { it.at }
    }

    /** The refusal when a reading step's permission is off: which switch, and that nothing leaves the phone. */
    fun readOff(switch: String) = "Reading this is off. Turn on \"$switch\" in Privacy (Privacy Center) to let agents use it (it stays on this phone)."

    /** A document's text from a little before the first query word, so the excerpt shows why it matched. */
    fun around(text: String, query: String, before: Int = 120): String {
        val low = text.lowercase()
        val at = WorkflowCore.queryWords(query).map { low.indexOf(it) }.filter { it >= 0 }.minOrNull() ?: return text
        val start = (at - before).coerceIn(0, text.length)
        return (if (start > 0) "… " else "") + text.substring(start)
    }

    /** 9.7 dev.4: the Abhi action that creates an approved item (null for a note, which is saved to Knowledge instead). */
    fun actionFor(kind: String, it: Map<String, Any?>): Pair<String, Map<String, Any?>>? = when (kind) {
        "task" -> "task.create" to mapOf("title" to it["title"], "due" to it["due"])
        "goal" -> "goal.create" to mapOf("title" to it["title"], "target_date" to it["target_date"])
        "event" -> {
            val st = it["start"] as? String
            val startMin = st?.split(":")?.let { p -> p[0].toInt() * 60 + p[1].toInt() }
            "calendar.add" to mapOf("title" to it["title"], "date" to it["date"], "start_min" to startMin, "minutes" to ((it["minutes"] as? Number)?.toInt() ?: 0))
        }
        else -> null
    }

    /** 9.7 dev.5: which way a search ranked its results, said to the agent (and shown under the step). */
    fun byMeaning(found: String) = "(Found by meaning, on this phone.)\n$found"
    fun byWords(found: String) = "(Found by matching words.)\n$found"

    val KIND_WORDS = mapOf("workflow" to "Workflow", "task" to "AI task", "agent_run" to "Project agent", "action" to "Abhi action")
}
