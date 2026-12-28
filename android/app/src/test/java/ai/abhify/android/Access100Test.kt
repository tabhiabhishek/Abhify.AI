package ai.abhify.android

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.0 dev.5 (approved plan 2.6): reduce animations and high contrast in the app; emoji icons are not read by TalkBack. */
class Access100Test {
    private fun src(f: String) = File("src/main/java/ai/abhify/android/ui/$f").readText()

    @Test fun reduceMotionAndHighContrastAreSettingsAndApply() {
        val vm = src("AppViewModel.kt")
        assertTrue("getBoolean(\"reduce_motion\", false)" in vm && "getBoolean(\"high_contrast\", false)" in vm)
        val theme = src("Theme.kt")
        assertTrue("if (LocalReduceMotion.current) return true" in theme && "if (highContrast) extra0.copy(muted = scheme.onSurface" in theme)
        val main = src("MainActivity.kt")
        assertTrue("AbhifyTheme(vm.theme.value, vm.accent.value, vm.highContrast.value)" in main && "LocalReduceMotion provides vm.reduceMotion.value" in main)
        val settings = src("ManageScreens.kt")
        assertTrue("SwitchRow(\"Reduce animations\"" in settings && "SwitchRow(\"High contrast\"" in settings)
    }

    @Test fun emojiIconsAreSilentForTalkBack() {
        assertTrue("modifier.clearAndSetSemantics { }" in src("Icons.kt"))
    }
}
