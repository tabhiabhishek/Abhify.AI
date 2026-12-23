package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.learn.LearningCore
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.8 dev.1: the Kotlin port reproduces every shared case in backend/tests/data/learning_cases.json. */
@Suppress("UNCHECKED_CAST")
class LearningCore98Test {
    private val root: File = run {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/learning_cases.json").isFile) d = d.parentFile
        d!!
    }
    private val cases = WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/learning_cases.json").readText())) as Map<String, Any?>
    private fun list(k: String) = cases.getValue(k) as List<Map<String, Any?>>
    private val tracks = LearningCore.tracks(File("src/main/assets/study_tracks.json").readText())

    private fun num(v: Any?) = (v as Number).toDouble()
    private fun state(m: Map<String, Any?>) = LearningCore.State(num(m["interval"]), num(m["ease"]), (m["lapses"] as Number).toInt(), (m["reviews"] as Number).toInt())
    private fun items(l: Any?) = (l as List<Map<String, Any?>>).map { LearningCore.Item(it["id"] as String, it["due"] as String?, it["retired"] == true) }
    private fun events(l: Any?) = (l as List<Map<String, Any?>>).map { LearningCore.Event(it["day"] as String, (it["n"] as Number?)?.toInt() ?: 1) }
    private fun log(l: Any?) = (l as List<Map<String, Any?>>).map { LearningCore.LogEntry(it["day"] as String, it["grade"] as String) }

    @Test fun reviewCases() {
        for (c in list("state")) {
            val s = LearningCore.srsState(c["card"] as Map<String, Any?>); val w = c["state"] as Map<String, Any?>
            assertEquals(c.toString(), state(w), s)
        }
        for (c in list("next")) {
            val n = LearningCore.srsNext(state(c["state"] as Map<String, Any?>), c["grade"] as String, c["today"] as String)
            val w = c["next"] as Map<String, Any?>
            assertEquals(c.toString(), LearningCore.Next(num(w["interval"]), num(w["ease"]), (w["lapses"] as Number).toInt(), (w["reviews"] as Number).toInt(), w["due"] as String), n)
        }
        assertTrue(runCatching { LearningCore.srsNext(LearningCore.State(0.0, 2.5, 0, 0), "perfect", "2026-12-22") }.isFailure)
        for (c in list("fields")) {
            val f = LearningCore.reviewFields(c["card"] as Map<String, Any?>, c["grade"] as String, c["today"] as String, c["quiz"] == true)
            val w = c["fields"] as Map<String, Any?>
            assertEquals(c.toString(), LearningCore.Next(num(w["interval"]), num(w["ease"]), (w["lapses"] as Number).toInt(), (w["reviews"] as Number).toInt(), w["due"] as String), f.next)
            assertEquals(c.toString(), (w["times_right"] as Number).toInt(), f.timesRight); assertEquals(false, f.done)
        }
        for (c in list("queue")) {
            val q = LearningCore.dueQueue(items(c["items"]), c["today"] as String, (c["cap"] as Number).toInt()); val w = c["queue"] as Map<String, Any?>
            assertEquals(c.toString(), w["today"], q.today); assertEquals(c.toString(), (w["waiting"] as Number).toInt(), q.waiting)
        }
        for (c in list("forecast")) assertEquals(c["forecast"], LearningCore.forecast(items(c["items"]), c["today"] as String, (c["days"] as Number).toInt()))
        for (c in list("stats")) {
            val s = LearningCore.reviewStats(log(c["log"]), c["today"] as String); val w = c["stats"] as Map<String, Any?>
            assertEquals(c.toString(), mapOf("today" to w["today"], "last_7" to w["last_7"], "last_30" to w["last_30"], "retention_30" to w["retention_30"], "streak" to w["streak"]),
                mapOf("today" to s.today, "last_7" to s.last7, "last_30" to s.last30, "retention_30" to s.retention30, "streak" to s.streak))
        }
    }

    @Test fun jobGapCases() {
        for (c in list("links")) {
            val l = LearningCore.moduleForSkill(c["skill"] as String, tracks, c["job"] as List<String>, c["started"] as List<String>)
            val w = c["link"] as Map<String, Any?>?
            assertEquals(c.toString(), w, l?.let { mapOf("track" to it.track, "module" to it.module, "track_title" to it.trackTitle, "module_title" to it.moduleTitle) })
        }
    }

    @Test fun homeLearningCardIncludesStudyCourses() {              // 9.8 dev.1 fix
        val home = File("src/main/java/ai/abhify/android/ui/V45Screens.kt").readText()
        assertTrue(home.contains("study?.courses ?: 0, study?.lessonsDone ?: 0)"))                     // courses and lessons now passed
        assertTrue(home.contains("h.dueCards + (study?.let { it.cardsDue + it.questionsDue } ?: 0)"))  // one Due today count (D3)
        assertEquals("3 lessons done in 2 courses · all cards reviewed",
            ai.abhify.android.hub.HomeLayout.learningLine(0, 1, emptyList(), 0, 0, coursesStarted = 2, lessonsDone = 3))
    }

    @Test fun dashboardCases() {
        for (c in list("days")) assertEquals(c["series"], LearningCore.daySeries(events(c["events"]), c["today"] as String, (c["days"] as Number).toInt()).map { mapOf("day" to it.day, "n" to it.n) })
        for (c in list("weeks")) assertEquals(c["series"], LearningCore.weekSeries(events(c["events"]), c["today"] as String, (c["weeks"] as Number).toInt()).map { mapOf("start" to it.start, "n" to it.n) })
        for (c in list("calendar")) assertEquals(c["calendar"], LearningCore.calendar(events(c["events"]), c["today"] as String).map { mapOf("day" to it.day, "n" to it.n, "level" to it.level) })
        for (c in list("trend")) assertEquals(c.toString(), c["trend"], LearningCore.trend((c["values"] as List<Number>).map { it.toDouble() }, num(c["tolerance"])))
    }
}
