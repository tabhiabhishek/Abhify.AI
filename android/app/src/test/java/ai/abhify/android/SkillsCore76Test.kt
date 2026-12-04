package ai.abhify.android

import ai.abhify.android.learn.SkillsCore
import ai.abhify.android.learn.StudyCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 7.6 (Android): SkillsCore against the shared cases (backend/tests/data/skills_cases.json), generated from the Python
 *  reference with hand-checked facts. JVM tests (no device). */
class SkillsCore76Test {
    private val cases: JSONObject by lazy { var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/skills_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/skills_cases.json").readText()) }
    private val tax by lazy { StudyCore.parseTaxonomy(File("src/main/assets/skills_taxonomy.json").readText()) }
    private fun norm(v: Any?): Any? = when (v) {
        null, JSONObject.NULL -> null
        is JSONObject -> v.keys().asSequence().associateWith { norm(v.get(it)) }
        is JSONArray -> (0 until v.length()).map { norm(v.get(it)) }
        is Map<*, *> -> v.entries.associate { it.key.toString() to norm(it.value) }
        is List<*> -> v.map { norm(it) }
        is Number -> if (v is Double && v != Math.floor(v)) v else v.toLong()
        else -> v
    }
    @Suppress("UNCHECKED_CAST") private fun map(o: JSONObject) = norm(o) as Map<String, Any?>
    @Suppress("UNCHECKED_CAST") private fun maps(a: JSONArray) = norm(a) as List<Map<String, Any?>>
    private fun each(name: String, f: (JSONObject) -> Unit) { val a = cases.getJSONArray(name); for (i in 0 until a.length()) f(a.getJSONObject(i)) }

    @Test fun scores() = each("scores") { c -> val a = c.getJSONArray("args").let { j -> (0 until j.length()).map { j.getLong(it) } }
        assertEquals(c.getString("name"), c.getInt("expect"), SkillsCore.scoreOf(a[0], a[1], a[2], a[3], a[4], a[5])) }

    @Test fun skills() = each("skills") { c -> assertEquals(c.getString("name"), norm(c.getJSONObject("expect")), norm(SkillsCore.skills(map(c.getJSONObject("input")), tax))) }

    @Test fun careerTopics() = each("career_skills") { c -> assertEquals(norm(c.getJSONArray("expect")), norm(SkillsCore.careerSkills(c.getString("topic"), tax))) }

    @Test fun weekly() {
        val w = cases.getJSONObject("weekly")
        assertEquals(norm(w.getJSONObject("expect")), norm(SkillsCore.weekly(maps(w.getJSONArray("events")), w.getLong("today"))))
        val e = cases.getJSONObject("weekly_empty")
        assertEquals(norm(e.getJSONObject("expect")), norm(SkillsCore.weekly(emptyList(), e.getLong("today"))))
    }

    @Test fun learningPath84() {
        each("path") { c -> assertEquals(norm(c.getJSONObject("expect")), norm(SkillsCore.learningPath(maps(c.getJSONArray("rows")), maps(c.getJSONArray("matches"))))) }
    }

    @Test fun jobs() {
        each("match") { c -> val dec = c.getJSONArray("declared").let { j -> (0 until j.length()).map { j.getString(it) } }
            assertEquals(c.getString("name"), norm(c.getJSONObject("expect")), norm(SkillsCore.jobMatch(c.getString("text"), tax, maps(c.getJSONArray("rows")), dec))) }
        val p = cases.getJSONObject("pipeline")
        assertEquals(norm(p.getJSONObject("expect")), norm(SkillsCore.pipeline(maps(p.getJSONArray("jobs")), p.getLong("today"))))
        each("validate") { c -> val got: Any? = runCatching { val v = SkillsCore.validateJob(map(c.getJSONObject("job")))
                listOf("title", "company", "stage", "applied_on", "next_date", "notes", "next_step").associateWith { v[it] } }.getOrElse { "error" }
            assertEquals(c.getString("name"), norm(c.get("expect")), norm(got)) }
        each("levels") { c -> assertEquals(c.getString("expect"), SkillsCore.level(c.getInt("score"))) }
    }
}
