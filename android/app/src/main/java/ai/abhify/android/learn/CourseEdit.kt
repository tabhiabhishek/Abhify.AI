package ai.abhify.android.learn

import org.json.JSONObject

/**
 * Study "Custom" tab and module tests: the same rules as backend/course_edit.py (the reference) and frontend/study-core.js
 * (cleanOutline / moduleTest / testRecord); all three reproduce backend/tests/data/course_edit_cases.json.
 *
 * [cleanOutline] checks a course outline typed by the user (new, or an edit of a custom course): blank rows are skipped, titles
 * tidied and capped; an id is kept only when it belonged to this course before (so progress stays with its lesson), and a new
 * id never reuses a removed one. It reports removed and renamed lessons so their progress / saved lesson text can be dropped.
 * Deterministic: no model, no I/O.
 */
object CourseEdit {
    const val MAX_MODULES = 30
    const val MAX_LESSONS = 20
    const val MAX_TITLE = 120
    const val TEST_SIZE = 10
    const val PASS_PERCENT = 70

    /** What the editor sends: ids only for rows that came from the saved course. */
    data class LessonIn(val id: String? = null, val title: String? = null)
    data class ModuleIn(val id: String? = null, val title: String? = null, val lessons: List<LessonIn> = emptyList())

    data class Result(val ok: Boolean, val error: String?, val title: String?, val modules: List<StudyCore.Module>,
                      val removedLessons: List<String>, val renamedLessons: List<String>, val removedModules: List<String>)
    data class TestResult(val total: Int, val correct: Int, val percent: Int?, val passed: Boolean)
    data class Record(val last: Int?, val best: Int?, val taken: Int, val passed: Boolean, val at: String) {
        fun toJson(): JSONObject = JSONObject().put("last", last ?: JSONObject.NULL).put("best", best ?: JSONObject.NULL)
            .put("taken", taken).put("passed", passed).put("at", at)
        companion object {
            fun from(o: JSONObject) = Record(if (o.isNull("last")) null else o.optInt("last"), if (o.isNull("best")) null else o.optInt("best"),
                o.optInt("taken"), o.optBoolean("passed"), o.optString("at"))
        }
    }

    /** Runs of any (Unicode) white space become one space, like Python's \s+; no regex flag (Android's ICU regex lacks the Unicode-class flag). */
    private fun collapse(s: String): String {
        val sb = StringBuilder(s.length); var space = false
        for (ch in s) { if (ch.isWhitespace()) { if (!space) sb.append(' '); space = true } else { sb.append(ch); space = false } }
        return sb.toString()
    }
    fun tidy(s: String?): String {
        val t = collapse(s ?: "").trim()
        val cps = t.codePoints().toArray()
        return String(cps, 0, minOf(MAX_TITLE, cps.size)).trim()
    }

    private fun fail(msg: String) = Result(false, msg, null, emptyList(), emptyList(), emptyList(), emptyList())

    /** [modules] null = not a list. */
    fun cleanOutline(title: String?, modules: List<ModuleIn>?, old: List<StudyCore.Module>?, taxonomy: List<StudyCore.Term>): Result {
        val oldMods = old ?: emptyList()
        val name = tidy(title)
        if (name.codePointCount(0, name.length) < 2) return fail("Give the course a name (at least 2 characters).")
        if (modules == null) return fail("Add at least one module with at least one lesson.")
        val oldMod = LinkedHashMap<String, StudyCore.Module>().apply { oldMods.forEach { put(it.id, it) } }
        val oldLes = LinkedHashMap<String, StudyCore.Lesson>().apply { oldMods.forEach { m -> m.lessons.forEach { put(it.id, it) } } }
        val usedM = HashSet<String>(); val usedL = HashSet<String>()
        val out = ArrayList<StudyCore.Module>()
        for (m in modules) {
            val mt = tidy(m.title)
            val lessons = m.lessons.map { it.id to tidy(it.title) }.filter { it.second.isNotEmpty() }
            if (mt.isEmpty() && lessons.isEmpty()) continue                      // a blank row
            if (mt.isEmpty()) return fail("Every module needs a name.")
            if (lessons.isEmpty()) return fail("Module \"$mt\" needs at least one lesson.")
            if (lessons.size > MAX_LESSONS) return fail("Module \"$mt\" has more than $MAX_LESSONS lessons. Split it into two modules.")
            var mid = m.id?.takeIf { it.isNotEmpty() }
            if (mid == null || mid !in oldMod || mid in usedM) {
                var n = 1
                while ("m$n" in oldMod || "m$n" in usedM) n++
                mid = "m$n"
            }
            usedM += mid
            val ls = ArrayList<StudyCore.Lesson>()
            for ((rawId, lt) in lessons) {
                var lid = rawId?.takeIf { it.isNotEmpty() }
                if (lid == null || lid !in oldLes || lid in usedL) {
                    var k = 1
                    while ("$mid-$k" in oldLes || "$mid-$k" in usedL) k++
                    lid = "$mid-$k"
                }
                usedL += lid
                ls += StudyCore.Lesson(lid, lt)
            }
            val prev = oldMod[mid]
            val skills = if (prev != null && prev.title == mt) prev.skills.toList() else StudyCore.findSkills("$name $mt", taxonomy).take(4)
            out += StudyCore.Module(mid, mt, skills, ls)
        }
        if (out.isEmpty()) return fail("Add at least one module with at least one lesson.")
        if (out.size > MAX_MODULES) return fail("A course can have up to $MAX_MODULES modules.")
        val newLes = out.flatMap { m -> m.lessons.map { it.id to it.title } }.toMap()
        return Result(true, null, name, out,
            oldLes.keys.filter { it !in newLes },
            oldLes.keys.filter { it in newLes && newLes[it] != oldLes[it]!!.title },
            oldMod.keys.filter { it !in usedM })
    }

    fun moduleTest(answers: List<Boolean>): TestResult {
        val total = answers.size; val correct = answers.count { it }
        val pct = if (total > 0) StudyCore.pyRound(100.0 * correct / total) else null
        return TestResult(total, correct, pct, pct != null && pct >= PASS_PERCENT)
    }

    fun testRecord(prev: Record?, result: TestResult, today: String): Record {
        val best = listOfNotNull(prev?.best, result.percent).maxOrNull()
        return Record(result.percent, best, (prev?.taken ?: 0) + 1, best != null && best >= PASS_PERCENT, today)
    }
}
