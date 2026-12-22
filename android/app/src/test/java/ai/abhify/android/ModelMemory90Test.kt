package ai.abhify.android

import ai.abhify.android.model.Compatibility
import ai.abhify.android.model.DeviceInfo
import ai.abhify.android.model.ModelCatalog
import ai.abhify.android.model.ModelSelector
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 9.0 (owner, Redmi K50i, 8 GB): Qwen3.5 4B, Gemma 4 E2B and Phi-4-mini were refused with 1.7–2.4 GB "free" although the
 * phone fits them. The memory-mapped file no longer has to fit in the memory free right now, only the working part; large
 * models load lite (smaller buffers, 8-bit chat memory) and start with context 1024 on phones under 10 GB.
 */
class ModelMemory90Test {
    private val catalog = ModelCatalog.parse(File("src/main/assets/model_catalog.json").readText())
    private val large = listOf("qwen3.5-4b-q4_k_m", "gemma-4-e2b-it-qat-q4_0", "phi-4-mini-instruct-q4_k_m")

    /** The owner's phone as the screenshots show it: RAM 7.3 GB, 1708 MB free, 65.9 GB free storage. */
    private fun redmi(availMb: Int = 1708) =
        DeviceInfo(34, "Xiaomi", "22041216I", "14", "MT6895Z", listOf("arm64-v8a"), 7475, availMb, false, false, 67_000, 8,
            setOf("asimd", "asimddp", "fphp"), "1.1.0", 0)

    @Test fun largeModelsStartOnTheOwnersPhone() {
        for (id in large) {
            val m = catalog.byId(id)!!
            assertTrue(id, ModelSelector.check(m, redmi()) is Compatibility.Ok)
            assertNull("$id must not be refused with 1708 MB free", ModelSelector.loadBlocker(m, 1708))
            assertTrue(id, ModelSelector.tight(m, 1708))                                  // a note, never a block
        }
    }

    @Test fun reallyLowMemoryStillBlocks() {
        for (m in catalog.models) assertNotNull(m.id, ModelSelector.loadBlocker(m, 600))
        assertTrue(ModelSelector.loadBlocker(catalog.byId(large[0])!!, 600)!!.contains("Close other apps"))
    }

    @Test fun workingMemoryNeverBelowTheFloor() {
        for (m in catalog.models) assertTrue(m.id, ModelSelector.workingMb(m) >= ModelSelector.MIN_WORKING_MB)
    }

    @Test fun onlyLargeModelsLoadLiteAndStartAt1024() {
        for (m in catalog.models) assertEquals(m.id, m.id in large, ModelSelector.lite(m))
        for (id in large) assertEquals(1024, ModelSelector.startContext(catalog.byId(id)!!, redmi()))
        val small = catalog.byId("qwen2.5-1.5b-instruct-q4_k_m")!!
        assertEquals(small.defaultContext, ModelSelector.startContext(small, redmi()))
        val big = redmi().copy(totalRamMb = 11_500)
        assertEquals(catalog.byId(large[0])!!.defaultContext, ModelSelector.startContext(catalog.byId(large[0])!!, big))
    }

    @Test fun cardsShowTheFriendlyNoteNotCloseApps() {
        val c = ModelSelector.check(catalog.byId(large[0])!!, redmi()) as Compatibility.Ok
        assertTrue(c.warnings.single().startsWith("Fits this phone."))
        val low = ModelSelector.check(catalog.byId(large[0])!!, redmi(availMb = 900)) as Compatibility.Ok
        assertTrue(low.warnings.single().contains("close other apps"))
    }

    @Test fun engineAndNativeCarryTheLiteFlag() {
        val cpp = File("src/main/cpp/abhify_llm.cpp").readText()
        assertTrue(cpp.contains("jint gpu_layers, jboolean lite)"))
        assertTrue(cpp.contains("cp.type_k = GGML_TYPE_Q8_0") && cpp.contains("cp.type_k = GGML_TYPE_F16"))   // with a fallback
        assertTrue(cpp.contains("llama_n_batch(g_ctx)"))                                   // prompt chunks follow the batch
        val eng = File("src/main/java/ai/abhify/android/llm/LlmEngine.kt").readText()
        assertTrue(eng.contains("gpuLayers: Int, lite: Boolean): String?"))
        val graph = File("src/main/java/ai/abhify/android/AppGraph.kt").readText()
        assertTrue(graph.contains("lite = lite)") && graph.contains("freeForLargeModel()") && graph.contains("ModelSelector.startContext("))
    }

    @Test fun startMakesRoomThenRetriesOnceAndNamesAnInstalledAlternative() {
        val graph = File("src/main/java/ai/abhify/android/AppGraph.kt").readText()
        val ensure = graph.substringAfter("suspend fun ensureModel()").substringBefore("fun withOthers(")
        assertTrue(ensure.indexOf("if (l != null) engine.unload()") < ensure.indexOf("freeForLargeModel()"))   // previous model out first
        assertTrue(ensure.contains("if (lite || tight || pressure) freeForLargeModel()"))      // 9.6 dev.4: also under memory pressure
        assertTrue(ensure.contains("engine.unload(); freeForLargeModel()") && ensure.contains("delay(1500)"))   // one retry
        assertTrue(graph.contains("You can switch to \${other.name} (installed)"))
        assertTrue(graph.contains("releaseHelpers?.invoke()"))
        val vosk = File("src/main/java/ai/abhify/android/voice/VoskWake.kt").readText()
        assertTrue(vosk.contains("if (service != null || model == null) return false"))  // never while listening
    }

    @Test fun hubShowsEveryModelAndCanFreeMemory() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        val inv = vm.substringAfter("fun modelInventory()").substringBefore("private fun heavyOcr()")
        for (w in listOf("Search by meaning", "OCR", "wake word", "Android speech recognition", "Android text-to-speech", "Chat and answers"))
            assertTrue(w, inv.contains(w))
        assertTrue(vm.contains("fun freeModelMemory()") && vm.contains("g.releaseHelpers = { if (!wakeListening.value) vosk.releaseIfIdle() }"))
        val ui = File("src/main/java/ai/abhify/android/ui/ManageScreens.kt").readText()
        assertTrue(ui.contains("listOf(\"Chat models\", \"All models\", \"In use\")") && ui.contains("\"Free memory now\""))
        val settings = ui.substringAfter("fun SettingsScreen(")
        for (g in listOf("SettingsGroup(\"AI\"", "SettingsGroup(\"Answer style\"", "SettingsGroup(\"Home suggestions\""))
            assertTrue(g, settings.contains(g))
        assertTrue(settings.contains("are in More → AI & System."))                         // 5.3: screens open from More only
    }

    @Test fun phonePageIsTheModelHubWithAButtonPerCard() {
        val ui = File("src/main/java/ai/abhify/android/ui/ManageScreens.kt").readText()
        val page = ui.substringAfter("fun ModelsScreen(").substringBefore("\n}\n")
        assertTrue(page.contains("Page(\"Model Hub\", vm)") || ui.contains("Page(\"Model Hub\", vm)"))
        assertTrue(page.indexOf("vm.compat().forEach") < page.indexOf("GroupTitle(\"Model in use\")"))   // list first
        assertTrue(page.contains("GradientButton(\"Download (\${m.sizeMb} MB)…\""))
        assertFalse(page.contains("Also installed on this phone"))                       // merged into the cards
        assertTrue(File("src/main/java/ai/abhify/android/voice/AppActions.kt").readText().contains("model hub"))
    }
}
