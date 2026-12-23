package ai.abhify.android

import ai.abhify.android.learn.StudyAi
import ai.abhify.android.learn.StudyData
import ai.abhify.android.learn.StudyError
import ai.abhify.android.learn.StudyService
import ai.abhify.android.ui.InterviewView
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.time.LocalDate
import kotlin.random.Random

/** 9.8 dev.3 Android: practice interviews on a course or one module with written questions and outlines, history per
 *  course (20 each), the older mock interview unchanged, and the screen text. Temp folders only. */
class Interview98Test {
    private val tracks = File("src/main/assets/study_tracks.json").readText(Charsets.UTF_8)
    private val tax = File("src/main/assets/skills_taxonomy.json").readText(Charsets.UTF_8)
    private val bank = File("src/main/assets/interview_bank.json").readText(Charsets.UTF_8)
    private val dir = Files.createTempDirectory("abhify-interview98").toFile()
    private val replies = ArrayDeque<String>()
    private val ai = StudyAi { _, _, _ -> replies.removeFirstOrNull() ?: error("no scripted reply") }
    private val svc = StudyService(File(dir, "study.json"), { tracks }, { tax }, ai, { LocalDate.parse("2026-12-23") }, { 1_800_000_000_000L }, Random(7),
        bankJson = { bank })

    @Test fun courseAndModuleInterviews() = runBlocking {
        val c = svc.createCourse("genai")
        val s = svc.courseMockStart(c.id, null, 6)
        assertEquals("course", s.source); assertEquals(c.id, s.courseId); assertNull(s.moduleId)
        assertEquals(listOf("technical", "technical", "technical", "behavioural", "technical", "technical"), s.questions.map { it.kind })
        val tech = s.questions.filter { it.kind == "technical" }
        assertTrue(tech.all { it.outline.size >= 3 && it.qid!!.startsWith("g-") })
        assertEquals(5, tech.map { it.module }.toSet().size)                                    // spread across modules
        val m = svc.courseMockStart(c.id, "genai-rag", 4)
        assertEquals("RAG pipelines", m.module)
        val again = svc.courseMockStart(c.id, "genai-rag", 4)
        assertTrue(m.questions.mapNotNull { it.qid }.none { q -> again.questions.any { it.qid == q } })   // not asked before first
        try { svc.courseMockStart(c.id, "aiml-math", 4); fail("a module of another course must be refused") } catch (_: StudyError) {}
        val saved = StudyData.parse(File(dir, "study.json").readText()).mocks.first { it.id == m.id }  // the new fields survive a save
        assertEquals("genai-rag", saved.moduleId); assertEquals(m.questions[0].outline, saved.questions[0].outline)
    }

    @Test fun lessonsWhenACourseHasNoWrittenQuestions() = runBlocking {
        val s = svc.courseMockStart(svc.createCourse("cloud").id, null, 5)
        assertTrue(s.questions.filter { it.kind == "technical" }.all { it.qid!!.startsWith("lesson:") && it.question.startsWith("Explain ") && it.outline.isEmpty() })
    }

    @Test fun answerReturnsTheOutlineAndHistoryIsPerCourse() = runBlocking {
        val a = svc.createCourse("genai"); val b = svc.createCourse("cloud")
        val s = svc.courseMockStart(a.id, "genai-rag", 3)
        replies += JSONObject().put("scores", JSONObject().put("relevance", 4).put("depth", 3).put("structure", 4)).put("evidence", org.json.JSONArray()).put("tips", org.json.JSONArray()).toString()
        val r = svc.mockAnswer(s.id, 0, "Embeddings map text to vectors.", 30)
        assertEquals(11, r.feedback!!.total); assertEquals(s.questions[0].outline, r.outline)
        repeat(21) { svc.courseMockStart(a.id, null, 3) }
        svc.courseMockStart(b.id, null, 3)
        assertEquals(20, svc.mockList(a.id).size); assertEquals(1, svc.mockList(b.id).size)   // 20 kept per course
        assertEquals(setOf(a.id, b.id), svc.mockList().mapNotNull { it.courseId }.toSet())
    }

    @Test fun screenText() {
        assertNull(InterviewView.trendLine(listOf(50)))
        assertEquals("Scores so far, oldest first: 40% → 55% → 70% (going up)", InterviewView.trendLine(listOf(40, 55, 70)))
        assertEquals("Scores so far, oldest first: 70% → 69% (steady)", InterviewView.trendLine(listOf(70, 69)))
        val screens = File("src/main/java/ai/abhify/android/ui/StudyScreens.kt").readText()
        assertTrue(screens.contains("CourseTab.INTERVIEW -> item") && screens.contains("if (q.answer != null && q.outline.isNotEmpty()) OutlineCard(q.outline)"))
        val factory = File("src/main/java/ai/abhify/android/learn/StudyAndroid.kt").readText()
        assertTrue(factory.contains("app.assets.open(\"interview_bank.json\")"))
    }
}
