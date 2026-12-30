package ai.abhify.android

import ai.abhify.android.brain.ConsentPolicy
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.5.0 (owner decision 2): the Android "share memories online" switch is retired. It changed nothing (since 9.0 an
 *  online AI gets only the current question), so it is no longer shown or written, and it always counts as off. The
 *  stored value stays readable: no migration, and older backups restore as before. */
class Privacy105Test {
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    @Test fun theCellIsKeptButNotShown() {
        assertTrue("assistant.memories.online" in ConsentPolicy.CELLS && "assistant.memories.online" in ConsentPolicy.offered())   // data compatibility
        assertFalse("assistant.memories.online" in ConsentPolicy.shown())
        assertTrue(ConsentPolicy.shown().containsAll(ConsentPolicy.offered() - ConsentPolicy.RETIRED))
        assertTrue("ConsentPolicy.shown()" in src("ui/ManageScreens.kt"))
    }

    @Test fun itIsAlwaysOffAndNeverWritten() {
        val g = src("AppGraph.kt")
        assertTrue("val shareMemoriesOnline: Boolean get() = false" in g)
        assertFalse("consent.set(\"assistant.memories.online\"" in g)
        val vm = src("ui/AppViewModel.kt")
        assertFalse("setShareMemories" in vm || "shareMemories.value" in vm)
    }

    @Test fun noSwitchIsShownAnyMore() {
        for (f in listOf("ui/HomeScreens.kt", "ui/SetupScreens.kt")) {
            val s = src(f)
            assertFalse(f, "setShareMemories" in s || "Share memories with online AI" in s || "\"Relevant personal memories\"" in s)
        }
    }

    @Test fun whatGoesOnlineIsStillOnlyTheQuestion() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue("val onlinePrompt = listOf(PromptBuilder.Msg(\"system\", generic + (publicLive?.let { \"\\n\\n\" + it } ?: \"\")), PromptBuilder.Msg(\"user\", question))" in vm)
        assertTrue("ai.abhify.android.privacy.PrivacyFirewall.decide(pfItems, g.privateTerms())" in vm)
    }
}
