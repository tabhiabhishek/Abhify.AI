package ai.abhify.android

import ai.abhify.android.ui.Layout
import ai.abhify.android.ui.WhatsNew
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.13 (owner): a compact layout like the desktop's, and a short "What's new" card once after an update. */
class Ui813Test {
    @Test fun whatsNewOnlyAfterAnUpdate() {
        assertFalse(WhatsNew.due(null, onboarded = false))          // a new install: never
        assertTrue(WhatsNew.due(null, onboarded = true))            // an install set up before this version
        assertTrue(WhatsNew.due("8.12", onboarded = true))
        assertFalse(WhatsNew.due(WhatsNew.REV, onboarded = true))       // "Got it": never again
        assertTrue(WhatsNew.due("9.0", onboarded = true))                // 9.0 seen before the update: shown again
        assertTrue(WhatsNew.due("9.0-r2", onboarded = true))             // 9.2 (owner's phone had dismissed the 9.0 card): shown for 9.2
        assertEquals(ai.abhify.android.BuildConfig.VERSION_NAME, WhatsNew.REV)   // each new build shows its news once
        assertTrue(WhatsNew.ITEMS.size in 3..5)
    }

    @Test fun compactLayoutKeepsTheTextSize() {
        assertEquals(2.75f * 0.9f, Layout.density(2.75f, true), 1e-5f)
        assertEquals(2.75f, Layout.density(2.75f, false), 1e-5f)
        // text size in pixels = density x fontScale: unchanged by the compact layout
        val normal = Layout.density(2.75f, false) * Layout.fontScale(1.1f * 1.15f, false)
        val compact = Layout.density(2.75f, true) * Layout.fontScale(1.1f * 1.15f, true)
        assertEquals(normal, compact, 1e-4f)
    }

    @Test fun openingIsSeenAndWaitsForTheAppAtMostMax() {
        val t = ai.abhify.android.ui.SplashTiming
        assertFalse(t.canEnd(1000, ready = true))                  // always seen: at least MIN
        assertTrue(t.canEnd(t.MIN, ready = true))
        assertFalse(t.canEnd(t.MIN + 500, ready = false))           // waits while the model loads…
        assertTrue(t.canEnd(t.MAX, ready = false))                  // …but never longer than MAX
        assertTrue(t.canEnd(t.REDUCED, ready = true, reduced = true))
        assertTrue(t.canEnd(t.MIN_SHORT, ready = true, first = false))   // returning users: shorter
        assertFalse(t.canEnd(t.MIN_SHORT, ready = true, first = true))
        assertTrue(t.canEnd(t.MAX_SHORT, ready = false, first = false))
    }

    @Test fun wiredIntoTheApp() {
        val ui = File("src/main/java/ai/abhify/android/ui")
        assertTrue(File(ui, "MainActivity.kt").readText().contains("Layout.density(dens.density, vm.compact.value)"))
        assertTrue(File(ui, "ManageScreens.kt").readText().contains("SegmentedTabs(listOf(\"Comfortable\", \"Compact\")"))
        assertTrue(File(ui, "V45Screens.kt").readText().contains("WhatsNewCard(vm)"))
        assertTrue(File(ui, "AppViewModel.kt").readText().contains("val compact = mutableStateOf(g.prefs.getBoolean(\"compact_layout\", false))"))
    }
}
