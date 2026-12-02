package ai.abhify.android.agent

import ai.abhify.android.hub.HubCore
import ai.abhify.android.learn.SkillsCore
import org.json.JSONObject

/**
 * 7.9 / 8.0 "Personal AI OS" rules on this phone: the same rules as backend/os_core.py and frontend/os-core.js (shared
 * cases in backend/tests/data/os_cases.json). Pure.
 * Voice-first stop phrases; AI-suggested actions (only messages that start like a request are checked by the LOCAL model,
 * and its reply is validated strictly: an allowed, switched-on type, never a memory, a title from the user's own words,
 * real dates and times); multi-step plans (each step an ordinary proposal); the monthly review; habit reminders.
 */
object OsCore {
    // ------------------------------------------------------------------ voice-first mode
    val STOP_PHRASES = listOf("stop", "stop listening", "goodbye", "bye", "good bye", "exit voice mode", "end voice mode", "stop voice mode",
        "that's all", "thats all", "that is all")
    const val SILENCE_LIMIT = 2
    private fun squash(s: String?): String = (s ?: "").split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

    fun isStop(text: String?): Boolean {
        val t = ActionsCore.normalize(text).lowercase().replace(Regex("[^a-z' ]+"), " ")
        return squash(t.replace("abhi", " ")) in STOP_PHRASES
    }

    // ------------------------------------------------------------------ AI-suggested actions
    val SUGGESTABLE = listOf("goal.create", "habit.create", "habit.check", "focus.start", "calendar.add", "task.create")
    val REQUEST_VERBS = listOf("add", "create", "schedule", "set", "start", "begin", "remind", "book", "plan", "log", "track", "put", "new", "check", "tick", "mark")
    private val ISO = Regex("^\\d{4}-\\d{2}-\\d{2}$")
    private val HM = Regex("^([01]?\\d|2[0-3]):([0-5]\\d)$")
    private val FIELDS = mapOf(
        "goal.create" to "{\"action\":\"goal.create\",\"title\":\"...\",\"date\":\"YYYY-MM-DD or null\"}",
        "habit.create" to "{\"action\":\"habit.create\",\"title\":\"...\"}",
        "habit.check" to "{\"action\":\"habit.check\",\"title\":\"the habit's name\"}",
        "focus.start" to "{\"action\":\"focus.start\",\"minutes\":25,\"label\":\"... or empty\"}",
        "calendar.add" to "{\"action\":\"calendar.add\",\"title\":\"...\",\"date\":\"YYYY-MM-DD\",\"time\":\"HH:MM or null\",\"minutes\":60}",
        "task.create" to "{\"action\":\"task.create\",\"title\":\"...\",\"date\":\"YYYY-MM-DD or null\"}")

    fun looksLikeRequest(text: String?): Boolean {
        val t = ActionsCore.normalize(text); val words = t.split(" ").filter { it.isNotEmpty() }
        return words.size in 2..40 && !t.endsWith("?") && words[0].lowercase() in REQUEST_VERBS
    }

    fun suggestPrompt(text: String?, today: Long, allowed: List<String>): String {
        val acts = SUGGESTABLE.filter { it in allowed }
        return (listOf("You turn one request into at most one app action. Today is ${HubCore.isoOf(today)}.", "Allowed actions:") +
            acts.map { "- ${FIELDS[it]}" } +
            listOf("If the request is not clearly one of these, reply {\"action\":\"none\"}.", "Reply with one JSON object only.", "Request: ${squash(text).take(400)}"))
            .joinToString("\n")
    }

    private fun tokens(s: String?): Set<String> = Regex("[a-z0-9]+").findAll((s ?: "").lowercase()).map { it.value }.filter { it.length >= 3 }.toSet()
    private fun firstJson(reply: String?): JSONObject? {
        val m = Regex("\\{.*\\}", RegexOption.DOT_MATCHES_ALL).find(reply ?: "") ?: return null
        return runCatching { JSONObject(m.value) }.getOrNull()
    }
    private fun raw(o: JSONObject, k: String): Any? = if (!o.has(k) || o.isNull(k)) null else o.get(k)
    private fun empty(v: Any?) = v == null || v == "" || v == "null"
    private fun text(v: Any?): String = when (v) { null -> ""; is String -> v; is Boolean -> if (v) "True" else ""; else -> v.toString() }
    private fun truthy(v: Any?): Boolean = when (v) { null -> false; is String -> v.isNotEmpty(); is Boolean -> v; is Number -> v.toDouble() != 0.0; else -> true }

    private fun dateOrNone(v: Any?, today: Long, required: Boolean): Pair<Boolean, String?> {
        if (empty(v)) return (!required) to null
        val s = text(v).trim().lowercase()
        if (s == "today" || s == "tomorrow") return true to HubCore.isoOf(today + if (s == "tomorrow") 1 else 0)
        if (!ISO.matches(s)) return false to null
        val d = try { HubCore.dayOf(s) } catch (e: java.time.DateTimeException) { return false to null }
        return (d >= today) to HubCore.isoOf(d)
    }
    private fun intIn(v: Any?, lo: Int, hi: Int, dflt: Int?): Int? {
        if (empty(v)) return dflt
        val n: Long = when (v) {
            is Boolean -> return null
            is Int -> v.toLong(); is Long -> v
            is Number -> { val x = v.toDouble(); if (x == Math.floor(x) && !x.isInfinite()) x.toLong() else return null }   // Double or BigDecimal
            is String -> v.trim().removePrefix("+").toLongOrNull() ?: return null
            else -> return null
        }
        return if (n in lo..hi) n.toInt() else null
    }

    fun fromModel(reply: String?, userText: String?, today: Long, platform: String, enabled: List<String>): Map<String, Any?>? {
        val o = firstJson(reply) ?: return null
        val a = text(raw(o, "action"))
        if (a !in SUGGESTABLE || a !in enabled || platform !in (ActionsCore.ACTIONS[a]?.platforms ?: emptyList())) return null
        val words = tokens(userText)
        val tv = raw(o, "title"); val lv = raw(o, "label")
        val title = squash(text(if (truthy(tv)) tv else if (truthy(lv)) lv else ""))
        if (a != "focus.start" && (title.isEmpty() || title.length > 120 || (tokens(title) intersect words).isEmpty())) return null
        val q: Map<String, Any?> = when (a) {
            "goal.create" -> { val (ok, d) = dateOrNone(raw(o, "date"), today, false); if (!ok) return null; linkedMapOf("title" to title, "target_date" to d) }
            "habit.create" -> linkedMapOf("title" to title.take(80), "schedule" to mapOf("type" to "daily"))
            "habit.check" -> linkedMapOf("title" to title.take(80), "day" to HubCore.isoOf(today))
            "focus.start" -> {
                val mins = intIn(raw(o, "minutes"), 1, ActionsCore.FOCUS_MAX, ActionsCore.FOCUS_DEFAULT)
                val label = squash(text(if (truthy(lv)) lv else "")).take(80)
                if (mins == null || (label.isNotEmpty() && (tokens(label) intersect words).isEmpty())) return null
                linkedMapOf("minutes" to mins, "label" to label)
            }
            "calendar.add" -> {
                val (ok, d) = dateOrNone(raw(o, "date"), today, true); if (!ok) return null
                val t = raw(o, "time")
                var start: Int? = null
                if (!empty(t)) { val m = HM.matchEntire(text(t).trim()) ?: return null; start = m.groupValues[1].toInt() * 60 + m.groupValues[2].toInt() }
                val mins = if (start != null) intIn(raw(o, "minutes"), 1, 24 * 60, ActionsCore.EVENT_DEFAULT) else null
                if (start != null && mins == null) return null
                linkedMapOf("title" to title, "date" to d, "start_min" to start, "minutes" to mins)
            }
            else -> { val (ok, d) = dateOrNone(raw(o, "date"), today, false); if (!ok) return null; linkedMapOf("title" to title, "due" to d) }
        }
        return linkedMapOf("action" to a, "params" to q, "preview" to ActionsCore.preview(a, q), "risk" to "reversible", "source" to "ai")
    }

    // ------------------------------------------------------------------ multi-step plans
    private const val DATE = "(?<date>\\d{4}-\\d{2}-\\d{2}|today|tomorrow)"
    private val I = setOf(RegexOption.IGNORE_CASE)
    private val P_WEEK = Regex("^plan\\s+(?:my|this|the)\\s+week$", I)
    private val P_INTERVIEW = Regex("^(?:plan|prepare)\\s+(?:me\\s+)?(?:for\\s+)?(?:my\\s+|an?\\s+|the\\s+)?interview(?:\\s+(?:for|as)\\s+(?<role>.+?))?\\s+on\\s+$DATE$", I)
    private val P_STUDY = Regex("^plan\\s+(?:my\\s+)?(?:study|studying|revision|learning)\\s+(?:for\\s+|of\\s+)?(?<topic>.+?)\\s+by\\s+$DATE$", I)
    const val PLAN_MAX_SESSIONS = 6

    private fun dayWord(w: String, today: Long): Long = when (w.lowercase()) { "today" -> today; "tomorrow" -> today + 1; else -> HubCore.dayOf(w) }
    private fun step(action: String, q: Map<String, Any?>, en: List<String>): Map<String, Any?> =
        linkedMapOf("action" to action, "params" to q, "preview" to ActionsCore.preview(action, q), "risk" to "reversible", "allowed" to (action in en))
    private fun ev(title: String, day: Long, start: Int, minutes: Int): Map<String, Any?> =
        linkedMapOf("title" to title, "date" to HubCore.isoOf(day), "start_min" to start, "minutes" to minutes)

    fun plan(text: String?, today: Long, platform: String, enabled: List<String>): Map<String, Any?>? {
        val t = ActionsCore.normalize(text)
        if (t.isEmpty() || t.length > 300) return null
        val en = enabled.filter { platform in (ActionsCore.ACTIONS[it]?.platforms ?: emptyList()) }
        val steps = mutableListOf<Map<String, Any?>>(); val kind: String; val title: String
        try {
            val iv = P_INTERVIEW.matchEntire(t); val st = P_STUDY.matchEntire(t)
            when {
                P_WEEK.matches(t) -> {
                    kind = "week"; title = "Plan for the week"
                    val days = mutableListOf<Long>(); var d = today + 1
                    while (days.size < 5) { if (HubCore.weekday(d) < 5) days += d; d++ }
                    days.forEach { steps += step("calendar.add", ev("Focus block", it, 540, 50), en) }
                    steps += step("calendar.add", ev("Weekly review", days[4], 1020, 30), en)
                }
                iv != null -> {
                    val day = dayWord(iv.groups["date"]!!.value, today)
                    if (day <= today) return null
                    val role = squash(iv.groups["role"]?.value).take(60); val sfx = if (role.isNotEmpty()) ": $role" else ""
                    kind = "interview"; title = "Interview preparation$sfx"
                    steps += step("goal.create", linkedMapOf("title" to "Interview prep$sfx", "target_date" to HubCore.isoOf(day)), en)
                    for (k in listOf(3, 2, 1)) if (day - k > today) steps += step("calendar.add", ev("Interview practice$sfx", day - k, 1080, 45), en)
                    steps += step("calendar.add", ev("Interview$sfx", day, 600, 60), en)
                }
                st != null -> {
                    val day = dayWord(st.groups["date"]!!.value, today); val topic = squash(st.groups["topic"]?.value).take(60)
                    if (day < today + 2 || topic.isEmpty()) return null
                    kind = "study"; title = "Study plan: $topic"
                    steps += step("goal.create", linkedMapOf("title" to "Learn $topic", "target_date" to HubCore.isoOf(day)), en)
                    steps += step("habit.create", linkedMapOf("title" to "Study $topic".take(80), "schedule" to mapOf("type" to "daily")), en)
                    var d = today + 1
                    while (d < day && steps.size < 2 + PLAN_MAX_SESSIONS) { steps += step("calendar.add", ev("Study: $topic", d, 1140, 45), en); d += 2 }
                }
                else -> return null
            }
        } catch (e: java.time.DateTimeException) { return null }
        if (steps.none { it["allowed"] == true }) return null
        return linkedMapOf("kind" to kind, "title" to title, "steps" to steps)
    }

    // ------------------------------------------------------------------ monthly review (last 30 days)
    private fun pl(n: Long, w: String) = if (n == 1L) "$n $w" else "$n ${w}s"
    private fun signed(n: Long) = if (n > 0) "+$n" else n.toString()
    private fun num(v: Any?): Long? = (v as? Number)?.toLong()
    private fun msDay(ms: Any?, off: Int): Long? = num(ms)?.let { HubCore.today(it, off) }
    @Suppress("UNCHECKED_CAST") private fun maps(v: Any?): List<Map<String, Any?>> = (v as? List<*>)?.filterIsInstance<Map<String, Any?>>() ?: emptyList()

    /** Elapsed time of a focus session map (backend/focus_core.elapsed). */
    private fun elapsed(s: Map<String, Any?>, now: Long): Long {
        val end = num(s["ended_at"]) ?: num(s["paused_at"]) ?: now
        return maxOf(0, minOf(num(s["planned_ms"]) ?: 0, end - (num(s["started_at"]) ?: 0) - (num(s["paused_total_ms"]) ?: 0)))
    }

    fun monthly(inp: Map<String, Any?>, today: Long): Map<String, Any?> {
        val off = num(inp["offset"])?.toInt() ?: 0
        val lo = today - 29; val prevLo = today - 59
        val events = maps(inp["events"])
        val learn = mapOf("this" to SkillsCore.period(events, lo, today), "last" to SkillsCore.period(events, prevLo, lo - 1))
        fun focusIn(a: Long, b: Long): Map<String, Any?> {
            var s = 0L; var m = 0L
            for (h in maps(inp["focus"])) {
                val end = num(h["ended_at"])
                if (h["kind"] == "focus" && h["state"] == "completed" && end != null) {
                    val d = HubCore.today(end, off)
                    if (d in a..b) { s++; m += (elapsed(h, end) + FOCUS_HALF) / 60_000L }
                }
            }
            return mapOf("sessions" to s, "minutes" to m)
        }
        val focus = mapOf("this" to focusIn(lo, today), "last" to focusIn(prevLo, lo - 1))
        val goals = maps(inp["goals"]).filter { it["status"] != "archived" }
        val active = goals.filter { (it["status"] ?: "active") == "active" }
        val doneRecent = goals.count { it["status"] == "done" && (msDay(it["updated_at"], off) ?: -1) >= lo }.toLong()
        var overdue = 0L
        for (g in active) { val td = g["target_date"] as? String
            if (!td.isNullOrEmpty()) runCatching { if (HubCore.dayOf(td) < today) overdue++ } }
        val avg = if (active.isNotEmpty()) (active.sumOf { HubCore.goalProgress(it) } * 2 + active.size) / (2 * active.size) else null
        val habits = maps(inp["habits"]).filter { it["archived"] != true }.map { h ->
            val st = HubCore.habitStats(h, today)
            linkedMapOf<String, Any?>("id" to h["id"], "title" to h["title"], "rate_30" to st.rate30, "week_done" to st.weekDone, "week_target" to st.weekTarget)
        }.sortedWith(compareBy<Map<String, Any?>> { -((it["rate_30"] as? Int) ?: -1) }.thenBy { (it["title"] as? String) ?: "" })
        var done = 0L; var undone = 0L
        for (e in maps(inp["actions"])) {
            val d = msDay(e["at"], off) ?: continue
            if (d in lo..today) when (e["status"]) { "done" -> done++; "undone" -> { undone++; done++ } }
        }
        val hl = mutableListOf<String>()
        val lt = learn["this"]!!; val ll = learn["last"]!!
        val ad = (lt["active_days"] as Number).toLong()
        if (ad > 0) { val diff = ad - (ll["active_days"] as Number).toLong()
            hl += "You studied on ${pl(ad, "day")}" + if (diff != 0L) " (${signed(diff)} vs the 30 days before)." else " (same as the 30 days before)." }
        val ans = (lt["answered"] as Number).toLong()
        if (ans > 0) hl += "${pl(ans, "practice answer")}, ${lt["accuracy"]}% correct."
        val fm = focus["this"]!!["minutes"] as Long
        if (fm > 0) hl += "$fm minutes of focus in ${pl(focus["this"]!!["sessions"] as Long, "session")}."
        if (doneRecent > 0) hl += "${pl(doneRecent, "goal")} completed."
        if (overdue > 0) hl += "${pl(overdue, "goal")} past the target date."
        habits.firstOrNull { ((it["rate_30"] as? Int) ?: 0) != 0 }?.let { hl += "Best habit: \"${it["title"]}\" (${it["rate_30"]}% of due days)." }
        if (hl.isEmpty()) hl += "Nothing recorded in the last 30 days yet. Study, focus, goals and habits will appear here."
        return linkedMapOf("from" to HubCore.isoOf(lo), "to" to HubCore.isoOf(today), "learning" to learn, "focus" to focus,
            "goals" to linkedMapOf("active" to active.size, "done_recent" to doneRecent, "overdue" to overdue, "avg_progress" to avg),
            "habits" to habits, "actions" to linkedMapOf("done" to done, "undone" to undone), "highlights" to hl.take(6))
    }
    private const val FOCUS_HALF = 30_000L

    // ------------------------------------------------------------------ habit reminders
    fun cleanRemind(v: Any?): String? {
        if (v == null || v == "") return null
        val m = HM.matchEntire(v.toString().trim()) ?: throw IllegalArgumentException("Use a reminder time like 08:30.")
        return "%02d:%s".format(java.util.Locale.ROOT, m.groupValues[1].toInt(), m.groupValues[2])
    }

    fun dueReminders(habits: List<Map<String, Any?>>, today: Long, nowMin: Int, fired: List<String>): List<Map<String, Any?>> {
        val iso = HubCore.isoOf(today)
        return habits.mapNotNull { h ->
            val r = h["remind"]
            if (h["archived"] == true || r == null || r == "") return@mapNotNull null
            val hm = runCatching { cleanRemind(r) }.getOrNull() ?: return@mapNotNull null
            val mins = hm.take(2).toInt() * 60 + hm.drop(3).toInt(); val key = "${h["id"]}|$iso"
            if (mins <= nowMin && key !in fired && HubCore.habitStats(h, today).dueToday)
                linkedMapOf("id" to h["id"], "title" to h["title"], "key" to key, "time" to hm) else null
        }
    }
    fun pruneFired(fired: List<String>, today: Long): List<String> { val iso = HubCore.isoOf(today); return fired.filter { it.endsWith("|$iso") } }

    // ------------------------------------------------------------------ honest answers (8.0 reliability fix)
    const val ACTION_CLAIM_NOTE = "Note from Abhify: nothing was actually created or changed. The AI only wrote text; no action ran. " +
        "To let Abhi do this, turn on Abhi actions in the Privacy Center and ask with a phrase like " +
        "\"add event Dentist tomorrow at 9am\" or \"add goal …\"."
    private val CLAIM_PATTERNS = listOf(
        Regex("\\bi(?:'ve| have| just)\\s+(?:successfully\\s+)?(?:created|added|scheduled|set up|set|saved|booked|logged|started|deleted|removed|updated|cancell?ed|marked|checked off)\\b", RegexOption.IGNORE_CASE),
        Regex("^[\\s>*_#✅✔-]*(?:task|to-?do|reminder|event|meeting|appointment|goal|habit|alarm|timer|focus session)s?\\b[\\s*_]*(?:has been|have been|was|were|is now)?\\s*(?:successfully\\s+)?(?:created|added|scheduled|set|saved|booked|started)\\b",
            setOf(RegexOption.IGNORE_CASE, RegexOption.MULTILINE)),
        Regex("\\b(?:task|to-?do|reminder|event|meeting|appointment|goal|habit|alarm|timer)s?\\b[^.!?\\n]{0,40}?\\b(?:has|have)\\s+been\\s+(?:successfully\\s+)?(?:created|added|scheduled|saved|booked|set)\\b", RegexOption.IGNORE_CASE))
    fun claimsAction(text: String?): Boolean { val t = text ?: ""; return CLAIM_PATTERNS.any { it.containsMatchIn(t) } }
    /** (answer, flagged): when an answer claims an app action but no tool ran, the note is appended once. */
    fun honestAnswer(answer: String?, toolsUsed: List<String>?): Pair<String, Boolean> {
        val a = answer ?: ""
        if (!toolsUsed.isNullOrEmpty() || a.contains(ACTION_CLAIM_NOTE) || !claimsAction(a)) return a to false
        return (a.trimEnd() + "\n\n> " + ACTION_CLAIM_NOTE) to true
    }
}
