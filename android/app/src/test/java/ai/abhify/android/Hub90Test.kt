package ai.abhify.android

import ai.abhify.android.ai.ThinkFilter
import ai.abhify.android.model.ModelCatalog
import ai.abhify.android.privacy.PrivacyFirewall
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.0 (owner's 9.1 + 9.3 lists, built into 9.0): newer phone models, hidden reasoning, ask before online, daily limit. */
class Hub90Test {
    @Test fun catalogHasTheNewModelsWithVerifiedFiles() {
        val c = ModelCatalog.parse(File("src/main/assets/model_catalog.json").readText())
        val ids = c.models.map { it.id }
        assertTrue(ids.containsAll(listOf("qwen2.5-1.5b-instruct-q4_k_m", "qwen2.5-0.5b-instruct-q4_k_m",         // existing models kept
            "qwen3.5-4b-q4_k_m", "gemma-4-e2b-it-qat-q4_0", "phi-4-mini-instruct-q4_k_m")))
        c.models.filter { it.id in setOf("qwen3.5-4b-q4_k_m", "gemma-4-e2b-it-qat-q4_0", "phi-4-mini-instruct-q4_k_m") }.forEach { m ->
            assertTrue(m.url.startsWith("https://huggingface.co/") && m.url.contains("/resolve/") && m.sha256.length == 64)
            assertTrue(m.minTotalRamMb >= 6000 && m.estimatedRuntimeMb > m.sizeMb)
        }
    }

    @Test fun engineFormatsGemma4AndTurnsQwenThinkingOff() {
        val cpp = File("src/main/cpp/abhify_llm.cpp").readText()
        assertTrue(cpp.contains("\"<|turn>\" + role + \"\\n\" + trim_ws(contents[i]) + \"<turn|>\\n\""))
        assertTrue(cpp.contains("return s + \"<|turn>model\\n\";"))
        assertTrue(cpp.contains("(empty_think ? \"<think>\\n\\n</think>\\n\\n\" : \"\")"))
    }

    @Test fun thinkBlocksAreHiddenAndPlainTextPasses() {
        val f = ThinkFilter()
        assertNull(f.feed("<thi")); assertNull(f.feed("nk>reasoning here")); assertNull(f.feed(" more</thi"))
        assertEquals("Answer.", f.feed("nk>\n\nAnswer."))
        assertEquals(" More", f.feed(" More"))
        val g = ThinkFilter()
        assertEquals("<html> is a tag", g.feed("<html> is a tag"))                       // not a think block: unchanged
        val h = ThinkFilter()
        assertEquals("Hello", h.feed("Hello"))
    }

    @Test fun dailyLimitStopsFurtherRequests() {
        val old = PrivacyFirewall.dailyLimit
        try {
            PrivacyFirewall.dailyLimit = 2; PrivacyFirewall.usageDay = ""; PrivacyFirewall.usageCount = 0
            assertTrue(PrivacyFirewall.takeUsage()); assertTrue(PrivacyFirewall.takeUsage())
            assertFalse(PrivacyFirewall.takeUsage())
            assertEquals(2, PrivacyFirewall.usedToday())
            PrivacyFirewall.dailyLimit = 0
            assertTrue(PrivacyFirewall.takeUsage())                                           // 0 = no limit
        } finally { PrivacyFirewall.dailyLimit = old; PrivacyFirewall.usageCount = 0 }
    }

    @Test fun askBeforeOnlineIsWired() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("val askNeeded = wantsOnline && pfDecision.allowed && askBeforeOnline.value && force == null && aiMode.value != ai.abhify.android.ai.AiMode.ONLINE"))
        assertTrue(vm.contains("(wantsOnline && (!pfDecision.allowed || !approvedOnline))"))
        assertTrue(File("src/main/java/ai/abhify/android/ui/MainActivity.kt").readText().contains("OnlineAskDialog(vm)"))
        assertTrue(File("src/main/java/ai/abhify/android/ai/HybridAi.kt").readText().contains("PrivacyFirewall.takeUsage()"))
    }
}
