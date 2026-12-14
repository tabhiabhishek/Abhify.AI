package ai.abhify.android.screens

import ai.abhify.android.ui.AbhifyTheme
import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.BrandBackground
import ai.abhify.android.ui.Router
import ai.abhify.android.ui.SETTINGS_CATS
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
 * 9.0 UI audit: every page the app can open (each Route, and each Settings category), rendered at a small-phone width
 * (360 dp) and a tall window so the whole page is in one image, dark and light. PNGs in app/build/screens/routes/ for review;
 * a page that throws while composing fails the test. Runs only on request: ./gradlew testDebugUnitTest -Pscreens
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h3600dp-xxhdpi")
class RouteScreensTest {
    private val routes = AppViewModel.Route.entries.filter { it != AppViewModel.Route.HOME }

    private fun shoot(theme: String) {
        // a real 64-bit phone (the test runtime reports a 32-bit processor, which shows the "can't run" page everywhere)
        org.robolectric.util.ReflectionHelpers.setStaticField(android.os.Build::class.java, "SUPPORTED_ABIS", arrayOf("arm64-v8a"))
        org.robolectric.util.ReflectionHelpers.setStaticField(android.os.Build::class.java, "SUPPORTED_64_BIT_ABIS", arrayOf("arm64-v8a"))
        val app = org.robolectric.RuntimeEnvironment.getApplication()
        // a mid-range phone: 8 GB RAM (4 GB free) and 20 GB free storage (the test runtime reports 0, so every model "doesn't fit")
        android.provider.Settings.Global.putFloat(app.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)   // cards appear at once (as with "Remove animations")
        val am = app.getSystemService(android.app.ActivityManager::class.java)
        Shadows.shadowOf(am).setMemoryInfo(android.app.ActivityManager.MemoryInfo().apply { totalMem = 8L shl 30; availMem = 4L shl 30; threshold = 256L shl 20 })
        org.robolectric.shadows.ShadowStatFs.registerStats(app.filesDir, 5_000_000, 5_000_000, 5_000_000)
        val vm = AppViewModel(app)
        vm.g.prefs.edit().putBoolean("tour_v1_done", true).putBoolean("onboarded", true).apply()
        val failures = mutableListOf<String>()
        fun capture(name: String) {
            val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
            try {
                activity.setContent { AbhifyTheme(theme) { BrandBackground { Router(vm, {}, { it() }, {}) } } }
                Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(4))   // let the cards finish rising in
                activity.window.decorView.captureRoboImage("build/screens/routes/${theme}-$name.png")
            } catch (e: Throwable) { failures += "$name: ${e.javaClass.simpleName} ${e.message?.take(120)}" }
            finally { activity.finish() }
        }
        for (r in routes) {
            vm.stack.clear(); vm.stack += AppViewModel.Route.HOME; vm.stack += r
            if (r == AppViewModel.Route.SETTINGS) {
                for ((cat, _) in SETTINGS_CATS) { vm.g.prefs.edit().putString("settings_cat", cat).apply(); capture("settings-$cat") }
            } else if (r == AppViewModel.Route.MODELS) {                  // 9.0: each Model Hub tab
                for (t in 0..2) { vm.g.prefs.edit().putInt("hub_tab", t).apply(); capture("models-tab$t") }
                vm.g.prefs.edit().remove("hub_tab").apply()
            } else capture(r.name.lowercase())
        }
        if (failures.isNotEmpty()) throw AssertionError("pages failed to render:\n" + failures.joinToString("\n"))
    }

    @Test fun dark() = shoot("dark")
    @Test fun light() = shoot("light")
}
