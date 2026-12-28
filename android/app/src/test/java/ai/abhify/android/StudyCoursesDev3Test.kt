package ai.abhify.android

import ai.abhify.android.learn.StudyAi
import ai.abhify.android.learn.StudyService
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.time.LocalDate
import kotlin.random.Random

/**
 * 10.1.0-dev.3 (owner): the 13 "AI Agents in Practice" courses on the phone, the same scenarios as the desktop
 * (backend/tests/test_study_courses_dev3.py) and the Web (backend/tests/js/study_courses_dev3_harness.js). A temp folder only.
 */
class StudyCoursesDev3Test {
    private val tracksJson = File("src/main/assets/study_tracks.json").readText(Charsets.UTF_8)
    private val taxJson = File("src/main/assets/skills_taxonomy.json").readText(Charsets.UTF_8)
    private val dir = Files.createTempDirectory("abhify-courses-dev3").toFile()
    private val file = File(dir, "study.json")
    private val noAi = StudyAi { _, _, _ -> error("no AI in these tests") }
    private fun svc() = StudyService(file, { tracksJson }, { taxJson }, noAi, { LocalDate.parse("2026-12-28") }, { 1_800_000_000_000L }, Random(3))

    @Test fun catalogueTitlesAndTheOutlineMark() {
        val t = svc().tracks().tracks.associateBy { it.id }
        val agt = t.values.filter { it.group == "AI Agents in Practice" }
        assertEquals(13, agt.size)
        assertTrue(t.getValue("agents").hidden && t.getValue("agents").outlineByAbhify)
        for (tr in agt) {
            assertTrue(tr.id, tr.outlineByAbhify && !tr.hidden)
            val c = tr.catalogue!!
            assertEquals(tr.id, c.title, tr.title)
            assertEquals(tr.id, c.lessons, tr.modules.single().lessons.size)
            assertEquals(tr.id, c.title.endsWith("\u2026"), c.cutOff)                              // a cut-off title is never completed
        }
        assertEquals("Full-Stack AI Agents: Java, Spr\u2026", t.getValue("agt-fullstack").title)
        assertNull(t.getValue("swe").catalogue); assertFalse(t.getValue("swe").outlineByAbhify)
        assertEquals("Outline written by Abhify AI \u2014 not the original course's material.", ai.abhify.android.ui.OUTLINE_NOTE)
    }

    @Test fun aFreshCourseStartsEmpty() = runBlocking {
        val c = svc().createCourse("agt-mcp")
        assertEquals("c-agt-mcp", c.id); assertTrue(c.done.isEmpty() && c.tests.isEmpty() && c.history.isEmpty())
    }

    @Test fun progressCarriesOverOnceAndTheBundleIsUntouched() = runBlocking {
        val s = svc()
        val t = s.tracks().tracks.associateBy { it.id }
        val rag = t.getValue("agt-rag").modules.single(); val pdf = t.getValue("agt-pdf").modules.single()
        val (l1, l2) = rag.lessons.map { it.id }; val other = pdf.lessons.first().id
        s.createCourse("agents")
        for (lid in listOf(l1, l2, other)) s.setDone("c-agents", lid, true)
        s.recordTest("c-agents", rag.id, List(10) { it < 9 })                                   // 90%
        // a saved lesson and practice scores in the bundle course (as written to the phone's study file)
        val o = JSONObject(file.readText(Charsets.UTF_8))
        o.getJSONObject("lessons").put("c-agents/$l1", JSONObject().put("course", "c-agents").put("lesson", l1).put("title", "t")
            .put("markdown", "# saved").put("at", 1).put("model", "m").put("prefs", "").put("used", JSONArray()))
        o.getJSONObject("courses").getJSONObject("c-agents").put("scores", JSONObject()
            .put(rag.id, JSONObject().put("answered", 4).put("correct", 3)).put(pdf.id, JSONObject().put("answered", 1).put("correct", 1)))
        file.writeText(o.toString(), Charsets.UTF_8)
        val before = JSONObject(file.readText(Charsets.UTF_8)).getJSONObject("courses").getJSONObject("c-agents").toString()

        val s2 = svc()
        val c = s2.createCourse("agt-rag")
        assertEquals(setOf(l1, l2), c.done.toSet())                                               // this module's lessons only
        assertEquals(90, c.tests.getValue(rag.id).best); assertEquals(setOf(rag.id), c.tests.keys)
        assertEquals(setOf(rag.id), c.scores.keys); assertEquals(3, c.scores.getValue(rag.id).correct)
        assertEquals("carried", c.history.single().kind)
        val saved = JSONObject(file.readText(Charsets.UTF_8))
        val les = saved.getJSONObject("lessons").getJSONObject("c-agt-rag/$l1")
        assertEquals("# saved", les.getString("markdown")); assertEquals("c-agt-rag", les.getString("course"))
        assertEquals(before, saved.getJSONObject("courses").getJSONObject("c-agents").toString())     // the bundle course is untouched
        assertNotNull(saved.getJSONObject("lessons").optJSONObject("c-agents/$l1"))
        // adding it again: the same course, nothing copied twice
        val again = s2.createCourse("agt-rag")
        assertEquals(c.id, again.id); assertEquals(c.done.toSet(), again.done.toSet()); assertEquals(1, again.history.size)
        // retrieved and listed after a restart, with the catalogue title; the bundle stays for its user
        val st = svc().state()
        val row = st.courses.single { it.id == "c-agt-rag" }
        assertEquals("RAG Agents for E-commerce", row.title); assertEquals(2, row.done); assertEquals(rag.lessons.size, row.total)
        assertTrue(st.courses.any { it.id == "c-agents" })
    }
}
