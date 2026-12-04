package ai.abhify.android.learn

import ai.abhify.android.hub.HubCore

/**
 * 7.6 Learning & Career Intelligence rules on this phone: the same rules as backend/skills_core.py and frontend/skills-core.js
 * (shared cases in backend/tests/data/skills_cases.json). Pure; results are Maps with the reference's keys.
 * My skills: one mastery score per skill derived from what Study and career practice already record (nothing new stored).
 * Weekly report: this week (Monday..today) next to last week. Jobs rules are shared too (Android keeps its own career screens).
 */
object SkillsCore {
    const val W_MCQ = 60; const val W_LESSONS = 30; const val W_CARDS = 10; const val FULL_AFTER = 10
    val STAGES = listOf("saved", "applied", "interview", "offer", "rejected", "withdrawn")
    val ACTIVE = listOf("saved", "applied", "interview")
    const val MAX_JOB_TEXT = 20000
    const val HAVE_AT = 70; const val WEAK_AT = 40

    private fun int(v: Any?): Long = maxOf(0L, (v as? Number)?.toLong() ?: 0L)
    private fun squash(s: Any?): String = (s as? String ?: "").split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
    @Suppress("UNCHECKED_CAST") private fun obj(v: Any?): Map<String, Any?> = (v as? Map<String, Any?>) ?: emptyMap()

    fun level(score: Int): String = if (score < WEAK_AT) "Needs work" else if (score < HAVE_AT) "Developing" else "Strong"
    fun confidence(evidence: Long): String = if (evidence < 5) "low" else if (evidence < 20) "medium" else "high"

    fun scoreOf(answered: Long, correct: Long, lessonsDone: Long, lessonsTotal: Long, cards: Long, learned: Long): Int {
        val parts = mutableListOf<Pair<Long, Long>>()
        if (answered > 0) parts += W_MCQ.toLong() to (correct * minOf(answered, FULL_AFTER.toLong()) * 1000) / (answered * FULL_AFTER)
        if (lessonsTotal > 0) parts += W_LESSONS.toLong() to (minOf(lessonsDone, lessonsTotal) * 1000) / lessonsTotal
        if (cards > 0) parts += W_CARDS.toLong() to (minOf(learned, cards) * 1000) / cards
        if (parts.isEmpty()) return 0
        val w = parts.sumOf { it.first }; val total = parts.sumOf { it.first * it.second }
        return ((total * 200 + w * 1000) / (2 * w * 1000)).toInt()
    }

    fun careerSkills(topic: String?, taxonomy: List<StudyCore.Term>): List<String> {
        val found = StudyCore.findSkills(topic ?: "", taxonomy)
        val t = squash(topic).take(80)
        return found.ifEmpty { if (t.isNotEmpty()) listOf(t) else emptyList() }
    }

    private val KEYS = listOf("answered", "correct", "lessons_done", "lessons_total", "cards", "cards_learned", "to_review")

    fun skills(inputs: Map<String, Any?>, taxonomy: List<StudyCore.Term>): Map<String, Any?> {
        val acc = LinkedHashMap<String, LongArray>()
        fun add(s: String, k: String, n: Any?) { acc.getOrPut(s) { LongArray(KEYS.size) }[KEYS.indexOf(k)] += int(n) }
        for ((s, m) in obj(inputs["mcq"])) { add(s, "answered", obj(m)["answered"]); add(s, "correct", obj(m)["correct"]) }
        for ((t, m) in obj(inputs["career"])) for (s in careerSkills(t, taxonomy)) { add(s, "answered", obj(m)["answered"]); add(s, "correct", obj(m)["correct"]) }
        for ((s, l) in obj(inputs["lessons"])) { add(s, "lessons_done", obj(l)["done"]); add(s, "lessons_total", obj(l)["total"]) }
        for ((s, c) in obj(inputs["cards"])) { add(s, "cards", obj(c)["total"]); add(s, "cards_learned", obj(c)["learned"]) }
        for ((s, n) in obj(inputs["reviews"])) add(s, "to_review", n)
        val rows = mutableListOf<Map<String, Any?>>()
        for ((s, a) in acc) {
            a[1] = minOf(a[1], a[0])
            val evidence = a[0] + a[2] + a[4]
            if (evidence == 0L) continue
            val score = scoreOf(a[0], a[1], a[2], a[3], a[4], a[5])
            rows += linkedMapOf<String, Any?>("skill" to s, "score" to score, "level" to level(score), "confidence" to confidence(evidence)) +
                KEYS.mapIndexed { i, k -> k to a[i] }.toMap()
        }
        val sorted = rows.sortedWith(compareBy<Map<String, Any?>>({ -(it["score"] as Int) }, { it["skill"] as String }))
        val sure = sorted.filter { it["confidence"] != "low" }.ifEmpty { sorted }
        val focus = sure.sortedWith(compareBy({ it["score"] as Int }, { it["skill"] as String })).filter { (it["score"] as Int) < HAVE_AT }.take(3).map { it["skill"] }
        val strongest = sorted.filter { (it["score"] as Int) >= HAVE_AT }.take(3).map { it["skill"] }
        val overall = if (sorted.isEmpty()) 0 else (sorted.sumOf { it["score"] as Int } * 2 + sorted.size) / (2 * sorted.size)
        return mapOf("skills" to sorted, "overall" to overall, "focus" to focus, "strongest" to strongest,
            "counts" to mapOf("strong" to sorted.count { it["level"] == "Strong" }, "developing" to sorted.count { it["level"] == "Developing" },
                "needs_work" to sorted.count { it["level"] == "Needs work" }))
    }

    internal fun period(events: List<Map<String, Any?>>, first: Long, last: Long): Map<String, Any?> {   // 8.0: also the monthly review (OsCore)
        val days = HashSet<Long>(); var lessons = 0L; var seconds = 0L; var answered = 0L; var correct = 0L
        for (e in events) {
            val d = (e["day"] as Number).toLong()
            if (d < first || d > last) continue
            val n = int(e["n"])
            if (e["kind"] == "active" || n > 0) days += d
            when (e["kind"]) {
                "lesson" -> lessons += n
                "seconds" -> seconds += n
                "answer" -> { answered += n; correct += minOf(n, int(e["ok"])) }
            }
        }
        return mapOf("active_days" to days.size.toLong(), "lessons" to lessons, "minutes" to seconds / 60, "answered" to answered, "correct" to correct,
            "accuracy" to if (answered > 0) HubCore.pct(correct.toInt(), answered.toInt()) else null)
    }

    fun weekly(events: List<Map<String, Any?>>, today: Long): Map<String, Any?> {
        val monday = today - HubCore.weekday(today)
        val th = period(events, monday, today); val la = period(events, monday - 7, monday - 1)
        return mapOf("week_start" to HubCore.isoOf(monday), "today" to HubCore.isoOf(today), "this" to th, "last" to la,
            "change" to listOf("active_days", "lessons", "minutes", "answered").associateWith { (th[it] as Long) - (la[it] as Long) })
    }

    fun validateJob(job: Map<String, Any?>): Map<String, Any?> {
        val title = squash(job["title"])
        require(title.isNotEmpty()) { "Give the job a title." }
        val stage = (job["stage"] as? String)?.takeIf { it.isNotEmpty() } ?: "saved"
        require(stage in STAGES) { "Unknown application stage." }
        for (k in listOf("applied_on", "next_date")) (job[k] as? String)?.takeIf { it.isNotEmpty() }?.let { require(runCatching { HubCore.dayOf(it) }.isSuccess) { "Use a YYYY-MM-DD date." } }
        val text = job["text"] as? String ?: ""
        require(text.length <= MAX_JOB_TEXT) { "The job description is too long (20,000 characters at most)." }
        return job + mapOf("title" to title.take(120), "company" to squash(job["company"]).take(120), "stage" to stage, "text" to text.trim(),
            "notes" to (job["notes"] as? String ?: "").trim().take(2000), "next_step" to squash(job["next_step"]).take(200),
            "applied_on" to (job["applied_on"] as? String)?.takeIf { it.isNotEmpty() }, "next_date" to (job["next_date"] as? String)?.takeIf { it.isNotEmpty() })
    }

    fun jobMatch(text: String?, taxonomy: List<StudyCore.Term>, masteryRows: List<Map<String, Any?>>, declared: List<String>): Map<String, Any?> {
        val ex = StudyCore.extractSkills(text ?: "", taxonomy)
        val mine = masteryRows.associate { it["skill"] as String to (it["score"] as Number).toInt() }
        val dec = declared.map { it.trim().lowercase() }.filter { it.isNotEmpty() }.toSet()
        fun row(s: String): Map<String, Any?> { val score = mine[s]
            val status = if (s.lowercase() in dec || (score != null && score >= HAVE_AT)) "have" else if (score != null) "weak" else "missing"
            return mapOf("skill" to s, "status" to status, "score" to score) }
        val req = ex.required.map(::row); val pref = ex.preferred.map(::row)
        val have = req.count { it["status"] == "have" }
        val study = (req + pref).filter { it["status"] != "have" }.map { it["skill"] }
        return mapOf("required" to req, "preferred" to pref, "match" to if (req.isNotEmpty()) HubCore.pct(have, req.size) else null,
            "study_next" to study.take(StudyCore.MAX_GAPS))
    }

    fun pipeline(jobs: List<Map<String, Any?>>, today: Long): Map<String, Any?> {
        val counts = LinkedHashMap<String, Int>(); STAGES.forEach { counts[it] = 0 }
        val overdue = mutableListOf<String>(); val upcoming = mutableListOf<Pair<Long, String>>()
        for (j in jobs) {
            val st = (j["stage"] as? String)?.takeIf { it.isNotEmpty() } ?: "saved"
            counts[st] = (counts[st] ?: 0) + 1
            val nd = (j["next_date"] as? String)?.takeIf { it.isNotEmpty() }
            if (st in ACTIVE && nd != null) { val d = HubCore.dayOf(nd)
                if (d < today) overdue += j["id"] as String else if (d <= today + 7) upcoming += d to (j["id"] as String) }
        }
        return mapOf("counts" to counts, "active" to ACTIVE.sumOf { counts[it] ?: 0 }, "overdue" to overdue,
            "upcoming" to upcoming.sortedWith(compareBy({ it.first }, { it.second })).map { it.second })
    }

    // ------------------------------------------------------------------ 8.4 learning path
    const val MAX_PATH = 6
    /** Same rule and cases as backend/skills_core.learning_path: the skills saved jobs ask for first (required x2, never
     *  practised before weak, lower score first), then the weakest practised skills; each step with its reason. */
    fun learningPath(rows: List<Map<String, Any?>>, matches: List<Map<String, Any?>>, limit: Int = MAX_PATH): Map<String, Any?> {
        val score = rows.associate { it["skill"] as String to (it["score"] as? Number)?.toInt() }
        data class Need(var weight: Int = 0, var jobs: Int = 0, var missing: Boolean = false)
        val need = LinkedHashMap<String, Need>()
        for (m in matches) {
            val seen = HashSet<String>()
            for ((weight, part) in listOf(2 to m["required"], 1 to m["preferred"])) {
                for (r in (part as? List<*>).orEmpty().filterIsInstance<Map<String, Any?>>()) {
                    val s = r["skill"] as? String ?: continue
                    if (s.isEmpty() || r["status"] == "have" || !seen.add(s)) continue
                    val n = need.getOrPut(s) { Need() }
                    n.weight += weight; n.jobs += 1; n.missing = n.missing || r["status"] == "missing" || score[s] == null
                }
            }
        }
        val steps = mutableListOf<Map<String, Any?>>()
        for ((s, n) in need.entries.sortedWith(compareBy<Map.Entry<String, Need>>({ -it.value.weight }, { !it.value.missing }, { score[it.key] ?: 0 }, { it.key.lowercase() }))) {
            val sc = if (n.missing) null else score[s]
            val jobsTxt = "Asked for by ${n.jobs} saved job" + if (n.jobs == 1) "" else "s"
            steps += linkedMapOf("skill" to s, "action" to (if (sc == null) "learn" else "practise"), "score" to sc,
                "reason" to jobsTxt + if (sc == null) " · not practised yet" else " · your score $sc (${level(sc)})")
        }
        for (r in rows.sortedWith(compareBy({ (it["score"] as? Number)?.toInt() ?: 999 }, { (it["skill"] as String).lowercase() }))) {
            val s = r["skill"] as String; val v = (r["score"] as? Number)?.toInt()
            if (v == null || v >= HAVE_AT || s in need) continue
            steps += linkedMapOf("skill" to s, "action" to "practise", "score" to v, "reason" to "Your score $v (${level(v)})")
        }
        return linkedMapOf("steps" to steps.take(limit), "jobs_considered" to matches.size)
    }
}
