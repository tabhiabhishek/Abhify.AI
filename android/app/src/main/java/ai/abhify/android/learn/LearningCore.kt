package ai.abhify.android.learn

import java.time.LocalDate
import java.time.temporal.ChronoUnit

/**
 * 9.8 Learning & Career: the shared rules (port of backend/learning_core.py; backend/tests/data/learning_cases.json
 * pins Python, JS and Kotlin). Pure functions, no I/O:
 * - review (D2): one four-button scheduler (Again / Hard / Good / Easy), the same steps as [Srs] but in whole days, with
 *   migration from the 7.2 ladder (existing cards keep their due day), the Due today queue with a daily cap (D4), a
 *   forecast, a capped review log and statistics;
 * - job gaps (D6): each skill linked to the course module that teaches it best;
 * - dashboard (D7): day and week series, the 12-week calendar and a score trend.
 */
object LearningCore {
    val GRADES = listOf("again", "hard", "good", "easy")
    val LEGACY_STEPS = listOf(1, 3, 7, 14, 30)
    const val EASE_START = 2.5
    const val EASE_MIN = 1.3
    const val EASE_MAX = 3.0
    const val MAX_DAYS = 180.0
    const val DAILY_CAP = 50
    const val LOG_MAX = 5000
    const val MATURE_DAYS = 21.0

    data class State(val interval: Double, val ease: Double, val lapses: Int, val reviews: Int)
    data class Next(val interval: Double, val ease: Double, val lapses: Int, val reviews: Int, val due: String) {
        val state get() = State(interval, ease, lapses, reviews)
    }
    data class Item(val id: String, val due: String?, val retired: Boolean = false)
    data class Queue(val today: List<String>, val waiting: Int)
    data class LogEntry(val day: String, val grade: String, val interval: Double = 0.0)
    data class Stats(val today: Int, val last7: Int, val last30: Int, val retention30: Int?, val streak: Int)
    data class Module(val id: String, val title: String, val skills: List<String>)
    data class Track(val id: String, val title: String, val modules: List<Module>)
    data class Link(val track: String, val module: String, val trackTitle: String, val moduleTitle: String)
    data class Event(val day: String, val n: Int = 1)
    data class Day(val day: String, val n: Int, val level: Int = 0)
    data class Week(val start: String, val n: Int)

    private fun d(s: String) = LocalDate.parse(s)
    private fun plus(today: String, days: Long) = d(today).plusDays(days).toString()
    private fun roundDays(x: Double): Int = (x + 0.5).toInt()

    // ---------------------------------------------------------------- review
    /** A card from before 9.8 (no ease) starts from the interval of its old step. */
    fun srsState(card: Map<String, Any?>): State {
        (card["ease"] as? Number)?.let { e ->
            return State((card["interval"] as? Number)?.toDouble() ?: 0.0, e.toDouble(), (card["lapses"] as? Number)?.toInt() ?: 0, (card["reviews"] as? Number)?.toInt() ?: 0)
        }
        val t = (card["times_right"] as? Number)?.toInt() ?: 0
        val interval = when {
            card["done"] == true || t >= LEGACY_STEPS.size -> LEGACY_STEPS.last().toDouble()
            t > 0 -> LEGACY_STEPS[t].toDouble()
            else -> 0.0
        }
        val lapses = (card["lapses"] as? Number)?.toInt() ?: 0
        return State(interval, EASE_START, lapses, t + lapses)
    }

    fun srsNext(s: State, grade: String, today: String): Next {
        require(grade in GRADES) { "grade must be again, hard, good or easy" }
        var i = s.interval; var e = s.ease; var lapses = s.lapses
        when (grade) {
            "again" -> { i = 0.0; e = maxOf(EASE_MIN, e - 0.20); lapses += 1 }
            "hard" -> { i = maxOf(1.0, i * 1.2); e = maxOf(EASE_MIN, e - 0.15) }
            "good" -> i = if (i < 1.0) 1.0 else if (i < 3.0) 3.0 else i * e
            else -> { i = if (i < 1.0) 3.0 else i * e * 1.3; e = minOf(EASE_MAX, e + 0.15) }
        }
        i = minOf(i, MAX_DAYS)
        val due = if (grade == "again") today else plus(today, maxOf(1, roundDays(i)).toLong())
        return Next(i, e, lapses, s.reviews + 1, due)
    }

    fun legacyGrade(correct: Boolean) = if (correct) "good" else "again"

    /** What is saved after one answer: [srsNext] plus timesRight (right answers in a row) and done = false (nothing is
     *  retired any more). A quiz question missed for the first time comes back tomorrow, as before 9.8. */
    data class Fields(val next: Next, val timesRight: Int, val done: Boolean = false)
    fun reviewFields(card: Map<String, Any?>, grade: String, today: String, quiz: Boolean = false): Fields {
        var n = srsNext(srsState(card), grade, today)
        if (quiz && grade == "again" && ((card["lapses"] as? Number)?.toInt() ?: 0) == 0) n = n.copy(due = plus(today, 1))
        return Fields(n, if (grade == "again") 0 else ((card["times_right"] as? Number)?.toInt() ?: 0) + 1)
    }
    fun mature(interval: Double) = interval >= MATURE_DAYS

    fun dueQueue(items: List<Item>, today: String, cap: Int = DAILY_CAP): Queue {
        val due = items.filter { !it.retired && (it.due == null || it.due <= today) }.sortedWith(compareBy({ it.due ?: "" }, { it.id }))
        return Queue(due.take(cap).map { it.id }, maxOf(0, due.size - cap))
    }

    fun forecast(items: List<Item>, today: String, days: Int = 30): List<Int> {
        val out = IntArray(days)
        for (it in items) {
            if (it.retired) continue
            val k = if (it.due == null) 0L else ChronoUnit.DAYS.between(d(today), d(it.due))
            if (k < days) out[maxOf(0L, k).toInt()] += 1
        }
        return out.toList()
    }

    fun logAppend(log: List<LogEntry>, entry: LogEntry, cap: Int = LOG_MAX): List<LogEntry> = (log + entry).takeLast(cap)

    fun reviewStats(log: List<LogEntry>, today: String): Stats {
        val age = log.map { ChronoUnit.DAYS.between(d(it.day), d(today)) }
        val last30 = log.filterIndexed { k, _ -> age[k] in 0..29 }
        val days = log.map { it.day }.toSet()
        var streak = 0; var day = if (today in days) today else plus(today, -1)
        while (day in days) { streak++; day = plus(day, -1) }
        val kept = last30.count { it.grade != "again" }
        return Stats(age.count { it == 0L }, age.count { it in 0..6 }, last30.size,
            if (last30.isEmpty()) null else Math.round(100.0 * kept / last30.size).toInt(), streak)
    }

    // ---------------------------------------------------------------- "what do I still need for this job?"
    private fun less(a: List<Int>, b: List<Int>): Boolean { for (k in a.indices) { if (a[k] != b[k]) return a[k] < b[k] }; return false }

    /** A course you've started first, then the course covering most of the job's skills, then a module whose title names
     *  the skill, then the more focused module, then catalogue order. */
    fun moduleForSkill(skill: String?, tracks: List<Track>, jobSkills: List<String> = emptyList(), started: List<String> = emptyList()): Link? {
        val s = skill.orEmpty().trim().lowercase()
        if (s.isEmpty()) return null
        val job = jobSkills.map { it.trim().lowercase() }.toSet()
        var best: Link? = null; var key: List<Int>? = null
        tracks.forEachIndexed { ti, tr ->
            val covers = tr.modules.flatMap { m -> m.skills.map { it.lowercase() } }.toSet()
            val affinity = job.count { it in covers }
            tr.modules.forEachIndexed { mi, m ->
                val ms = m.skills.map { it.lowercase() }
                if (s in ms) {
                    val k = listOf(if (tr.id in started) 0 else 1, -affinity, if (m.title.lowercase().contains(s)) 0 else 1, ms.size, ti, mi)
                    if (key == null || less(k, key!!)) { best = Link(tr.id, m.id, tr.title, m.title); key = k }
                }
            }
        }
        return best
    }

    fun gapLinks(gaps: List<String>, tracks: List<Track>, jobSkills: List<String> = emptyList(), started: List<String> = emptyList()) =
        gaps.map { it to moduleForSkill(it, tracks, jobSkills, started) }

    // ---------------------------------------------------------------- dashboard series
    fun daySeries(events: List<Event>, today: String, days: Int): List<Day> {
        val counts = HashMap<String, Int>()
        events.forEach { counts[it.day] = (counts[it.day] ?: 0) + it.n }
        return (days - 1 downTo 0).map { k -> val day = plus(today, -k.toLong()); Day(day, counts[day] ?: 0) }
    }

    fun weekSeries(events: List<Event>, today: String, weeks: Int): List<Week> {
        val days = daySeries(events, today, weeks * 7)
        return (0 until weeks).map { w -> Week(days[w * 7].day, days.subList(w * 7, (w + 1) * 7).sumOf { it.n }) }
    }

    fun heatLevel(n: Int) = when { n <= 0 -> 0; n <= 2 -> 1; n <= 5 -> 2; n <= 9 -> 3; else -> 4 }
    fun calendar(events: List<Event>, today: String, weeks: Int = 12) = daySeries(events, today, weeks * 7).map { it.copy(level = heatLevel(it.n)) }

    fun trend(values: List<Double>, tolerance: Double): String? {
        if (values.size < 2) return null
        val h = values.size / 2
        val a = values.take(h).sum() / h
        val b = values.drop(h).sum() / (values.size - h)
        return if (b - a > tolerance) "up" else if (a - b > tolerance) "down" else "flat"
    }

    /** The course tracks (assets/study_tracks.json, the same file as Windows and the Web) as [Track]s. */
    fun tracks(json: String): List<Track> {
        val a = org.json.JSONObject(json).getJSONArray("tracks")
        return (0 until a.length()).map { a.getJSONObject(it) }.map { t ->
            val ms = t.getJSONArray("modules")
            Track(t.getString("id"), t.optString("title", t.getString("id")), (0 until ms.length()).map { ms.getJSONObject(it) }.map { m ->
                val sk = m.optJSONArray("skills")
                Module(m.getString("id"), m.optString("title", m.getString("id")), (0 until (sk?.length() ?: 0)).map { sk!!.getString(it) })
            })
        }
    }
}
