package ai.abhify.android

import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.RunningNow
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.0 dev.2: Running now on the phone (waiting work first, every kind cancellable) and the Knowledge hub row. */
class Workspace100Test {
    @Test fun runningNowOrdersWaitingWorkFirst() {
        val items = listOf(RunningNow.Item("download", "m", "B model", "downloading", 25, AppViewModel.Route.MODELS),
            RunningNow.Item("workflow", "w", "Z research", "waiting_approval", 50, AppViewModel.Route.AGENTS),
            RunningNow.Item("import", "i", "A doc", "reading", null, null))
        assertEquals(listOf("w", "m", "i"), RunningNow.order(items).map { it.id })
        assertEquals(25, RunningNow.pct(1, 4)); assertEquals(null, RunningNow.pct(5, 0)); assertEquals(100, RunningNow.pct(9, 4))
    }

    @Test fun everyKindCanBeCancelledAndTheHubLinksEverything() {
        val src = File("src/main/java/ai/abhify/android/ui/RunningScreen.kt").readText()
        for (k in listOf("workflow", "task", "ai", "download", "transcribe", "import")) {
            assertTrue(k, "RunningNow.Item(\"$k\"" in src && "\"$k\" ->" in src)              // listed and cancellable
        }
        val hub = File("src/main/java/ai/abhify/android/ui/LifeScreens.kt").readText()
        for (r in listOf("SEMANTIC", "TRANSCRIPTS", "RESEARCH", "MEMORIES", "OVERVIEW")) assertTrue(r, "vm.go(AppViewModel.Route.$r)" in hub)
        // appended: 10.4.0-dev.3 adds RECOVERY_KIT after INTEGRATIONS (earlier routes keep their places)
        assertEquals(AppViewModel.Route.INTEGRATIONS, AppViewModel.Route.entries[AppViewModel.Route.entries.size - 2])
        assertEquals(AppViewModel.Route.RECOVERY_KIT, AppViewModel.Route.entries.last())
    }
}
