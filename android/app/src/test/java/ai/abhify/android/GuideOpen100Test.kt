package ai.abhify.android

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.0: the phone's "how do I ..." answers get an Open button (IntentCore.guideTarget is now used by the chat). */
class GuideOpen100Test {
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    @Test fun chatUsesGuideTargetAndShowsOpen() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("IntentCore.guideTarget(text, pages.list)"))
        assertTrue(vm.contains("guideOpen.value = if (attachment.value == null) guidePage(text) else null"))
        assertTrue(vm.contains("fun openGuidePage()"))
        val ui = src("ui/V3Screens.kt")
        assertTrue(ui.contains("vm.openGuidePage()") && ui.contains("Text(\"Open \$label\")"))
    }
}
