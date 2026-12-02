package ai.abhify.android

import ai.abhify.android.agent.OsCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 7.9 / 8.0 (Android): OsCore against the shared cases (backend/tests/data/os_cases.json). JVM tests (no device). */
class OsCore80Test {
    private val cases: JSONObject by lazy { var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/os_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/os_cases.json").readText()) }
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

    @Test fun voiceStopPhrasesAndRequests() {
        each("stop") { c -> assertEquals(c.getString("text"), c.getBoolean("want"), OsCore.isStop(c.getString("text"))) }
        each("request") { c -> assertEquals(c.getString("text"), c.getBoolean("want"), OsCore.looksLikeRequest(c.getString("text"))) }
        each("prompt") { c -> assertEquals(c.getString("want"), OsCore.suggestPrompt(c.getString("text"), today, strs(c.getJSONArray("allowed")))) }
    }

    @Test fun modelRepliesAreValidatedStrictly() {
        each("model") { c ->
            assertEquals(c.getString("name"), norm(c.get("want")),
                norm(OsCore.fromModel(c.getString("reply"), c.getString("text"), today, c.getString("platform"), strs(c.getJSONArray("enabled")))))
        }
        // never a memory, whatever the switches say
        assertEquals(null, OsCore.fromModel("{\"action\":\"memory.save\",\"title\":\"my pin\"}", "save my pin", today, "android", listOf("memory.save")))
    }

    @Test fun plans() {
        each("plans") { c ->
            assertEquals(c.getString("text"), norm(c.get("want")), norm(OsCore.plan(c.getString("text"), today, c.getString("platform"), strs(c.getJSONArray("enabled")))))
        }
    }

    @Test fun monthlyReview() {
        each("monthly") { c -> assertEquals(norm(c.get("want")), norm(OsCore.monthly(map(c.getJSONObject("input")), today))) }
    }

    @Test fun habitReminders() {
        each("remind_clean") { c ->
            if (c.optBoolean("error")) { var threw = false; try { OsCore.cleanRemind(c.get("value")) } catch (e: IllegalArgumentException) { threw = true }; assertTrue(c.toString(), threw) }
            else assertEquals(norm(c.opt("want")), OsCore.cleanRemind(if (c.isNull("value")) null else c.get("value")))
        }
        each("remind_due") { c ->
            assertEquals(norm(c.get("want")), norm(OsCore.dueReminders(maps(c.getJSONArray("habits")), today, c.getInt("now_min"), strs(c.getJSONArray("fired")))))
        }
        each("prune") { c -> assertEquals(norm(c.get("want")), OsCore.pruneFired(strs(c.getJSONArray("fired")), today)) }
    }

    @Test fun honestAnswers() {
        assertEquals(cases.getString("note"), OsCore.ACTION_CLAIM_NOTE)
        each("claims") { c -> assertEquals(c.getString("text"), c.getBoolean("want"), OsCore.claimsAction(c.getString("text"))) }
        each("honest") { c -> val w = c.getJSONArray("want")
            val (a, f) = OsCore.honestAnswer(c.getString("answer"), strs(c.getJSONArray("tools")))
            assertEquals(w.getString(0), a); assertEquals(w.getBoolean(1), f) }
    }
}
