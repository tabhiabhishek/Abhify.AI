package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.ai.SpeedCheck
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.7 dev.5: the phone Speed check's comparison with the owner's 9.6.0 Benchmark, its 5-step run and its wiring. */
class SpeedCheck97Test {
    private val base = SpeedCheck.BASELINE
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    @Test fun theBaselineIsTheOwnersPhoneBenchmark() {
        assertEquals(4000L, base.loadMs); assertEquals(582.0, base.firstTokenMs, 0.01); assertEquals(24.47, base.tps, 0.01)
        assertEquals(2214, base.inUseMb); assertEquals(2048, base.context); assertEquals(4, base.threads)
    }

    @Test fun withinTenPercentPassesAndAnyLineOutsideIsMarked() {
        val ok = base.copy(loadMs = 4300, firstTokenMs = 600.0, tps = 23.0, inUseMb = 2230)
        val lines = SpeedCheck.compare(ok)!!
        assertTrue(lines.all { it.ok }); assertEquals(8, lines[0].changePct)
        val slow = base.copy(tps = 21.0, inUseMb = 2300)
        val l2 = SpeedCheck.compare(slow)!!
        assertFalse(l2[2].ok); assertFalse(l2[3].ok); assertTrue(l2[0].ok)
        assertTrue(SpeedCheck.report("bench", slow, listOf(1000, 2000), "now").contains("Outside the 9.7 limit"))
        assertTrue(SpeedCheck.report("bench", ok, listOf(1000, 2000), "now").contains("Within the 9.7 limit."))
    }

    @Test fun onlyTheSameSetupOnARealPhoneIsCompared() {
        assertNull(SpeedCheck.compare(base.copy(emulator = true)))
        assertNull(SpeedCheck.compare(base.copy(context = 4096)))
        assertNull(SpeedCheck.compare(base.copy(modelId = "llama-3.2-1b-instruct-q4_k_m")))
        assertTrue(SpeedCheck.compare(base.copy(modelId = "qwen2.5-1.5b-instruct-q4_k_m.gguf")) != null)
        assertTrue(SpeedCheck.report("b", base.copy(emulator = true), emptyList(), "now").contains("This is an emulator"))
        assertTrue(SpeedCheck.report("b", null, emptyList(), "now").contains("not possible"))
    }

    @Test fun theFiveStepRunChainsEachStepIntoTheNext() {
        val cat = WorkflowCore.parseCatalog(File("src/main/assets/agents.json").readText())
        assertEquals(5, SpeedCheck.WORKFLOW_STEPS.size)
        assertTrue(SpeedCheck.WORKFLOW_STEPS.all { WorkflowCore.risk(cat, it.first) == "draft" })              // writing steps only
        assertTrue(SpeedCheck.stepPrompt(cat, 0, null).user.endsWith("INPUTS: none."))
        assertTrue(SpeedCheck.stepPrompt(cat, 2, "Q1 text").user.contains("<<<Write a lesson\nQ1 text\n>>>"))
    }

    @Test fun benchmarkIsUnchangedAndTheSpeedCheckIsWired() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("fun runBenchmark() = tool { benchmark().first }"))
        assertTrue(vm.contains("BenchStats.save(g.prefs, inst.id"))                                           // the record is saved as before
        val sc = vm.substringAfter("fun runSpeedCheck()").substringBefore("\n    }\n")
        assertTrue(sc.contains("speed_check.txt") && !sc.contains("workspace.engine"))                       // not saved as a workflow
        assertTrue(src("ui/ManageScreens.kt").contains("OutlinedButton(vm::runSpeedCheck"))
    }
}
