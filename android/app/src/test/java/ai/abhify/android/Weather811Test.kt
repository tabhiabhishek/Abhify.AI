package ai.abhify.android

import ai.abhify.android.intel.WeatherCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import java.io.File

/** 8.11: weather answers written by the app (WeatherCore) match the Python reference (weather_cases.json). */
class Weather811Test {
    private fun norm(v: Any?): Any? = when (v) {
        null, JSONObject.NULL -> null
        is JSONObject -> v.keys().asSequence().associateWith { norm(v.get(it)) }
        is JSONArray -> (0 until v.length()).map { norm(v.get(it)) }
        else -> v
    }
    @Suppress("UNCHECKED_CAST")
    @Test fun matchesReference() {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/weather_cases.json").isFile) d = d.parentFile
        val cases = JSONObject(File(d!!, "backend/tests/data/weather_cases.json").readText()).getJSONArray("cases")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            val got = WeatherCore.reply(c.getString("q"), norm(c.getJSONObject("data")) as Map<String, Any?>)
            assertEquals(c.getString("q"), c.getString("want"), got)
            assertFalse(got.contains("http"))
        }
    }
}
