package ai.abhify.android.task

import ai.abhify.android.hub.HubStore
import org.json.JSONObject
import java.io.File

/**
 * 8.6 routines on this phone: an AI task you ran once, repeated on a schedule you choose (daily or chosen weekdays at a
 * time). Checked once a minute only while Abhify is open in the foreground; each due routine starts an ordinary AI task
 * (same source, settings and the phone's current AI mode, with the usual online consent). Schedule rules are shared with
 * Windows ([ai.abhify.android.agent.OsCore.dueRoutines]). Stored in routines.json beside tasks.json; no new permission.
 */
class RoutineStore(private val file: File) {
    @Suppress("UNCHECKED_CAST")
    @Synchronized fun load(): List<Map<String, Any?>> = runCatching {
        if (!file.isFile) return emptyList()
        (HubStore.fromJson(JSONObject(file.readText()).optJSONArray("routines")) as? List<Map<String, Any?>>).orEmpty().filter { it["id"] is String }
    }.getOrElse { file.renameTo(File(file.parentFile, "routines.corrupt-${System.currentTimeMillis()}.json")); emptyList() }

    @Synchronized fun save(items: List<Map<String, Any?>>) {
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.writeText(JSONObject().put("schema", 1).put("routines", HubStore.toJson(items)).toString())
        if (!tmp.renameTo(file)) { file.delete(); tmp.renameTo(file) }
    }

    companion object {
        const val MAX_RUNS = 20
        fun sourceMap(s: TaskSource): Map<String, Any?> = mapOf("type" to s.type, "id" to s.id, "label" to s.label, "categories" to s.categories, "text" to s.text)
        @Suppress("UNCHECKED_CAST")
        fun sourceOf(m: Map<String, Any?>?): TaskSource = TaskSource((m?.get("type") as? String) ?: "text", (m?.get("id") as? Number)?.toLong(),
            (m?.get("label") as? String).orEmpty(), (m?.get("categories") as? List<String>).orEmpty(), (m?.get("text") as? String).orEmpty())
        fun scheduleText(s: Map<String, Any?>?): String {
            val days = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
            @Suppress("UNCHECKED_CAST") val d = (s?.get("days") as? List<Number>).orEmpty()
            return if (s?.get("type") == "weekdays") "${d.joinToString(", ") { days[it.toInt()] }} at ${s["time"]}" else "Every day at ${s?.get("time")}"
        }
    }
}
