package ai.abhify.android

import ai.abhify.android.productivity.FocusCore
import ai.abhify.android.productivity.IcsCore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 7.4 (Android): IcsCore and FocusCore against the shared cases (backend/tests/data/ics_cases.json, focus_cases.json),
 *  generated from the Python reference. JVM tests (no device). */
class ProductivityCore74Test {
    private val dataDir: File by lazy { var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/ics_cases.json").isFile) d = d.parentFile
        File(d!!, "backend/tests/data") }
    private fun norm(v: Any?): Any? = when (v) {
        null, JSONObject.NULL -> null
        is JSONObject -> v.keys().asSequence().associateWith { norm(v.get(it)) }
        is JSONArray -> (0 until v.length()).map { norm(v.get(it)) }
        is Map<*, *> -> v.entries.associate { it.key.toString() to norm(it.value) }
        is List<*> -> v.map { norm(it) }
        is Int -> v.toLong()
        is Double -> if (v == Math.floor(v)) v.toLong() else v
        is Number -> v.toLong()
        else -> v
    }

    @Test fun icsParseCases() {
        val c = JSONObject(File(dataDir, "ics_cases.json").readText()).getJSONArray("parse")
        for (i in 0 until c.length()) { val k = c.getJSONObject(i); val r = IcsCore.parse(k.getString("text"))
            assertEquals(k.getString("name"), norm(k.getJSONObject("expect")), norm(mapOf("events" to r.events, "errors" to r.errors, "name" to r.name))) }
    }

    @Test fun icsExpandCases() {
        val c = JSONObject(File(dataDir, "ics_cases.json").readText()).getJSONArray("expand")
        for (i in 0 until c.length()) { val k = c.getJSONObject(i)
            @Suppress("UNCHECKED_CAST") val ev = norm(k.getJSONObject("event")) as Map<String, Any?>
            assertEquals(k.getString("name"), norm(k.getJSONArray("expect")), IcsCore.expand(ev, 10)) }
    }

    @Test fun focusCases() {
        val c = JSONObject(File(dataDir, "focus_cases.json").readText())
        val flows = c.getJSONArray("flows")
        for (i in 0 until flows.length()) { val f = flows.getJSONObject(i); val steps = f.getJSONArray("steps"); var s: FocusCore.Session? = null; var at = 0L
            for (j in 0 until steps.length()) { val st = steps.getJSONArray(j); at = st.getLong(st.length() - 1)
                s = when (st.getString(0)) { "start" -> FocusCore.start(st.getString(1), st.getInt(2), st.getLong(3), "f-1")
                    "settle" -> FocusCore.settle(s!!, at); "pause" -> FocusCore.pause(s!!, at); "resume" -> FocusCore.resume(s!!, at); else -> FocusCore.cancel(s!!, at) } }
            val e = f.getJSONObject("expect")
            assertEquals(f.getString("name"), listOf(e.getString("state"), if (e.isNull("ended_at")) null else e.getLong("ended_at"), e.getLong("elapsed"), e.getLong("remaining")),
                listOf(s!!.state, s.endedAt, FocusCore.elapsed(s, at), FocusCore.remaining(s, at))) }
        val next = c.getJSONArray("next")
        for (i in 0 until next.length()) { val n = next.getJSONObject(i); val h = n.getJSONArray("history")
            val hist = (0 until h.length()).map { val p = h.getJSONArray(it); FocusCore.Session("x$it", p.getString(0), "", null, 1, 0, state = p.getString(1)) }
            assertEquals(n.getString("name"), n.getString("expect"), FocusCore.nextKind(hist)) }
        val st = c.getJSONObject("stats"); val hs = st.getJSONArray("history")
        val hist = (0 until hs.length()).map { val o = hs.getJSONObject(it); FocusCore.Session("s$it", o.getString("kind"), "", null, o.getLong("planned_ms"), o.getLong("started_at"),
            o.getLong("paused_total_ms"), null, o.getLong("ended_at"), o.getString("state")) }
        val r = FocusCore.stats(hist, st.getLong("now"), st.getInt("offset_min")); val e = st.getJSONObject("expect")
        assertEquals(listOf(e.getInt("today_minutes"), e.getInt("today_sessions"), e.getInt("week_minutes"), e.getInt("week_sessions"), norm(e.getJSONArray("week"))),
            listOf(r.todayMinutes, r.todaySessions, r.weekMinutes, r.weekSessions, r.week.map { it.toLong() }))
    }
}
