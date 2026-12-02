package ai.abhify.android

import ai.abhify.android.hub.HubCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.File

/** 7.5 (Android): HubCore against the shared cases (backend/tests/data/hub_cases.json), generated from the Python reference
 *  with hand-checked facts. JVM tests (no device). */
class HubCore75Test {
    private val cases: JSONObject by lazy { var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/hub_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/hub_cases.json").readText()) }
    private fun norm(v: Any?): Any? = when (v) {
        null, JSONObject.NULL -> null
        is JSONObject -> v.keys().asSequence().associateWith { norm(v.get(it)) }
        is JSONArray -> (0 until v.length()).map { norm(v.get(it)) }
        is Map<*, *> -> v.entries.associate { it.key.toString() to norm(it.value) }
        is List<*> -> v.map { norm(it) }
        is Number -> if (v is Double && v != Math.floor(v)) v else v.toLong()
        else -> v
    }
    @Suppress("UNCHECKED_CAST") private fun map(o: JSONObject) = norm(o) as Map<String, Any?>
    private val today get() = HubCore.dayOf(cases.getString("today"))

    @Test fun days() { assertEquals(listOf(20789L, "2026-12-02", 2), listOf(today, HubCore.isoOf(today), HubCore.weekday(today))) }

    @Test fun habitCases() {
        val a = cases.getJSONArray("habits")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            assertEquals(c.getString("name"), norm(c.getJSONObject("expect")), norm(HubCore.habitStats(map(c.getJSONObject("habit")), today).toMap())) }
    }

    @Test fun toggleCases() {
        val a = cases.getJSONArray("toggle")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            val ins = c.getJSONArray("checkins").let { j -> (0 until j.length()).map { j.getString(it) } }
            val got: Any = runCatching { HubCore.toggle(ins, c.getString("day"), today) }.getOrElse { "error" }
            assertEquals(c.getString("name"), norm(c.get("expect")), norm(got)) }
    }

    @Test fun goalCases() {
        val a = cases.getJSONArray("goals")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            assertEquals(c.getString("name"), c.getInt("expect"), HubCore.goalProgress(map(c.getJSONObject("goal")))) }
    }

    @Test fun agendaCase() {
        val g = cases.getJSONObject("agenda")
        @Suppress("UNCHECKED_CAST") val ev = norm(g.getJSONArray("events")) as List<Map<String, Any?>>
        assertEquals(norm(g.getJSONArray("expect")), norm(HubCore.agenda(ev, g.getLong("now"), g.getInt("offset_min")).map { it.toMap() }))
    }

    @Test fun sectionCases() {
        val a = cases.getJSONArray("sections")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            assertEquals(c.getString("name"), norm(c.getJSONArray("expect")), norm(HubCore.sections(map(c.getJSONObject("input"))).map { it.toMap() })) }
    }

    @Test fun validation() {
        assertThrows(IllegalArgumentException::class.java) { HubCore.validateGoal(mapOf("title" to "  ")) }
        assertThrows(IllegalArgumentException::class.java) { HubCore.validateGoal(mapOf("title" to "x", "target_date" to "2026-02-30")) }
        assertThrows(IllegalArgumentException::class.java) { HubCore.validateHabit(mapOf("title" to "x", "schedule" to mapOf("type" to "weekdays", "days" to listOf<Int>()))) }
        assertThrows(IllegalArgumentException::class.java) { HubCore.validateHabit(mapOf("title" to "x", "schedule" to mapOf("type" to "weekly", "times" to 8))) }
        assertEquals(mapOf("type" to "weekdays", "days" to listOf(0, 4)),
            HubCore.validateHabit(mapOf("title" to " Gym ", "schedule" to mapOf("type" to "weekdays", "days" to listOf(4, 0, 4))))["schedule"])
    }
}
