package ai.abhify.android

import ai.abhify.android.learn.LearningCore
import ai.abhify.android.learn.StudyAi
import ai.abhify.android.learn.StudyData
import ai.abhify.android.learn.StudyError
import ai.abhify.android.learn.StudyExtras
import ai.abhify.android.learn.StudyService
import ai.abhify.android.ui.ReviewView
import kotlinx.coroutines.runBlocking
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
import java.util.Locale
import kotlin.random.Random

/** 9.8 dev.2 Android: four buttons with migration, one capped Due today queue, the review log and statistics, the reminder
 *  text with Studio decks, and the screen text. Temp folders only. */
class Review98Test {
    private val tracks = File("src/main/assets/study_tracks.json").readText(Charsets.UTF_8)
    private val tax = File("src/main/assets/skills_taxonomy.json").readText(Charsets.UTF_8)
    private var day = LocalDate.parse("2026-12-22")
    private val dir = Files.createTempDirectory("abhify-review98").toFile()
    private val file = File(dir, "study.json")
    private val svc = StudyService(file, { tracks }, { tax }, StudyAi { _, _, _ -> error("no AI in these tests") }, { day }, { 1_800_000_000_000L }, Random(7))

    private fun card(due: String?, timesRight: Int = 0, done: Boolean = false) = JSONObject().put("front", "F").put("back", "B").put("course", "c1")
        .put("lesson", "c1/l1").put("module", "m1").put("title", "L").put("due", due ?: JSONObject.NULL).put("times_right", timesRight).put("done", done)
    private fun seed(cards: Map<String, JSONObject>, reviews: Map<String, JSONObject> = emptyMap()) =
        file.writeText(JSONObject().put("schema", 1).put("cards", JSONObject(cards)).put("reviews", JSONObject(reviews))
            .put("courses", JSONObject().put("c1", JSONObject().put("id", "c1").put("title", "Synthetic").put("created", 0).put("done", org.json.JSONArray())))   // 10.4.0-dev.2: reviews of a deleted course are hidden
            .toString())
    private fun missed(due: String) = JSONObject().put("question", JSONObject().put("q", "Missed?").put("options", org.json.JSONArray(listOf("a", "b"))).put("answer", 0))
        .put("skill", "SQL").put("course", "c1").put("due", due).put("times_right", 0).put("done", false).put("lapses", 1)

    @Test fun fourButtonsWithMigrationAndLog() = runBlocking {
        seed(mapOf("old" to card("2026-12-22", timesRight = 2), "new" to card("2026-12-22")))
        val g = svc.gradeCard("old", "good")
        assertEquals("2027-01-09", g.due); assertEquals(17.5, g.srs.interval!!, 0.0); assertEquals(3, g.timesRight)   // step 2 (7 days) x 2.5
        val a = svc.gradeCard("new", "again")
        assertEquals("2026-12-22", a.due); assertEquals(1, a.lapses)                                         // Again: back today
        assertEquals("2026-12-23", svc.gradeCard("new", true).due)                                           // two buttons still work
        try { svc.gradeCard("new", "perfect"); fail("an unknown grade must be refused") } catch (_: StudyError) {}
        val saved = JSONObject(file.readText())
        assertEquals(3, saved.getJSONArray("review_log").length())
        assertEquals(2.5, saved.getJSONObject("cards").getJSONObject("old").getDouble("ease"), 0.0)          // the fields are saved
        val reread = StudyData.parse(file.readText())
        assertEquals(17.5, reread.cards["old"]!!.srs.interval!!, 0.0); assertEquals(3, reread.reviewLog.size)
        assertNull(StudyData.parse(JSONObject().put("cards", JSONObject().put("x", card("2026-12-01"))).toString()).cards["x"]!!.srs.ease)  // old file: no ease yet
    }

    @Test fun missedQuestionsKeepTheirTiming() = runBlocking {
        val q = StudyData.Question("rep9", "Which?", listOf("a", "b"), 0, "", "", "", "SQL", "", "", null)
        svc.answer(q, false, "SQL", null, null)
        assertEquals(0, svc.reviewToday().questions.size)                                                    // first miss: tomorrow, as before 9.8
        day = day.plusDays(1)
        assertEquals(1, svc.reviewToday().questions.size)
        svc.answer(q, false, "SQL", null, null)
        assertEquals(1, svc.reviewToday().questions.size)                                                    // missed again: the same day
    }

    @Test fun dueTodayIsCappedOldestFirst() = runBlocking {
        seed((0 until 40).associate { "f-%03d".format(it) to card("2026-12-19") } + mapOf("future" to card("2026-12-30", 1), "retired" to card("2026-12-01", 5, done = true)),
            (0 until 20).associate { "q%03d".format(it) to missed("2026-12-20") })
        val r = svc.reviewToday()
        assertEquals(50, r.count); assertEquals(10, r.waiting)
        assertEquals(40, r.cards.size)                                                                       // oldest (Dec 19) first
        assertEquals(60, r.forecast[0]); assertEquals(1, r.forecast[8]); assertEquals(30, r.forecast.size)
        assertEquals(LearningCore.Stats(0, 0, 0, null, 0), r.stats)
    }

    @Test fun reminderCountsStudioDecks() {
        assertEquals("2 flashcards, 1 missed question and 3 deck cards due", StudyExtras.reminderText(2, 1, null, 3))
        assertEquals("3 deck cards due. Next lesson: RAG", StudyExtras.reminderText(0, 0, "RAG", 3))
        assertEquals("2 flashcards due", StudyExtras.reminderText(2, 0, null))                               // unchanged without decks
        val work = File("src/main/java/ai/abhify/android/learn/StudyWork.kt").readText()
        assertTrue(work.contains("ctx.graph.db.dueCards(null).size") && work.contains("if (!prefs.getBoolean(PREF_ON, false)) return Result.success()"))  // still off by default
    }

    @Test fun screenText() {
        assertEquals("today", ReviewView.whenText("2026-12-22", "2026-12-22")); assertEquals("tomorrow", ReviewView.whenText("2026-12-23", "2026-12-22"))
        assertEquals("8 days", ReviewView.whenText("2026-12-30", "2026-12-22")); assertEquals("6 months", ReviewView.whenText("2027-06-20", "2026-12-22"))
        assertEquals("Again", ReviewView.label("again"))
        assertEquals("Reviewed today 3 · last 7 days 12 · remembered 88% (last 30 days) · streak 1 day", ReviewView.statsLine(LearningCore.Stats(3, 12, 20, 88, 1)))
        assertEquals("Reviewed today 0 · last 7 days 0 · remembered – (last 30 days) · streak 0 days", ReviewView.statsLine(LearningCore.Stats(0, 0, 0, null, 0)))
        val labels = ReviewView.dayLabels(LocalDate.parse("2026-12-22"), Locale.US)
        assertEquals(listOf("Today", "Tmrw", "Thu", "Fri", "Sat", "Sun", "Mon"), labels)
        assertEquals("Today 1, Tomorrow 0, Thu 2, Fri 0, Sat 0, Sun 0, Mon 5", ReviewView.forecastText(listOf(1, 0, 2, 0, 0, 0, 5), labels))
        val st = ReviewView.state(StudyData.Card("F", "B", "c", "c/l", "m", "t", "2026-12-22", 1, false))
        assertEquals(3.0, st.interval, 0.0)                                                                  // migration: step 1 = 3 days
        val screens = File("src/main/java/ai/abhify/android/ui/StudyScreens.kt").readText()
        assertTrue(screens.contains("GradeButtons(it.card)") && screens.contains("Review Studio decks (\$decks)") && screens.contains("rv?.let { ReviewStats(it) }"))
        assertFalse(screens.contains("GradientButton(\"I remembered\""))
    }
}
