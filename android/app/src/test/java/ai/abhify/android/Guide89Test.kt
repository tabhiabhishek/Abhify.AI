package ai.abhify.android

import ai.abhify.android.chat.PromptBuilder
import ai.abhify.android.intel.AppGuide
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.9: the app guide (same file and rule on every platform) and Friend mode (same text as Windows). */
class Guide89Test {
    private val root: File by lazy { var d: File? = File("").absoluteFile; while (d != null && !File(d, "frontend/app-guide.md").isFile) d = d.parentFile; d!! }

    @Test fun guideAssetIsTheSameFileAsTheWindowsAndWebGuide() {
        assertEquals(File(root, "frontend/app-guide.md").readText(), File(root, "android/app/src/main/assets/app-guide.md").readText())
    }

    @Test fun guideMatchesTheReferenceCases() {
        val s = AppGuide.parse(File(root, "frontend/app-guide.md").readText())
        val c = JSONObject(File(root, "backend/tests/data/guide_cases.json").readText())
        val qs = c.getJSONArray("questions")
        for (i in 0 until qs.length()) { val o = qs.getJSONObject(i); val want = o.getJSONArray("want")
            assertEquals(o.getString("q"), (0 until want.length()).map { want.getString(it) }, AppGuide.match(o.getString("q"), s).map { it.title }) }
        val bl = c.getJSONArray("block")
        for (i in 0 until bl.length()) { val o = bl.getJSONObject(i); assertEquals(o.getString("want"), AppGuide.block(o.getString("q"), s)) }
    }

    @Test fun friendModeHasTheSameTextAsWindows() {
        val py = File(root, "backend/intelligence.py").readText()
        val text = PromptBuilder.Personality.FRIEND.instruction
        assertTrue(text.startsWith("Talk like a warm, caring friend") && text.endsWith("never claim to be human."))
        assertTrue(py.contains(text.substring(0, 60)) && py.contains("never claim to be human."))
    }
}

class OnlineBackup89Test {
    private fun inputs(backup: Boolean, installed: Boolean = true, online: Boolean = true, allowed: Boolean = true) =
        ai.abhify.android.ai.RouteInputs(ai.abhify.android.ai.AiMode.DEVICE, online, allowed, false, installed,
            listOf(ai.abhify.android.providers.Provider.GROQ), ai.abhify.android.ai.OnlineTarget.Personal(ai.abhify.android.providers.Provider.GROQ), true, false, emptyMap(), backup)

    @org.junit.Test fun phoneFirstThenTheSelectedProviderOnlyWhenSwitchedOn() {
        val R = ai.abhify.android.ai.RoutePolicy
        org.junit.Assert.assertEquals(listOf(ai.abhify.android.ai.Route.Device), R.plan(inputs(false)))                     // default unchanged
        org.junit.Assert.assertEquals(listOf(ai.abhify.android.ai.Route.Device, ai.abhify.android.ai.Route.Personal(ai.abhify.android.providers.Provider.GROQ)), R.plan(inputs(true)))
        org.junit.Assert.assertEquals(listOf(ai.abhify.android.ai.Route.Personal(ai.abhify.android.providers.Provider.GROQ)), R.plan(inputs(true, installed = false)))
        org.junit.Assert.assertEquals(listOf(ai.abhify.android.ai.Route.Device), R.plan(inputs(true, allowed = false)))     // Privacy says no
        org.junit.Assert.assertEquals(listOf(ai.abhify.android.ai.Route.Device), R.plan(inputs(true, online = false)))
        org.junit.Assert.assertTrue(R.plan(inputs(false, installed = false)).single() is ai.abhify.android.ai.Route.Unavailable)
        org.junit.Assert.assertFalse(R.mayTryNext(3))                                                                        // never mixes two models
    }
}
