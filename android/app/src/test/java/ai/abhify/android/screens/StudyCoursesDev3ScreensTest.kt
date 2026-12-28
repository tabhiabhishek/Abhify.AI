package ai.abhify.android.screens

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
 * 10.1.0-dev.3 (owner): Study → Courses with one of the 13 catalogue courses added (it shows in My courses with its title from
 * the catalogue and the outline note), the rest listed under "AI Agents in Practice", and the course's own page. A small
 * phone (360 dp), dark and light, state set directly (no AI). PNGs in app/build/screens/courses-dev3/.
 * Runs only on request: ./gradlew testDebugUnitTest -Pscreens
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h2600dp-xxhdpi")
class StudyCoursesDev3ScreensTest {
    private fun shoot(theme: String) {
        val app = org.robolectric.RuntimeEnvironment.getApplication()
        android.provider.Settings.Global.putFloat(app.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)
        val vm = AppViewModel(app)
        vm.g.prefs.edit().putBoolean("tour_v1_done", true).putBoolean("onboarded", true).apply()
        val s = vm.study
        val svc = s.service
        runBlocking {
            val c = svc.createCourse("agt-rag")
            svc.setPrefs(c.id, "LLM / GenAI Engineer", "intermediate", 60)
            svc.setDone(c.id, "agt-rag-1", true)
            s.st.value = svc.state(); s.tracks.value = svc.tracks()
            s.cid.value = c.id; s.detail.value = svc.courseDetail(c.id); s.dash.value = svc.dashboard(c.id)
        }
        val failures = mutableListOf<String>()
        fun capture(name: String, setup: () -> Unit) {
            setup()
            val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
            try {
                activity.setContent { AbhifyTheme(theme) { BrandBackground { StudyPrepView(vm) } } }
                Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(3))
                activity.window.decorView.captureRoboImage("build/screens/courses-dev3/${theme}-$name.png")
            } catch (e: Throwable) { failures += "$name: ${e.javaClass.simpleName} ${e.message?.take(160)}" }
            finally { activity.finish() }
        }
        capture("1-courses") { s.section.value = StudyState.Section.COURSES; s.screen.value = StudyState.Screen.HOME }
        capture("2-course") { s.section.value = StudyState.Section.COURSES; s.screen.value = StudyState.Screen.COURSE; s.courseTab.value = StudyState.CourseTab.ROADMAP }
        if (failures.isNotEmpty()) throw AssertionError("screens failed to render:\n" + failures.joinToString("\n"))
    }

    @Test fun dark() = shoot("dark")
    @Test fun light() = shoot("light")
}
