package ai.abhify.android

import ai.abhify.android.workspace.ResearchCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 7.7 (Android): ResearchCore against the shared cases (backend/tests/data/research_cases.json). JVM tests (no device). */
class ResearchCore77Test {
    private val cases: JSONObject by lazy { var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/research_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/research_cases.json").readText()) }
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
    private fun each(name: String, f: (JSONObject) -> Unit) { val a = cases.getJSONArray(name); for (i in 0 until a.length()) f(a.getJSONObject(i)) }
    private val today get() = cases.getLong("today")

    @Test fun freshness() = each("freshness") { c -> assertEquals(c.getString("expect"), ResearchCore.freshness(if (c.isNull("day")) null else c.getLong("day"), today)) }

    @Test fun checks() = each("check") { c -> assertEquals(c.getString("name"), norm(c.getJSONObject("expect")), norm(ResearchCore.check(c.getString("text"), c.getInt("n")))) }

    @Test fun pins() {
        each("pins") { c -> val got: Any? = runCatching { ResearchCore.validatePin(map(c.getJSONObject("pin"))) }.getOrElse { "error" }
            assertEquals(c.getString("name"), norm(c.get("expect")), norm(got)) }
        val a = cases.getJSONObject("add_pin"); val pin = map(a.getJSONObject("pin"))
        val first = ResearchCore.addPin(emptyList(), pin)
        assertEquals(norm(a.getJSONObject("expect_first")), norm(first))
        @Suppress("UNCHECKED_CAST") val again = ResearchCore.addPin(first["pins"] as List<Map<String, Any?>>, pin + ("title" to "other"))
        assertEquals(norm(a.getJSONObject("expect_again")), norm(again))
    }

    @Test fun prompts() {
        each("prompt") { c -> assertEquals(c.getString("expect"), ResearchCore.prompt(c.getString("question"), maps(c.getJSONArray("pins")), c.getString("notes"))) }
        each("sentences") { c -> assertEquals(norm(c.getJSONArray("expect")), norm(ResearchCore.sentences(c.getString("text")))) }
    }
}
