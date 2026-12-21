package ai.abhify.android

import ai.abhify.android.chat.ChatPromptAssembler
import ai.abhify.android.chat.ChatPromptAssembler.Docs
import ai.abhify.android.chat.ChatPromptAssembler.Grants
import ai.abhify.android.chat.Companion
import ai.abhify.android.chat.PersonalContext
import ai.abhify.android.chat.PersonalContext.ChatHit
import ai.abhify.android.chat.PromptBuilder
import ai.abhify.android.chat.SearchIndex
import ai.abhify.android.hub.HubCore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.6 dev.2: unified personal context (other chats, this chat's summary, Home topics), one budget, local only; D3 language. */
class PersonalContext96Test {
    private val day = 86_400_000L
    private val now = 1_800_000_000_000L
    private fun hit(conv: Long, q: String, a: String, daysAgo: Long = 1, title: String = "Chat $conv") = ChatHit(conv, title, now - daysAgo * day, q, a)

    // ------------------------------------------------------------------ Home topics
    @Test fun topicsNeedAPersonalQuestion() {
        assertEquals(setOf("goals"), PersonalContext.topics("What are my goals for this month?"))
        assertTrue(PersonalContext.topics("What is the goal of gradient descent?").isEmpty())        // general knowledge
        assertEquals(setOf("agenda"), PersonalContext.topics("What's on the agenda today?"))             // always personal
        assertEquals(setOf("study"), PersonalContext.topics("meri padhai kaisi chal rahi hai"))
        assertEquals(setOf("habits"), PersonalContext.topics("मेरी आदतें कैसी चल रही हैं?"))
        assertTrue(PersonalContext.topics("Explain transformers").isEmpty())
    }

    @Test fun hubPartsOnlyTheAskedSections() {
        val secs = listOf(HubCore.Section("goals", "Goals", listOf(HubCore.Line("Learn Kotlin — 40%", "your goals"))),
            HubCore.Section("habits", "Habits", listOf(HubCore.Line("Run — 3-day streak", "your habits"))))
        val p = PersonalContext.hubParts(secs, setOf("goals"))
        assertEquals(1, p.size); assertTrue(p[0].label.contains("goals")); assertTrue(p[0].text.contains("Learn Kotlin"))
        assertTrue(PersonalContext.hubParts(secs, emptySet()).isEmpty())
    }

    // ------------------------------------------------------------------ this chat's saved summary
    @Test fun summaryOnlyWhenOlderTurnsLeftTheWindow() {
        assertNull(PersonalContext.summaryPart("We planned the exam.", historySize = 6, window = 8))
        assertNotNull(PersonalContext.summaryPart("We planned the exam.", historySize = 20, window = 8))
        assertNull(PersonalContext.summaryPart("  ", 20, 8)); assertNull(PersonalContext.summaryPart(null, 20, 8))
        assertTrue(PersonalContext.summaryPart("x".repeat(2000), 20, 8)!!.text.length <= PersonalContext.SUMMARY_CHARS)
    }

    // ------------------------------------------------------------------ other chats
    @Test fun earlierChatsRankedByRelevanceAndRecency() {
        val r = PersonalContext.rankChats("How should I prepare for the Kotlin interview?", listOf(
            hit(1, "Kotlin interview tips please", "Practise coroutines and collections.", daysAgo = 200),
            hit(2, "Kotlin interview questions list", "Here are common questions.", daysAgo = 2),
            hit(3, "Best pizza in town", "Try the corner place.", daysAgo = 1)), now)
        assertEquals(listOf(2L, 1L), r.map { it.hit.conversationId })           // recent first; the unrelated chat is out
    }

    @Test fun earlierChatsNeedTwoSharedWordsAndSkipRememberCommands() {
        assertTrue(PersonalContext.rankChats("Kotlin interview prep", listOf(hit(1, "Kotlin basics", "val and var")), now).isEmpty())
        // a memory command (later deleted from memory) never comes back through the old chat
        assertTrue(PersonalContext.rankChats("my exam date in May", listOf(hit(1, "remember that my exam date is in May", "Saved: my exam date is in May")), now).isEmpty())
        // a stopped/empty answer is not a pair
        assertTrue(PersonalContext.rankChats("Kotlin interview prep", listOf(hit(1, "Kotlin interview prep", "")), now).isEmpty())
    }

    @Test fun userWordsCountMoreThanTheAnswersAndOnePerChat() {
        val r = PersonalContext.rankChats("python pandas groupby", listOf(
            hit(1, "how does python pandas groupby work", "It splits rows.", daysAgo = 3),
            hit(1, "pandas groupby again with python", "Same idea.", daysAgo = 3),
            hit(2, "data question", "In python, pandas groupby splits rows.", daysAgo = 3)), now)
        assertEquals(listOf(1L, 2L), r.map { it.hit.conversationId })
        assertTrue(r[0].score > r[1].score)
    }

    @Test fun hindiChatsMatch() {
        val r = PersonalContext.rankChats("मशीन लर्निंग परीक्षा की तैयारी", listOf(hit(1, "मशीन लर्निंग परीक्षा कब है", "अगले महीने।")), now)
        assertEquals(1, r.size)
    }

    // ------------------------------------------------------------------ one budget
    @Test fun oneBudgetInPriorityOrder() {
        val s = PersonalContext.summaryPart("We planned the ML exam: three topics left.", 20, 8)
        val hub = listOf(ai.abhify.android.workspace.ContextOrchestrator.Part("your goals (Home, on this phone)", "- Learn Kotlin — 40%"))
        val chats = listOf(PersonalContext.chatPart(PersonalContext.Ranked(hit(5, "Kotlin interview prep", "Practise coroutines."), 1.0, 3), now))
        val all = PersonalContext.assemble(s, hub, chats, 900)
        assertTrue(all.text.indexOf("saved summary") < all.text.indexOf("your goals"))
        assertTrue(all.text.indexOf("your goals") < all.text.indexOf("earlier chat"))
        assertEquals(3, all.labels.size); assertTrue(all.labels.all { it.startsWith("💬 ") })
        assertTrue(all.text.length <= PersonalContext.MAX_BUDGET + 120)
        assertEquals(PersonalContext.Result.NONE, PersonalContext.assemble(s, hub, chats, 100))     // the documents used the budget
        assertEquals(PersonalContext.Result.NONE, PersonalContext.assemble(null, emptyList(), emptyList(), 900))
        val tight = PersonalContext.assemble(s, hub, chats, 150)                                   // a small budget keeps the first part only
        assertEquals(1, tight.labels.size); assertTrue(tight.labels[0].contains("summary"))
    }

    // ------------------------------------------------------------------ never online
    private fun inputs(localRecords: String, docsConsented: Boolean) = ChatPromptAssembler.Inputs("Abhi", "How should I prepare?", emptyList(), emptyList(), "",
        Grants(true, true, true, true, docsConsented, false), "", "", null, null, 8, "",
        Docs(false, false, null, false, "", "", localRecords, "", null, null), null, null)

    @Test fun personalContextIsLocalOnly() {
        val secret = PersonalContext.assemble(null, emptyList(), listOf(PersonalContext.chatPart(
            PersonalContext.Ranked(hit(9, "My salary talk PERSONAL-CTX-8812 with the manager", "Ask for a review."), 1.0, 3), now)), 900).text
        for (consented in listOf(true, false)) {
            val i = inputs(secret, consented)
            val a = ChatPromptAssembler.assemble(i)
            assertTrue(a.local.first().content.contains("PERSONAL-CTX-8812"))
            assertFalse(a.online.joinToString { it.content }.contains("PERSONAL-CTX-8812"))
            assertTrue(a.local.first().content.contains("your own records on this phone"))             // honest label without documents
        }
        // the defence-in-depth check refuses an online prompt that contains it
        val leaked = listOf(PromptBuilder.Msg("system", "x " + secret), PromptBuilder.Msg("user", "q"))
        assertTrue(ChatPromptAssembler.validateOnline(inputs(secret, false), leaked).contains("documents"))
    }

    @Test fun viewModelAddsItOnlyToTheLocalRecords() {
        val src = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        val uses = Regex("pc\\.text").findAll(src).count()
        assertEquals(1, uses)
        assertTrue(src.contains("workspaceLocalText = listOf(wsLocal.text, pc.text)"))
        // the online prompt is built by the Privacy Firewall from generic instructions, public live results and the question
        assertTrue(src.contains("val onlinePrompt = listOf(PromptBuilder.Msg(\"system\", generic + (publicLive?.let { \"\\n\\n\" + it } ?: \"\")), PromptBuilder.Msg(\"user\", question))"))
        assertTrue(src.contains("if (privateChat.value || budget < 120) return none"))
        assertTrue(src.contains("val pc = if (d != null || ws != null)"))                          // never displaces a file; not in a project chat
    }

    // ------------------------------------------------------------------ why a memory was used
    @Test fun memoryShowsWhy() {
        assertEquals("Exam in May  (matched: exam)", PersonalContext.withWhy("Exam in May", "When is my exam?"))
        assertEquals("Likes tea", PersonalContext.withWhy("Likes tea", "Plan my week"))
    }

    // ------------------------------------------------------------------ D3: reply in the user's language
    @Test fun languageNoteOnlyForHindiOrHinglish() {
        assertNotNull(Companion.languageNote("मुझे पायथन सिखाओ"))
        assertNotNull(Companion.languageNote("mujhe python kaise seekhna chahiye?"))
        assertNull(Companion.languageNote("How do I learn Python?"))
        assertNull(Companion.languageNote("Abhi, what is a tensor?"))                                // the assistant's name isn't Hinglish
        assertTrue(Companion.turn("kya hai ye, batao", emptyList()).contains(Companion.LANGUAGE_NOTE))
        assertFalse(Companion.turn("What is this?", emptyList()).contains(Companion.LANGUAGE_NOTE))
    }

    // ------------------------------------------------------------------ shared cases (Windows and Web run the same file)
    @Test fun sharedCases() {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/personal_context_cases.json").isFile) d = d.parentFile
        val c = org.json.JSONObject(File(d!!, "backend/tests/data/personal_context_cases.json").readText())
        val failed = mutableListOf<String>()
        c.getJSONArray("topics").let { a -> for (i in 0 until a.length()) { val o = a.getJSONObject(i)
            val want = (0 until o.getJSONArray("want").length()).map { o.getJSONArray("want").getString(it) }.toSet()
            if (PersonalContext.topics(o.getString("q")) != want) failed += "topics: " + o.getString("q") } }
        c.getJSONArray("language").let { a -> for (i in 0 until a.length()) { val o = a.getJSONObject(i)
            if ((Companion.languageNote(o.getString("q")) != null) != o.getBoolean("note")) failed += "language: " + o.getString("q") } }
        c.getJSONArray("rank").let { a -> for (i in 0 until a.length()) { val o = a.getJSONObject(i); val hs = o.getJSONArray("hits")
            val hits = (0 until hs.length()).map { hs.getJSONObject(it) }.map { h -> hit(h.getString("c").toLong(), h.getString("q"), h.getString("a"), h.getLong("days")) }
            val want = (0 until o.getJSONArray("want").length()).map { o.getJSONArray("want").getString(it).toLong() }
            if (PersonalContext.rankChats(o.getString("q"), hits, now).map { it.hit.conversationId } != want) failed += "rank: " + o.getString("q") } }
        assertEquals(emptyList<String>(), failed)
    }

    // ------------------------------------------------------------------ Hindi in document retrieval
    @Test fun documentRetrievalKeepsHindiWords() {
        val q = SearchIndex.anyOf(listOf("परीक्षा", "तैयारी", "exam"))
        assertEquals("परीक्षा OR तैयारी OR exam", q)
    }
}
