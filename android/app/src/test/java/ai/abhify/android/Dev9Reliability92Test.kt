package ai.abhify.android

import ai.abhify.android.chat.CloudHelp
import ai.abhify.android.chat.Continuation
import ai.abhify.android.chat.Continuation.Turn
import ai.abhify.android.chat.PhoneModelSwitch
import ai.abhify.android.ui.OrbState
import ai.abhify.android.ui.PhoneModelCondition
import ai.abhify.android.ui.orbStatusText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.2 dev.9 (owner-approved R1–R5 from the dev.8 emulator run): orb status, echo answers, model history, Stop, "already using". */
class Dev9Reliability92Test {
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    // ---------------------------------------------------------------- R1: the orb says what Home says
    @Test fun r1OrbStatusFollowsTheRealModelState() {
        val idle = OrbState.IDLE
        // fresh install / model removed: nothing can answer
        assertEquals("No AI model yet", orbStatusText(idle, PhoneModelCondition.NONE, nothingCanAnswer = true, deviceMode = false))
        assertEquals("No AI model yet", orbStatusText(idle, PhoneModelCondition.NONE, nothingCanAnswer = true, deviceMode = true))
        // downloading the first model
        assertEquals("Downloading an AI model", orbStatusText(idle, PhoneModelCondition.DOWNLOADING, nothingCanAnswer = true, deviceMode = false))
        // installed, not started yet / starting / ready / failed (phone mode)
        assertEquals("Ready · the phone model starts on your first question", orbStatusText(idle, PhoneModelCondition.NOT_STARTED, false, true))
        assertEquals("Starting the phone model", orbStatusText(idle, PhoneModelCondition.STARTING, false, true))
        assertEquals("Ready", orbStatusText(idle, PhoneModelCondition.READY, false, true))
        assertEquals("Needs attention: the phone model couldn't start", orbStatusText(OrbState.ERROR, PhoneModelCondition.FAILED, false, true))
        // no phone model but an online AI can answer (Auto/Online): Ready, as before
        assertEquals("Ready", orbStatusText(idle, PhoneModelCondition.NONE, nothingCanAnswer = false, deviceMode = false))
        // activity always wins
        assertEquals(OrbState.LISTENING.label, orbStatusText(OrbState.LISTENING, PhoneModelCondition.NONE, true, false))
        assertEquals(OrbState.OFFLINE.label, orbStatusText(OrbState.OFFLINE, PhoneModelCondition.NONE, true, false))
    }

    @Test fun r1VisibleTextAndSpokenLabelAreTheSameString() {
        val home = src("ui/V45Screens.kt")
        assertTrue(home.contains("val status = orbStatusOf(vm, state, downloading = "))
        assertTrue(home.contains(" + \" · \" + status"))                                   // the visible line
        assertTrue(home.contains("AiOrb(state, 52, label = status)") && home.contains("AiOrb(state, 88, label = status)"))   // the spoken label
        assertTrue(home.contains("label = if (m == null) \"No AI model yet\" else orbStatusOf(vm)"))
        assertTrue(src("ui/HomeScreens.kt").contains("AiOrb(orbStateOf(vm), 96, label = orbStatusOf(vm))"))
        assertTrue(src("ui/Aurora.kt").contains("contentDescription = \"Abhify.AI: \${label ?: state.label}\""))
    }

    // ---------------------------------------------------------------- R2: an answer that only repeats the question
    @Test fun r2EchoesAreRecognised() {
        val echoes = listOf(
            "Python kaise seekhein jaldi se" to "Python kaise seekhein jaldi se?",                                   // Hinglish, exact
            "Python kaise seekhein jaldi se" to "python kaiseee seekhein jaldi se",                                  // transliteration
            "kya tum mujhe bata sakte ho ki python kaise seekhein" to "Kya aap mujhe bata sakte hain ki Python kaise seekhein?",   // pronoun swap
            "What is the capital of France?" to "What is the capital of France?",                                     // English, exact
            "what is the capital of france" to "What is the capital of France",                                       // punctuation/case
            "मैं पायथन कैसे सीखूं जल्दी से" to "मैं पायथन कैसे सीखूं जल्दी से?",                                            // Hindi
            "Tell me about Delhi weather today" to "You asked: Tell me about Delhi weather today.")                   // with a prefix
        for ((q, a) in echoes) assertTrue("$q -> $a", CloudHelp.echo(q, a))
    }

    @Test fun r2RealAnswersAreNotEchoes() {
        val answers = listOf(
            "Is 7 a prime number?" to "Yes.",                                                                         // short answer
            "Is Python easy to learn?" to "Yes, Python is easy to learn.",                                            // confirmation
            "Is Python easy to learn" to "Python is easy to learn.",                                                  // statement answer
            "What is the capital of France?" to "What is the capital of France? Paris.",                              // echo + answer
            "What is the best laptop for me" to "What is your budget for the best laptop?",                          // clarifying question
            "Translate 'how are you' into English please" to "How are you",                                          // translation asked
            "Repeat after me: I love my India" to "I love my India",                                                  // repeat asked
            "What does \"carpe diem\" mean in English" to "\"Carpe diem\" means \"seize the day\".",                   // quoted
            "Write a python function to add two numbers" to "```python\ndef add(a, b):\n    return a + b\n```",     // code
            "how to print hello world in python" to "```python\nprint(\"hello world\")\n```",
            "Python kaise seekhein jaldi se" to "Python seekhne ke liye pehle basics se shuru karein: variables, loops aur functions.",
            "मैं पायथन कैसे सीखूं" to "पायथन सीखने के लिए रोज़ थोड़ा अभ्यास करें।",
            "what is the boiling point of water" to "The boiling point of water is 100 °C.",
            "hi" to "hi",                                                                                             // too short to judge
            "Python kaise seekhein jaldi se" to "")
        for ((q, a) in answers) assertFalse("$q -> $a", CloudHelp.echo(q, a))
    }

    @Test fun r2RecoveryAsksFirstRechecksTheFirewallAndOnlySuggests() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("val echoed = phoneAnswered && !declined && sb.isNotBlank() && ai.abhify.android.chat.CloudHelp.echo(question, sb.toString())"))
        // cloud help: the existing dialog (with the exact message), then the firewall again on the exact payload before it goes
        assertTrue(vm.contains("if (askOnline(p.title, why, sent = question))"))
        val after = vm.substringAfter("if (askOnline(p.title, why, sent = question))")
        assertTrue(after.indexOf("PrivacyFirewall.decide(pfItems, g.privateTerms())") < after.indexOf("g.hybrid.generateOn(ai.abhify.android.ai.Route.Personal(p), local, onlinePrompt)"))
        assertTrue(src("ui/PrivacyFirewallCard.kt").contains("What is sent: "))
        // honest wording: repeated, not "declined"
        assertTrue(CloudHelp.REASON_ECHO.contains("only repeated your question") && !CloudHelp.REASON_ECHO.contains("declined"))
        // no cloud help: a suggestion only; never switches or downloads by itself
        val noCloud = vm.substringAfter("if (echoed && !helped) {").substringBefore("} catch (e: kotlinx.coroutines.CancellationException)")
        assertTrue(noCloud.contains("betterInstalledModel()") && noCloud.contains("noAnswer = true"))
        assertFalse(noCloud.contains("pickModel(") || noCloud.contains("download") || noCloud.contains("setAiMode("))
        assertEquals("switch to qwen 1.5b", PhoneModelSwitch.phrase("Qwen2.5 1.5B Instruct"))
        assertEquals("qwen 1.5b", PhoneModelSwitch.parse(PhoneModelSwitch.phrase("Qwen2.5 1.5B Instruct"))?.name)   // the suggestion works as said
    }

    // ---------------------------------------------------------------- R3: what the model gets as history
    @Test fun r3StoppedFailedEmptyAndEchoAnswersAreNotGivenToTheModel() {
        val chat = listOf(
            Turn("user", "What is Python?"), Turn("assistant", "Python is a programming language."),                    // complete: kept
            Turn("user", "Python kaise seekhein?"), Turn("assistant", "Python seekhne ke liye", Continuation.Status.STOPPED),   // stopped
            Turn("user", "Explain loops"), Turn("assistant", Continuation.STOPPED_EMPTY, Continuation.Status.STOPPED),
            Turn("user", "And functions?"), Turn("assistant", "⚠️ The answer couldn't be completed"),                    // failed
            Turn("user", "kya hai list"), Turn("assistant", "kya hai list?", Continuation.Status.NO_ANSWER),             // echo
            Turn("user", "Give an example"), Turn("assistant", "for i in range(3): print(i)", Continuation.Status.LENGTH))  // length: complete text
        val ctx = Continuation.modelContext(chat)
        assertEquals(listOf("What is Python?", "Python is a programming language.", "Give an example", "for i in range(3): print(i)"), ctx.map { it.content })
        // well-formed: user/assistant alternate, never two questions in a row
        ctx.zipWithNext().forEach { (a, b) -> assertTrue(a.role != b.role) }
        // the visible chat isn't touched: the input list still has every row
        assertEquals(12, chat.size)
    }

    @Test fun r3StopThenAskAgainGivesACleanHistory() {
        // 1 ask, 2 stop, 3 ask another question in the same chat: the stopped text isn't a completed answer in the history
        val ctx = Continuation.modelContext(listOf(Turn("user", "Python kaise seekhein?"), Turn("assistant", "I'm sorry, but", Continuation.Status.STOPPED)))
        assertTrue(ctx.isEmpty())
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("val history = ai.abhify.android.chat.Continuation.modelContext((if (regenerate) all.dropLast(1) else all)"))   // stored chats
        assertTrue(vm.contains("Quad(-1L, ai.abhify.android.chat.Continuation.modelContext(messages.take("))                                 // private chats
        assertTrue(vm.contains("val history = ai.abhify.android.chat.Continuation.modelContext(rows.takeWhile { it.id != m.dbId }"))       // Continue
    }

    // ---------------------------------------------------------------- R4: Stop keeps a visible answer
    @Test fun r4StopKeepsTheAnswerVisibleAndStoredOnce() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("catch (e: kotlinx.coroutines.CancellationException) { stoppedByUser = true; throw e"))
        assertTrue(vm.contains("val stoppedEmpty = stoppedByUser && answer.isEmpty() && failure == null"))
        assertTrue(vm.contains("stoppedEmpty -> ai.abhify.android.chat.Continuation.Status.STOPPED"))
        // stored in one place only (no duplicate after a cancel), with the kept text
        assertEquals(1, Regex("g\\.db\\.addMessage\\(conv, \"assistant\", text, note").findAll(vm).count())
        assertFalse(vm.contains("g.db.addMessage(conv, \"assistant\", answer, note"))
        // a partial answer with no Done event is STOPPED (shown as partial, never as complete)
        assertEquals(Continuation.Status.STOPPED, Continuation.statusOf(false, false, false, null))
        val bubble = src("ui/HomeScreens.kt")
        assertTrue(bubble.contains("\"Stopped: partial answer (you stopped it).\"") && Continuation.STOPPED_EMPTY == "Stopped before answering.")
        assertTrue(bubble.contains("\"No answer: the model only repeated your question.\""))
        // nothing to continue after an empty stop; Retry is still there
        assertTrue(vm.contains("m.text.trim() != ai.abhify.android.chat.Continuation.STOPPED_EMPTY &&"))
    }

    // ---------------------------------------------------------------- dev.9.1: emulator re-test of dev.9 (every Stop hung; R3 with no stored reply)
    @Test fun stopAlwaysFreesTheChatAndFinishesOnce() {
        val vm = src("ui/AppViewModel.kt")
        // the end of an answer is its own plain (non-suspending) function: it never completed inside the huge interpreted answer method
        assertTrue(vm.contains("    private fun finishAnswer(end: AnswerEnd,") && !vm.contains("suspend fun finishAnswer("))
        val fin = vm.substringAfter("private fun finishAnswer(").substringBefore("\n    fun routeInputs()")
        assertTrue(fin.contains("if (!end.done.compareAndSet(false, true)) return"))                       // exactly once: no duplicate row
        assertTrue(fin.contains("if (currentEnd === end) generating.value = false                         // always"))   // (unless a newer answer runs)
        // the watchdog only touches this answer's own, still-streaming bubble
        assertTrue(fin.contains("messages[end.idx].role == \"assistant\" && messages[end.idx].streaming) messages[end.idx] = msg"))
        assertTrue(vm.contains("it.role == \"assistant\" && it.streaming && currentEnd === end"))
        assertTrue(fin.contains("g.localChanged(); refreshPending()"))                                     // the chat reloads only after the write
        assertTrue(vm.contains("finishAnswer(end.also { it.conv = conv }, sb.toString()"))                  // from answer()'s finally
        // the watchdog: Stop frees the chat within 3 s even if the answer never finishes by itself, marked Stopped
        val stop = vm.substringAfter("    fun stop() {").substringBefore("\n    }\n")
        assertTrue(stop.contains("kotlinx.coroutines.delay(STOP_WATCHDOG_MS)") && stop.contains("if (!end.done.get())") && stop.contains("stoppedByUser = true"))
        assertTrue(vm.contains("private val STOP_WATCHDOG_MS = 3000L"))
        // 9.3.0 rebuild (emulator, first 9.3.0 build): the watchdog stored nothing because the conversation was only known in finally; it is set
        // as soon as the conversation exists (before the question is even stored), so a stopped reply survives reopening
        val prep = vm.substringAfter("val c = conversationId.value ?: g.db.newConversation(text.take(60))").substringBefore("g.db.addMessage(c, \"user\", text)")
        assertTrue(prep.trimStart().startsWith("end.conv = c"))
        // 9.3.0 rebuild 2 (emulator, debug APK: SIGABRT in ART after an early Stop): the answer's work is its own suspend lambda,
        // and answer()'s own try only calls it, so the catch/finally aren't copied onto every suspension point of a huge method
        val launch = vm.substringAfter("val body: suspend () -> Unit = body@{").substringBefore("\n    private class AnswerEnd")
        assertTrue(launch.contains("            try {\n                body()\n            } catch (e: kotlinx.coroutines.CancellationException)"))
        val ans = vm.substringAfter("    private fun answer(text: String, regenerate: Boolean").substringBefore("\n    private class AnswerEnd")
        assertFalse(ans.contains("return@launch"))
    }

    @Test fun aNewQuestionNeverFollowsAnUnansweredOne() {
        // a Stop that stored nothing (dev.9 emulator): reopened chat, new question -> two questions in a row -> refusal
        val chat = listOf(Turn("user", "What is Python?"), Turn("assistant", "A language."), Turn("user", "Write a 300 word story about a robot"))
        assertEquals(listOf("What is Python?", "A language."), Continuation.modelContext(chat, keepTrailingQuestion = false).map { it.content })
        assertEquals(3, Continuation.modelContext(chat).size)                                              // Continue keeps it (its own question)
        assertEquals(2, Regex("keepTrailingQuestion = false\\)").findAll(src("ui/AppViewModel.kt")).count())   // stored + private chats
    }

    @Test fun r1NoReadyBeforeAnyModelOnSplashAndWelcomeAndAutoStaysAuto() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("startStatus.value = runCatching { orbStatusOf(this@AppViewModel, OrbState.IDLE) }"))
        assertTrue(src("ui/OnboardingScreens.kt").contains("AiOrb(OrbState.IDLE, 56, label = \"Welcome\")"))
        // R5: Auto with no usable online AI answers on the phone: "already using", and Auto is kept (emulator, dev.9)
        assertTrue(vm.contains("val phoneAnswers = aiMode.value == AiMode.DEVICE || (aiMode.value == AiMode.AUTO &&"))
    }

    // ---------------------------------------------------------------- R5: "already using" and only confirmed switches
    @Test fun r5AlreadyOnTheBestModelSaysSoAndChangesNothing() {
        val vm = src("ui/AppViewModel.kt")
        val block = vm.substringAfter("// 9.2 dev.9 (R5): already on the fastest/best").substringBefore("label = \"this phone's model")
        assertTrue(block.contains("\"Already using the \$which installed model (\${m.name}).\""))
        assertFalse(block.contains("pickModel(") || block.contains("setAiMode(") || block.contains("unload"))      // no reload, no change
        assertTrue(block.contains("it isn't downloaded."))                                                            // a better one not installed: named only
        // Auto (the default) with no usable online AI answers on the phone too: "already", and the mode stays Auto
        assertTrue(block.contains("aiMode.value == AiMode.AUTO &&") && block.contains("RoutePolicy.plan(routeInputs()).first() is ai.abhify.android.ai.Route.Device"))
        assertTrue(block.contains("&& phoneAnswers && r.scope != \"once\""))
        // a switch is only confirmed by the runtime: a failed start is said in the chat
        assertTrue(vm.contains("if (g.store.activeId() == id && engine.value is Engine.Ready) return"))
        assertEquals(2, Regex("\\.join\\(\\); confirmSwitch\\(").findAll(vm).count())                                // by name + fastest/best
    }
}
