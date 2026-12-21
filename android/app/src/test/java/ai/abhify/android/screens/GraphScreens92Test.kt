package ai.abhify.android.screens

import ai.abhify.android.chat.addTasks
import ai.abhify.android.chat.addWorkspace
import ai.abhify.android.chat.linkToWorkspace
import ai.abhify.android.chat.saveNote
import ai.abhify.android.chat.tasks
import ai.abhify.android.ui.AbhifyTheme
import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.BrandBackground
import ai.abhify.android.ui.KnowledgeGraph92
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** 9.2 Phase 3: the knowledge graph explorer on a small phone (360 dp), list and map, dark and light, with sample data.
 *  PNGs in app/build/screens/graph/. Runs only on request: ./gradlew testDebugUnitTest -Pscreens */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h1400dp-xxhdpi")
class GraphScreens92Test {
    @Test fun explorer() {
        val app = org.robolectric.RuntimeEnvironment.getApplication()
        val vm = AppViewModel(app)
        val g = vm.g
        g.consent.set("assistant.records.local", true)
        val w = g.db.addWorkspace("Solar pump", "project")
        val chat = g.db.newConversation("Pump sizing"); g.db.addMessage(chat, "user", "How many panels for a two horsepower solar pump with drip irrigation?")
        val c2 = g.db.newConversation("Drip irrigation"); g.db.addMessage(c2, "user", "Drip irrigation emitters and solar panels for a small farm")
        g.db.linkToWorkspace(w, "chat", chat)
        g.db.saveNote(null, w, "Subsidy forms", "State subsidy for solar irrigation pumps: forms and deadlines")
        g.db.addTasks(w, listOf("Order the panels"))
        val task = g.db.tasks(w).first().id
        vm.personalHub.saveGoal(mapOf("title" to "Finish the pump pilot", "links" to listOf(mapOf("kind" to "project_todo", "ref" to task.toString(), "label" to "panels"))))
        val failures = mutableListOf<String>()
        for (theme in listOf("dark", "light")) for (map in listOf(false, true)) {
            val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
            try {
                activity.setContent { AbhifyTheme(theme) { BrandBackground { Column(Modifier.padding(16.dp).verticalScroll(rememberScrollState())) { KnowledgeGraph92(vm, startOpen = true, startMap = map) } } } }
                Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(3))
                activity.window.decorView.captureRoboImage("build/screens/graph/$theme-${if (map) "map" else "list"}.png")
            } catch (e: Throwable) { failures += "$theme $map: ${e.javaClass.simpleName} ${e.message?.take(160)}" } finally { activity.finish() }
        }
        check(failures.isEmpty()) { failures.joinToString("\n") }
    }
}
