package ai.abhify.android

import ai.abhify.android.brain.ConsentPolicy
import ai.abhify.android.ui.Integrations
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.0 dev.4: Integrations on the phone (D8) and the phone's live-information switch (D10). */
class Integrations100Test {
    @Test fun everyPhoneConnectionIsListedWithWhereToTurnItOff() {
        val items = Integrations.parse(File("src/main/assets/connectors.json").readText()) { "when_used" }
        val ids = items.map { it.id }
        assertTrue(ids.containsAll(listOf("ai_providers", "abhify_server", "google_drive", "weather", "currency", "news_feeds", "model_downloads")))
        assertTrue("companion" !in ids && "model_discovery" !in ids)                                // Windows-only connections
        assertTrue(items.all { it.dataOut.isNotEmpty() && it.disconnect.isNotEmpty() && it.goesTo.isNotEmpty() })
        assertTrue(items.filter { it.risk != "read" }.all { it.manage != null })                    // anything that sends or syncs has its page
    }

    @Test fun projectAgentsCheckTheirSwitchesAndEveryGraphItemOpens() {
        val agent = File("src/main/java/ai/abhify/android/ui/AgentState.kt").readText()
        assertEquals(2, Regex("if \\(!g.consent.allows\\(\"assistant.records.local\"\\)\\) \\{ finish\\(Phase.DONE, NEEDS_RECORDS\\)").findAll(agent).count())
        assertTrue("if (!g.consent.allows(\"assistant.documents.local\")) { finish(Phase.DONE, NEEDS_DOCUMENTS)" in agent)
        val graph = File("src/main/java/ai/abhify/android/ui/V40State.kt").readText().substringAfter("fun openConnection(").substringBefore("\n    }\n")
        for (k in listOf("conversation", "memory", "note", "research", "document", "project", "task", "goal", "lesson")) assertTrue(k, "\"$k\"" in graph)
    }

    @Test fun liveInformationHasItsOwnSwitchAndExistingPhonesKeepTheirSetting() {
        assertEquals(listOf("android"), ConsentPolicy.CELLS["live.info.online"])
        assertEquals(true, ConsentPolicy.migrate("android", true)["live.info.online"])            // existing phone: on, as before
        assertEquals(false, ConsentPolicy.migrate("android", true, mapOf("rt_enabled" to false))["live.info.online"])
        assertNull(ConsentPolicy.migrate("android", false)["live.info.online"])                    // a new phone is asked
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue("g.prefs.getBoolean(\"rt_enabled\", true) && g.consent.allows(\"live.info.online\")" in vm)
    }
}
