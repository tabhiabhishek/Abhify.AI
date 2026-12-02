package ai.abhify.android.workspace

import ai.abhify.android.hub.HubCore
import ai.abhify.android.hub.HubStore
import org.json.JSONObject
import java.io.File
import java.util.TimeZone
import java.util.UUID

/**
 * 7.7 on this phone: research notebooks (filesDir/notebooks.json, in the app-files part of backups). A notebook holds a
 * question, sources pinned from your own material, your notes and a brief the on-device model drafts from the pinned
 * sources only (rules and the citation check in [ResearchCore], shared with Windows and the Web app). No database change.
 * An unreadable file is kept aside, never overwritten.
 */
class ResearchStore(private val dir: File, private val now: () -> Long = System::currentTimeMillis,
                    private val offsetMin: () -> Int = { TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60_000 }) {
    private val file get() = File(dir, "notebooks.json")
    private fun id() = "n-" + UUID.randomUUID().toString().replace("-", "").take(10)
    fun todayDay(): Long = HubCore.today(now(), offsetMin())

    @Suppress("UNCHECKED_CAST")
    @Synchronized fun notebooks(): List<Map<String, Any?>> {
        val f = file; if (!f.isFile) return emptyList()
        val o = runCatching { JSONObject(f.readText()) }.getOrElse { f.renameTo(File(dir, "notebooks.corrupt-${now()}.json")); return emptyList() }
        return (HubStore.fromJson(o.optJSONArray("notebooks")) as? List<Map<String, Any?>>).orEmpty()
    }
    private fun write(list: List<Map<String, Any?>>) {
        val t = File(dir, "notebooks.json.tmp"); t.writeText(JSONObject().put("schema", 1).put("notebooks", HubStore.toJson(list)).toString())
        if (!t.renameTo(file)) { file.delete(); t.renameTo(file) }
    }

    /** The notebook with each pin numbered (S1..) and its freshness in words. */
    @Suppress("UNCHECKED_CAST")
    fun view(nb: Map<String, Any?>): Map<String, Any?> { val t = todayDay()
        return nb + ("pins" to (nb["pins"] as? List<Map<String, Any?>>).orEmpty().mapIndexed { i, p -> p + mapOf("n" to i + 1, "freshness" to ResearchCore.freshness((p["day"] as? Number)?.toLong(), t)) }) }

    fun get(nbId: String): Map<String, Any?> = view(notebooks().firstOrNull { it["id"] == nbId } ?: throw IllegalArgumentException("Notebook not found"))

    @Synchronized fun save(body: Map<String, Any?>, nbId: String? = null): Map<String, Any?> {
        val list = notebooks(); val keep = body.filterKeys { it in setOf("title", "question", "notes") }
        val nb = if (nbId != null) {
            val old = list.firstOrNull { it["id"] == nbId } ?: throw IllegalArgumentException("Notebook not found")
            ResearchCore.validateNotebook(old + keep + ("updated_at" to now())).also { n -> write(list.map { if (it["id"] == nbId) n else it }) }
        } else {
            require(list.size < ResearchCore.MAX_NOTEBOOKS) { "You can keep up to ${ResearchCore.MAX_NOTEBOOKS} notebooks." }
            ResearchCore.validateNotebook(mapOf("pins" to emptyList<Any>(), "brief" to null) + keep + mapOf("id" to id(), "created_at" to now(), "updated_at" to now()))
                .also { write(list + listOf(it)) }
        }
        return view(nb)
    }

    @Synchronized fun delete(nbId: String): Boolean { val list = notebooks(); val kept = list.filter { it["id"] != nbId }; if (kept.size == list.size) return false; write(kept); return true }

    @Suppress("UNCHECKED_CAST")
    @Synchronized private fun update(nbId: String, f: (MutableMap<String, Any?>) -> Unit): Map<String, Any?> {
        val list = notebooks(); val old = list.firstOrNull { it["id"] == nbId } ?: throw IllegalArgumentException("Notebook not found")
        val nb = old.toMutableMap(); f(nb); nb["updated_at"] = now()
        write(list.map { if (it["id"] == nbId) nb else it }); return view(nb)
    }

    @Suppress("UNCHECKED_CAST")
    fun pin(nbId: String, source: Map<String, Any?>) = update(nbId) { it["pins"] = ResearchCore.addPin((it["pins"] as? List<Map<String, Any?>>).orEmpty(), source)["pins"] }

    @Suppress("UNCHECKED_CAST")
    fun unpin(nbId: String, index: Int) = update(nbId) { nb ->
        val pins = (nb["pins"] as? List<Map<String, Any?>>).orEmpty()
        require(index in pins.indices) { "No such source." }
        nb["pins"] = pins.filterIndexed { i, _ -> i != index }
        (nb["brief"] as? Map<String, Any?>)?.let { nb["brief"] = it + ("stale" to true) }        // numbering changed: kept but marked stale
    }

    /** Stores a drafted brief with its citation check (the text comes from the on-device model). */
    @Suppress("UNCHECKED_CAST")
    fun setBrief(nbId: String, text: String) = update(nbId) { nb ->
        val n = (nb["pins"] as? List<*>).orEmpty().size
        nb["brief"] = mapOf("text" to text.take(6000), "at" to now(), "check" to ResearchCore.check(text, n), "stale" to false, "sources" to n)
    }
}
