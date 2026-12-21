package ai.abhify.android

import ai.abhify.android.chat.MemoryItem
import ai.abhify.android.memory.MemoryKit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 9.6 dev.1 (B2): Devanagari vowel signs and virama are Unicode marks (\p{M}), not letters, so `[\p{L}\p{N}]` cut
 * Hindi words apart or dropped them ("मिठाई" -> only 1-letter pieces -> no term at all). Every keyword matcher used for
 * memories, documents, context, chat search, projects, career, courses, quizzes and news now keeps them whole.
 */
class HindiWords96Test {
    private fun mem(id: Long, text: String) = MemoryItem(id, "u$id", text, "fact", 2, true, null, null, 1_000, 1_000)

    @Test fun hindiWordsStayWhole() {
        assertTrue("समझना" in MemoryKit.terms("मुझे पायथन समझना है"))
        assertTrue("मिठाई" in MemoryKit.terms("मिठाई"))
        assertTrue("मिठाई" in ai.abhify.android.intel.ContextResolver.terms("मेरी पसंदीदा मिठाई"))
        assertTrue("मिठाई" in ai.abhify.android.docs.Library.terms("मेरी पसंदीदा मिठाई"))
        assertEquals("मुझे पायथन समझना है", ai.abhify.android.career.McqPractice.normalize("मुझे पायथन, समझना है!"))
    }

    @Test fun aHindiQuestionFindsTheHindiMemory() {
        val items = listOf(mem(1, "मुझे मिठाई बहुत पसंद है"), mem(2, "Weekly grocery list"), mem(3, "Mera favourite khana rajma chawal hai"))
        assertEquals(listOf(1L), MemoryKit.relevant("मिठाई?", items, now = 10_000).map { it.item.id })
        assertEquals(listOf(3L), MemoryKit.relevant("mera favourite khana kya hai", items, now = 10_000).map { it.item.id })
        assertFalse(MemoryKit.relevant("what is the weather", items, now = 10_000).any { it.item.id == 1L })
    }

    @Test fun noKeywordMatcherDropsMarks() {
        val root = File("src/main/java/ai/abhify/android")
        val files = listOf("memory/MemoryKit.kt", "intel/ContextResolver.kt", "docs/Library.kt", "docs/Documents.kt", "workspace/ContextOrchestrator.kt",
            "chat/SchemaV9.kt", "agent/ProjectInsights.kt", "agent/ProjectReview.kt", "career/McqPractice.kt", "career/CareerEngine.kt",
            "learn/CourseDiscovery.kt", "ui/IntelScreens78.kt", "news/NewsIntel.kt", "intel/ProjectBrief.kt")
        for (f in files) {
            val s = File(root, f).readText()
            assertFalse("$f still splits on marks", s.contains("\\\\p{L}\\\\p{N}"))
            assertTrue("$f keeps marks", s.contains("\\\\p{L}\\\\p{M}\\\\p{N}"))
        }
    }
}

/** 9.6 dev.1: Hindi / Hinglish follow-ups (same cases as backend/tests/test_followup_96.py). */
class HindiFollowUp96Test {
    private val h = listOf(ai.abhify.android.chat.PromptBuilder.Msg("user", "Python mein list comprehension kya hai?"), ai.abhify.android.chat.PromptBuilder.Msg("assistant", "..."))
    @Test fun hinglishAndHindiFollowUps() {
        for (q in listOf("aur?", "kyon?", "kaise?", "iska example do", "matlab?", "और?", "क्यों?", "इसका उदाहरण दो", "phir kya karein"))
            assertTrue(q, ai.abhify.android.chat.Companion.isFollowUp(q, h))
        assertTrue(ai.abhify.android.chat.Companion.retrievalQuery("iska example do", h).contains("list comprehension"))
    }
    @Test fun newQuestionsAreNotFollowUps() {
        for (q in listOf("How do I use pandas for CSV files?", "Mujhe JavaScript seekhni hai, kahan se shuru karun aur kya padhun pehle?",
                "पायथन क्या है और यह किस काम आता है, विस्तार से समझाओ अभी"))
            assertFalse(q, ai.abhify.android.chat.Companion.isFollowUp(q, h))
        assertFalse(ai.abhify.android.chat.Companion.isFollowUp("aur?", emptyList()))
    }
}
