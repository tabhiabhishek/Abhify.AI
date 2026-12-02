package ai.abhify.android.workspace

import ai.abhify.android.docs.Embedder
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.Base64
import kotlin.math.sqrt

/**
 * 7.3.4 local semantic search on this phone (additive; the keyword UnifiedSearch is unchanged).
 *
 * A small vector file (filesDir/semantic_index.json) over the user's chats, memories and project notes, embedded with the phone's
 * existing embedding model (the one Knowledge uses). Nothing leaves the phone. [sync] re-embeds only changed items and removes
 * deleted or no-longer-permitted ones, so a deleted item can never come back in results. An unreadable file is rebuilt (it is
 * derived data, never the user's data). Without an installed embedding model there is no semantic section (keyword search stays).
 */
class PersonalSemantic(private val file: File) {
    /** Something that may be indexed now (already filtered by the caller's permissions). */
    data class Item(val id: String, val kind: String, val ref: Long?, val title: String, val text: String)
    data class Hit(val id: String, val kind: String, val ref: Long?, val title: String, val preview: String, val score: Double)

    private class Entry(val kind: String, val ref: Long?, val title: String, val hash: String, val model: String, val vector: FloatArray)

    private fun hash(model: String, text: String): String =
        MessageDigest.getInstance("SHA-256").digest((model + "\n" + text).toByteArray()).take(8).joinToString("") { "%02x".format(it) }

    private fun load(): MutableMap<String, Entry> = runCatching {
        val o = JSONObject(file.readText())
        val out = LinkedHashMap<String, Entry>()
        for (k in o.keys()) { val e = o.getJSONObject(k)
            val bytes = Base64.getDecoder().decode(e.getString("v"))
            val bb = java.nio.ByteBuffer.wrap(bytes).order(java.nio.ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
            val v = FloatArray(bb.remaining()).also { bb.get(it) }
            out[k] = Entry(e.getString("kind"), if (e.isNull("ref")) null else e.getLong("ref"), e.getString("title"), e.getString("hash"), e.getString("model"), v) }
        out
    }.getOrElse { if (file.exists()) runCatching { file.delete() }; LinkedHashMap() }    // damaged or missing: rebuilt from the sources

    private fun save(m: Map<String, Entry>) {
        val o = JSONObject()
        m.forEach { (k, e) ->
            val bb = java.nio.ByteBuffer.allocate(e.vector.size * 4).order(java.nio.ByteOrder.LITTLE_ENDIAN); e.vector.forEach { bb.putFloat(it) }
            o.put(k, JSONObject().put("kind", e.kind).put("ref", e.ref ?: JSONObject.NULL).put("title", e.title).put("hash", e.hash).put("model", e.model)
                .put("v", Base64.getEncoder().encodeToString(bb.array()))) }
        val tmp = File(file.parentFile, file.name + ".tmp"); tmp.writeText(o.toString()); tmp.renameTo(file).also { if (!it) { file.delete(); tmp.renameTo(file) } }
    }

    /** Re-embed changed items, drop missing ones. Returns (indexed, added, removed). */
    @Synchronized fun sync(items: List<Item>, embedder: Embedder): Triple<Int, Int, Int> {
        val model = "${embedder.id}#${embedder.version}"
        val idx = load()
        val want = items.associateBy { it.id }
        val removed = idx.keys.filter { it !in want }.onEach { idx.remove(it) }.size
        val todo = items.filter { idx[it.id]?.hash != hash(model, it.text) }
        todo.chunked(16).forEach { batch ->
            val vs = embedder.embed(batch.map { it.text.take(800) }, query = false)
            batch.zip(vs).forEach { (it, v) -> idx[it.id] = Entry(it.kind, it.ref, it.title.take(160), hash(model, it.text), model, v) }
        }
        save(idx)
        return Triple(idx.size, todo.size, removed)
    }

    @Synchronized fun remove(id: String) { val idx = load(); if (idx.remove(id) != null) save(idx) }

    /** Cosine top-k over the index; only ids present in [items] (deleted or no longer permitted items are never returned). */
    @Synchronized fun search(query: String, items: List<Item>, embedder: Embedder, k: Int = 8, minScore: Double = 0.25): List<Hit> {
        if (query.trim().length < 2) return emptyList()
        val idx = load(); val byId = items.associateBy { it.id }
        val q = embedder.embed(listOf(query.trim()), query = true).first()
        return idx.entries.filter { it.key in byId }.map { (id, e) -> id to cosine(q, e.vector) }.filter { it.second >= minScore }
            .sortedByDescending { it.second }.take(k).map { (id, s) -> val it = byId.getValue(id)
                Hit(id, it.kind, it.ref, it.title, preview(it.text, query), Math.round(s * 1000) / 1000.0) }
    }

    companion object {
        fun cosine(a: FloatArray, b: FloatArray): Double {
            if (a.size != b.size || a.isEmpty()) return 0.0
            var d = 0.0; var na = 0.0; var nb = 0.0
            for (i in a.indices) { d += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i] }
            return if (na == 0.0 || nb == 0.0) 0.0 else d / (sqrt(na) * sqrt(nb))
        }
        fun preview(text: String, query: String, n: Int = 180): String {
            val w = query.lowercase().split(Regex("\\s+")).firstOrNull { it.length >= 2 && text.lowercase().contains(it) }
            val at = w?.let { maxOf(0, text.lowercase().indexOf(it) - 50) } ?: 0
            return (if (at > 0) "…" else "") + text.substring(at, minOf(text.length, at + n)).replace(Regex("\\s+"), " ") + (if (text.length > at + n) "…" else "")
        }
    }
}
