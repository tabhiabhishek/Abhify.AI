package ai.abhify.android.hub

import ai.abhify.android.productivity.IcsCore
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneOffset

/**
 * 7.5 Personal Intelligence Hub rules on this phone: the same rules as backend/hub_core.py and frontend/hub-core.js (shared
 * cases in backend/tests/data/hub_cases.json). Pure. Goals, habits and events are Maps with the same keys as the reference.
 * Days are epoch days (1970-01-01 was a Thursday); check-ins are local dates "YYYY-MM-DD".
 */
object HubCore {
    const val MIN = 60_000L
    const val DAY = 86_400_000L
    const val EDIT_WINDOW_DAYS = 7

    fun dayOf(iso: String): Long = LocalDate.parse(iso.take(10)).toEpochDay()
    fun isoOf(day: Long): String = LocalDate.ofEpochDay(day).toString()
    fun today(now: Long, offsetMin: Int = 0): Long = Math.floorDiv(now + offsetMin * MIN, DAY)
    fun weekday(day: Long): Int = Math.floorMod(day + 3, 7L).toInt()
    fun weekOf(day: Long): Long = Math.floorDiv(day + 3, 7L)
    fun pct(done: Int, total: Int): Int = (done * 200 + total) / (2 * total)

    private fun num(v: Any?): Int? = (v as? Number)?.toInt()
    private fun str(v: Any?): String? = v as? String
    @Suppress("UNCHECKED_CAST") private fun maps(v: Any?): List<Map<String, Any?>> = (v as? List<*>)?.filterIsInstance<Map<String, Any?>>() ?: emptyList()

    // ---------------------------------------------------------------- goals
    fun goalProgress(goal: Map<String, Any?>): Int {
        val ms = maps(goal["milestones"])
        if (ms.isNotEmpty()) return pct(ms.count { it["done"] == true }, ms.size)
        return (num(goal["progress"]) ?: 0).coerceIn(0, 100)
    }

    fun validateGoal(goal: Map<String, Any?>): Map<String, Any?> {
        val title = str(goal["title"]).orEmpty().trim()
        require(title.isNotEmpty()) { "Give the goal a title." }
        str(goal["target_date"])?.takeIf { it.isNotEmpty() }?.let { require(runCatching { dayOf(it) }.isSuccess) { "Use a YYYY-MM-DD date." } }
        require((str(goal["status"]) ?: "active") in listOf("active", "done", "archived")) { "Unknown goal status." }
        return goal + mapOf("title" to title.take(120), "why" to str(goal["why"]).orEmpty().trim().take(500))
    }

    // ---------------------------------------------------------------- habits
    @Suppress("UNCHECKED_CAST") private fun schedule(h: Map<String, Any?>): Map<String, Any?> = (h["schedule"] as? Map<String, Any?>) ?: mapOf("type" to "daily")

    fun isDue(habit: Map<String, Any?>, day: Long): Boolean {
        val s = schedule(habit)
        return if (s["type"] == "weekdays") (s["days"] as? List<*>).orEmpty().mapNotNull { num(it) }.contains(weekday(day)) else true
    }

    fun validateHabit(habit: Map<String, Any?>): Map<String, Any?> {
        val title = str(habit["title"]).orEmpty().trim()
        require(title.isNotEmpty()) { "Give the habit a name." }
        val s = schedule(habit)
        val clean: Map<String, Any?> = when (s["type"]) {
            "weekdays" -> { val days = (s["days"] as? List<*>).orEmpty().mapNotNull { num(it) }.toSortedSet().toList()
                require(days.isNotEmpty() && days.all { it in 0..6 }) { "Choose at least one weekday." }; mapOf("type" to "weekdays", "days" to days) }
            "weekly" -> { val t = num(s["times"]) ?: 0; require(t in 1..7) { "Choose between 1 and 7 times a week." }; mapOf("type" to "weekly", "times" to t) }
            "daily" -> mapOf("type" to "daily")
            else -> throw IllegalArgumentException("Unknown schedule.")
        }
        return habit + mapOf("title" to title.take(80), "schedule" to clean)
    }

    fun canCheck(day: Long, todayDay: Long): Boolean = todayDay - day in 0..EDIT_WINDOW_DAYS.toLong()

    fun toggle(checkins: List<String>, iso: String, todayDay: Long): List<String> {
        val d = dayOf(iso)
        require(canCheck(d, todayDay)) { "Only today and the last 7 days can be changed." }
        val have = checkins.toSortedSet(); val key = isoOf(d)
        return if (key in have) have.filter { it != key } else (have + key).sorted()
    }

    data class HabitStats(val unit: String, val current: Int, val best: Int, val doneToday: Boolean, val dueToday: Boolean,
                          val weekDone: Int?, val weekTarget: Int?, val rate7: Int?, val rate30: Int?) {
        fun toMap(): Map<String, Any?> = mapOf("unit" to unit, "current" to current, "best" to best, "done_today" to doneToday, "due_today" to dueToday,
            "week_done" to weekDone, "week_target" to weekTarget, "rate_7" to rate7, "rate_30" to rate30)
    }

    fun habitStats(habit: Map<String, Any?>, todayDay: Long): HabitStats {
        val done = (habit["checkins"] as? List<*>).orEmpty().mapNotNull { str(it) }.map(::dayOf).toSet()
        var created = str(habit["created"])?.takeIf { it.isNotEmpty() }?.let(::dayOf) ?: (done.minOrNull() ?: todayDay)
        done.minOrNull()?.let { created = minOf(created, it) }
        val s = schedule(habit)
        val doneToday = todayDay in done
        if (s["type"] == "weekly") {
            val target = num(s["times"]) ?: 1
            val counts = HashMap<Long, Int>()
            for (d in done) if (d <= todayDay) counts.merge(weekOf(d), 1, Int::plus)
            val thisWeek = weekOf(todayDay)
            fun met(w: Long) = (counts[w] ?: 0) >= target
            var w = if (met(thisWeek)) thisWeek else thisWeek - 1; var current = 0
            while (w >= weekOf(created) && met(w)) { current++; w-- }
            var best = 0; var run = 0
            for (x in weekOf(created)..thisWeek) { run = if (met(x)) run + 1 else if (x == thisWeek) run else 0; best = maxOf(best, run) }
            return HabitStats("weeks", current, best, doneToday, (counts[thisWeek] ?: 0) < target && !doneToday, counts[thisWeek] ?: 0, target, null, null)
        }
        fun dueDays(lo: Long, hi: Long) = (maxOf(lo, created)..hi).filter { isDue(habit, it) && !(it == todayDay && it !in done) }
        var current = 0
        var d = if (doneToday || !isDue(habit, todayDay)) todayDay else todayDay - 1
        while (d >= created) { if (isDue(habit, d)) { if (d !in done) break; current++ }; d-- }
        var best = 0; var run = 0
        for (x in dueDays(created, todayDay)) { run = if (x in done) run + 1 else 0; best = maxOf(best, run) }
        fun rate(n: Int): Int? { val ds = dueDays(todayDay - n + 1, todayDay); return if (ds.isEmpty()) null else pct(ds.count { it in done }, ds.size) }
        return HabitStats("days", current, best, doneToday, isDue(habit, todayDay) && !doneToday, null, null, rate(7), rate(30))
    }

    // ---------------------------------------------------------------- agenda
    data class Item(val title: String, val allDay: Boolean, val start: String?, val end: String?, val location: String) {
        fun toMap(): Map<String, Any?> = mapOf("title" to title, "all_day" to allDay, "start" to start, "end" to end, "location" to location)
    }

    private fun wallMs(local: String): Long = LocalDateTime.parse(local.take(19)).toEpochSecond(ZoneOffset.UTC) * 1000
    private fun hhmm(ms: Long): String { val m = Math.floorMod(ms, DAY) / MIN; return String.format(java.util.Locale.ROOT, "%02d:%02d", m / 60, m % 60) }

    fun agenda(events: List<Map<String, Any?>>, now: Long, offsetMin: Int = 0): List<Item> {
        val t = today(now, offsetMin); val until = isoOf(t + 2)
        val out = ArrayList<Pair<Long, Item>>()
        for (e in events) {
            val occ = IcsCore.expand(e, 5000, until)
            val title = str(e["title"])?.takeIf { it.isNotEmpty() } ?: "(no title)"; val loc = str(e["location"]).orEmpty()
            if (e["all_day"] == true) {
                val span = str(e["end"])?.let { maxOf(1L, dayOf(it) - dayOf(e["start"] as String)) } ?: 1L
                if (occ.any { dayOf(it) <= t && t < dayOf(it) + span }) out += -1L to Item(title, true, null, null, loc)
                continue
            }
            val dur = str(e["end"])?.let { wallMs(it) - wallMs(e["start"] as String) } ?: 0L
            val shift = num(e["offset"])?.let { (offsetMin - it) * MIN } ?: 0L
            for (o in occ) {
                val st = wallMs(o) + shift
                if (Math.floorDiv(st, DAY) == t) out += Math.floorMod(st, DAY) to Item(title, false, hhmm(st), if (dur > 0) hhmm(st + dur) else null, loc)
            }
        }
        return out.sortedWith(compareBy<Pair<Long, Item>>({ it.first }, { it.second.title.lowercase() })).map { it.second }
    }

    // ---------------------------------------------------------------- briefing sections
    data class Line(val text: String, val source: String)
    data class Section(val id: String, val title: String, val items: List<Line>) {
        fun toMap(): Map<String, Any?> = mapOf("id" to id, "title" to title, "items" to items.map { mapOf("text" to it.text, "source" to it.source) })
    }

    private fun plural(n: Int, w: String) = if (n == 1) "$n $w" else "$n ${w}s"

    /** Inputs as in the reference: now, offset_min, events, focus (map or null), goals, habits, study, memories (null = permission off). */
    fun sections(inp: Map<String, Any?>): List<Section> {
        val now = (inp["now"] as Number).toLong(); val off = num(inp["offset_min"]) ?: 0
        val t = today(now, off); val tIso = isoOf(t)
        val out = ArrayList<Section>()
        fun sec(id: String, title: String, items: List<Line>) { if (items.isNotEmpty()) out += Section(id, title, items) }

        val ag = agenda(maps(inp["events"]), now, off)
        val cal = "your imported calendar"
        val agItems = ag.take(6).map { Line((if (it.allDay) "All day · " else it.start + (it.end?.let { e -> "–$e" } ?: "") + " · ") + it.title, cal) }.toMutableList()
        if (ag.size > 6) agItems += Line("+${ag.size - 6} more", cal)
        sec("agenda", "Today's agenda", agItems)

        @Suppress("UNCHECKED_CAST") val f = inp["focus"] as? Map<String, Any?>
        if (f != null && (num(f["week_minutes"]) ?: 0) != 0)
            sec("focus", "Focus", listOf(Line("Today: ${num(f["today_minutes"])} min in ${plural(num(f["today_sessions"]) ?: 0, "session")}", "Focus Mode"),
                Line("Last 7 days: ${num(f["week_minutes"])} min", "Focus Mode")))

        val allGoals = maps(inp["goals"])
        val goals = allGoals.filter { (str(it["status"]) ?: "active") == "active" }
            .sortedWith(compareBy({ str(it["target_date"])?.takeIf { d -> d.isNotEmpty() } ?: "9999-12-31" }, { (it["title"] as String).lowercase() }))
        val gItems = goals.take(3).map { g -> val td = str(g["target_date"])?.takeIf { it.isNotEmpty() }
            val due = if (td == null) "" else if (td >= tIso) " · due $td" else " · overdue since $td"
            Line("${g["title"]} — ${goalProgress(g)}%$due", "your goals") }.toMutableList()
        if (goals.size > 3) gItems += Line("+${goals.size - 3} more active", "your goals")
        sec("goals", "Goals", gItems)

        val habits = maps(inp["habits"]).filter { it["archived"] != true }
        if (habits.isNotEmpty()) {
            val st = habits.map { it to habitStats(it, t) }
            val todo = st.filter { it.second.dueToday }.map { it.first["title"] as String }
            val done = st.filter { it.second.doneToday }.map { it.first["title"] as String }
            val items = ArrayList<Line>()
            if (todo.isNotEmpty()) items += Line("Still to do today: " + todo.joinToString(", "), "your habits")
            if (done.isNotEmpty()) items += Line("Done today: " + done.joinToString(", "), "your habits")
            if (items.isEmpty()) items += Line("Nothing due today.", "your habits")
            st.filter { it.second.current >= 2 }.sortedWith(compareBy({ -it.second.current }, { (it.first["title"] as String).lowercase() })).firstOrNull()?.let {
                items += Line("${it.first["title"]}: ${it.second.current}-${it.second.unit.dropLast(1)} streak", "your habits") }
            sec("habits", "Habits", items)
        }

        val study = maps(inp["study"]).filter { (num(it["total"]) ?: 0) != 0 }
        sec("study", "Study", study.take(3).map { c -> val sk = num(c["streak"]) ?: 0
            Line("${c["title"]} — ${num(c["done"])}/${num(c["total"])} lessons" + (if (sk >= 2) " · $sk-day streak" else ""), "Study courses") })

        if (inp["memories"] != null) {
            val titles = allGoals.map { (it["title"] as String).trim().lowercase() }.toSet()
            val picked = maps(inp["memories"]).map { str(it["text"]).orEmpty().trim() }.filter { it.isNotEmpty() && it.lowercase() !in titles }.take(2)
            sec("memories", "From your memories", picked.map { Line(if (it.length > 140) it.take(137) + "..." else it, "saved memory (goal)") })
        }
        return out
    }
}
