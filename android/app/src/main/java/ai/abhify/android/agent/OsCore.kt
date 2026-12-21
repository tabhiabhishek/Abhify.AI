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

    // ------------------------------------------------------------------ 8.3 weekly progress (this week vs the week before)
    /**
     * The last 7 days (today-6 .. today) next to the 7 days before, from the same records as [monthly]: study (skills events),
     * focus sessions, habit check-ins, goals completed and Abhi actions done. Read-only; same rules and cases as
     * backend/os_core.weekly and frontend/os-core.js weekly (backend/tests/data/os_cases.json "weekly").
     */
    fun weekly(inp: Map<String, Any?>, today: Long): Map<String, Any?> {
        val off = num(inp["offset"])?.toInt() ?: 0
        val lo = today - 6; val prevLo = today - 13
        val events = maps(inp["events"])
        val learn = mapOf("this" to SkillsCore.period(events, lo, today), "last" to SkillsCore.period(events, prevLo, lo - 1))
        fun focusIn(a: Long, b: Long): Map<String, Any?> {
            var s = 0L; var m = 0L
            for (h in maps(inp["focus"])) {
                val end = num(h["ended_at"])
                if (h["kind"] == "focus" && h["state"] == "completed" && end != null && HubCore.today(end, off) in a..b) { s++; m += (elapsed(h, end) + FOCUS_HALF) / 60_000L }
            }
            return mapOf("sessions" to s, "minutes" to m)
        }
        val focus = mapOf("this" to focusIn(lo, today), "last" to focusIn(prevLo, lo - 1))
        var hThis = 0L; var hLast = 0L
        for (h in maps(inp["habits"])) {
            if (h["archived"] == true) continue
            for (c in (h["checkins"] as? List<*>).orEmpty()) {
                val d = runCatching { HubCore.dayOf(c.toString()) }.getOrNull() ?: continue
                if (d in lo..today) hThis++ else if (d in prevLo until lo) hLast++
            }
        }
        val goalsDone = maps(inp["goals"]).count { it["status"] == "done" && (msDay(it["updated_at"], off) ?: -1) in lo..today }.toLong()
        var acts = 0L
        for (e in maps(inp["actions"])) { val d = msDay(e["at"], off) ?: continue; if (d in lo..today && (e["status"] == "done" || e["status"] == "undone")) acts++ }
        fun vs(diff: Long) = if (diff != 0L) " (${signed(diff)} vs last week)." else " (same as last week)."
        val hl = mutableListOf<String>()
        val lt = learn["this"]!!; val ll = learn["last"]!!
        val ad = (lt["active_days"] as Number).toLong()
        if (ad > 0) hl += "You studied on ${pl(ad, "day")} this week" + vs(ad - (ll["active_days"] as Number).toLong())
        val ans = (lt["answered"] as Number).toLong()
        if (ans > 0) hl += "${pl(ans, "practice answer")}, ${lt["accuracy"]}% correct."
        val fm = focus["this"]!!["minutes"] as Long
        if (fm > 0) hl += "$fm minutes of focus" + vs(fm - focus["last"]!!["minutes"] as Long)
        if (hThis > 0) hl += pl(hThis, "habit check-in") + vs(hThis - hLast)
        if (goalsDone > 0) hl += "${pl(goalsDone, "goal")} completed."
        if (acts > 0) hl += "${pl(acts, "Abhi action")} done."
        if (hl.isEmpty()) hl += "Nothing recorded this week yet. Study, focus, goals and habits will appear here."
        return linkedMapOf("from" to HubCore.isoOf(lo), "to" to HubCore.isoOf(today), "learning" to learn, "focus" to focus,
            "habits" to linkedMapOf("this" to hThis, "last" to hLast), "goals_done" to goalsDone, "actions_done" to acts, "highlights" to hl.take(6))
    }

    // ------------------------------------------------------------------ 8.3 today's top 3 priorities
    // ---- 8.5 connections: explainable links between your items (same rule as backend/os_core.relate and os-core.js relate)
    val STOP_WORDS: Set<String> = ("that this with from have what your about they will would there their which when were been into more some than them " +
        "then these like just also only over such very make made each most other does here much many well could should after before because while " +
        "where being using used need want know help please thanks thank abhi abhify chat question answer hello okay sure yes").split(" ").filter { it.isNotEmpty() }.toSet()
    const val MAX_LINKS = 20
    private val WORD = Regex("[a-z0-9]+")
    private fun relWords(text: String): Set<String> =
        WORD.findAll(text.lowercase()).map { it.value }.filter { it.length >= 4 && it !in STOP_WORDS && !it.all { ch -> ch in '0'..'9' } }.toSet()

    /** Compares by code point (as Python), not by UTF-16 unit. */
    private fun cpCompare(x: String, y: String): Int {
        val a = x.codePoints().toArray(); val b = y.codePoints().toArray()
        for (i in 0 until minOf(a.size, b.size)) if (a[i] != b[i]) return a[i].compareTo(b[i])
        return a.size.compareTo(b.size)
    }

    /** Items are maps with id, kind, title, text. Returns {links: [{a, b, score, words, reason}], items: {id: {kind, title}}}. */
    fun relate(items: List<Map<String, Any?>>?, limit: Int = MAX_LINKS): Map<String, Any?> {
        val its = (items ?: emptyList()).filter { !(it["id"] as? String).isNullOrEmpty() }.take(400)
        val ws = its.map { relWords("${it["title"] ?: ""} ${it["text"] ?: ""}") }
        val df = HashMap<String, Int>()
        for (w in ws) for (x in w) df[x] = (df[x] ?: 0) + 1
        val cap = maxOf(2, its.size * 3 / 10)
        val links = ArrayList<Map<String, Any?>>()
        for (i in its.indices) for (j in i + 1 until its.size) {
            val shared = ws[i].filter { it in ws[j] && df.getValue(it) in 2..cap }
                .sortedWith(compareBy<String> { df.getValue(it) }.thenComparator { x, y -> cpCompare(x, y) })
            if (shared.size < 2) continue
            val top = shared.take(3)
            links += mapOf("a" to its[i]["id"], "b" to its[j]["id"], "score" to shared.size, "words" to top, "reason" to "Both mention " + top.joinToString(", "))
        }
        val sorted = links.sortedWith(compareBy<Map<String, Any?>> { -(it["score"] as Int) }.thenComparator { x, y -> cpCompare(x["a"] as String, y["a"] as String) }
            .thenComparator { x, y -> cpCompare(x["b"] as String, y["b"] as String) }).take(limit)
        val used = sorted.flatMap { listOf(it["a"], it["b"]) }.toSet()
        val out = LinkedHashMap<String, Any?>()
        for (it in its) if (it["id"] in used) out[it["id"] as String] = mapOf("kind" to it["kind"], "title" to it["title"])
        return mapOf("links" to sorted, "items" to out)
    }

    // ---------------------------------------------------------------- 9.2 Phase 3: the personal knowledge graph
    // Same rules and cases as backend/os_core.graph and os-core.js graph (backend/tests/data/graph_cases.json). Pure.
    val REL_LABEL = mapOf("in_project" to "is part of", "for_project" to "is a goal for", "for_goal" to "belongs to", "for_skill" to "practises",
        "in_workspace" to "is a note in")
    private val KIND_ORDER = mapOf("yours" to 0, "recorded" to 1, "confirmed" to 2, "suggested" to 3)
    const val GRAPH_MAX = 60

    fun pairKey(a: String, b: String): String = if (cpCompare(a, b) <= 0) "$a|$b" else "$b|$a"
    private fun cpTake(s: String, n: Int): String = if (s.codePointCount(0, s.length) > n) s.substring(0, s.offsetByCodePoints(0, n)) else s

    /** {added: [{a, b, note}], confirmed: ["a|b"], hidden: ["a|b"]}: keys in one order (8.9 hid links as a|b in list order), no repeats. */
    fun cleanCorrections(c: Any?): Map<String, List<Any>> {
        val m = c as? Map<*, *> ?: emptyMap<String, Any?>()
        val added = (m["added"] as? List<*>).orEmpty().mapNotNull { x ->
            val o = x as? Map<*, *> ?: return@mapNotNull null
            if (!truthy(o["a"]) || !truthy(o["b"]) || o["a"] == o["b"]) return@mapNotNull null
            mapOf("a" to o["a"].toString(), "b" to o["b"].toString(), "note" to cpTake(o["note"]?.takeIf { truthy(it) }?.toString() ?: "", 200))
        }.take(500)
        fun keys(v: Any?): List<String> {
            val out = ArrayList<String>()
            for (k in (v as? List<*>).orEmpty().take(500)) {
                val s = k.toString(); val i = s.indexOf('|')
                if (i < 0) continue
                val a = s.substring(0, i); val b = s.substring(i + 1)
                if (a.isNotEmpty() && b.isNotEmpty() && a != b && pairKey(a, b) !in out) out += pairKey(a, b)
            }
            return out
        }
        return mapOf("added" to added, "confirmed" to keys(m["confirmed"]), "hidden" to keys(m["hidden"]))
    }

    /**
     * Items are maps with id, kind, title, text, at (ms, optional) and links ([{to, rel}], facts the app stores). Returns
     * {links: [{a, b, kind, reason, score, rel?}], total, counts, corrections (cleaned; save it when pruned > 0), pruned,
     * items: {id: {kind, title, at}}}. Kinds strongest first: yours, recorded, confirmed, suggested (shared words, a guess).
     */
    @Suppress("UNCHECKED_CAST")
    fun graph(items: List<Map<String, Any?>>?, corrections: Any? = null, q: String = "", kinds: List<String>? = null,
              since: Long? = null, until: Long? = null, focus: String? = null, limit: Int = GRAPH_MAX): Map<String, Any?> {
        val its = (items ?: emptyList()).filter { !(it["id"] as? String).isNullOrEmpty() }.take(400)
        val by = LinkedHashMap<String, Map<String, Any?>>(); for (it in its) by[it["id"] as String] = it
        val c0 = cleanCorrections(corrections)
        val before = c0.values.sumOf { it.size }
        fun both(k: String): Boolean { val i = k.indexOf('|'); return k.substring(0, i) in by && k.substring(i + 1) in by }
        val added = (c0["added"] as List<Map<String, String>>).filter { it["a"] in by && it["b"] in by }
        val conf = (c0["confirmed"] as List<String>).filter(::both); val hid = (c0["hidden"] as List<String>).filter(::both)
        val pruned = before - (added.size + conf.size + hid.size)
        val hidden = hid.toSet(); val confirmed = conf.toSet()
        val out = LinkedHashMap<String, Map<String, Any?>>()
        fun put(a: String, b: String, kind: String, reason: String, score: Int = 0, rel: String? = null) {
            val k = pairKey(a, b)
            if (k in hidden) return
            val cur = out[k]
            if (cur == null || KIND_ORDER.getValue(kind) < KIND_ORDER.getValue(cur["kind"] as String)) {
                val i = k.indexOf('|')
                out[k] = linkedMapOf<String, Any?>("a" to k.substring(0, i), "b" to k.substring(i + 1), "kind" to kind, "reason" to reason, "score" to score)
                    .apply { if (!rel.isNullOrEmpty()) put("rel", rel) }
            }
        }
        for (x in added) put(x.getValue("a"), x.getValue("b"), "yours", "Linked by you" + (x["note"]?.takeIf { it.isNotEmpty() }?.let { ": $it" } ?: ""))
        for (it in its) {
            val id = it["id"] as String
            for (r in (it["links"] as? List<*>).orEmpty()) {
                val rm = r as? Map<*, *> ?: continue
                val to = rm["to"] as? String ?: continue
                val rel = rm["rel"] as? String
                if (to in by && to != id) {
                    val t1 = (it["title"] as? String)?.takeIf { s -> s.isNotEmpty() } ?: id
                    val t2 = (by.getValue(to)["title"] as? String)?.takeIf { s -> s.isNotEmpty() } ?: to
                    put(id, to, "recorded", "$t1 ${REL_LABEL[rel] ?: "is linked to"} $t2", 0, rel)
                }
            }
        }
        for (l in relate(its, Int.MAX_VALUE)["links"] as List<Map<String, Any?>>) {
            val a = l["a"] as String; val b = l["b"] as String
            put(a, b, if (pairKey(a, b) in confirmed) "confirmed" else "suggested", l["reason"] as String, l["score"] as Int)
        }
        val words = WORD.findAll(q.lowercase()).map { it.value }.toList()
        val ks = kinds.orEmpty().toSet()
        fun at(e: Map<String, Any?>) = (e["at"] as? Number)?.toLong()
        fun keep(l: Map<String, Any?>): Boolean {
            val ends = listOf(by.getValue(l["a"] as String), by.getValue(l["b"] as String))
            if (!focus.isNullOrEmpty() && focus != l["a"] && focus != l["b"]) return false
            if (ks.isNotEmpty() && ends.none { it["kind"] in ks }) return false
            if ((since != null || until != null) && ends.none { e -> at(e)?.let { t -> (since == null || t >= since) && (until == null || t <= until) } == true }) return false
            if (words.isNotEmpty()) {
                val hay = "${ends[0]["title"] ?: ""} ${ends[1]["title"] ?: ""} ${l["reason"]}".lowercase()
                if (!words.all { it in hay }) return false
            }
            return true
        }
        val all = out.values.filter(::keep).sortedWith(compareBy<Map<String, Any?>> { KIND_ORDER.getValue(it["kind"] as String) }
            .thenBy { -(it["score"] as Int) }.thenComparator { x, y -> cpCompare(x["a"] as String, y["a"] as String) }
            .thenComparator { x, y -> cpCompare(x["b"] as String, y["b"] as String) })
        val links = all.take(limit)
        val counts = LinkedHashMap<String, Int>(); for (l in links) counts[l["kind"] as String] = (counts[l["kind"] as String] ?: 0) + 1
        val used = links.flatMap { listOf(it["a"] as String, it["b"] as String) }.toSet().sortedWith { x, y -> cpCompare(x, y) }
        val itemsOut = LinkedHashMap<String, Any?>()
        for (i in used) by.getValue(i).let { itemsOut[i] = mapOf("kind" to it["kind"], "title" to it["title"], "at" to it["at"]) }
        return mapOf("links" to links, "total" to all.size, "counts" to counts, "pruned" to pruned, "items" to itemsOut,
            "corrections" to mapOf("added" to added, "confirmed" to conf, "hidden" to hid))
    }

    const val MAX_PRIORITIES = 3
    /** Same rule as backend/os_core.clean_priorities: trimmed (spaces collapsed, <= 120 chars), empties and case-duplicates dropped, more than 3 is an error. */
    fun cleanPriorities(items: List<Any?>?): List<Map<String, Any?>> {
        val out = mutableListOf<Map<String, Any?>>(); val seen = HashSet<String>()
        for (it in items.orEmpty()) {
            val m = it as? Map<*, *>
            val v = if (m != null) m["text"] else it
            val sq = squash(if (v is Boolean) null else v?.toString())
            val t = if (sq.codePointCount(0, sq.length) > 120) sq.substring(0, sq.offsetByCodePoints(0, 120)) else sq   // 120 code points, as Python
            if (t.isEmpty() || !seen.add(t.lowercase())) continue
            out += linkedMapOf("text" to t, "done" to (m?.get("done") == true))
        }
        if (out.size > MAX_PRIORITIES) throw IllegalArgumentException("Up to 3 priorities a day: keep the ones that matter most.")
        return out
    }

    // ------------------------------------------------------------------ 8.6 routines (same rule as backend/os_core and os-core.js)
    const val MAX_ROUTINES = 10
    fun cleanSchedule(v: Any?): Map<String, Any?> {
        val s = v as? Map<*, *> ?: emptyMap<String, Any?>()
        val t = runCatching { cleanRemind(s["time"]) }.getOrNull() ?: throw IllegalArgumentException("Choose a time for the routine, like 08:30.")
        if (s["type"] == "weekdays") {
            val raw = (s["days"] as? List<*>)?.map { d -> when (d) {                                   // whole numbers or digit strings
                is Int -> d; is Long -> d.toInt(); is Number -> if (d.toDouble() % 1.0 == 0.0) d.toInt() else null
                is String -> d.trim().takeIf { x -> x.isNotEmpty() && x.all { it in '0'..'9' } }?.toIntOrNull()
                else -> null } } ?: listOf(null)
            val days = if (raw.any { it == null }) emptyList() else raw.filterNotNull().toSortedSet().toList()
            if (days.isEmpty() || days.any { it < 0 || it > 6 }) throw IllegalArgumentException("Choose at least one weekday.")
            return linkedMapOf("type" to "weekdays", "days" to days, "time" to t)
        }
        if (s["type"] != null && s["type"] != "daily") throw IllegalArgumentException("A routine runs daily or on chosen weekdays.")
        return linkedMapOf("type" to "daily", "time" to t)
    }
    @Suppress("UNCHECKED_CAST")
    fun routineSlot(schedule: Any?, today: Long, nowMin: Int): String? {
        val s = runCatching { cleanSchedule(schedule) }.getOrNull() ?: return null
        if (s["type"] == "weekdays" && HubCore.weekday(today) !in (s["days"] as List<Int>)) return null
        val t = s["time"] as String; val mins = t.substring(0, 2).toInt() * 60 + t.substring(3).toInt()
        return if (mins <= nowMin) "${HubCore.isoOf(today)} $t" else null
    }
    fun dueRoutines(routines: List<Map<String, Any?>>, today: Long, nowMin: Int): List<Map<String, Any?>> = routines.mapNotNull { r ->
        if (r["enabled"] == false) return@mapNotNull null
        val slot = routineSlot(r["schedule"], today, nowMin)
        if (slot != null && r["last_slot"] != slot) linkedMapOf("id" to r["id"], "slot" to slot) else null
    }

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
        Regex("^[\\s>*_#✅✔-]*(?:task|to-?do|reminder|event|meeting|appointment|goal|habit|alarm|timer|focus session)s?\\b[\\s*_]*(?:(?:has been|have been|was|were|is now)\\s*)?(?:successfully\\s+)?(?:created|added|scheduled|set|saved|booked|started)\\b",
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
