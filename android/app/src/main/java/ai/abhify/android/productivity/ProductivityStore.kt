package ai.abhify.android.productivity

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

/**
 * 7.4 on this phone: imported calendar events (filesDir/calendar.json) and Focus Mode (filesDir/focus.json). JSON files like the
 * AI tasks (no database change); both are in the app-files part of backups. An unreadable file is kept aside, never overwritten.
 */
class ProductivityStore(private val dir: File, private val now: () -> Long = System::currentTimeMillis) {
    companion object {
        /** Timed events by their UTC start; all-day (and floating) events by midnight UTC of their date (same as the backend). */
        fun sortKey(e: Map<String, Any?>): Long = (e["start_utc"] as? Number)?.toLong()
            ?: runCatching { java.time.LocalDate.parse((e["start"] as String).take(10)).toEpochDay() * 86_400_000L }.getOrDefault(0L)
    }
    private fun file(n: String) = File(dir, n)
    private fun read(n: String): JSONObject? {
        val f = file(n); if (!f.isFile) return null
        return runCatching { JSONObject(f.readText()) }.getOrElse { f.renameTo(File(dir, n.removeSuffix(".json") + ".corrupt-${now()}.json")); null }
    }
    private fun write(n: String, o: JSONObject) { val t = File(dir, "$n.tmp"); t.writeText(o.toString()); if (!t.renameTo(file(n))) { file(n).delete(); t.renameTo(file(n)) } }

    // ---------------------------------------------------------------- calendar
    private fun toJson(v: Any?): Any = when (v) { null -> JSONObject.NULL; is Map<*, *> -> JSONObject().apply { v.forEach { (k, x) -> put(k.toString(), toJson(x)) } }; else -> v }
    private fun fromJson(o: JSONObject): Map<String, Any?> = o.keys().asSequence().associateWith { k -> o.get(k).let { if (it == JSONObject.NULL) null else it } }

    @Synchronized fun events(): List<Map<String, Any?>> = read("calendar.json")?.optJSONArray("events")?.let { a -> (0 until a.length()).map { fromJson(a.getJSONObject(it)) } } ?: emptyList()

    /** Preview: the file's events with a duplicate flag (against imported ones and earlier ones in the same file). Nothing is saved. */
    fun preview(text: String): Pair<IcsCore.Result, List<Boolean>> {
        val r = IcsCore.parse(text); val have = events().map { it["key"] }.toMutableSet()
        return r to r.events.map { e -> val dup = e["key"] in have; have += e["key"]; dup }
    }

    /** Imports only the chosen events (re-parsed here); duplicates skipped. Returns (added, skipped). */
    @Synchronized fun import(text: String, keys: Set<String>, source: String): Pair<Int, Int> {
        val r = IcsCore.parse(text); val list = events().toMutableList(); val have = list.map { it["key"] }.toMutableSet()
        var added = 0; var skipped = 0
        for (e in r.events) { if (e["key"] !in keys) continue
            if (e["key"] in have) { skipped++; continue }
            list += e + mapOf("id" to "e-" + UUID.randomUUID().toString().take(10), "source" to source.take(120), "imported_at" to now()); have += e["key"]; added++ }
        saveEvents(list); return added to skipped
    }
    private fun saveEvents(list: List<Map<String, Any?>>) = write("calendar.json", JSONObject().put("schema", 1).put("events", JSONArray().apply { list.forEach { put(toJson(it)) } }))

    @Synchronized fun editEvent(id: String, title: String, location: String, description: String): Boolean {
        val list = events().toMutableList(); val i = list.indexOfFirst { it["id"] == id }; if (i < 0) return false
        list[i] = list[i] + mapOf("title" to title.take(300).ifBlank { "(no title)" }, "location" to location.take(300), "description" to description.take(5000), "edited_at" to now())
        saveEvents(list); return true
    }
    @Synchronized fun deleteEvent(id: String): Boolean { val list = events(); val kept = list.filter { it["id"] != id }; if (kept.size == list.size) return false; saveEvents(kept); return true }

    // ---------------------------------------------------------------- focus
    data class FocusData(val current: FocusCore.Session?, val history: List<FocusCore.Session>, val settings: Map<String, Int>)

    private fun sJson(s: FocusCore.Session) = JSONObject().put("id", s.id).put("kind", s.kind).put("label", s.label)
        .put("task", s.task?.let { JSONObject().put("type", it.type).put("ref", it.ref ?: JSONObject.NULL).put("title", it.title) } ?: JSONObject.NULL)
        .put("planned_ms", s.plannedMs).put("started_at", s.startedAt).put("paused_total_ms", s.pausedTotalMs)
        .put("paused_at", s.pausedAt ?: JSONObject.NULL).put("ended_at", s.endedAt ?: JSONObject.NULL).put("state", s.state)
    private fun sOf(o: JSONObject) = FocusCore.Session(o.getString("id"), o.getString("kind"), o.optString("label"),
        o.optJSONObject("task")?.let { FocusCore.Task(it.getString("type"), if (it.isNull("ref")) null else it.getString("ref"), it.getString("title")) },
        o.getLong("planned_ms"), o.getLong("started_at"), o.getLong("paused_total_ms"), if (o.isNull("paused_at")) null else o.getLong("paused_at"),
        if (o.isNull("ended_at")) null else o.getLong("ended_at"), o.getString("state"))

    @Synchronized fun focus(): FocusData {
        val o = read("focus.json") ?: return FocusData(null, emptyList(), FocusCore.DEFAULTS)
        val h = o.optJSONArray("history")?.let { a -> (0 until a.length()).map { sOf(a.getJSONObject(it)) } } ?: emptyList()
        val st = o.optJSONObject("settings")?.let { s -> FocusCore.DEFAULTS.mapValues { (k, d) -> s.optInt(k, d) } } ?: FocusCore.DEFAULTS
        return settle(FocusData(o.optJSONObject("current")?.let(::sOf), h, st))
    }
    private fun save(d: FocusData) = write("focus.json", JSONObject().put("schema", 1).put("current", d.current?.let(::sJson) ?: JSONObject.NULL)
        .put("history", JSONArray().apply { d.history.takeLast(2000).forEach { put(sJson(it)) } }).put("settings", JSONObject(d.settings)))

    /** A session that ran out (also while the app was closed) moves to the history at its real end time. */
    private fun settle(d: FocusData): FocusData {
        val c = d.current?.let { FocusCore.settle(it, now()) } ?: return d
        val out = if (c.state == "completed" || c.state == "cancelled") d.copy(current = null, history = d.history + c) else d.copy(current = c)
        if (out != d) save(out)
        return out
    }
    @Synchronized fun start(kind: String, minutes: Int?, label: String, task: FocusCore.Task?): FocusData {
        val d = focus(); require(d.current == null) { "A session is already running. Pause, finish or cancel it first." }
        val s = FocusCore.start(kind, minutes ?: d.settings[kind] ?: 25, now(), "f-" + UUID.randomUUID().toString().take(10), label, task)
        return d.copy(current = s).also(::save)
    }
    @Synchronized fun act(action: String): FocusData {
        val d = focus(); val c = d.current ?: throw IllegalStateException("No session is running.")
        val n = when (action) { "pause" -> FocusCore.pause(c, now()); "resume" -> FocusCore.resume(c, now()); else -> FocusCore.cancel(c, now()) }
        return settle(d.copy(current = n).also(::save))
    }
    @Synchronized fun settings(changes: Map<String, Int>): FocusData {
        val d = focus(); changes.forEach { (k, v) -> require(k in FocusCore.DEFAULTS && v in 1..(if (k == "long_every") 12 else 240)) { "Out of range." } }
        return d.copy(settings = d.settings + changes).also(::save)
    }
}
