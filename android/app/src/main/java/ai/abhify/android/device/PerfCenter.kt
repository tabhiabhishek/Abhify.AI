package ai.abhify.android.device

import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject

/**
 * 10.2 (P5): the phone's Performance Center history: app start-up, page drawing and the speed of each on-device answer,
 * measured on this phone. Numbers only (and a model or page name), never content; kept in the app's preferences (the
 * newest [MAX]), never sent, never synced. The Windows and Web apps keep their own (frontend/perf-core.js).
 */
object PerfCenter {
    const val KEY = "perf_history_v1"
    const val MAX = 200
    val KINDS: Map<String, String> = linkedMapOf("startup" to "App start-up", "switch" to "Page drawing", "model" to "AI answer speed")

    /** [v]: milliseconds, or tokens per second for "model". [detail]: the page or the model (no content). */
    data class Entry(val k: String, val v: Double, val t: Long, val detail: String? = null)
    data class Summary(val count: Int, val median: Double?, val last: Double?, val lastAt: Long?)

    fun valid(e: Entry): Boolean = e.k in KINDS && e.v.isFinite() && e.v >= 0 && e.t > 0

    /** Adds [e] (ignored when not a real measurement), keeping the newest [max]. */
    fun add(list: List<Entry>, e: Entry, max: Int = MAX): List<Entry> = if (!valid(e)) list else (list + e).takeLast(max)

    /** Stored text -> entries; a damaged value or an unknown kind is dropped, never shown. */
    fun parse(raw: String?): List<Entry> = runCatching {
        val a = JSONArray(raw ?: "[]")
        (0 until a.length()).mapNotNull { i ->
            val o = a.optJSONObject(i) ?: return@mapNotNull null
            Entry(o.optString("k"), o.optDouble("v", Double.NaN), o.optLong("t", 0L), o.optString("d").ifBlank { null }).takeIf(::valid)
        }.takeLast(MAX)
    }.getOrDefault(emptyList())

    fun encode(list: List<Entry>): String = JSONArray().apply {
        list.forEach { e -> put(JSONObject().put("k", e.k).put("v", e.v).put("t", e.t).apply { e.detail?.let { put("d", it) } }) }
    }.toString()

    fun median(xs: List<Double>): Double? {
        val a = xs.filter { it.isFinite() }.sorted()
        if (a.isEmpty()) return null
        val m = a.size / 2
        return if (a.size % 2 == 1) a[m] else (a[m - 1] + a[m]) / 2
    }

    fun summarize(list: List<Entry>, kind: String): Summary {
        val es = list.filter { it.k == kind }
        return Summary(es.size, median(es.map { it.v }), es.lastOrNull()?.v, es.lastOrNull()?.t)
    }

    /** "–" when unknown, "85 ms", "1.4 s". */
    fun fmtMs(ms: Double?): String = when {
        ms == null || !ms.isFinite() -> "–"
        ms < 1000 -> "${ms.toLong()} ms"
        else -> "%.1f s".format(java.util.Locale.ROOT, ms / 1000)
    }

    fun all(prefs: SharedPreferences): List<Entry> = parse(prefs.getString(KEY, null))

    @Synchronized fun record(prefs: SharedPreferences, kind: String, value: Double, detail: String? = null) {
        val e = Entry(kind, Math.round(value * 10) / 10.0, System.currentTimeMillis(), detail?.take(60))
        if (!valid(e)) return
        prefs.edit().putString(KEY, encode(add(all(prefs), e))).apply()
    }

    fun clear(prefs: SharedPreferences) = prefs.edit().remove(KEY).apply()
}
