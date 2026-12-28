package ai.abhify.android

import ai.abhify.android.music.KnownMusicApps
import ai.abhify.android.voice.AppActions
import ai.abhify.android.voice.WakeMatcher
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 10.1.0-dev.3 (owner, physical test: "my assistant doesn't follow what I tell it"): regression tests for the phone's
 * command routing. Typed and spoken commands reach the same registered app actions; confirmations stay; nothing new goes online.
 */
class AssistantRoutingDev3Test {
    private fun id(t: String, name: String = "Abhi") = AppActions.match(t, name)?.spec?.id

    @Test fun directCommandsWithTheAssistantsNameInFront() {
        assertEquals("open_study", id("Abhi, open study"))
        assertEquals("open_study", id("hey abhi open study"))
        assertEquals("plan_day", id("Nova, plan my day", "Nova"))
        assertEquals("briefing", id("ok Nova brief me", "Nova"))
        assertEquals("open_documents", id("open documents"))               // Documents, not the Knowledge page
        assertEquals("open_projects", id("Abhify, please open my projects"))
        assertNull(id("Nova, plan my day"))                                  // another name is not stripped: an ordinary message
    }

    @Test fun questionsAndAmbiguousRequestsStayWithTheAi() {
        assertNull(id("what is the capital of France"))
        assertNull(id("open the window and tell me a story"))
        assertNull(id("can you explain how RAG works"))
        val rec = AppActions.match("what should I do")!!
        assertTrue(AppActions.typedNeedsContext(rec, "what should I do", chatHasMessages = true))     // advice about the chat
        assertFalse(AppActions.typedNeedsContext(rec, "what should I do", chatHasMessages = false))   // empty chat: the app suggests
        val help = AppActions.match("explain this")!!
        assertTrue(AppActions.typedNeedsContext(help, "explain this", chatHasMessages = false))         // "this" = the last answer
        assertFalse(AppActions.typedNeedsContext(AppActions.match("explain this screen")!!, "explain this screen", false))
    }

    @Test fun confirmationsAreKept() {
        val todo = AppActions.match("add a to-do buy milk")!!
        assertEquals("create_task", todo.spec.id); assertEquals("buy milk", todo.arg)
        assertTrue(todo.spec.needsConfirmation)
        assertEquals(AppActions.Kind.SENSITIVE, AppActions.match("delete all my chats")!!.spec.kind)
        assertEquals("That title is too long.", AppActions.validate(AppActions.Match(todo.spec, "x".repeat(121))))
        val v = File("src/main/java/ai/abhify/android/ui/VoiceState.kt").readText()
        val typed = v.substringAfter("fun handleTyped(").substringBefore("fun typedQuestion(")
        assertTrue(typed.contains("AppActions.Kind.REVERSIBLE -> typedPending.value = text to m"))        // nothing written before Confirm
        assertTrue(typed.contains("vm.go(AppViewModel.Route.PRIVACY)"))                                  // destructive: the confirmation screen
        assertFalse(typed.contains("g.db."))
        val confirm = v.substringAfter("private fun confirmWith(").substringBefore("fun cancel()")
        assertTrue(confirm.contains("onFailure { out(\"That didn't work:") && confirm.contains("Nothing was changed."))   // failures are reported
    }

    @Test fun typedCommandsTakeTheSamePathAsSpeechAndStayOnThePhone() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        val send = vm.substringAfter("fun send(textIn: String, skipActions: Boolean) {").substringBefore("runCatching { suggestModelFor(text) }")
        val order = listOf("handleMusicText(text)", "voiceState.handleTyped(text)", "commandCenter(text)", "proposeAction(text)").map { send.indexOf(it) }
        assertTrue(order.toString(), order.all { it >= 0 } && order == order.sorted())
        val reply = vm.substringAfter("internal fun appReply(").substringBefore("private fun answerByApp(")
        for (bad in listOf("http", "provider", "Route.Server", "Route.Personal", "answer(")) assertFalse(bad, reply.contains(bad))   // never online
        assertTrue(vm.contains("this phone app doesn't have that page."))                               // no silent AI guess
    }

    @Test fun searchOnlyForTheUsersOwnThings() {
        assertTrue(AppActions.personalSearch("find my notes about Kafka"))
        assertTrue(AppActions.personalSearch("search the documents for invoices"))
        assertTrue(AppActions.personalSearch("look up what I saved about Docker"))
        assertFalse(AppActions.personalSearch("look up the capital of France"))
        assertFalse(AppActions.personalSearch("find a good pasta recipe"))
    }

    @Test fun openGoogleNeverOpensYouTube() {
        val apps = listOf("com.google.android.youtube" to "YouTube", "com.google.android.apps.youtube.music" to "YouTube Music",
            "app.revanced.android.youtube" to "YouTube ReVanced", "com.spotify.music" to "Spotify")
        assertEquals(emptyList<String>(), KnownMusicApps.match("google", apps))
        assertEquals(emptyList<String>(), KnownMusicApps.match("android", apps))
        assertEquals("com.google.android.youtube", KnownMusicApps.match("youtube", apps).first())
        assertEquals(listOf("app.revanced.android.youtube"), KnownMusicApps.match("youtube revanced", apps))
        assertEquals(listOf("com.spotify.music"), KnownMusicApps.match("spotify", apps))
    }

    @Test fun theWordsAfterTheWakeNameAreKeptAsSpoken() {
        assertEquals("add a to-do: buy milk", WakeMatcher.match("Abhi, add a to-do: buy milk", "Abhi")!!.command)
        assertEquals("create_task", id(WakeMatcher.match("Abhi, add a to-do: buy milk", "Abhi")!!.command))
        assertEquals("what's my study progress?", WakeMatcher.rest("hey abhi what's my study progress?", 2))
    }
}
