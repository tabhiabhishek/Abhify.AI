package ai.abhify.android

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.2.0 (owner-approved audit, Android): one name per thing, a Home without repeated cards, pinnable shortcuts, the
 *  launcher lists every page once, Knowledge as one home, recent items in Search, a tour once. No page was removed. */
class Ui82Test {
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    @Test fun oneNamePerThing() {
        assertTrue(src("ui/AppViewModel.kt").contains("CHAT(\"Chat\", \"💬\")"))
        val more = src("ui/V3Screens.kt")
        assertTrue(more.contains("NavRow(\"✅\", \"AI tasks\"") && more.contains("NavRow(\"🧠\", \"Memory\"") && more.contains("NavRow(\"🔖\", \"Knowledge\""))
        assertTrue(src("ui/TaskScreens.kt").contains("ScreenTitle(\"AI tasks\""))
        assertTrue(src("ui/ManageScreens.kt").contains("SettingsGroup(\"Document processing\""))           // not a second "Performance"
        assertFalse(more.contains("semantic (embedding) search.\")"))                                    // no longer contradicts Knowledge Center
        assertTrue(src("ui/HomeScreens.kt").contains("\"🧠 Memory (on) ›\"") && src("ui/HomeScreens.kt").contains("\"🗂 Project\""))
    }

    @Test fun homeHasNoRepeatedCardsAndShortcutsCanBePinned() {
        val home = src("ui/V45Screens.kt")
        for (gone in listOf("BentoCard(\"🕘\", \"Recent chats\"", "BentoCard(\"📋\", \"Saved prompts\"", "BentoCard(\"☁\", \"Google Drive\"", "\"Quiz score\"", "BentoCard(\"✅\", \"AI Task Runner\""))
            assertFalse(gone, home.contains(gone))
        for (tile in listOf("\"Chat\")", "\"Study\")", "\"Documents\")", "\"Knowledge\")", "\"Memory\")", "\"Projects\")", "\"AI tasks\")", "\"Career\")"))
            assertTrue(tile, home.contains(tile))                                                       // every space is still one tap away
        assertTrue(home.contains("internal const val DEFAULT_HOME_SHORTCUTS = \"search,discover,history,models\"") && home.contains("putString(\"home_shortcuts\""))
        assertTrue(home.contains("HomeTour(vm)") && home.contains("putBoolean(\"tour_v1_done\", true)"))
    }

    @Test fun launcherListsEveryPageOnce() {
        val sheet = src("ui/Aurora.kt").substringAfter("fun BrandLauncherSheet(").substringBefore("\n}\n")
        for (r in listOf("Route.OVERVIEW", "Route.CALENDAR", "Route.FOCUS", "Route.GOALS", "Route.SKILLS", "Route.RESEARCH", "Route.ACTIONS", "Tab.CAREER", "Route.PROVIDERS"))
            assertTrue(r, sheet.contains(r))
        val dests = Regex("(?:tab|route) = AppViewModel\\.(?:Tab|Route)\\.([A-Z_]+)").findAll(sheet).map { it.value }.toList()
        assertEquals(dests.size, dests.toSet().size)
    }

    @Test fun knowledgeIsOneHomeAndSearchShowsRecentItems() {
        val k = src("ui/LifeScreens.kt")
        assertTrue(k.contains("Sections(listOf(\"Saved\", \"Projects\", \"Documents\")") && k.contains("else -> DocumentsTab(vm)") && k.contains("Route.SEMANTIC"))
        val s = src("ui/V40Screens.kt")
        assertTrue(s.contains("val recentChats = vm.conversations.take(5)"))
    }
}
