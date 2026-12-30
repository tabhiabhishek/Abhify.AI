package ai.abhify.android

import ai.abhify.android.learn.StudyCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.5.0-dev.1: course from my notes (S1), adaptive practice difficulty (S2), the newest 3 before-import copies (S3).
 *  The Kotlin rules reproduce every shared case in backend/tests/data/study_105_cases.json. */
class Study105Test {
    private val cases: JSONObject by lazy {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/study_105_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/study_105_cases.json").readText())
    }
    private fun list(k: String) = cases.getJSONArray(k).let { a -> (0 until a.length()).map { a.getJSONObject(it) } }
    private fun str(o: JSONObject, k: String): String? = if (o.isNull(k)) null else o.getString(k)
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    @Test fun notesCases() = list("notes").forEach { c ->
        val r = StudyCore.notesForOutline(str(c, "text"), c.getInt("budget")); val o = c.getJSONObject("out")
        assertEquals(c.getString("name"), o.getBoolean("ok"), r.ok)
        assertEquals(c.getString("name"), o.getString("text"), r.text)
        assertEquals(c.getString("name"), o.getBoolean("cut"), r.cut)
        assertEquals(c.getString("name"), str(o, "error"), r.error)
    }

    @Test fun promptCases() = list("prompt").forEach { c -> assertEquals(c.getString("prompt"), StudyCore.notesPrompt(c.getString("notes"))) }

    @Test fun difficultyCases() = list("difficulty").forEach { c ->
        val r = StudyCore.adaptiveDifficulty(str(c, "recent")); val o = c.getJSONObject("out")
        assertEquals(str(c, "recent"), o.getString("difficulty"), r.difficulty)
        assertEquals(str(c, "recent"), o.getString("reason"), r.reason)
    }

    @Test fun pushAndPruneCases() {
        list("push").forEach { c -> assertEquals(c.getString("out"), StudyCore.pushRecent(str(c, "recent"), c.getBoolean("correct"))) }
        list("prune").forEach { c ->
            val a: JSONArray = c.getJSONArray("stamps"); val want = c.getJSONArray("out")
            assertEquals((0 until want.length()).map { want.getLong(it) }, StudyCore.pruneCopies((0 until a.length()).map { a.getLong(it) }, c.getInt("keep")))
        }
        val b = cases.getJSONObject("budget")
        assertEquals(StudyCore.NOTES_BUDGET, b.keys().asSequence().associateWith { b.getInt(it) })
    }

    @Test fun theServiceUsesTheRules() {
        val s = src("learn/StudyService.kt")
        val notes = s.substringAfter("suspend fun notesCourse(").substringBefore("\n    }\n")
        assertTrue("StudyCore.notesForOutline(notes, StudyCore.NOTES_BUDGET.getValue(\"android\"))" in notes && "aiJson(StudyCore.notesPrompt(r.text))" in notes)
        assertTrue("\"Outline made from your notes\"" in notes)
        assertTrue("StudyCore.adaptiveDifficulty(c.scores[m.id]?.recent)" in s && "StudyCore.pushRecent(m.recent, correct)" in s)
        val imp = s.substringAfter("suspend fun importJson(").substringBefore("\n    }\n")
        assertTrue("pruneCopies" !in imp && ".delete()" !in imp)                 // owner decision P2: an import never removes a copy
        assertTrue("StudyCore.pruneCopies(copyStamps()).count { File(file.parentFile, \"study.before-import-\$it.json\").delete() }" in s)
        assertTrue("StudyConfirm(\"Remove older copies?\"" in src("ui/StudyScreens.kt"))
        assertTrue("difficulty = \"auto\"" in src("ui/StudyState.kt"))           // practice adapts; module tests stay medium
    }

    @Test fun aRecentListSurvivesSaveAndLoad() {
        val data = ai.abhify.android.learn.StudyData.parse("{\"schema\":1,\"courses\":{\"c-1\":{\"id\":\"c-1\",\"title\":\"K\",\"modules\":[],\"created\":1,\"done\":[],\"scores\":{\"m1\":{\"answered\":3,\"correct\":2,\"recent\":\"110\"}}}}}")
        assertEquals("110", data.courses.getValue("c-1").scores.getValue("m1").recent)
        val again = ai.abhify.android.learn.StudyData.parse(data.toJson().toString())
        assertEquals(StudyCore.Stat(3, 2, "110"), again.courses.getValue("c-1").scores.getValue("m1"))
    }
}
