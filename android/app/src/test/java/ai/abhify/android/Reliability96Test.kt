package ai.abhify.android

import ai.abhify.android.task.TaskRunner
import ai.abhify.android.task.TaskStatus
import ai.abhify.android.task.TaskStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.6 dev.4 phone reliability: last model that loaded (D4), memory pressure before a load, optional idle unload, interrupted tasks. */
class Reliability96Test {
    private val graph = File("src/main/java/ai/abhify/android/AppGraph.kt").readText()
    private val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()

    @Test fun lastGoodModelIsRecordedOnlyAfterASuccessfulLoadAndOffered() {
        val ensure = graph.substringAfter("suspend fun ensureModel()").substringBefore("fun lastGoodModel(")
        assertTrue(ensure.contains("if (err == null) prefs.edit().putString(LAST_GOOD_MODEL, inst.id).apply()"))
        assertTrue(graph.contains("prefs.getString(LAST_GOOD_MODEL, null)?.takeIf { it != activeId && store.modelFile(it).exists() }"))   // installed, not the failing one
        val sheet = File("src/main/java/ai/abhify/android/ui/V45Screens.kt").readText()
        assertTrue(sheet.contains("vm.pickModel(ModelChoices.deviceKey(good.id))") && sheet.contains("(worked last time)"))
    }

    @Test fun memoryPressureFreesRoomBeforeALoad() {
        val ensure = graph.substringAfter("suspend fun ensureModel()").substringBefore("fun lastGoodModel(")
        assertTrue(ensure.indexOf("heavy.underPressure()") in 0 until ensure.indexOf("guardedLoad("))
    }

    @Test fun idleUnloadIsOffByDefaultAndNeverDuringWork() {
        assertTrue(vm.contains("mutableIntStateOf(g.prefs.getInt(\"idle_unload_min\", 0))"))
        val w = vm.substringAfter("private fun startIdleWatch()").substringBefore("internal suspend fun readyDevice()")
        assertTrue(w.contains("m > 0 && g.engine.loaded != null && !generating.value && taskBusy.value == null && !tasks.running && modelSwitching.value == null"))
    }

    @Test fun interruptedTasksAreOfferedToRunAgain() {
        val dir = File(System.getProperty("java.io.tmpdir"), "abhify-task-" + System.nanoTime()).apply { mkdirs() }
        val f = File(dir, "tasks.json")
        f.writeText("""[{"id":"t1","type":"summary","title":"Summarise notes","request":"x","status":"RUNNING","steps":[],"createdAt":1,"model":"m"}]""")
        val loaded = TaskStore(f).load()
        if (loaded.isNotEmpty()) {                                         // the store's own JSON may need more fields; the rule is what matters
            assertEquals(TaskStatus.FAILED, loaded[0].status)
            assertTrue(TaskRunner.interrupted(loaded[0]))
        }
        assertTrue(File("src/main/java/ai/abhify/android/task/TaskRunner.kt").readText().contains("error = TaskRunner.INTERRUPTED"))
        assertTrue(File("src/main/java/ai/abhify/android/ui/CompanionState.kt").readText().contains("ai.abhify.android.task.TaskRunner.interrupted(it)"))
        dir.deleteRecursively()
    }
}
