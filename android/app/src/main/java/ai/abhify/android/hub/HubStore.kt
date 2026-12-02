package ai.abhify.android.hub

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.TimeZone
import java.util.UUID

/**
 * 7.5 on this phone: goals (filesDir/goals.json) and habits (filesDir/habits.json). JSON files like the 7.4 calendar and
 * focus files (no database change); both are in the app-files part of backups. An unreadable file is kept aside, never
 * overwritten. Rules (progress, streaks, the check-in window) live in [HubCore], shared with Windows and the Web app.
 */
class HubStore(private val dir: File, private val now: () -> Long = System::currentTimeMillis,
               private val offsetMin: () -> Int = { TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60_000 }) {
    companion object {
        const val MAX_GOALS = 200
        const val MAX_HABITS = 100
        val LINK_KINDS = setOf("study_course", "project_todo", "text")

        fun toJson(v: Any?): Any = when (v) {
            null -> JSONObject.NULL
            is Map<*, *> -> JSONObject().apply { v.forEach { (k, x) -> put(k.toString(), toJson(x)) } }
            is List<*> -> JSONArray().apply { v.forEach { put(toJson(it)) } }
            else -> v
        }
        fun fromJson(v: Any?): Any? = when (v) {
            null, JSONObject.NULL -> null
            is JSONObject -> v.keys().asSequence().associateWith { fromJson(v.get(it)) }
            is JSONArray -> (0 until v.length()).map { fromJson(v.get(it)) }
            else -> v
        }
    }

    fun todayDay(): Long = HubCore.today(now(), offsetMin())
    private fun id(p: String) = p + UUID.randomUUID().toString().replace("-", "").take(10)
    private fun file(n: String) = File(dir, n)

    @Suppress("UNCHECKED_CAST")
    private fun read(n: String, key: String): List<Map<String, Any?>> {
        val f = file(n); if (!f.isFile) return emptyList()
        val o = runCatching { JSONObject(f.readText()) }.getOrElse { f.renameTo(File(dir, n.removeSuffix(".json") + ".corrupt-${now()}.json")); return emptyList() }
        return (fromJson(o.optJSONArray(key) ?: JSONArray()) as List<Map<String, Any?>>)
    }
    private fun write(n: String, key: String, list: List<Map<String, Any?>>) {
        val t = File(dir, "$n.tmp"); t.writeText(JSONObject().put("schema", 1).put(key, toJson(list)).toString())
        if (!t.renameTo(file(n))) { file(n).delete(); t.renameTo(file(n)) }
    }

    // ---------------------------------------------------------------- goals
    @Synchronized fun goals(): List<Map<String, Any?>> = read("goals.json", "goals")

    @Synchronized fun saveGoal(body: Map<String, Any?>, gid: String? = null): Map<String, Any?> {
        val list = goals(); val old = gid?.let { k -> list.firstOrNull { it["id"] == k } }
        require(gid == null || old != null) { "Goal not found" }
        require(old != null || list.size < MAX_GOALS) { "Up to $MAX_GOALS goals." }
        val g = (old ?: mapOf("id" to id("g-"), "created_at" to now(), "status" to "active", "milestones" to emptyList<Any>(), "links" to emptyList<Any>(), "progress" to 0)).toMutableMap()
        for (k in listOf("title", "why", "target_date", "status", "progress")) if (body[k] != null) g[k] = body[k]
        if (body.containsKey("target_date") && (body["target_date"] as? String).isNullOrEmpty()) g["target_date"] = null
        (body["milestones"] as? List<*>)?.let { ms -> g["milestones"] = ms.filterIsInstance<Map<*, *>>().take(50).mapNotNull { m ->
            val t = (m["title"] as? String).orEmpty().trim().take(120); if (t.isEmpty()) null
            else mapOf("id" to ((m["id"] as? String) ?: id("m-")).take(20), "title" to t, "done" to (m["done"] == true)) } }
        (body["links"] as? List<*>)?.let { ls -> g["links"] = ls.filterIsInstance<Map<*, *>>().take(10).map { l ->
            val kind = l["kind"] as? String; require(kind in LINK_KINDS) { "Unknown link type." }
            mapOf("kind" to kind, "ref" to (l["ref"]?.toString() ?: "").take(80), "label" to (l["label"] as? String).orEmpty().trim().take(160)) } }
        g["progress"] = ((g["progress"] as? Number)?.toInt() ?: 0).coerceIn(0, 100)
        val v = HubCore.validateGoal(g) + ("updated_at" to now())
        write("goals.json", "goals", if (old != null) list.map { if (it["id"] == v["id"]) v else it } else list + v)
        return v
    }

    @Synchronized fun deleteGoal(gid: String): Boolean {
        val list = goals(); val kept = list.filter { it["id"] != gid }
        if (kept.size == list.size) return false
        write("goals.json", "goals", kept); return true
    }

    // ---------------------------------------------------------------- habits
    @Synchronized fun habits(): List<Map<String, Any?>> = read("habits.json", "habits")

    @Synchronized fun saveHabit(body: Map<String, Any?>, hid: String? = null): Map<String, Any?> {
        val list = habits(); val old = hid?.let { k -> list.firstOrNull { it["id"] == k } }
        require(hid == null || old != null) { "Habit not found" }
        require(old != null || list.size < MAX_HABITS) { "Up to $MAX_HABITS habits." }
        val h = (old ?: mapOf("id" to id("h-"), "created" to HubCore.isoOf(todayDay()), "created_at" to now(), "checkins" to emptyList<String>(), "archived" to false)).toMutableMap()
        for (k in listOf("title", "schedule", "archived")) if (body[k] != null) h[k] = body[k]
        h["archived"] = h["archived"] == true
        if (body.containsKey("remind")) h["remind"] = ai.abhify.android.agent.OsCore.cleanRemind(body["remind"])   // 8.0: "HH:MM" or null (clears it)
        val v = HubCore.validateHabit(h) + ("updated_at" to now())
        write("habits.json", "habits", if (old != null) list.map { if (it["id"] == v["id"]) v else it } else list + v)
        return v
    }

    /** Checks or unchecks [day] (default today). Only today and the last 7 days can change. */
    @Synchronized fun check(hid: String, day: String? = null): Map<String, Any?> {
        val list = habits(); val h = list.firstOrNull { it["id"] == hid } ?: throw IllegalArgumentException("Habit not found")
        val t = todayDay()
        val ins = HubCore.toggle((h["checkins"] as? List<*>).orEmpty().filterIsInstance<String>(), day ?: HubCore.isoOf(t), t).takeLast(3660)
        val v = h + mapOf("checkins" to ins, "updated_at" to now())
        write("habits.json", "habits", list.map { if (it["id"] == hid) v else it })
        return v
    }

    @Synchronized fun deleteHabit(hid: String): Boolean {
        val list = habits(); val kept = list.filter { it["id"] != hid }
        if (kept.size == list.size) return false
        write("habits.json", "habits", kept); return true
    }

    /** Creates a goal from a saved memory (the memory itself is not changed). */
    fun goalFromMemory(memoryId: Long, content: String): Map<String, Any?> {
        val text = content.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
        return saveGoal(mapOf("title" to text.take(120), "why" to "From a saved memory", "links" to listOf(mapOf("kind" to "text", "ref" to "memory:$memoryId", "label" to text.take(160)))))
    }
}
