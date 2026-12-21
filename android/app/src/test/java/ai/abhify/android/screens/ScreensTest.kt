package ai.abhify.android.screens

import ai.abhify.android.ui.AbhifyTheme
import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.BrandBackground
import ai.abhify.android.ui.HomeScreen
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * 8.2.1 Android screen tests: every bottom-bar tab and the main secondary tabs, rendered on the JVM (Robolectric, native
 * graphics) at phone size in dark and light, saved as PNGs in app/build/screens/ for review. They run only on request:
 * ./gradlew testDebugUnitTest -Pscreens (they download Robolectric's Android runtime once). A screen that throws while
 * composing fails the test, so this also catches crashes on screens nobody opened.
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class ScreensTest {
    private val tabs = listOf(AppViewModel.Tab.HOME, AppViewModel.Tab.CHAT, AppViewModel.Tab.STUDY, AppViewModel.Tab.NEWS, AppViewModel.Tab.MORE,
        AppViewModel.Tab.KNOWLEDGE, AppViewModel.Tab.DOCS, AppViewModel.Tab.CAREER)

    private fun shoot(theme: String) {
        val app = org.robolectric.RuntimeEnvironment.getApplication()
        // 9.2.0-dev.6: render with Android's "remove animations" setting, the app's own reduced-motion path (reducedMotion()).
        // The orb's and skeletons' infinite animations otherwise keep the main looper busy, and the capture sometimes never
        // finished (two hangs of 25+ minutes in a row, stack in InfiniteTransition.onFrame). The app itself is unchanged.
        android.provider.Settings.Global.putFloat(app.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)
        app.getSharedPreferences("abhify", android.content.Context.MODE_PRIVATE).edit().putBoolean("tour_v1_done", true).apply()
        val vm = AppViewModel(app)
        vm.g.prefs.edit().putBoolean("tour_v1_done", true).apply()
        for (t in tabs) {
            val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
            vm.tab.value = t
            activity.setContent { AbhifyTheme(theme) { BrandBackground { HomeScreen(vm) { } } } }
            Shadows.shadowOf(android.os.Looper.getMainLooper()).idle()
            activity.window.decorView.captureRoboImage("build/screens/${theme}-${t.name.lowercase()}.png")
            activity.finish()
        }
    }

    @Test fun darkTheme() = shoot("dark")
    @Test fun lightTheme() = shoot("light")
}
