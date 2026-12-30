package ai.abhify.android

import ai.abhify.android.backup.Backup
import ai.abhify.android.intel.AssistCore
import ai.abhify.android.intel.AssistRouting
import ai.abhify.android.intel.AssistRouting.Handler
import ai.abhify.android.intel.IntentCore
import ai.abhify.android.model.TaskAdvice
import ai.abhify.android.music.KeyValue
import ai.abhify.android.voice.PushToTalk
import ai.abhify.android.voice.VocabCore
import ai.abhify.android.voice.VocabStore
import ai.abhify.android.voice.Voice
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.3.0-dev.1 (Android): vocabulary store, push-to-talk, routing decisions, follow-ups, model advice, and the privacy rules. */
class Assistant103Test {
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText().replace("\r\n", "\n")
    private class Mem : KeyValue { val m = HashMap<String, String>(); override fun get(key: String) = m[key]; override fun put(key: String, value: String?) { if (value == null) m.remove(key) else m[key] = value } }

    private val dest = JSONObject(File("src/main/assets/destinations.json").readText()).getJSONArray("destinations")
    private val destinations = (0 until dest.length()).map { dest.getJSONObject(it) }.map { o -> IntentCore.Destination(o.getString("id"), o.getString("label"),
        (0 until o.getJSONArray("words").length()).map { o.getJSONArray("words").getString(it) }) }
    private val phone = AssistCore.Ctx(listOf("Jarvis"), listOf(AssistCore.App("com.spotify.music", "Spotify", listOf("spotify"))), media = true)
    private fun decide(t: String, actionsOn: Boolean = false) = AssistRouting.decide(AssistCore.understand(t, destinations, phone), actionsOn)

    // ------------------------------------------------------------------ P1 vocabulary store
    @Test fun vocabularyAddEditDeleteAndLimits() {
        val kv = Mem(); val s = VocabStore(kv)
        assertNull(s.add("PyTorch", "pie torch, pi torch", "en"))
        assertEquals("\"pytorch\" is already in your vocabulary.", s.add("pytorch", "", "en"))
        assertEquals("Type the word or phrase as it should be written.", s.add("  ", "", "en"))
        assertEquals("\"the\" is a common word, so correcting it could change what you meant.", s.add("X", "the", "en"))
        assertNull(s.add("Ravi", "robbie", "zz"))
        assertEquals(listOf("PyTorch", "Ravi"), s.all().map { it.term })
        assertEquals("en", s.all()[1].lang)                                                       // an unknown language falls back to English
        assertNull(s.update(1, "Ravi", "robbie, rabbi", "hinglish"))
        assertEquals(listOf("robbie", "rabbi"), s.all()[1].soundsLike); assertEquals("hinglish", s.all()[1].lang)
        assertEquals("\"PyTorch\" is already in your vocabulary.", s.update(1, "PyTorch", "", "en"))
        assertEquals("That entry no longer exists.", s.update(9, "A", "", "en"))
        assertTrue(s.remove(0)); assertFalse(s.remove(5))
        assertEquals(listOf("Ravi"), s.all().map { it.term })
        assertEquals("I met Ravi", s.correct("I met robbie").text)
        for (i in 1 until VocabCore.MAX_ENTRIES) assertNull(s.add("Word$i", "", "en"))
        assertEquals(VocabCore.MAX_ENTRIES, s.all().size)
        assertTrue(s.add("OneMore", "", "en")!!.contains("full"))
        kv.put(VocabStore.KEY, "not json"); assertTrue(s.all().isEmpty())                          // damaged storage: an empty list, never a crash
    }

    @Test fun vocabularyStaysOnThisPhone() {
        assertFalse(VocabStore.KEY in Backup.SETTINGS_WHITELIST)                                   // not in backups' settings
        assertFalse(src("AppGraph.kt").substringAfter("db.onRemotePreference = {").substringBefore("\n        }\n").contains("vocab"))   // never a remote preference
        assertTrue(File("src/main/AndroidManifest.xml").readText().contains("android:allowBackup=\"false\""))  // no Android cloud backup
        for (f in listOf("voice/VocabStore.kt", "voice/VocabCore.kt")) assertFalse(f, src(f).contains("Http") || src(f).contains("CloudClient") || src(f).contains("Drive"))
    }

    @Test fun hintsAndRecognizerExtras() {
        assertEquals(listOf("Abhi", "PyTorch"), Voice.biasing(" Abhi ", listOf("PyTorch", "abhi", " ")))
        val v = src("voice/Voice.kt")
        assertTrue(v.contains("Build.VERSION.SDK_INT >= 33) biasing(nameHint, vocabHints)") && v.contains("EXTRA_LANGUAGE_PREFERENCE, tag") && v.contains("EXTRA_MAX_RESULTS, MAX_RESULTS"))
        assertTrue(v.contains("bilingual && Build.VERSION.SDK_INT >= 34") && v.contains("arrayListOf(\"en-IN\", \"hi-IN\")"))
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("onResult = { raw -> val text = heardText(raw, voice.lastResults.drop(1));"))       // corrected before routing
        assertTrue(vm.contains("voiceState.startFromWake(heardText(hit.command))"))
        assertTrue(src("voice/BackgroundWake.kt").contains("VocabStore.of(graph.prefs).correct(raw)"))
        // the composer microphone uses the Voice settings' language, like the conversation (the 10.3 fix)
        assertTrue(src("ui/AssistViews.kt").contains("vm.startVoice(languageTag = vm.voiceSettings.value.recognitionTag("))
    }

    // ------------------------------------------------------------------ P2 push-to-talk
    @Test fun pushToTalkStates() {
        val p = PushToTalk()
        assertEquals(PushToTalk.Effect.START, p.press(0)); assertEquals(PushToTalk.State.LISTENING, p.state); assertEquals("Hold to talk", PushToTalk().label())
        assertEquals(PushToTalk.Effect.STOP, p.release(1000)); assertEquals(PushToTalk.State.PROCESSING, p.state)   // hold, release: processing
        assertEquals(PushToTalk.Effect.NONE, p.press(1100))                                                       // busy: ignored
        p.inserted(); assertEquals(PushToTalk.State.DONE, p.state)
        assertEquals(PushToTalk.Effect.START, p.press(2000)); assertEquals(PushToTalk.Effect.NONE, p.release(2050))   // a tap keeps listening
        assertTrue(p.tapMode); assertEquals(PushToTalk.State.LISTENING, p.state)
        assertEquals(PushToTalk.Effect.NONE, p.press(5000)); assertEquals(PushToTalk.Effect.STOP, p.release(5010))    // the second tap stops
        p.reset(); assertEquals(PushToTalk.State.IDLE, p.state)
        p.press(0); assertEquals(PushToTalk.Effect.CANCEL, p.cancel()); assertEquals(PushToTalk.State.IDLE, p.state)  // slid away
        assertEquals(PushToTalk.Effect.NONE, p.cancel()); assertEquals(PushToTalk.Effect.NONE, p.release(10))
        p.press(0); p.recognizerStopped(); assertEquals(PushToTalk.State.PROCESSING, p.state)                   // ended by itself
    }

    // ------------------------------------------------------------------ P5/P6 routing
    @Test fun routingDecisions() {
        assertEquals(Handler.CLARIFY, decide("search for vector databases"))
        assertEquals(Handler.CLARIFY, decide("delete everything"))
        assertEquals(Handler.CLARIFY, decide("note down"))
        assertEquals(Handler.FIND_TO_DELETE, decide("Abhi, delete my old note."))
        assertEquals(Handler.FIND_TO_DELETE, decide("purana note hata do"))
        assertEquals(Handler.OPEN_APP, decide("Hey Abhi, open Spotify"))
        assertEquals(Handler.UNSUPPORTED, decide("open whatsapp app"))
        assertEquals(Handler.UNSUPPORTED, decide("call mom"))
        assertEquals(Handler.UNSUPPORTED, decide("turn off wifi"))
        assertEquals(Handler.CONFIRM_CREATE, decide("remind me to call the bank at 5 pm"))
        assertEquals(Handler.PASS, decide("remind me to call the bank at 5 pm", actionsOn = true))          // Abhi actions keep what they handle
        for (t in listOf("open my calendar", "find my notes on Kubernetes", "what is RAG?", "tell me a joke", "play some music", "create a project called Thesis",
                "start an AI task to summarise this week's news", "look up the capital of France", "hello"))
            assertEquals(t, Handler.PASS, decide(t))                                                       // the existing pipeline, unchanged
        assertTrue(AssistRouting.specificDelete(AssistCore.understand("delete my chat about pizza", destinations, phone)))
        assertFalse(AssistRouting.specificDelete(AssistCore.understand("clear all my chats", destinations, phone)))   // bulk: Privacy as before
        assertFalse(AssistRouting.specificDelete(AssistCore.understand("export my data", destinations, phone)))
    }

    @Test fun routingIsWiredForTypedAndSpokenAndNeverDeletes() {
        val send = src("ui/AppViewModel.kt").substringAfter("fun send(textIn: String, skipActions: Boolean) {").substringBefore("\n    }\n")
        val order = listOf("handleMusicText(text)", "voiceState.handleTyped(text)", "assist.route(text)", "commandCenter(text)", "proposeAction(text)",
            "assist.holdFollowup(text)", "suggestModelFor(text)").map { send.indexOf(it) }
        assertTrue(order.toString(), order.all { it >= 0 } && order == order.sorted())
        val vs = src("ui/VoiceState.kt")
        assertTrue(vs.indexOf("vm.assist.route(text)") in 0 until vs.indexOf("vm.assistantProblem()?.let"))
        assertTrue(vs.contains("AppActions.Kind.SENSITIVE -> { vm.go(AppViewModel.Route.PRIVACY)"))                 // the Privacy path stays
        val a = src("ui/AssistState.kt")
        assertFalse(a.contains("deleteNote(") || a.contains("deleteTask(") || a.contains("deleteConversation") || a.contains("deleteMemory"))
        assertTrue(a.contains("vm.musicPlatform.open(pkg)") && a.contains("if (ok) \"Opening \$label.\""))           // success only after the launch worked
    }

    // ------------------------------------------------------------------ P7 follow-ups
    @Test fun onlineFollowupsAreShownNeverSent() {
        val prevA = "Good options:\n1. **Llama 3.2 3B** — fast\n2. **Qwen 2.5 7B**: better reasoning"
        val f = AssistCore.resolveFollowup("which one is faster?", "Find a good local AI model", prevA)
        assertEquals(AssistRouting.Followup.SEND_AS, AssistRouting.followup(true, false, f))
        assertEquals(AssistRouting.Followup.NONE, AssistRouting.followup(false, false, f))          // a local model keeps the history
        assertEquals(AssistRouting.Followup.NONE, AssistRouting.followup(true, true, f))            // history allowed online: unchanged
        assertEquals(AssistRouting.Followup.ASK_WHICH, AssistRouting.followup(true, false, AssistCore.resolveFollowup("the second one", null, null)))
        assertEquals(AssistRouting.Followup.NONE, AssistRouting.followup(true, false, AssistCore.resolveFollowup("explain transformers", "x", prevA)))
    }

    // ------------------------------------------------------------------ P8 model advice
    @Test fun bestForAdvice() {
        val small = TaskAdvice.Model("s", "Small", 468, 750, emptyList(), installed = true, fits = true, tps = 14.0)
        val big = TaskAdvice.Model("b", "Big", 2613, 3300, listOf("reasoning", "multilingual", "coding"), installed = true, fits = true, tps = 5.0)
        val phi = TaskAdvice.Model("p", "Phi", 2376, 2900, listOf("reasoning", "coding"), installed = false, fits = true, tps = null)
        val all = TaskAdvice.adviseAll(listOf(small, big, phi), 8192).associateBy { it.task }
        assertEquals("s", all.getValue(TaskAdvice.Task.CONVERSATION).id)                                  // the fastest measured for chat
        assertEquals("installed · fits 8 GB · 14 tok/s measured · the fastest measured", all.getValue(TaskAdvice.Task.CONVERSATION).reason)
        assertEquals("b", all.getValue(TaskAdvice.Task.REASONING).id)
        assertEquals("installed · fits 8 GB · 5 tok/s measured · supports Hindi", all.getValue(TaskAdvice.Task.HINDI).reason)
        assertEquals("b", all.getValue(TaskAdvice.Task.DOCUMENTS).id)                                    // the most capable installed
        assertTrue(all.values.all { it.installed })
        // nothing installed fits: a catalog model is named as text only
        val none = TaskAdvice.advise(TaskAdvice.Task.CODING, listOf(small.copy(installed = false), phi), 8192)
        assertFalse(none.installed); assertEquals("p", none.id)
        assertEquals("Not installed: Phi (2376 MB) would suit this (strong at coding). Nothing is downloaded unless you choose it.", none.reason)
        // an installed model without the strength: still advised, the stronger one named
        val only = TaskAdvice.advise(TaskAdvice.Task.CODING, listOf(small, phi), 8192)
        assertEquals("s", only.id); assertTrue(only.reason.endsWith("Not installed: Phi (2376 MB) is strong at coding"))
        // too slow when measured: not advised
        assertNull(TaskAdvice.advise(TaskAdvice.Task.CONVERSATION, listOf(small.copy(tps = 1.0)), 8192).id)
        assertNotNull(TaskAdvice.advise(TaskAdvice.Task.CONVERSATION, listOf(small.copy(tps = null)), 8192).id)
        // the screen never switches or downloads by itself
        val card = src("ui/ManageScreens.kt").substringAfter("fun BestForCard(").substringBefore("\n}\n")
        assertFalse(card.contains("startDownload") || card.contains("LaunchedEffect"))
        assertTrue(card.contains("TextButton({ vm.pickModel("))
    }
}
