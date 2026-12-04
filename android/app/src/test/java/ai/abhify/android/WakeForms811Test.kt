package ai.abhify.android

import ai.abhify.android.voice.VoskWake
import ai.abhify.android.voice.WakeForms
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.11: wake names the Vosk model doesn't know get the same sound-alike spellings as on Windows (wakeforms_cases.json). */
class WakeForms811Test {
    private val cases by lazy {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/wakeforms_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/wakeforms_cases.json").readText())
    }

    @Test fun matchesTheWindowsRule() {
        val v = cases.getJSONArray("vocab"); val vocab = (0 until v.length()).map { v.getString(it) }.toSet()
        val cs = cases.getJSONArray("cases")
        for (i in 0 until cs.length()) {
            val c = cs.getJSONObject(i); val f = c.getJSONArray("forms")
            assertEquals(c.getString("phrase"), (0 until f.length()).map { f.getString(it) }, WakeForms.forms(c.getString("phrase"), vocab::contains))
        }
        val vs = cases.getJSONObject("variants")
        for (w in vs.keys()) { val a = vs.getJSONArray(w); assertEquals(w, (0 until a.length()).map { a.getString(it) }, WakeForms.variants(w)) }
    }

    @Test fun grammarUsesTheSpellingsAndDetectionMapsBack() {
        val g = JSONArray(VoskWake.grammar("Abhify", listOf("abby fi", "abby fai")))
        val list = (0 until g.length()).map { g.getString(it) }
        assertTrue("hey abby fi" in list && "hello abby fai" in list && list.last() == "[unk]" && "abhify" !in list)
        assertTrue(VoskWake.heardForm("hey abby fi", listOf("abby fi")))
        assertTrue(VoskWake.heardForm("[unk] hello abby fai", listOf("abby fi", "abby fai")))
        assertFalse(VoskWake.heardForm("hey abby", listOf("abby fi")))
        assertFalse(VoskWake.heardForm("have a baby", listOf("abby fi")))
        assertEquals(VoskWake.grammar("Nova"), VoskWake.grammar("Nova", emptyList()))                // known names: unchanged
    }
}
