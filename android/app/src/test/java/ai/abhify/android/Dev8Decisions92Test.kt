package ai.abhify.android

import ai.abhify.android.chat.CloudHelp
import ai.abhify.android.chat.ModelSwitchIntent
import ai.abhify.android.chat.PhoneModelSwitch
import ai.abhify.android.storage.StorageTips
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.2 dev.8 (owner 2026-12-16): named phone-model switching, cloud help "ask each time", storage tips + manual backup. */
class Dev8Decisions92Test {
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()
    private val installed = listOf("qwen2.5-1.5b-instruct-q4_k_m" to "Qwen2.5 1.5B Instruct", "qwen2.5-0.5b-instruct-q4_k_m" to "Qwen2.5 0.5B Instruct")

    // ---------------------------------------------------------------- 1. switching to a phone model by name
    @Test fun namedModelRequestsAreRecognised() {
        for ((q, name) in listOf("switch to qwen 1.5b" to "qwen 1.5b", "Switch to Qwen 1.5B" to "Qwen 1.5B", "hey abhi switch to qwen 0.5b please" to "qwen 0.5b",
                "use the 1.5b model" to "1.5b", "change to gemma" to "gemma", "can you switch the model to qwen2.5 1.5b" to "qwen2.5 1.5b",
                "use phi 4" to "phi 4", "switch back to qwen 0.5b" to "qwen 0.5b"))
            assertEquals(q, name, PhoneModelSwitch.parse(q)?.name)
        assertEquals("what is python?", PhoneModelSwitch.parse("use qwen 1.5b and what is python?")?.rest)
    }

    @Test fun ordinaryMessagesAreNotModelSwitches() {
        for (q in listOf("switch to dark mode", "go to 221b baker street", "use a 2b pencil for the drawing", "change to english", "use python for this",
                "switch to the phone", "use groq", "what is qwen?", "tell me about gemma models", "Python kaise seekhein"))
            assertNull(q, PhoneModelSwitch.parse(q))
    }

    @Test fun theDesktopSharedCommandsAreUnchanged() {
        // the provider/mode commands keep matching the desktop's reference cases (Switch811Test); a model name isn't one of them
        assertNull(ModelSwitchIntent.parseRoute("switch to qwen 1.5b"))
        assertEquals("local", ModelSwitchIntent.parseRoute("switch to this phone")?.target)
    }

    @Test fun namesMatchTheInstalledModels() {
        assertEquals(listOf("qwen2.5-1.5b-instruct-q4_k_m"), PhoneModelSwitch.match("qwen 1.5b", installed))
        assertEquals(listOf("qwen2.5-0.5b-instruct-q4_k_m"), PhoneModelSwitch.match("0.5b", installed))
        assertEquals(listOf("qwen2.5-1.5b-instruct-q4_k_m"), PhoneModelSwitch.match("Qwen2.5 1.5B", installed))
        assertEquals(listOf("qwen2.5-1.5b-instruct-q4_k_m"), PhoneModelSwitch.match("qwen 1.5", installed))
        assertEquals(2, PhoneModelSwitch.match("qwen", installed).size)                        // ambiguous: Abhi asks which
        assertTrue(PhoneModelSwitch.match("gemma", installed).isEmpty())                     // not installed
        assertTrue(PhoneModelSwitch.match("15b", installed).isEmpty())                       // a size must be exact
        assertEquals(listOf("phi"), PhoneModelSwitch.match("phi 4", listOf("phi" to "Phi-4-mini")))
        assertEquals(listOf("q"), PhoneModelSwitch.match("qwen3 4b", listOf("q" to "Qwen3.5 4B")))
    }

    @Test fun theChatAnswersSwitchesItselfAndFastestBestPickAmongInstalled() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("PhoneModelSwitch.parse(text)?.let { switchToNamedModel(text, it); return }"))
        assertTrue(vm.indexOf("ModelSwitchIntent.parseRoute(text)?.let") < vm.indexOf("PhoneModelSwitch.parse(text)?.let"))
        assertTrue(vm.contains("isn't on this phone yet. Download it in Model Hub"))
        assertTrue(vm.contains("inst.minByOrNull { it.sizeBytes } else inst.maxByOrNull { it.sizeBytes }"))
        assertTrue(vm.contains("is still starting. Switch again when it's ready."))                 // a second quick pick waits
    }

    @Test fun emulatorBugsAreFixed() {
        // a pick during an answer said nothing (rows disabled silently): the sheet now says why, with Stop
        assertTrue(src("ui/V45Screens.kt").contains("An answer is being written. Wait for it, or stop it, then pick a model."))
        // DialogText inside a scrolling dialog body crashed (infinite height): it has a bounded height now
        assertTrue(src("ui/Components.kt").contains("Column(Modifier.heightIn(max = 480.dp).verticalScroll(rememberScrollState())) { Text(text, style = style"))
    }

    @Test fun emulatorFindingsTheOwnerApproved() {
        val vm = src("ui/AppViewModel.kt")
        // (1) memories on a new install: asked in setup and when the first memory is saved; the note once, not under every answer
        assertTrue(src("ui/SetupScreens.kt").contains("Use your saved memories in answers (on this phone)"))
        assertTrue(vm.contains("if (fact != null) askMemoryConsentIfUndecided()") && src("ui/V34State.kt").contains("vm.askMemoryConsentIfUndecided()"))
        assertTrue(vm.contains("&& !memoryNoteShown) {"))
        assertTrue(src("ui/MainActivity.kt").contains("MemoryConsentDialog(vm)"))
        // (2) no model: Home doesn't say Ready; the chat notice has a button
        assertTrue(src("ui/V45Screens.kt").contains("AiOrb(state, 88, label = status)") && src("ui/Aurora.kt").contains("\"No AI model yet\""))   // dev.9 (R1): one status for text and orb
        assertTrue(src("ui/HomeScreens.kt").contains("TextButton(onModelHub) { Text(\"Open Model Hub\") }"))
        // (3) the page/sheet/slide instruction only when the document has such markers
        val withMarkers = ai.abhify.android.chat.PromptBuilder.build("q", emptyList(), emptyList(), "",
            doc = ai.abhify.android.chat.PromptBuilder.Doc("a.pdf", "[[Page 1]]\nHello", true, untrusted = true)).first().content
        val without = ai.abhify.android.chat.PromptBuilder.build("q", emptyList(), emptyList(), "",
            doc = ai.abhify.android.chat.PromptBuilder.Doc("a.txt", "Just text", true, untrusted = true)).first().content
        assertTrue(withMarkers.contains("Mention the page, sheet or slide marker"))
        assertFalse(without.contains("marker"))
        assertFalse(without.contains("[Page 3]"))
        // (4) wording
        assertFalse(src("ui/SetupScreens.kt").contains("(about 1 GB)"))
        assertFalse(src("device/Setup.kt").contains("Model Hub (Settings)"))
        assertFalse(src("ui/OnboardingScreens.kt").contains("unless you later turn on cloud sync"))
        assertTrue(src("ui/V34Screens.kt").contains("if (m.items.size == 1) \"memory\" else \"memories\""))
        assertTrue(ai.abhify.android.ui.WhatsNew.ITEMS.any { it.first == "Your Home, your way" })     // 9.6: the card lists 9.6's news
        // (5) download progress at most twice a second
        assertEquals(500L, ai.abhify.android.DownloadService.PROGRESS_EVERY_MS)
    }

    // ---------------------------------------------------------------- 2. cloud help: ask each time
    @Test fun refusalsAreRecognisedAndRealAnswersAreNot() {
        for (a in listOf("I'm sorry, but I can't assist with that.", "I’m sorry, but I cannot help with that request.", "Sorry, I can't help with that.",
                "I am sorry, I am unable to provide that information.", "As an AI language model, I cannot browse the internet."))
            assertTrue(a, CloudHelp.refusal(a))
        for (a in listOf("", "Python seekhne ke liye pehle basics se shuru karein: variables, loops aur functions.",
                "I can't be sure about today's price, but in general gold prices depend on demand.",
                "Sure! Here is a plan. " + "Step. ".repeat(80), "I'm sorry to hear that. Here are some tips to sleep better: keep a routine."))
            assertFalse(a, CloudHelp.refusal(a))
        assertFalse(CloudHelp.refusal("I'm sorry, but I can't assist with that. " + "x".repeat(400)))   // long answers are kept
    }

    @Test fun cloudHelpIsOffByDefaultAsksFirstAndStaysOneQuestion() {
        val graph = src("AppGraph.kt"); val vm = src("ui/AppViewModel.kt")
        assertTrue(graph.contains("prefs.getBoolean(\"cloud_help\", false)"))
        assertTrue(vm.contains("if (!g.cloudHelp || !g.onlineAllowed || !online.value || aiMode.value == AiMode.ONLINE) return null"))
        // both triggers ask (the dialog), and only a firewall-allowed question goes
        assertTrue(vm.contains("askOnline(p.title, ai.abhify.android.chat.CloudHelp.REASON_LIVE, sent = question)"))   // dev.9: shows what is sent
        assertTrue(vm.contains("declined -> ai.abhify.android.chat.CloudHelp.REASON_REFUSED; echoed -> ai.abhify.android.chat.CloudHelp.REASON_ECHO") && vm.contains("if (askOnline(p.title, why, sent = question))"))   // dev.9 adds the echo case
        assertTrue(vm.contains("&& pfDecision.allowed && onlineProblems.isEmpty()) {"))
        assertTrue(vm.contains("if (cloudHelpRoute != null && (!pfDecision.allowed || onlineProblems.isNotEmpty())) {"))
        // one question: a forced route for this answer only; the AI mode is never changed by cloud help
        val block = vm.substringAfter("var cloudHelpRoute").substringBefore("} catch (e: kotlinx.coroutines.CancellationException)")
        assertFalse(block.contains("setAiMode("))
        assertTrue(vm.contains("g.hybrid.generateOn(cloudHelpRoute!!, local, onlinePrompt)"))
        // honest about a cloud model without search
        assertTrue(vm.contains("if (cloudHelpRoute != null) ai.abhify.android.chat.CloudHelp.LIVE_NOTE else null"))
        assertTrue(CloudHelp.note("Gemini", live = true).contains("may not know events after its training date"))
        assertTrue(CloudHelp.note("Gemini", live = false).contains("your next message is answered on this phone"))
        assertTrue(src("ui/ProviderScreens.kt").contains("SwitchRow(\"Cloud help for current information\""))
        assertTrue(src("ui/PrivacyFirewallCard.kt").contains("\"Stay on this phone\""))
    }

    // ---------------------------------------------------------------- 3. storage tips + manual backup
    @Test fun storageTipsSayWhereTheSpaceGoes() {
        val mb = 1L shl 20
        val t = StorageTips.lines(1700 * mb, listOf(StorageTips.Model("a", "Qwen2.5 1.5B Instruct", 1066 * mb, true),
            StorageTips.Model("b", "Qwen2.5 0.5B Instruct", 469 * mb, false)), 12 * mb)
        assertTrue(t[0], t[0].startsWith("AI models use 1.50 GB of 1.66 GB (90%): most of the space."))
        assertTrue(t[1], t[1].contains("Removing Qwen2.5 0.5B Instruct frees 469.0 MB"))
        assertTrue(t.last().contains("Google Drive") && t.last().contains("nothing uploads by itself"))
        val one = StorageTips.lines(1200 * mb, listOf(StorageTips.Model("a", "Qwen2.5 1.5B Instruct", 1066 * mb, true)), mb)
        assertTrue(one[1].startsWith("Only the model in use is installed"))
        val screen = src("ui/V34Screens.kt")
        assertTrue(screen.contains("SettingsGroup(\"Where the space goes\")") && screen.contains("NavRow(\"💾\", \"Back up to my Google Drive\""))
    }
}
