package ai.abhify.android

import ai.abhify.android.agent.OsCore
import ai.abhify.android.task.RoutineStore
import ai.abhify.android.task.TaskSource
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** 8.6 routines: the store keeps a routine's task definition and history; the shared rule decides when it runs. */
class Routines86Test {
    @Test fun storeRoundTripAndSchedule() {
        val dir = Files.createTempDirectory("routines").toFile()
        val store = RoutineStore(File(dir, "routines.json"))
        assertTrue(store.load().isEmpty())
        val src = TaskSource("text", null, "Pasted text", emptyList(), "Kubernetes autoscaling notes")
        val r = mapOf("id" to "r1", "name" to "Daily summary", "template" to "summary", "source" to RoutineStore.sourceMap(src),
            "schedule" to OsCore.cleanSchedule(mapOf("type" to "weekdays", "days" to listOf(2), "time" to "9:30")), "enabled" to true, "last_slot" to null, "runs" to emptyList<Any>())
        store.save(listOf(r))
        val back = store.load().single()
        @Suppress("UNCHECKED_CAST") assertEquals(src, RoutineStore.sourceOf(back["source"] as Map<String, Any?>))
        @Suppress("UNCHECKED_CAST") assertEquals("Wed at 09:30", RoutineStore.scheduleText(back["schedule"] as Map<String, Any?>))
        val wed = java.time.LocalDate.of(2026, 12, 2).toEpochDay()
        assertEquals(listOf(mapOf("id" to "r1", "slot" to "2026-12-02 09:30")), OsCore.dueRoutines(listOf(back), wed, 10 * 60))
        assertTrue(OsCore.dueRoutines(listOf(back + ("last_slot" to "2026-12-02 09:30")), wed, 10 * 60).isEmpty())
        assertNull(OsCore.routineSlot(back["schedule"], wed + 1, 10 * 60))                 // Thursday: not scheduled
        File(dir, "routines.json").writeText("{broken")
        assertTrue(store.load().isEmpty() && dir.listFiles()!!.any { it.name.startsWith("routines.corrupt-") })   // kept, never deleted
        dir.deleteRecursively()
    }
}
