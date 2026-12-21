package ai.abhify.android

import ai.abhify.android.agent.OsCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 9.2 Phase 3 (Android): OsCore.graph against the shared cases (backend/tests/data/graph_cases.json, the Python reference). */
class GraphCore92Test {
    private val cases: JSONObject by lazy { var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/graph_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/graph_cases.json").readText()) }
    private fun norm(v: Any?): Any? = when (v) {
        null, JSONObject.NULL -> null
        is JSONObject -> v.keys().asSequence().associateWith { norm(v.get(it)) }
        is JSONArray -> (0 until v.length()).map { norm(v.get(it)) }
        is Map<*, *> -> v.entries.associate { it.key.toString() to norm(it.value) }
        is List<*> -> v.map { norm(it) }
        is Number -> v.toDouble().let { d -> if (d != Math.floor(d)) d else v.toLong() }
        else -> v
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun graphMatchesTheReference() {
        val a = cases.getJSONArray("graph")
        for (i in 0 until a.length()) {
            val c = a.getJSONObject(i)
            val items = norm(c.getJSONArray("items")) as List<Map<String, Any?>>
            val got = OsCore.graph(items, if (c.has("corrections")) norm(c.get("corrections")) else null, c.optString("q", ""),
                if (c.has("kinds")) norm(c.getJSONArray("kinds")) as List<String> else null,
                if (c.has("since")) c.getLong("since") else null, if (c.has("until")) c.getLong("until") else null,
                if (c.has("focus")) c.getString("focus") else null, if (c.has("limit")) c.getInt("limit") else OsCore.GRAPH_MAX)
            assertEquals(c.getString("name"), norm(c.get("want")), norm(got))
        }
        val p = cases.getJSONArray("pair_key")
        for (i in 0 until p.length()) p.getJSONObject(i).let { assertEquals(it.getString("want"), OsCore.pairKey(it.getString("a"), it.getString("b"))) }
    }
}
