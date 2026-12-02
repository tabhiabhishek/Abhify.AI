package ai.abhify.android

import ai.abhify.android.agent.ActionsCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 7.8 (Android): ActionsCore against the shared cases (backend/tests/data/actions_cases.json). JVM tests (no device). */
class ActionsCore78Test {
    private val cases: JSONObject by lazy { var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/actions_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/actions_cases.json").readText()) }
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
    @Suppress("UNCHECKED_CAST") private fun maps(a: JSONArray) = norm(a) as List<Map<String, Any?>>
    private fun strs(a: JSONArray) = (0 until a.length()).map { a.getString(it) }
    private fun each(name: String, f: (JSONObject) -> Unit) { val a = cases.getJSONArray(name); for (i in 0 until a.length()) f(a.getJSONObject(i)) }
    private val today get() = cases.getLong("today")

    @Test fun phrases() {
        each("parse") { c -> assertEquals(c.getString("text"), norm(c.get("expect")), norm(ActionsCore.parse(c.getString("text"), today, c.getString("platform")))) }
        each("parse_enabled") { c -> assertEquals(norm(c.get("expect")), norm(ActionsCore.parse(c.getString("text"), today, c.getString("platform"), strs(c.getJSONArray("enabled"))))) }
        each("normalize") { c -> assertEquals(c.getString("expect"), ActionsCore.normalize(c.getString("text"))) }
    }

    @Test fun habitsEventsAndSettings() {
        val r = cases.getJSONObject("resolve"); val habits = maps(r.getJSONArray("habits")); val rc = r.getJSONArray("cases")
        for (i in 0 until rc.length()) { val c = rc.getJSONObject(i); assertEquals(c.getString("q"), norm(c.getJSONObject("expect")), norm(ActionsCore.resolveHabit(c.getString("q"), habits))) }
        each("ics") { c -> assertEquals(c.getString("expect"), ActionsCore.icsOf(map(c.getJSONObject("params")), c.getString("uid"))) }
        each("enabled") { c -> val s = if (c.isNull("settings")) null else map(c.getJSONObject("settings"))
            assertEquals(norm(c.getJSONArray("expect")), norm(ActionsCore.enabledActions(s, c.getString("platform"), c.getBoolean("permission")))) }
        each("can_undo") { c -> assertEquals(c.getBoolean("expect"), ActionsCore.canUndo(map(c.getJSONObject("entry")), c.getLong("now"))) }
        assertEquals(norm(cases.getJSONObject("actions")), norm(ActionsCore.ACTIONS.mapValues { mapOf("platforms" to it.value.platforms, "undo" to it.value.undo) }))
        var log = emptyList<Map<String, Any?>>()
        repeat(510) { log = ActionsCore.append(log, ActionsCore.logEntry("x$it", "focus.start", "done", it.toLong(), "f")) }
        assertEquals(listOf(500, "x10", setOf("id", "action", "status", "at", "ref")), listOf(log.size, log[0]["id"], log[0].keys))
    }
}
