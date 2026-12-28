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
    /** 10.1.0-dev.3: [hidden] = a retired bundle (kept for courses already started, never offered); [group] = a heading in Courses. */
    data class Track(val id: String, val title: String, val modules: List<Module>, val hidden: Boolean = false, val group: String? = null)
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
            if (tr.hidden && tr.id !in started) return@forEachIndexed          // 10.1.0-dev.3: a retired bundle only for those who started it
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

    // ---------------------------------------------------------------- job check (dev.4)
    /** One skill a job asks for that you don't have yet, with the module that teaches it best and your course for it. */
    data class Gap(val skill: String, val status: String?, val score: Int?, val required: Boolean, val link: Link?, val courseId: String?)
    data class Course(val id: String, val track: String?)

    /** [match] is a SkillsCore.jobMatch result (required / preferred rows of skill, status, score). Required first, missing
     *  before weak, then the job's order. */
    @Suppress("UNCHECKED_CAST")
    fun jobGaps(match: Map<String, Any?>, tracks: List<Track>, courses: List<Course> = emptyList()): List<Gap> {
        val req = (match["required"] as? List<Map<String, Any?>>).orEmpty(); val pref = (match["preferred"] as? List<Map<String, Any?>>).orEmpty()
        val job = (req + pref).map { it["skill"] as String }
        val started = ArrayList<String>(); val byTrack = LinkedHashMap<String, String>()
        courses.forEach { c -> val t = c.track; if (t != null && t !in byTrack) { byTrack[t] = c.id; started += t } }
        val rows = ArrayList<Pair<Boolean, Map<String, Any?>>>(); val seen = HashSet<String>()
        for ((isReq, part) in listOf(true to req, false to pref)) for (r in part) {
            val s = r["skill"] as String
            if (r["status"] == "have" || s in seen) continue
            seen += s; rows += isReq to r
        }
        return rows.sortedBy { (isReq, r) -> (if (isReq) 0 else 2) + (if (r["status"] != "missing") 1 else 0) }.map { (isReq, r) ->
            val link = moduleForSkill(r["skill"] as String, tracks, job, started)
            Gap(r["skill"] as String, r["status"] as String?, (r["score"] as Number?)?.toInt(), isReq, link, link?.let { byTrack[it.track] })
        }
    }

    // ---------------------------------------------------------------- course practice interview (dev.3)
    /** One practice-interview question: technical (from the written bank, or a lesson when a course has none) or behavioural. */
    data class IQ(val kind: String, val id: String? = null, val module: String? = null, val skill: String? = null, val question: String,
                  val outline: List<String> = emptyList(), val competency: String? = null)
    data class BankQ(val id: String, val module: String, val q: String, val outline: List<String>)
    data class Comp(val id: String, val question: String)
    data class Mod(val id: String, val title: String, val lessons: List<Pair<String, String>>)   // lesson id to title

    private fun <T> roundRobin(groups: List<List<T>>): List<T> {
        val out = ArrayList<T>(); var k = 0
        while (groups.any { k < it.size }) { groups.forEach { if (k < it.size) out += it[k] }; k++ }
        return out
    }

    /** Written questions not asked before first, spread across modules; a course without written questions gets one per
     *  lesson; about one STAR question in four, after every third technical one. */
    fun interviewQuestions(bank: Map<String, List<BankQ>>, track: String?, modules: List<Mod>, moduleId: String? = null, count: Int = 6,
                           asked: List<String> = emptyList(), competencies: List<Comp> = emptyList(), sessionNo: Int = 0): List<IQ> {
        val n = count.coerceIn(3, 12)
        val mods = modules.filter { moduleId == null || it.id == moduleId }
        val titles = modules.associate { it.id to it.title }
        var pool = (bank[track.orEmpty()] ?: emptyList()).filter { it.module in titles && (moduleId == null || it.module == moduleId) }
            .map { IQ("technical", it.id, it.module, titles[it.module], it.q, it.outline) }
        if (pool.isEmpty()) pool = mods.flatMap { m -> m.lessons.map { (lid, lt) ->
            IQ("technical", "lesson:$lid", m.id, titles[m.id], "Explain $lt, and give an example of where you would use it.") } }
        val seen = asked.toSet(); val order = mods.map { it.id }
        fun groups(qs: List<IQ>) = order.map { mid -> qs.filter { it.module == mid } }
        val ranked = roundRobin(groups(pool.filter { it.id !in seen })) + roundRobin(groups(pool.filter { it.id in seen }))
        val nBeh = if (competencies.isEmpty()) 0 else minOf(competencies.size, maxOf(1, n / 4))
        val tech = ranked.take(n - nBeh)
        val beh = (0 until nBeh).map { k -> val c = competencies[(sessionNo + k) % competencies.size]; IQ("behavioural", question = c.question, competency = c.id) }
        val out = ArrayList<IQ>(); var b = 0
        tech.forEachIndexed { k, q -> out += q; if ((k + 1) % 3 == 0 && b < beh.size) out += beh[b++] }
        return out + beh.drop(b)
    }

    /** assets/interview_bank.json (the same file as Windows and the Web): course id to its written questions. */
    fun bank(json: String): Map<String, List<BankQ>> {
        val c = org.json.JSONObject(json).getJSONObject("courses")
        return c.keys().asSequence().associateWith { k -> val a = c.getJSONArray(k); (0 until a.length()).map { a.getJSONObject(it) }.map { q ->
            val o = q.optJSONArray("outline"); BankQ(q.getString("id"), q.getString("module"), q.getString("q"), (0 until (o?.length() ?: 0)).map { o!!.getString(it) }) } }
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

    /** A chart's text for screen readers. [series] is (label, n). */
    fun barsText(series: List<Pair<String, Int>>, what: String): String {
        val total = series.sumOf { it.second }
        if (total == 0) return "$what: none yet."
        val top = series.reduce { b, x -> if (x.second > b.second) x else b }
        return "$what: $total in all, most on ${top.first} (${top.second})."
    }

    // ---------------------------------------------------------------- the Learning progress page (dev.5)
    data class CourseIn(val id: String, val title: String, val done: Int, val total: Int)
    data class InterviewIn(val course: String, val title: String?, val day: String, val percent: Int?)
    data class DashIn(val courses: List<CourseIn> = emptyList(), val reviewItems: List<Item> = emptyList(), val reviewLog: List<LogEntry> = emptyList(),
                      val lessonDays: List<String> = emptyList(), val interviews: List<InterviewIn> = emptyList(), val activeDays: List<String> = emptyList())
    data class CourseOut(val id: String, val title: String, val done: Int, val total: Int, val percent: Int)
    data class InterviewOut(val course: String, val title: String, val scores: List<Int>, val trend: String?)
    data class Dashboard(val courses: List<CourseOut>, val due: Int, val waiting: Int, val stats: Stats, val forecast: List<Int>, val perDay: List<Day>,
                         val perDayText: String, val perWeek: List<Week>, val perWeekText: String, val lessonsTotal: Int, val interviews: List<InterviewOut>,
                         val calendar: List<Day>, val activeDays: Int, val calendarText: String)

    fun dashboard(inp: DashIn, today: String): Dashboard {
        val reviews = inp.reviewLog.map { Event(it.day, 1) }
        val lessons = inp.lessonDays.map { Event(it, 1) }
        val ivs = inp.interviews.filter { it.percent != null }.sortedBy { it.day }                // stable, as Python
        val counts = LinkedHashMap<String, Int>()
        (reviews + lessons + ivs.map { Event(it.day, 1) }).forEach { counts[it.day] = (counts[it.day] ?: 0) + it.n }
        inp.activeDays.toSet().forEach { counts.putIfAbsent(it, 1) }
        val cal = calendar(counts.map { (k, v) -> Event(k, v) }, today)
        val perDay = daySeries(reviews, today, 14); val perWeek = weekSeries(lessons, today, 8); val q = dueQueue(inp.reviewItems, today)
        val groups = LinkedHashMap<String, Pair<String, MutableList<Int>>>()
        ivs.forEach { x -> groups.getOrPut(x.course) { (x.title ?: x.course) to ArrayList() }.second += x.percent!! }
        val interviews = groups.map { (k, v) -> val s = v.second.takeLast(10); InterviewOut(k, v.first, s, trend(s.map { it.toDouble() }, 5.0)) }
        val courses = inp.courses.map { c -> CourseOut(c.id, c.title, c.done, c.total, if (c.total > 0) roundDays(100.0 * c.done / c.total) else 0) }
        val active = cal.count { it.n > 0 }
        return Dashboard(courses, q.today.size, q.waiting, reviewStats(inp.reviewLog, today), forecast(inp.reviewItems, today, 30), perDay,
            barsText(perDay.map { it.day to it.n }, "Reviews per day, last 14 days"), perWeek,
            barsText(perWeek.map { it.start to it.n }, "Lessons finished per week, last 8 weeks"), lessons.size, interviews, cal, active,
            "Active on $active of the last 84 days.")
    }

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
            }, t.optBoolean("hidden", false), t.optString("group").ifBlank { null })
        }
    }
}
