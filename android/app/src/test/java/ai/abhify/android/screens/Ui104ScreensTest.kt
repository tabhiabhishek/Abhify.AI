package ai.abhify.android.screens

import ai.abhify.android.ui.AbhifyTheme
import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.BrandBackground
import ai.abhify.android.ui.LoadState
import ai.abhify.android.ui.PageBody
import ai.abhify.android.ui.Router
import ai.abhify.android.ui.SectionTitle
import ai.abhify.android.ui.SkeletonCourseCard
import ai.abhify.android.ui.SkeletonList
import ai.abhify.android.ui.SkeletonStats
import ai.abhify.android.ui.StateView
import ai.abhify.android.ui.StudyPrepView
import ai.abhify.android.ui.StudyState
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Density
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
 * 10.4.0-dev.1 (UI/UX & Accessibility): the page states (skeletons, empty, nothing matches, offline, not available, error
 * with Try again), Study's lesson while it is written and the course list while it loads, the history page at font scale
 * 2.0, in landscape (w800dp-h360dp) and in a short window like one with the keyboard open. Dark and light, state set
 * directly (no AI, no network, a fresh test data folder). PNGs in app/build/screens/ui104/.
 * Runs only on request: ./gradlew testDebugUnitTest -Pscreens --tests '*Ui104Screens*'
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h800dp-xxhdpi")
class Ui104ScreensTest {
    private val failures = mutableListOf<String>()

    private fun vm(): AppViewModel {
        org.robolectric.util.ReflectionHelpers.setStaticField(android.os.Build::class.java, "SUPPORTED_ABIS", arrayOf("arm64-v8a"))
        org.robolectric.util.ReflectionHelpers.setStaticField(android.os.Build::class.java, "SUPPORTED_64_BIT_ABIS", arrayOf("arm64-v8a"))
        val app = org.robolectric.RuntimeEnvironment.getApplication()
        android.provider.Settings.Global.putFloat(app.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)
        return AppViewModel(app).also { it.g.prefs.edit().putBoolean("tour_v1_done", true).putBoolean("onboarded", true).apply() }
    }

    private fun capture(theme: String, name: String, fontScale: Float = 1f, content: @Composable () -> Unit) {
        val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
        try {
            activity.setContent { AbhifyTheme(theme) { BrandBackground {
                val d = LocalDensity.current
                CompositionLocalProvider(LocalDensity provides Density(d.density, d.fontScale * fontScale)) { content() }
            } } }
            Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(2))
            activity.window.decorView.captureRoboImage("build/screens/ui104/${theme}-$name.png")
        } catch (e: Throwable) { failures += "$name: ${e.javaClass.simpleName} ${e.message?.take(160)}" }
        finally { activity.finish() }
    }
    private fun done() { if (failures.isNotEmpty()) throw AssertionError("screens failed to render:\n" + failures.joinToString("\n")) }

    @Composable private fun States(retry: () -> Unit = {}) = PageBody {
        SectionTitle("Loading: list"); SkeletonList(3)
        SectionTitle("Loading: course card"); SkeletonCourseCard(1)
        SectionTitle("Loading: stats"); SkeletonStats(1, 3)
        SectionTitle("Empty"); StateView(LoadState.Empty, "💬", "No conversations yet", "Your chats appear here.")
        SectionTitle("Nothing matches"); StateView(LoadState.EmptySearch, "💬", "No conversations yet", searchHint = "Try other words or dates.")
        SectionTitle("Offline"); StateView(LoadState.Offline, "📰", "No news yet", onRetry = retry)
        SectionTitle("Not available"); StateView(LoadState.Unavailable, "🎤", "", unavailableText = "Microphone permission is off. Turn it on in Android settings.")
        SectionTitle("Error"); StateView(LoadState.Error("Couldn't load your chats: the database is busy."), "💬", "No conversations yet", onRetry = retry)
    }

    private fun shoot(theme: String) {
        val vm = vm()
        // Study: a lesson being written (before 10.4: a blank page under the busy line). The course list's loading shape is in 1-states.
        val s = vm.study
        runBlocking {
            val c = s.service.createCourse("agt-rag")
            s.st.value = s.service.state(); s.tracks.value = s.service.tracks()
            s.cid.value = c.id; s.detail.value = s.service.courseDetail(c.id); s.dash.value = s.service.dashboard(c.id)
        }
        s.section.value = StudyState.Section.COURSES; s.screen.value = StudyState.Screen.LESSON
        s.lessonId.value = "agt-rag-1"; s.lesson.value = null; s.error.value = null
        s.busy.value = "Writing your lesson for your goal and level… on this phone this can take a few minutes."
        capture(theme, "3-study-lesson-loading") { StudyPrepView(vm) }
        s.busy.value = null
        // Conversation history after its first load (empty: no "flash"; the real empty state) at font scale 2.0
        vm.stack.clear(); vm.stack += AppViewModel.Route.HOME; vm.stack += AppViewModel.Route.HISTORY
        capture(theme, "4-history-font2", fontScale = 2f) { Router(vm, {}, { it() }, {}) }
        done()
    }

    /** Every state on one tall page, at the normal font size and at font scale 2.0 (nothing may clip). */
    @Test @Config(qualifiers = "w360dp-h3400dp-xxhdpi")
    fun states() {
        vm()
        for (theme in listOf("dark", "light")) {
            capture(theme, "1-states") { States() }
            capture(theme, "2-states-font2", fontScale = 2f) { States() }
        }
        done()
    }

    @Test fun dark() = shoot("dark")
    @Test fun light() = shoot("light")

    /** Landscape on a phone: the page states and the memory page keep a readable width, nothing clips. */
    @Test @Config(qualifiers = "w800dp-h360dp-land-xxhdpi")
    fun landscape() {
        val vm = vm()
        capture("dark", "6-landscape-states") { States() }
        vm.stack.clear(); vm.stack += AppViewModel.Route.HOME; vm.stack += AppViewModel.Route.MEMORIES
        capture("dark", "7-landscape-memory") { Router(vm, {}, { it() }, {}) }
        done()
    }

    /** A short window, like a phone with the keyboard open (about 400 dp left above it): Search keeps its field and space. */
    @Test @Config(qualifiers = "w360dp-h400dp-xxhdpi")
    fun keyboardOpen() {
        val vm = vm()
        vm.stack.clear(); vm.stack += AppViewModel.Route.HOME; vm.stack += AppViewModel.Route.SEARCH
        capture("light", "8-short-window-search") { Router(vm, {}, { it() }, {}) }
        vm.stack.clear(); vm.stack += AppViewModel.Route.HOME; vm.stack += AppViewModel.Route.HISTORY
        capture("light", "9-short-window-history") { Router(vm, {}, { it() }, {}) }
        done()
    }
}
