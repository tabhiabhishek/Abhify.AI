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

    @Test fun dashboardCasesDev5() {
        for (c in list("dashboards")) {
            val i = c["input"] as Map<String, Any?>
            val inp = LearningCore.DashIn(
                (i["courses"] as List<Map<String, Any?>>? ?: emptyList()).map { LearningCore.CourseIn(it["id"] as String, it["title"] as String, (it["done"] as Number).toInt(), (it["total"] as Number).toInt()) },
                items(i["review_items"] ?: emptyList<Any>()), log(i["review_log"] ?: emptyList<Any>()), (i["lesson_days"] as List<String>?) ?: emptyList(),
                (i["interviews"] as List<Map<String, Any?>>? ?: emptyList()).map { LearningCore.InterviewIn(it["course"] as String, it["title"] as String?, it["day"] as String, (it["percent"] as Number?)?.toInt()) },
                (i["active_days"] as List<String>?) ?: emptyList())
            val d = LearningCore.dashboard(inp, c["today"] as String)
            val st = d.stats
            val got = mapOf(
                "courses" to d.courses.map { mapOf("id" to it.id, "title" to it.title, "done" to it.done, "total" to it.total, "percent" to it.percent) },
                "reviews" to mapOf("due" to d.due, "waiting" to d.waiting, "stats" to mapOf("today" to st.today, "last_7" to st.last7, "last_30" to st.last30, "retention_30" to st.retention30, "streak" to st.streak),
                    "forecast" to d.forecast, "per_day" to d.perDay.map { mapOf("day" to it.day, "n" to it.n) }, "per_day_text" to d.perDayText),
                "lessons" to mapOf("per_week" to d.perWeek.map { mapOf("start" to it.start, "n" to it.n) }, "per_week_text" to d.perWeekText, "total" to d.lessonsTotal),
                "interviews" to d.interviews.map { mapOf("course" to it.course, "title" to it.title, "scores" to it.scores, "trend" to it.trend) },
                "calendar" to d.calendar.map { mapOf("day" to it.day, "n" to it.n, "level" to it.level) }, "active_days" to d.activeDays, "calendar_text" to d.calendarText)
            assertEquals(WorkflowCore.plain(JSONObject(JSONObject.wrap(c["dashboard"]).toString())), WorkflowCore.plain(JSONObject(JSONObject.wrap(got).toString())))
        }
    }

    @Test fun jobGapCasesDev4() {
        for (c in list("gaps")) {
            val courses = (c["courses"] as List<Map<String, Any?>>).map { LearningCore.Course(it["id"] as String, it["track"] as String?) }
            val got = LearningCore.jobGaps(c["match"] as Map<String, Any?>, tracks, courses).map { g ->
                mapOf("skill" to g.skill, "status" to g.status, "score" to g.score, "required" to g.required,
                    "link" to g.link?.let { mapOf("track" to it.track, "module" to it.module, "track_title" to it.trackTitle, "module_title" to it.moduleTitle) }, "course_id" to g.courseId) }
            val want = (c["gaps"] as List<Map<String, Any?>>).map { g -> g + ("score" to (g["score"] as Number?)?.toInt()) }
            assertEquals(c.toString().take(200), want, got)
        }
    }

    @Test fun interviewCases() {                                       // dev.3: the course practice interview
        val bank = LearningCore.bank(File("src/main/assets/interview_bank.json").readText())
        val raw = WorkflowCore.plain(JSONObject(File("src/main/assets/study_tracks.json").readText())) as Map<String, Any?>
        val mods = (raw["tracks"] as List<Map<String, Any?>>).associate { t -> t["id"] as String to (t["modules"] as List<Map<String, Any?>>).map { m ->
            LearningCore.Mod(m["id"] as String, m["title"] as String, (m["lessons"] as List<Map<String, Any?>>).map { it["id"] as String to it["title"] as String }) } }
        for (c in list("interviews")) {
            val comps = (c["competencies"] as List<Map<String, Any?>>).map { LearningCore.Comp(it["id"] as String, it["question"] as String) }
            val got = LearningCore.interviewQuestions(bank, c["track"] as String, mods[c["track"]] ?: emptyList(), c["module"] as String?, (c["count"] as Number).toInt(),
                c["asked"] as List<String>, comps, (c["session_no"] as Number).toInt())
            val want = (c["questions"] as List<Map<String, Any?>>).map { q ->
                if (q["kind"] == "behavioural") LearningCore.IQ("behavioural", question = q["question"] as String, competency = q["competency"] as String)
                else LearningCore.IQ("technical", q["id"] as String, q["module"] as String, q["skill"] as String, q["question"] as String, q["outline"] as List<String>)
            }
            assertEquals(c.toString().take(200), want, got)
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
