package ai.abhify.android

import ai.abhify.android.intel.IntentCore
import ai.abhify.android.intel.Pages
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.0 dev.3: the command center in the phone's chat (shared intent rules; open and search run, the rest are proposals). */
class Command100Test {
    private val pages = Pages.parse(File("src/main/assets/destinations.json").readText())

    @Test fun pagesKnowThePhoneKeyAndLabel() {
        assertEquals("route:CALENDAR", pages.key("calendar")); assertEquals("tab:STUDY", pages.key("study"))
        assertEquals("Model Hub", pages.label("models")); assertEquals(null, pages.key("mcq"))                 // not a phone page
        assertEquals(mapOf("intent" to "open", "target" to "transcripts"), IntentCore.classify("open transcripts", pages.list))
    }

    @Test fun chatChecksCommandsFirstAndKeepsProposalsProposals() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        val send = vm.substringAfter("fun send(textIn: String, skipActions: Boolean) {").substringBefore("runCatching { suggestModelFor(text) }")
        assertTrue(send.indexOf("commandCenter(text)") in 0 until send.indexOf("proposeAction(text)"))
        val cc = vm.substringAfter("private fun commandCenter(text: String): Boolean {").substringBefore("private fun offerWorkflow")
        assertTrue("\"open\" ->" in cc && "go(Route.valueOf(name))" in cc && "\"search\" ->" in cc && "hub.search()" in cc)
        assertTrue("projects.nameDraft.value = name" in cc && "p.create" !in cc && "create(name)" !in cc)        // filled in, you tap Create
        assertTrue("return offerWorkflow(ask)" in cc)                                                             // tasks and plans: an offer card
        val screens = File("src/main/java/ai/abhify/android/ui/ProjectScreens.kt").readText()
        assertTrue("p.nameDraft.value" in screens)
    }
}
