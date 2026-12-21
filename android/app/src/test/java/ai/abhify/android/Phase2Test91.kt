package ai.abhify.android

import ai.abhify.android.ai.BenchStats
import ai.abhify.android.backup.Backup
import ai.abhify.android.model.LoadGuard
import ai.abhify.android.model.ModelCatalog
import ai.abhify.android.ui.modelFacts
import android.content.Context
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import java.io.File

/**
 * 9.1 Phase 2 (Adaptive AI): a phone-model start that never finished is noticed at the next app start (GPU off for it,
 * no endless retries), benchmark records keep temperature, thermal status and an emulator label, and Model Hub cards show
 * the catalog facts with estimates and publisher claims labelled.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class Phase2Test91 {
    private fun prefs(name: String) = RuntimeEnvironment.getApplication().getSharedPreferences(name, Context.MODE_PRIVATE).also { it.edit().clear().commit() }
    private val src = File("src/main/java/ai/abhify/android")

    @Test fun aLoadThatFinishesLeavesNoMark() {
        val p = prefs("lg1")
        LoadGuard.begin(p, "qwen", gpu = false); LoadGuard.end(p, "qwen", ok = true)
        assertNull(LoadGuard.onAppStart(p))
        LoadGuard.begin(p, "qwen", gpu = false); LoadGuard.end(p, "qwen", ok = false)     // an error message is not a crash
        assertNull(LoadGuard.onAppStart(p)); assertEquals(0, LoadGuard.count(p, "qwen"))
    }

    @Test fun anInterruptedLoadIsCountedAndBlocksAfterTwoInARow() {
        val p = prefs("lg2")
        LoadGuard.begin(p, "gemma", gpu = true)                                           // the app is killed here
        val first = LoadGuard.onAppStart(p)!!
        assertEquals(LoadGuard.Interrupted("gemma", true, 1), first)
        assertFalse(LoadGuard.blocked(p, "gemma"))
        assertNull(LoadGuard.onAppStart(p))                                              // counted once, not on every start
        LoadGuard.begin(p, "gemma", gpu = false)
        assertEquals(2, LoadGuard.onAppStart(p)!!.count)
        assertTrue(LoadGuard.blocked(p, "gemma")); assertFalse(LoadGuard.blocked(p, "qwen"))
        LoadGuard.reset(p, "gemma")                                                      // "Try starting again"
        assertFalse(LoadGuard.blocked(p, "gemma"))
        LoadGuard.begin(p, "gemma", false); LoadGuard.onAppStart(p)
        LoadGuard.begin(p, "gemma", false); LoadGuard.end(p, "gemma", ok = true)          // a finished start clears the count
        assertEquals(0, LoadGuard.count(p, "gemma"))
    }

    @Test fun everyChatModelLoadIsGuardedAndGuardKeysAreNotBackedUp() {
        val graph = File(src, "AppGraph.kt").readText()
        val ensure = graph.substringAfter("suspend fun ensureModel()").substringBefore("private fun withOthers")
        assertFalse(ensure.contains("engine.load("))
        assertEquals(3, Regex("guardedLoad\\(").findAll(ensure).count())
        assertTrue(ensure.indexOf("LoadGuard.blocked") < ensure.indexOf("guardedLoad("))
        assertTrue(graph.contains("if (i.gpu && prefs.getString(ai.abhify.android.model.GpuPolicy.KEY, null) == i.modelId)"))
        assertTrue(File(src, "ui/AppViewModel.kt").readText().contains("g.guardedLoad(inst.id, file, inst.context, gpu, lite = lite)"))
        assertFalse(LoadGuard.PENDING in Backup.SETTINGS_WHITELIST || LoadGuard.COUNTS in Backup.SETTINGS_WHITELIST)
        assertFalse("bench_v1" in Backup.SETTINGS_WHITELIST)
    }

    @Test fun benchmarkRecordsKeepThermalAndEmulatorAndReadOldRecords() {
        val p = prefs("bench")
        p.edit().putString("bench_v1", """{"old":{"loadMs":900,"tps":6.5,"at":1}}""").commit()   // a 9.1.0-dev.1 record
        val old = BenchStats.all(p)["old"]!!
        assertEquals(6.5, old.tps!!, 0.0); assertNull(old.tempStartC); assertNull(old.emulator)
        BenchStats.save(p, "new", BenchStats.Record(1200, 800.0, 9.0, 2100, 1800, true, true, true, 5, 31.5, 34.0, 1, true))
        val r = BenchStats.all(p)["new"]!!
        assertEquals(31.5, r.tempStartC!!, 0.0); assertEquals(34.0, r.tempEndC!!, 0.0); assertEquals(1, r.thermal); assertEquals(true, r.emulator)
        assertEquals(6.5, BenchStats.all(p)["old"]!!.tps!!, 0.0)                         // other models' records are kept
        assertEquals("light", BenchStats.thermalLabel(1)); assertEquals("unknown", BenchStats.thermalLabel(null))
    }

    @Test fun emulatorsAreRecognisedAndPhonesAreNot() {
        assertTrue(BenchStats.isEmulator("google/sdk_gphone64_x86_64/emu64xa:15/AE3A.240806.005/12228598:user/release-keys", "ranchu", "sdk_gphone64_x86_64"))
        assertTrue(BenchStats.isEmulator("generic/sdk/generic:9/x", "goldfish", "sdk"))
        assertFalse(BenchStats.isEmulator("Redmi/munch_in/munch:14/UKQ1.230804.001/V816.0.3.0:user/release-keys", "qcom", "munch_in"))
        assertFalse(BenchStats.isEmulator(null, null, null))
    }

    @Test fun gpuIsChosenOnlyWithTheSameAnswerAndMoreThanTenPercentFaster() {          // the 4.6 rule, unchanged
        val a = "A neural network is a computer model inspired by the brain."
        assertTrue(BenchStats.gpuWins(a, a, 10.0, 11.5))
        assertFalse(BenchStats.gpuWins(a, a, 10.0, 10.9))                                 // not enough faster
        assertFalse(BenchStats.gpuWins(a, "Neural networks are layers of numbers...", 10.0, 30.0))   // different answer
        assertFalse(BenchStats.gpuWins(a, null, 10.0, null))                              // GPU failed to start
    }

    @Test fun cpuGpuComparisonIsSavedPerModelAndUsesTheBenchmarkWorkload() {
        val p = prefs("gpu")
        val cpu = BenchStats.Side(1500, 900.0, 8.2, 2300)
        BenchStats.saveGpu(p, "qwen", BenchStats.GpuCompare(cpu, BenchStats.Side(2100, 600.0, 11.0, 2500), true, true, false, 7))
        BenchStats.saveGpu(p, "gemma", BenchStats.GpuCompare(cpu, null, false, false, true, 8))
        val all = BenchStats.gpuAll(p)
        assertEquals(11.0, all["qwen"]!!.gpu!!.tps, 0.0); assertTrue(all["qwen"]!!.gpuChosen)
        assertNull(all["gemma"]!!.gpu); assertTrue(all["gemma"]!!.lite); assertEquals(cpu, all["gemma"]!!.cpu)
        val vm = File(src, "ui/AppViewModel.kt").readText()
        val gpu = vm.substringAfter("fun checkGpu()").substringBefore("fun verifyModel()")
        val bench = vm.substringAfter("fun runBenchmark()").substringBefore("fun checkGpu()")
        for (body in listOf(gpu, bench)) assertTrue(body.contains("BenchStats.WORKLOAD_SYSTEM") && body.contains("BenchStats.WORKLOAD_USER"))
        assertTrue(gpu.contains("lite = lite") && gpu.contains("ModelSelector.loadBlocker") && gpu.contains("BenchStats.gpuWins(") && gpu.contains("if (generating.value)"))
        assertFalse("gpu_cmp_v1" in Backup.SETTINGS_WHITELIST)
    }

    @Test fun modelHubCardsShowCatalogFactsWithLabels() {
        val cat = ModelCatalog.parse(File("src/main/assets/model_catalog.json").readText())
        cat.models.forEach { m ->
            val f = modelFacts(m)
            assertTrue(f, f.startsWith("${m.parameters} parameters · context up to ${m.contextOptions.max()} tokens · about ${m.estimatedRuntimeMb} MB memory (estimate)"))
            assertEquals(f, m.strengths.isNotEmpty(), f.contains("(publisher)"))
        }
    }
}
