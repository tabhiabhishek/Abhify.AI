package ai.abhify.android.screens

import ai.abhify.android.learn.CourseEdit
import ai.abhify.android.learn.StudyData
import ai.abhify.android.ui.AbhifyTheme
import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.BrandBackground
import ai.abhify.android.ui.StudyPrepView
import ai.abhify.android.ui.StudyState
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.github.takahirom.roborazzi.captureRoboImage
import kotlinx.coroutines.runBlocking
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * Study Custom tab, course editor, module test and Course MCQs tab on a small phone (360 dp), dark and light, with the state
 * set directly (no AI). PNGs in app/build/screens/study99/; a screen that throws while composing fails the test.
 * Runs only on request: ./gradlew testDebugUnitTest -Pscreens
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h1800dp-xxhdpi")
class StudyCustom99ScreensTest {
    private fun shoot(theme: String) {
        val app = org.robolectric.RuntimeEnvironment.getApplication()
        android.provider.Settings.Global.putFloat(app.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)
        val vm = AppViewModel(app)
        vm.g.prefs.edit().putBoolean("tour_v1_done", true).putBoolean("onboarded", true).apply()
        val s = vm.study
        val svc = s.service
        val c = runBlocking {
            val c = svc.ownCourse("Kafka for beginners", listOf(
                CourseEdit.ModuleIn(null, "Kafka basics", listOf(CourseEdit.LessonIn(null, "What is Kafka"), CourseEdit.LessonIn(null, "Topics and partitions"),
                    CourseEdit.LessonIn(null, "Producers and consumers with a long lesson name that wraps"))),
                CourseEdit.ModuleIn(null, "Kafka in production", listOf(CourseEdit.LessonIn(null, "Replication"), CourseEdit.LessonIn(null, "Monitoring")))))
            svc.setPrefs(c.id, "Data engineer", "beginner", 60)
            svc.setDone(c.id, "m1-1", true)
            svc.recordTest(c.id, "m1", List(8) { true } + List(2) { false })
            svc.recordTest(c.id, "m2", List(5) { true } + List(5) { false })
            s.st.value = svc.state(); s.tracks.value = svc.tracks()
            s.cid.value = c.id; s.detail.value = svc.courseDetail(c.id); s.dash.value = svc.dashboard(c.id)
            c
        }
        val qs = (1..3).map { i -> StudyData.Question("k$i", "Question $i: which statement about Kafka partitions is right?",
            listOf("They keep order within a partition", "They are always replicated 10 times", "They are a Python library", "They store only JSON"), 0,
            "Order is kept within one partition.", "t", "medium", "Kafka", "Kafka basics", "m1", c.id) }
        val failures = mutableListOf<String>()
        fun capture(name: String, setup: () -> Unit) {
            setup()
            val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
            try {
                activity.setContent { AbhifyTheme(theme) { BrandBackground { StudyPrepView(vm) } } }
                Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(3))
                activity.window.decorView.captureRoboImage("build/screens/study99/${theme}-$name.png")
            } catch (e: Throwable) { failures += "$name: ${e.javaClass.simpleName} ${e.message?.take(160)}" }
            finally { activity.finish() }
        }
        capture("1-custom") { s.section.value = StudyState.Section.CUSTOM; s.screen.value = StudyState.Screen.HOME }
        capture("2-editor") {
            s.draftTitle.value = "Kafka for beginners"; s.draftModules.clear()
            s.draftModules += StudyState.DraftModule("m1", "Kafka basics", listOf(StudyState.DraftLesson("m1-1", "What is Kafka", true),
                StudyState.DraftLesson("m1-2", "Topics and partitions"), StudyState.DraftLesson(null, "")))
            s.draftModules += StudyState.DraftModule(null, "", listOf(StudyState.DraftLesson()))
            s.draft.value = StudyState.Draft(c.id, listOf("m1-1")); s.screen.value = StudyState.Screen.EDITOR
        }
        capture("3-roadmap") { s.draft.value = null; s.section.value = StudyState.Section.COURSES; s.screen.value = StudyState.Screen.COURSE; s.courseTab.value = StudyState.CourseTab.ROADMAP }
        capture("4-test") {
            s.courseTab.value = StudyState.CourseTab.PRACTICE; s.testModule.value = "m1"; s.testQs.clear()
            s.testQs += StudyState.PracticeQ(qs[0], 0); s.testQs += StudyState.PracticeQ(qs[1], 2); s.testQs += StudyState.PracticeQ(qs[2])
        }
        capture("5-test-done") {
            s.testQs[2] = StudyState.PracticeQ(qs[2], 1); s.testDone.value = true
            s.testResult.value = runBlocking { svc.recordTest(c.id, "m1", listOf(true, false, false)) }
        }
        capture("6-mcqs") {
            s.closeTest(); s.section.value = StudyState.Section.MCQS; s.screen.value = StudyState.Screen.HOME; s.mcqCourse.value = c.id; s.mcqMode.value = null
            runBlocking { s.dash.value = svc.dashboard(c.id) }
        }
        if (failures.isNotEmpty()) throw AssertionError("screens failed to render:\n" + failures.joinToString("\n"))
    }

    @Test fun dark() = shoot("dark")
    @Test fun light() = shoot("light")
}
