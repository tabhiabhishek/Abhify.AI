package ai.abhify.android

import ai.abhify.android.chat.ModelSwitchIntent
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.io.File

/** 8.11: Android's switching commands match the Windows rule (backend/tests/data/switch_cases.json). */
class Switch811Test {
    @Test fun matchesReference() {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/switch_cases.json").isFile) d = d.parentFile
        val cases = JSONObject(File(d!!, "backend/tests/data/switch_cases.json").readText()).getJSONArray("cases")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i); val q = c.getString("q")
            val got = ModelSwitchIntent.parseRoute(q)
            if (c.isNull("want")) { assertNull(q, got); continue }
            val w = c.getJSONObject("want")
            assertEquals(q, ModelSwitchIntent.Route(w.getString("target"), w.getString("value"), w.getString("scope"), w.getString("rest")), got)
        }
    }
    @Test fun phoneWordsMeanTheLocalModel() {
        assertEquals("local", ModelSwitchIntent.parseRoute("switch to this phone")?.target)
        assertEquals("local", ModelSwitchIntent.parseRoute("back to the phone model")?.target)
    }
}
