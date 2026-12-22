package ai.abhify.android

import ai.abhify.android.ai.BenchStats
import ai.abhify.android.ai.TaskRouter
import ai.abhify.android.ai.TaskRouter.Candidate
import ai.abhify.android.ai.TaskRouter.Task
import ai.abhify.android.model.ModelCatalog
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.1 Adaptive AI on the phone: task categories (same as Windows), one-tap suggestions, benchmark records, switch rollback. */
class Adaptive91Test {
    private fun cases(): JSONObject {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/task_cases.json").isFile) d = d.parentFile
        return JSONObject(File(d!!, "backend/tests/data/task_cases.json").readText())
    }
    private val catalog = ModelCatalog.parse(File("src/main/assets/model_catalog.json").readText())
    private fun cand(id: String, strengths: List<String>, tps: Double? = null, starts: Boolean = true, mb: Int = 2000) =
        Candidate(id, id, strengths, mb, tps, starts)

    @Test fun classificationMatchesTheWindowsReference() {
        val a = cases().getJSONArray("tasks")
        for (i in 0 until a.length()) {
            val c = a.getJSONObject(i)
            val focus = if (c.isNull("focus")) null else c.getString("focus")
            val att = if (c.isNull("attachment")) null else c.getString("attachment")
            assertEquals(c.getString("text"), c.getString("want"), TaskRouter.classify(c.getString("text"), focus, att).name)
        }
        assertEquals(TaskRouter.HINGLISH.size, 31)
    }

    @Test fun suggestsOnlyAnInstalledModelWithTheNeededStrength() {
        val models = listOf(cand("small", emptyList()), cand("gemma", listOf("multilingual")), cand("phi", listOf("reasoning", "coding")))
        assertEquals("gemma", TaskRouter.suggest(Task.MULTILINGUAL, "small", models)!!.id)
        assertEquals("phi", TaskRouter.suggest(Task.CODING, "small", models)!!.id)
        assertTrue(TaskRouter.suggest(Task.MULTILINGUAL, "small", models)!!.reason.contains("speed not measured"))
        assertNull(TaskRouter.suggest(Task.GENERAL, "small", models))                         // no strength needed: nothing shown
        assertNull(TaskRouter.suggest(Task.MULTILINGUAL, "gemma", models))                    // the model in use already has it
        assertNull(TaskRouter.suggest(Task.IMAGE, "small", models))                           // phone models are text only
        assertNull(TaskRouter.suggest(Task.SUMMARY, "small", models))
    }

    @Test fun memorySpeedAndMeasurementDecide() {
        val tooBig = listOf(cand("small", emptyList()), cand("gemma", listOf("multilingual"), starts = false))
        assertNull(TaskRouter.suggest(Task.MULTILINGUAL, "small", tooBig))                    // can't start with the memory free now
        val slow = listOf(cand("small", emptyList()), cand("gemma", listOf("multilingual"), tps = 1.2))
        assertNull(TaskRouter.suggest(Task.MULTILINGUAL, "small", slow))                      // measured too slow here
        val both = listOf(cand("small", emptyList()), cand("qwen", listOf("multilingual"), mb = 1000), cand("gemma", listOf("multilingual"), tps = 6.0, mb = 3700))
        val s = TaskRouter.suggest(Task.MULTILINGUAL, "small", both)!!
        assertEquals("gemma", s.id); assertTrue(s.measured && s.reason.contains("6.0 tokens/s"))   // measured beats unmeasured
    }

    @Test fun catalogStrengthsArePublisherStatedAndKnown() {
        val allowed = setOf("reasoning", "coding", "multilingual", "vision")
        catalog.models.forEach { m -> assertTrue(m.id, m.strengths.all { it in allowed }) }
        assertTrue("multilingual" in catalog.byId("gemma-4-e2b-it-qat-q4_0")!!.strengths)
        assertTrue("reasoning" in catalog.byId("phi-4-mini-instruct-q4_k_m")!!.strengths)
    }

    @Test fun benchmarkChecksAreHonest() {
        assertTrue(BenchStats.stable(listOf(10.0, 11.0, 9.5)))
        assertFalse(BenchStats.stable(listOf(10.0, 4.0, 10.0)))
        assertFalse(BenchStats.stable(listOf(10.0, 0.0)))
        assertTrue(BenchStats.hindiOk("पानी जीवन के लिए ज़रूरी है।"))
        assertFalse(BenchStats.hindiOk("Water is important for life."))
        assertTrue(BenchStats.longOk("MANGO-73")); assertFalse(BenchStats.longOk("I don't know"))
        assertTrue(BenchStats.longPrompt().startsWith("Remember this code word: MANGO-73"))
    }

    @Test fun neverSwitchesBySelfAndRollsBackAFailedSwitch() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        val suggest = vm.substringAfter("internal fun suggestModelFor(").substringBefore("fun useSuggestedModel()")
        assertFalse(suggest.contains("pickModel(") || suggest.contains("setActive("))     // a suggestion only
        val pick = vm.substringAfter("fun pickModel(key: String)").substringBefore("fun ")
        assertTrue(pick.contains("val previous = g.store.activeId()"))
        assertTrue(vm.contains("// 9.1: a failed switch keeps the previous working model") && vm.contains("Kept \$backName."))
        assertTrue(File("src/main/java/ai/abhify/android/ui/HomeScreens.kt").readText().contains("ModelSuggestionBar(vm)"))
        val bench = vm.substringAfter("fun runBenchmark()").substringBefore("fun checkGpu()")
        assertTrue(bench.contains("if (generating.value) return \"Wait for the current answer to finish"))   // never during an answer (9.7: body shared with the Speed check)
        assertTrue(bench.contains("BenchStats.save("))
    }
}
