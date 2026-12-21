package ai.abhify.android

import ai.abhify.android.chat.ModelSwitchIntent
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.1.1 (owner-approved): calm Home hero, compact Today, quiet answer actions with a ⋯ sheet, chips that never wrap, and
 *  "change the model" answered by the app (opens the model picker). Nothing removed. */
class Ui811Test {
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    @Test fun changeTheModelOpensThePickerInsteadOfAskingTheModel() {
        for (t in listOf("hai abhi can you change the model", "change the model", "Switch model", "can you switch to another model?",
                "please use a different model", "I want to change the AI model", "hey abhi, change model please", "open the model picker"))
            assertTrue(t, ModelSwitchIntent.matches(t))
        for (t in listOf("what is a model?", "explain how language models work", "change the colour of my model train", "model",
                "can you change the tone of this email", "which model are you?"))
            assertFalse(t, ModelSwitchIntent.matches(t))
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("ModelSwitchIntent.matches(text)") && vm.contains("openModelPicker.value = true; return"))
        assertTrue(vm.indexOf("Identity.answer(text, g.assistantName)") < vm.indexOf("ModelSwitchIntent.matches(text)"))   // after identity, before any AI
        assertTrue(src("ui/HomeScreens.kt").contains("if (vm.openModelPicker.value) { modelsOpen = true; vm.openModelPicker.value = false }"))
    }

    @Test fun answerActionsAreOneQuietRowAndEverythingElseIsInTheSheet() {
        val h = src("ui/HomeScreens.kt")
        assertTrue(h.contains("contentDescription = \"More actions for this answer\""))
        for (a in listOf("\"Actions: summarise, explain, translate…\"", "\"Share\"", "\"Save to Knowledge\"", "\"Save as a note\"", "\"Regenerate\"", "\"Correct this answer\""))
            assertTrue(a, h.contains(a))                                                               // nothing removed, one tap further
        assertTrue(h.contains("Text(\"↻ Retry\"") && h.contains("Text(\"🔑 Open AI Providers\""))      // fixes for the answer stay visible
        assertTrue(h.contains("Text(\"🗣 Talk\", style = MaterialTheme.typography.labelLarge, maxLines = 1, softWrap = false)"))   // 8.2: one voice chip
        assertTrue(File("src/main/java/ai/abhify/android/ui/VoiceScreens.kt").readText().contains("androidx.compose.material3.Switch(v.firstMode.value, { v.firstMode.value = it }"))
    }

    @Test fun homeHeroIsCalmAndTodayIsCompact() {
        val home = src("ui/V45Screens.kt")
        assertFalse(home.contains("HeroBrush"))                                                       // no solid blue card
        assertTrue(home.contains("AiOrb(state, 88, label = status)") && home.contains("HeroChip(\"Summarise my day\")"))
        val hub = src("ui/HubScreens.kt")
        // 8.12 (owner): Today as tiles (it was lines in 8.1.1)
        assertTrue(listOf("Top 3", "Agenda", "Focus", "Goals", "Habits").all { hub.contains("HubTile(\"") && hub.contains("\"$it\"") })
    }
}
