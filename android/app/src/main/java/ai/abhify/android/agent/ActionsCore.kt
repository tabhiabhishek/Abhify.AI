package ai.abhify.android.agent

import ai.abhify.android.hub.HubCore

/**
 * 7.8 Personal AI Agents ("Abhi actions") rules on this phone: the same rules as backend/actions_core.py and
 * frontend/actions-core.js (shared cases in backend/tests/data/actions_cases.json). Pure.
 * Proposal -> preview -> confirm -> audit -> undo for a short allowlist of reversible actions. Proposals come only from fixed
 * phrase patterns on the user's own words; nothing is proposed without the permission actions.propose.local and that action
 * type's own switch (all off by default). The activity log never holds content. "Remember that…" is never an action.
 */
object ActionsCore {
    data class Spec(val label: String, val platforms: List<String>, val undo: String)
    private val ALL3 = listOf("windows", "android", "web")
    val ACTIONS: Map<String, Spec> = linkedMapOf(
        "goal.create" to Spec("Create a goal", ALL3, "goal.delete"),
        "habit.create" to Spec("Add a habit", ALL3, "habit.delete"),
        "habit.check" to Spec("Check off a habit for today", ALL3, "habit.uncheck"),
        "focus.start" to Spec("Start a focus session", ALL3, "focus.cancel"),
        "calendar.add" to Spec("Add a calendar event", ALL3, "calendar.delete"),
        "task.create" to Spec("Add a to-do", listOf("android"), "task.delete"),
        "memory.save" to Spec("Save a memory you dictate", ALL3, "memory.delete"))
    val STATUSES = listOf("done", "declined", "undone", "failed")
    const val LOG_MAX = 500; const val UNDO_DAYS = 7; const val FOCUS_DEFAULT = 25; const val FOCUS_MAX = 180; const val EVENT_DEFAULT = 60

    private const val DATE = "(?<date>\\d{4}-\\d{2}-\\d{2}|today|tomorrow)"
    private val I = setOf(RegexOption.IGNORE_CASE)
    private val P_GOAL = Regex("^(?:add|create|new|set)\\s+(?:a\\s+)?(?:new\\s+)?goal\\s*:?\\s+(?<title>.+?)(?:\\s+by\\s+$DATE)?$", I)
    private val P_HABIT = Regex("^(?:add|create|new|start)\\s+(?:a\\s+)?(?:new\\s+)?(?:daily\\s+)?habit\\s*:?\\s+(?<title>.+)$", I)
    private val P_CHECK = Regex("^(?:check(?:\\s+off)?|tick(?:\\s+off)?|mark|complete)\\s+(?:the\\s+|my\\s+)?habit\\s*:?\\s+(?<title>.+?)(?:\\s+(?:as\\s+)?done)?$", I)
    private val P_FOCUS = Regex("^(?<start>start\\s+)?(?:a\\s+)?focus(?:\\s+session)?(?:\\s+for)?(?:\\s+(?<min>\\d{1,3})\\s*(?:m|min|mins|minutes))?(?:\\s+on\\s+(?<label>.+))?$", I)
    private val P_EVENT = Regex("^(?:add|create|schedule|new)\\s+(?:an?\\s+)?(?:event|meeting|appointment)\\s*:?\\s+(?<title>.+?)\\s+(?:on\\s+)?$DATE" +
        "(?:\\s+at\\s+(?<time>\\d{1,2}(?::\\d{2})?\\s*(?:am|pm)?))?(?:\\s+for\\s+(?<dur>\\d{1,3})\\s*(?<unit>m|min|mins|minutes|h|hr|hrs|hour|hours))?$", I)
    private val P_TASK = Regex("^(?:add|create|new)\\s+(?:a\\s+)?(?:to-?do|task)\\s*:?\\s+(?<title>.+?)(?:\\s+(?:due|by)\\s+$DATE)?$", I)
    private val P_MEMORY = Regex("^save\\s+(?:a\\s+|this\\s+)?(?:as\\s+a\\s+)?memory\\s*:?\\s+(?<text>.+)$", I)
    private val P_LEAD = Regex("^(?:(?:hey|ok|okay)\\s+)?(?:abhi\\s*[,:]?\\s+)?(?:please\\s+)?", I)
    private val P_TIME = Regex("^(?<h>\\d{1,2})(?::(?<m>\\d{2}))?\\s*(?<ap>am|pm)?$", I)
    private val TRAIL = Regex("[.!]+$")

    private fun squash(s: Any?): String = (s as? String ?: "").split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
    private fun MatchResult.g(name: String): String? = groups[name]?.value

    fun normalize(text: String?): String = TRAIL.replace(P_LEAD.replaceFirst(squash(text), ""), "").trim()

    private fun dayWord(word: String?, today: Long): Long? = when {
        word == null -> null
        word.equals("today", true) -> today
        word.equals("tomorrow", true) -> today + 1
        else -> HubCore.dayOf(word)
    }

    private fun clock(s: String?): Int? {
        if (s == null) return null
        val m = P_TIME.matchEntire(s.trim()) ?: return null
        var h = m.g("h")!!.toInt(); val mi = m.g("m")?.toInt() ?: 0; val ap = m.g("ap")?.lowercase() ?: ""
        if (ap.isNotEmpty()) { if (h !in 1..12) return null; h = (if (h == 12) 0 else h) + (if (ap == "pm") 12 else 0) }
        if (h > 23 || mi > 59) return null
        return h * 60 + mi
    }

    fun hhmm(minutes: Int): String = "%02d:%02d".format(java.util.Locale.ROOT, minutes / 60, minutes % 60)
    private fun title(s: String?, n: Int = 120) = squash(s).take(n)

    fun parse(text: String?, today: Long, platform: String, enabled: List<String>? = null): Map<String, Any?>? {
        val t = normalize(text)
        if (t.isEmpty() || t.length > 600) return null
        val ok = ACTIONS.filter { (a, s) -> platform in s.platforms && (enabled == null || a in enabled) }.keys
        var action: String? = null; var params: Map<String, Any?> = emptyMap()
        try {
            val ev = P_EVENT.matchEntire(t); val goal = P_GOAL.matchEntire(t); val chk = P_CHECK.matchEntire(t); val hab = P_HABIT.matchEntire(t)
            val foc = P_FOCUS.matchEntire(t); val task = P_TASK.matchEntire(t); val mem = P_MEMORY.matchEntire(t)
            when {
                ev != null && "calendar.add" in ok -> {
                    val start = clock(ev.g("time"))
                    if (ev.g("time") != null && start == null) return null
                    var dur: Int? = null
                    if (start != null) {
                        dur = EVENT_DEFAULT
                        ev.g("dur")?.let { dur = it.toInt() * (if (ev.g("unit")!!.lowercase().startsWith("h")) 60 else 1) }
                        if (dur!! !in 1..24 * 60) return null
                    }
                    action = "calendar.add"
                    params = linkedMapOf("title" to title(ev.g("title")), "date" to HubCore.isoOf(dayWord(ev.g("date"), today)!!), "start_min" to start, "minutes" to dur)
                }
                goal != null && "goal.create" in ok -> { val d = dayWord(goal.g("date"), today)
                    action = "goal.create"; params = linkedMapOf("title" to title(goal.g("title")), "target_date" to d?.let { HubCore.isoOf(it) }) }
                chk != null && "habit.check" in ok -> { action = "habit.check"; params = linkedMapOf("title" to title(chk.g("title"), 80), "day" to HubCore.isoOf(today)) }
                hab != null && "habit.create" in ok -> { action = "habit.create"; params = linkedMapOf("title" to title(hab.g("title"), 80), "schedule" to mapOf("type" to "daily")) }
                foc != null && "focus.start" in ok && (foc.g("start") != null || foc.g("min") != null) -> {
                    val mins = foc.g("min")?.toInt() ?: FOCUS_DEFAULT
                    if (mins !in 1..FOCUS_MAX) return null
                    action = "focus.start"; params = linkedMapOf("minutes" to mins, "label" to title(foc.g("label"), 80))
                }
                task != null && "task.create" in ok -> { val d = dayWord(task.g("date"), today)
                    action = "task.create"; params = linkedMapOf("title" to title(task.g("title")), "due" to d?.let { HubCore.isoOf(it) }) }
                mem != null && "memory.save" in ok -> { action = "memory.save"; params = linkedMapOf("text" to squash(mem.g("text")).take(500)) }
            }
        } catch (e: java.time.DateTimeException) { return null }                   // an impossible date such as 2026-02-30
        val a = action ?: return null
        if ((params["title"] as? String).isNullOrEmpty() && (params["text"] as? String).isNullOrEmpty() && a != "focus.start") return null
        return linkedMapOf("action" to a, "params" to params, "preview" to preview(a, params), "risk" to "reversible")
    }

    fun preview(action: String, q: Map<String, Any?>): String = when (action) {
        "goal.create" -> "Create the goal \"${q["title"]}\"" + (q["target_date"]?.let { " with target date $it" } ?: "")
        "habit.create" -> "Add the daily habit \"${q["title"]}\""
        "habit.check" -> "Check off the habit \"${q["title"]}\" for today (${q["day"]})"
        "focus.start" -> "Start a ${q["minutes"]}-minute focus session" + ((q["label"] as? String)?.takeIf { it.isNotEmpty() }?.let { " on \"$it\"" } ?: "")
        "calendar.add" -> "Add the event \"${q["title"]}\" on ${q["date"]}" +
            ((q["start_min"] as? Number)?.let { " at ${hhmm(it.toInt())} for ${q["minutes"]} min" } ?: " (all day)")
        "task.create" -> "Add the to-do \"${q["title"]}\"" + (q["due"]?.let { " due $it" } ?: "")
        "memory.save" -> "Save this memory: \"${q["text"]}\""
        else -> throw IllegalArgumentException("Unknown action.")
    }

    fun resolveHabit(q0: String?, habits: List<Map<String, Any?>>): Map<String, Any?> {
        val q = squash(q0).lowercase()
        val act = habits.filter { it["archived"] != true }
        val exact = act.filter { squash(it["title"]).lowercase() == q }
        if (exact.size == 1) return mapOf("id" to exact[0]["id"], "candidates" to listOf(exact[0]["title"]))
        val near = act.filter { q.isNotEmpty() && (squash(it["title"]).lowercase().contains(q) || q.contains(squash(it["title"]).lowercase())) }
        return mapOf("id" to if (near.size == 1) near[0]["id"] else null, "candidates" to exact.ifEmpty { near }.map { it["title"] }.take(5))
    }

    private fun icsText(s: String) = s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    private fun stamp(day: Long, minute: Int?): String { val iso = HubCore.isoOf(day).replace("-", "")
        return if (minute == null) iso else "${iso}T%02d%02d00".format(java.util.Locale.ROOT, minute / 60, minute % 60) }

    fun icsOf(q: Map<String, Any?>, uid: String): String {
        val d = HubCore.dayOf(q["date"] as String)
        val sm = (q["start_min"] as? Number)?.toInt()
        val (start, end) = if (sm == null) "DTSTART;VALUE=DATE:${stamp(d, null)}" to "DTEND;VALUE=DATE:${stamp(d + 1, null)}"
            else { val e = sm + (q["minutes"] as Number).toInt(); "DTSTART:${stamp(d, sm)}" to "DTEND:${stamp(d + e / 1440, e % 1440)}" }
        return listOf("BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Abhify.AI//Abhi actions//EN", "BEGIN:VEVENT", "UID:$uid",
            "SUMMARY:${icsText(q["title"] as String)}", start, end, "END:VEVENT", "END:VCALENDAR", "").joinToString("\r\n")
    }

    fun defaultSettings(): Map<String, Any?> = mapOf("schema" to 1, "enabled" to ACTIONS.keys.associateWith { false })

    @Suppress("UNCHECKED_CAST")
    fun enabledActions(settings: Map<String, Any?>?, platform: String, permission: Boolean): List<String> {
        if (!permission) return emptyList()
        val en = (settings?.get("enabled") as? Map<String, Any?>).orEmpty()
        return ACTIONS.filter { (a, s) -> platform in s.platforms && en[a] == true }.keys.toList()
    }

    fun logEntry(id: String, action: String, status: String, at: Long, ref: String? = null): Map<String, Any?> {
        require(action in ACTIONS) { "Unknown action." }
        require(status in STATUSES) { "Unknown status." }
        return linkedMapOf("id" to id.take(40), "action" to action, "status" to status, "at" to at, "ref" to ref?.take(80))
    }
    fun append(log: List<Map<String, Any?>>, entry: Map<String, Any?>): List<Map<String, Any?>> = (log + listOf(entry)).takeLast(LOG_MAX)
    fun canUndo(entry: Map<String, Any?>, now: Long): Boolean =
        entry["status"] == "done" && !(entry["ref"] as? String).isNullOrEmpty() && now - ((entry["at"] as? Number)?.toLong() ?: 0L) <= UNDO_DAYS * HubCore.DAY
    fun mark(log: List<Map<String, Any?>>, id: String, status: String): List<Map<String, Any?>> {
        require(status in STATUSES) { "Unknown status." }
        return log.map { if (it["id"] == id) it + ("status" to status) else it }
    }
}
