package ai.abhify.android.screens

import ai.abhify.android.ui.AbhifyTheme
import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.BrandBackground
import ai.abhify.android.ui.ChatTab
import ai.abhify.android.ui.LocalOpenPart
import ai.abhify.android.ui.VocabSettingsGroup
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * 10.3.0-dev.1: Settings → Voice → Personal vocabulary (open, with entries) and the Chat composer while listening and while
 * processing (hold to talk), with a vocabulary note, on a small phone in dark and light. PNGs in app/build/screens/assist103/;
 * a screen that throws while composing fails the test. Runs only on request: ./gradlew testDebugUnitTest -Pscreens
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h800dp-xxhdpi")
class Assistant103ScreensTest {
    private fun shoot(theme: String) {
        val app = org.robolectric.RuntimeEnvironment.getApplication()
        android.provider.Settings.Global.putFloat(app.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)
        val vm = AppViewModel(app)
        vm.g.prefs.edit().putBoolean("tour_v1_done", true).putBoolean("onboarded", true).apply()
        vm.vocab.add("PyTorch", "pie torch, pi torch", "en"); vm.vocab.add("Kubernetes", "cooper netties", "en"); vm.vocab.add("बेंगलुरु", "बंगलौर", "hi")
        val failures = mutableListOf<String>()
        fun capture(name: String, setup: () -> Unit, content: @androidx.compose.runtime.Composable () -> Unit) {
            setup()
            val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
            try {
                activity.setContent { AbhifyTheme(theme) { BrandBackground { content() } } }
                Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(1))
                activity.window.decorView.captureRoboImage("build/screens/assist103/${theme}-$name.png")
            } catch (e: Throwable) { failures += "$name: ${e.javaClass.simpleName} ${e.message?.take(160)}" }
            finally { activity.finish() }
        }
        capture("1-vocabulary", {}) {
            CompositionLocalProvider(LocalOpenPart provides mutableStateOf("vocab")) {
                Column(Modifier.verticalScroll(rememberScrollState())) { VocabSettingsGroup(vm) }
            }
        }
        capture("2-composer-listening", { vm.tab.value = AppViewModel.Tab.CHAT; vm.listening.value = true; vm.heard.value = "I use pie torch for"
            vm.composerMic.ptt.press(0); vm.composerMic.sync() }) { ChatTab(vm, { it() }) }
        capture("3-composer-processing", { vm.listening.value = false; vm.heard.value = ""; vm.composerMic.ptt.release(5_000); vm.composerMic.sync()
            vm.vocabNote.value = "Corrected after recognition with your vocabulary: \"pie torch\" → \"PyTorch\"." }) { ChatTab(vm, { it() }) }
        if (failures.isNotEmpty()) throw AssertionError("screens failed to render:\n" + failures.joinToString("\n"))
    }

    @Test fun dark() = shoot("dark")
    @Test fun light() = shoot("light")
}
