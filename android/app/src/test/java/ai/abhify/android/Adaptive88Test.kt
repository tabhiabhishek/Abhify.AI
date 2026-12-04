package ai.abhify.android

import ai.abhify.android.ai.SpeedStats
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 8.8: Android SpeedStats.update against backend/tests/data/adaptive_cases.json "speed" (the Python reference's output). */
class Adaptive88Test {
    private val cases by lazy {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/adaptive_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/adaptive_cases.json").readText())
    }
    private fun norm(v: Any?): Any? = when (v) {
        null, JSONObject.NULL -> null
        is JSONObject -> v.keys().asSequence().associateWith { norm(v.get(it)) }
        is JSONArray -> (0 until v.length()).map { norm(v.get(it)) }
        is Map<*, *> -> v.entries.associate { it.key.toString() to norm(it.value) }
        is Number -> v.toDouble()
        else -> v
    }
    @Suppress("UNCHECKED_CAST")
    @Test fun speedMatchesReference() {
        val a = cases.getJSONArray("speed")
        for (i in 0 until a.length()) {
            val c = a.getJSONObject(i)
            val entry = norm(c.opt("entry")) as Map<String, Any?>?
            val tps = if (c.isNull("tps")) null else c.getDouble("tps")
            val first = if (c.isNull("first_s")) null else c.getDouble("first_s")
            assertEquals("case $i", norm(c.get("want")), norm(SpeedStats.update(entry, tps, first)))
        }
    }

    /** 8.8 living aurora: the same parts of the day as the Web/Windows app (app.js setDaypart). */
    @Test fun dayParts() {
        val want = mapOf(0 to 3, 4 to 3, 5 to 0, 7 to 0, 8 to 1, 16 to 1, 17 to 2, 19 to 2, 20 to 3, 23 to 3)
        want.forEach { (h, p) -> assertEquals("hour $h", p, ai.abhify.android.ui.dayPart(h)) }
    }
}
