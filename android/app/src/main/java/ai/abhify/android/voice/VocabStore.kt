package ai.abhify.android.voice

import ai.abhify.android.music.KeyValue
import org.json.JSONArray
import org.json.JSONObject

/**
 * 10.3 P1: the Personal Vocabulary list on this phone: one JSON list in the app's preferences under [KEY] (no database change).
 * Never synced and never sent anywhere: the key is not in the backup settings whitelist, not a remote preference, and the
 * app's preferences are excluded from Android's cloud backup (allowBackup=false). Every write goes through
 * [VocabCore.validate] / [VocabCore.cleanList]; at most [VocabCore.MAX_ENTRIES] entries.
 */
class VocabStore(private val kv: KeyValue) {
    companion object {
        const val KEY = "voice_vocab_v1"
        /** The store over the app's own preferences (the same file as the other settings; see the class doc for why it stays local). */
        fun of(prefs: android.content.SharedPreferences) = VocabStore(object : KeyValue {
            override fun get(key: String): String? = prefs.getString(key, null)
            override fun put(key: String, value: String?) { prefs.edit().apply { if (value == null) remove(key) else putString(key, value) }.apply() }
        })
    }

    /** The heard text corrected with this list (with the heard text kept); [alternatives]: the recognizer's other results. */
    fun correct(heard: String, alternatives: List<String> = emptyList()): VocabCore.Result {
        val list = all()
        if (list.isEmpty()) return VocabCore.Result(heard, heard, emptyList(), emptyList())
        return VocabCore.preferAlternative(VocabCore.correct(heard, list), alternatives.filter { it != heard })
    }

    fun all(): List<VocabCore.Entry> = runCatching {
        val a = JSONArray(kv.get(KEY) ?: "[]")
        VocabCore.cleanList((0 until a.length()).map { i -> a.optJSONObject(i)?.let { o ->
            mapOf("term" to o.optString("term"), "lang" to o.optString("lang"),
                "sounds_like" to (o.optJSONArray("sounds_like")?.let { s -> (0 until s.length()).map { s.optString(it) } } ?: emptyList<String>()))
        } })
    }.getOrDefault(emptyList())

    private fun write(list: List<VocabCore.Entry>) {
        val a = JSONArray()
        VocabCore.cleanList(list).forEach { e -> a.put(JSONObject().put("term", e.term).put("sounds_like", JSONArray(e.soundsLike)).put("lang", e.lang)) }
        kv.put(KEY, a.toString())
    }

    /** Adds an entry; null = saved, else why not (the user can fix it). */
    fun add(term: String, soundsLike: String, lang: String): String? {
        val (e, err) = VocabCore.validate(term, soundsLike, lang)
        if (e == null) return err
        val list = all()
        if (list.size >= VocabCore.MAX_ENTRIES) return "Your vocabulary is full (${VocabCore.MAX_ENTRIES} entries). Delete one first."
        if (list.any { same(it, e) }) return "\"${e.term}\" is already in your vocabulary."
        write(list + e); return null
    }

    /** Replaces the entry at [index]; null = saved, else why not. */
    fun update(index: Int, term: String, soundsLike: String, lang: String): String? {
        val list = all()
        if (index !in list.indices) return "That entry no longer exists."
        val (e, err) = VocabCore.validate(term, soundsLike, lang)
        if (e == null) return err
        if (list.withIndex().any { (i, x) -> i != index && same(x, e) }) return "\"${e.term}\" is already in your vocabulary."
        write(list.toMutableList().also { it[index] = e }); return null
    }

    fun remove(index: Int): Boolean {
        val list = all()
        if (index !in list.indices) return false
        write(list.filterIndexed { i, _ -> i != index }); return true
    }

    private fun same(a: VocabCore.Entry, b: VocabCore.Entry) = VocabCore.words(a.term) == VocabCore.words(b.term)
}
