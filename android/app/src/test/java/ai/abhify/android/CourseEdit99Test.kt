package ai.abhify.android

import ai.abhify.android.learn.CourseEdit
import ai.abhify.android.learn.StudyAi
import ai.abhify.android.learn.StudyCore
import ai.abhify.android.learn.StudyData
import ai.abhify.android.learn.StudyError
import ai.abhify.android.learn.StudyService
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.time.LocalDate
import kotlin.random.Random

/**
 * Study Custom tab and module tests on the phone: CourseEdit reproduces backend/tests/data/course_edit_cases.json (the Python
 * reference, also checked by the Web port), and the service keeps progress for kept lessons, drops the rest, refuses ready-made
 * courses and keeps the best test score: the same scenarios as backend/tests/test_course_edit_99.py. No AI is used.
 */
class CourseEdit99Test {
    private val cases: JSONObject by lazy {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/course_edit_cases.json").isFile) d = d.parentFile
        JSONObject(File(d ?: error("repo root (with backend/) not found"), "backend/tests/data/course_edit_cases.json").readText(Charsets.UTF_8))
    }
    private val tax = StudyCore.parseTaxonomy(File("src/main/assets/skills_taxonomy.json").readText(Charsets.UTF_8))

    /** A case's JSON input the way the Python reference reads it: non-object modules skipped, plain strings as lesson titles. */
    private fun modulesIn(v: Any?): List<CourseEdit.ModuleIn>? {
        if (v !is JSONArray) return null
        return (0 until v.length()).mapNotNull { v.opt(it) as? JSONObject }.map { m ->
            val ls = m.optJSONArray("lessons") ?: JSONArray()
            CourseEdit.ModuleIn(m.opt("id") as? String, m.opt("title")?.takeIf { it != JSONObject.NULL }?.toString(),
                (0 until ls.length()).map { i ->
                    when (val l = ls.opt(i)) {
                        is JSONObject -> CourseEdit.LessonIn(l.opt("id") as? String, l.opt("title")?.takeIf { it != JSONObject.NULL }?.toString())
                        null, JSONObject.NULL -> CourseEdit.LessonIn(null, null)
                        else -> CourseEdit.LessonIn(null, l.toString())
                    }
                })
        }
    }
    private fun oldIn(v: Any?): List<StudyCore.Module>? = (v as? JSONArray)?.let { a -> (0 until a.length()).map { StudyCore.moduleFrom(a.getJSONObject(it)) } }
    private fun json(r: CourseEdit.Result): JSONObject = JSONObject().put("ok", r.ok).put("error", r.error ?: JSONObject.NULL).put("title", r.title ?: JSONObject.NULL)
        .put("modules", JSONArray(r.modules.map { m -> JSONObject().put("id", m.id).put("title", m.title).put("skills", JSONArray(m.skills))
            .put("lessons", JSONArray(m.lessons.map { JSONObject().put("id", it.id).put("title", it.title) })) }))
        .put("removed_lessons", JSONArray(r.removedLessons)).put("renamed_lessons", JSONArray(r.renamedLessons)).put("removed_modules", JSONArray(r.removedModules))
    private fun json(t: CourseEdit.TestResult): JSONObject = JSONObject().put("total", t.total).put("correct", t.correct)
        .put("percent", t.percent ?: JSONObject.NULL).put("passed", t.passed)
    private fun answers(a: JSONArray) = (0 until a.length()).map { a.getBoolean(it) }

    @Test fun limitsMatchTheReference() {
        val l = cases.getJSONObject("limits")
        assertEquals(listOf(l.getInt("max_modules"), l.getInt("max_lessons"), l.getInt("max_title"), l.getInt("test_size"), l.getInt("pass_percent")),
            listOf(CourseEdit.MAX_MODULES, CourseEdit.MAX_LESSONS, CourseEdit.MAX_TITLE, CourseEdit.TEST_SIZE, CourseEdit.PASS_PERCENT))
    }

    @Test fun cleanOutlineReproducesEverySharedCase() {
        val a = cases.getJSONArray("clean")
        assertTrue(a.length() >= 15)
        for (i in 0 until a.length()) {
            val c = a.getJSONObject(i)
            val got = CourseEdit.cleanOutline(c.optString("title"), modulesIn(c.opt("modules")), oldIn(c.opt("old")), tax)
            assertEquals(c.getString("name"), StudyCoreTest.canon(c.getJSONObject("expect")), StudyCoreTest.canon(json(got)))
        }
    }

    @Test fun testsAndRecordsReproduceTheSharedCases() {
        val t = cases.getJSONArray("test")
        for (i in 0 until t.length()) {
            val c = t.getJSONObject(i)
            assertEquals(StudyCoreTest.canon(c.getJSONObject("expect")), StudyCoreTest.canon(json(CourseEdit.moduleTest(answers(c.getJSONArray("answers"))))))
        }
        val r = cases.getJSONArray("record")
        for (i in 0 until r.length()) {
            val c = r.getJSONObject(i)
            val prev = c.optJSONObject("prev")?.let { CourseEdit.Record.from(it) }
            val got = CourseEdit.testRecord(prev, CourseEdit.moduleTest(answers(c.getJSONArray("answers"))), c.getString("today"))
            assertEquals(StudyCoreTest.canon(c.getJSONObject("expect")), StudyCoreTest.canon(got.toJson()))
        }
    }

    // ------------------------------------------------------------------ the service (same scenarios as the desktop and Web)
    private val tracks = File("src/main/assets/study_tracks.json").readText(Charsets.UTF_8)
    private val taxJson = File("src/main/assets/skills_taxonomy.json").readText(Charsets.UTF_8)
    private val dir = Files.createTempDirectory("abhify-course-edit").toFile()
    private val noAi = StudyAi { _, _, _ -> error("no AI in these tests") }
    private val svc = StudyService(File(dir, "study.json"), { tracks }, { taxJson }, noAi, { LocalDate.parse("2026-12-28") }, { 1_800_000_000_000L }, Random(3))
    private val outline = listOf(
        CourseEdit.ModuleIn(null, "Basics", listOf(CourseEdit.LessonIn(null, "What is Kafka"), CourseEdit.LessonIn(null, "Topics and partitions"), CourseEdit.LessonIn(null, "Producers"))),
        CourseEdit.ModuleIn(null, "Production", listOf(CourseEdit.LessonIn(null, "Replication"), CourseEdit.LessonIn(null, "Monitoring"))))

    private inline fun expectError(msg: String, block: () -> Unit) {
        try { block(); fail("expected: $msg") } catch (e: StudyError) { assertTrue(e.message, e.message!!.contains(msg)) }
    }
    private fun question(mid: String, cid: String) = StudyData.Question("k-$mid", "A question on $mid?", listOf("a", "b", "c", "d"), 0, "Because.", "t", "medium",
        "Kafka", mid, mid, cid)

    @Test fun ownCourseNeedsNoAiAndIsChecked() = runBlocking {
        val c = svc.ownCourse("Kafka for beginners", outline)
        assertNull(c.track)
        assertEquals(listOf("m1", "m2"), c.modules.map { it.id })
        assertEquals(listOf("m1-1", "m1-2", "m1-3"), c.modules[0].lessons.map { it.id })
        assertTrue(c.modules[0].skills.contains("Kafka"))
        assertTrue(svc.state().courses.any { it.id == c.id })
        expectError("Module \"Basics\" needs at least one lesson.") { svc.ownCourse("Kafka", listOf(CourseEdit.ModuleIn(null, "Basics", emptyList()))) }
        expectError("at least 2 characters") { svc.ownCourse("x", outline) }
    }

    @Test fun editKeepsProgressForKeptLessonsAndDropsTheRest() = runBlocking {
        val cid = svc.ownCourse("Kafka for beginners", outline).id
        for (lid in listOf("m1-1", "m1-2", "m2-1")) svc.setDone(cid, lid, true)
        svc.answer(question("m1", cid), true, "Kafka", cid, "m1")
        svc.answer(question("m2", cid), false, "Kafka", cid, "m2")
        svc.recordTest(cid, "m2", List(8) { true } + listOf(false, false))
        val c = svc.editCourse(cid, "Kafka from zero", listOf(
            CourseEdit.ModuleIn("m1", "Basics", listOf(CourseEdit.LessonIn("m1-1", "What is Kafka"), CourseEdit.LessonIn("m1-3", "Producers in Python"), CourseEdit.LessonIn(null, "Consumers"))),
            CourseEdit.ModuleIn(null, "Streams", listOf(CourseEdit.LessonIn(null, "KStreams")))))
        assertEquals("Kafka from zero", c.title)
        assertEquals(listOf("m1-1", "m1-3", "m1-4"), c.modules[0].lessons.map { it.id })            // m1-2 was removed: its id is never reused
        assertEquals("m3", c.modules[1].id)
        assertEquals(listOf("m1-1"), c.done)                                                      // kept lesson keeps its tick
        assertEquals(setOf("m1"), c.scores.keys)                                                  // the removed module's scores and test go
        assertTrue(c.tests.isEmpty())
        assertEquals("edit", c.history.last().kind)
        expectError("Add at least one module") { svc.editCourse(cid, "Kafka", emptyList()) }
        assertEquals("Kafka from zero", svc.courseDetail(cid).course.title)                       // a refused edit changes nothing
        // saved to disk and read back the same (a fresh service reads the file)
        val again = StudyService(File(dir, "study.json"), { tracks }, { taxJson }, noAi, { LocalDate.parse("2026-12-28") }, { 1L }, Random(1))
        assertEquals(listOf("m1-1", "m1-3", "m1-4"), again.courseDetail(cid).course.modules[0].lessons.map { it.id })
    }

    @Test fun readyMadeCoursesCannotBeEdited() = runBlocking {
        val cid = svc.createCourse("agents").id
        expectError("Ready-made courses can't be edited") { svc.editCourse(cid, "Kafka", outline) }
        expectError("Unknown course") { svc.editCourse("c-nope", "Kafka", outline) }
        assertEquals(13, svc.dashboard(cid).mastery.size)
    }

    @Test fun moduleTestKeepsTheBestScoreAndSurvivesASave() = runBlocking {
        val cid = svc.createCourse("agents").id
        var r = svc.recordTest(cid, "agt-mcp", List(6) { true } + List(4) { false })
        assertEquals(60, r.result.percent); assertFalse(r.result.passed); assertEquals(1, r.record.taken)
        r = svc.recordTest(cid, "agt-mcp", List(9) { true } + listOf(false))
        assertTrue(r.result.passed); assertEquals(90, r.record.best)
        r = svc.recordTest(cid, "agt-mcp", List(10) { false })
        assertEquals(CourseEdit.Record(0, 90, 3, true, "2026-12-28"), r.record)
        val row = svc.dashboard(cid).mastery.first { it.mastery.module == "agt-mcp" }
        assertEquals(90, row.test?.best); assertTrue(row.test!!.passed)
        val again = StudyService(File(dir, "study.json"), { tracks }, { taxJson }, noAi, { LocalDate.parse("2026-12-28") }, { 1L }, Random(1))
        assertEquals(CourseEdit.Record(0, 90, 3, true, "2026-12-28"), again.courseDetail(cid).course.tests["agt-mcp"])
        expectError("Unknown module.") { svc.recordTest(cid, "nope", listOf(true)) }
        expectError("Answer the test") { svc.recordTest(cid, "agt-mcp", emptyList()) }
    }
}
