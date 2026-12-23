package ai.abhify.android

import ai.abhify.android.learn.LearningCore
import ai.abhify.android.learn.StudyAi
import ai.abhify.android.learn.StudyService
import ai.abhify.android.ui.ProgressText
import ai.abhify.android.ui.StudyState
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.time.LocalDate
import kotlin.random.Random

/** 9.8 dev.5 Android: the Learning progress page from this phone's Study records (read-only, fast), and its text. */
class Progress98Test {
    private val tracks = File("src/main/assets/study_tracks.json").readText(Charsets.UTF_8)
    private val tax = File("src/main/assets/skills_taxonomy.json").readText(Charsets.UTF_8)
    private val bank = File("src/main/assets/interview_bank.json").readText(Charsets.UTF_8)
    private val dir = Files.createTempDirectory("abhify-progress98").toFile()
    private val file = File(dir, "study.json")
    private val replies = ArrayDeque<String>()
    private val svc = StudyService(file, { tracks }, { tax }, StudyAi { _, _, _ -> replies.removeFirstOrNull() ?: error("no AI") },
        { LocalDate.now() }, { System.currentTimeMillis() }, Random(7), bankJson = { bank })

    @Test fun progressFromRecords() = runBlocking {
        val c = svc.createCourse("genai")
        val o = JSONObject(file.readText())
        val lid = JSONObject(tracks).getJSONArray("tracks").let { a -> (0 until a.length()).map { a.getJSONObject(it) }.first { it.getString("id") == "genai" } }
            .getJSONArray("modules").getJSONObject(0).getJSONArray("lessons").getJSONObject(0).getString("id")
        val co = o.getJSONObject("courses").getJSONObject(c.id)
        co.put("done", JSONArray(listOf(lid)))
        co.put("history", (co.optJSONArray("history") ?: JSONArray()).put(JSONObject().put("at", System.currentTimeMillis()).put("kind", "done").put("detail", "x")))
        o.put("cards", JSONObject().put("f-1", JSONObject().put("front", "F").put("back", "B").put("course", c.id).put("lesson", "${c.id}/$lid").put("module", "m")
            .put("title", "t").put("due", "2000-01-01").put("times_right", 0).put("done", false)))
        file.writeText(o.toString())
        svc.gradeCard("f-1", "good")
        val m = svc.courseMockStart(c.id, "genai-rag", 3)
        replies += JSONObject().put("scores", JSONObject().put("relevance", 4).put("depth", 4).put("structure", 4)).put("evidence", JSONArray()).put("tips", JSONArray()).toString()
        svc.mockAnswer(m.id, 0, "Embeddings and retrieval.", 20); svc.mockFinish(m.id)
        val before = file.readText()
        val t0 = System.nanoTime()
        val p = svc.progress()
        assertTrue((System.nanoTime() - t0) / 1_000_000 < 1000)                     // the phone target is 300 ms; generous here
        val today = LocalDate.now().toString()
        val course = p.courses.single()
        assertEquals(1, course.done); assertEquals((100.0 * 1 / course.total + 0.5).toInt(), course.percent)
        assertEquals(LearningCore.Day(today, 1), p.perDay.last()); assertEquals(1, p.lessonsTotal); assertEquals(1, p.perWeek.last().n)
        assertEquals(listOf(80), p.interviews.single().scores)
        assertEquals(today, p.calendar.last().day); assertTrue(p.calendar.last().n >= 3)
        assertEquals(before, file.readText())                                      // read-only
    }

    @Test fun screenText() {
        val iv = LearningCore.InterviewOut("c-1", "GenAI", listOf(40, 55, 70), "up")
        assertEquals("3 scored · last 70% · going up", ProgressText.interviewLine(iv))
        assertEquals("GenAI interview scores, oldest first: 40%, 55%, 70%, going up.", ProgressText.interviewText(iv))
        assertEquals("1 scored · last 60%", ProgressText.interviewLine(LearningCore.InterviewOut("c", "X", listOf(60), null)))
        assertEquals(listOf(0.3f, 0.5f, 0.75f, 1f), (1..4).map { ProgressText.alpha(it) })
        assertEquals("Progress", StudyState.Section.PROGRESS.label)
        val screens = File("src/main/java/ai/abhify/android/ui/StudyScreens.kt").readText()
        assertTrue(screens.contains("Section.PROGRESS -> ProgressView(vm)") && screens.contains("HeatGrid(p.calendar.map { it.level }, p.calendarText)"))
    }
}
