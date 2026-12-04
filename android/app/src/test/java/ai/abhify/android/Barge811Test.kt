package ai.abhify.android

import ai.abhify.android.voice.BargeIn
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 8.11: Android's barge-in detector matches the reference cases shared with the Web app (barge_cases.json). */
class Barge811Test {
    @Test fun matchesTheSharedCases() {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/barge_cases.json").isFile) d = d.parentFile
        val root = JSONObject(File(d!!, "backend/tests/data/barge_cases.json").readText())
        val p = root.getJSONObject("params")
        assertEquals(p.getDouble("min_level"), BargeIn.MIN_LEVEL, 0.0); assertEquals(p.getDouble("factor"), BargeIn.FACTOR, 0.0)
        assertEquals(p.getDouble("min_ms"), BargeIn.MIN_MS, 0.0); assertEquals(p.getDouble("calib_ms"), BargeIn.CALIB_MS, 0.0)
        assertEquals(p.getDouble("gap_ms"), BargeIn.GAP_MS, 0.0); assertEquals(p.getDouble("floor_cap"), BargeIn.FLOOR_CAP, 0.0)
        val step = p.getInt("step_ms")
        val cases = root.getJSONArray("cases")
        assertEquals(8, cases.length())
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i); val lv = c.getJSONArray("levels"); val ex = c.getJSONArray("expect")
            val b = BargeIn()
            val got = (0 until lv.length()).map { b.feed(lv.getDouble(it), (it * step).toDouble()).name.lowercase() }
            assertEquals(c.getString("name"), (0 until ex.length()).map { ex.getString(it) }, got)
        }
    }

    @Test fun rmsOfSamples() {
        assertEquals(0.0, BargeIn.rms(ShortArray(4), 4), 1e-9)
        assertEquals(0.5, BargeIn.rms(shortArrayOf(16384, -16384), 2), 1e-9)
        assertEquals(0.0, BargeIn.rms(ShortArray(0), 0), 1e-9)
    }
}
