package ai.abhify.android.brain

import android.content.SharedPreferences
import org.json.JSONObject

/**
 * 7.3 M1 unified consent (Personal AI Brain), Android. Same rules as backend/consent.py (Windows) and frontend/consent.js
 * (Web); backend/tests/data/consent_cases.json is shared by all three.
 *
 * - [allowsIn] denies by default: undecided (null), missing, unknown, not offered or unreadable = denied.
 * - Memories and Study also need the app-wide memory switch (7.2.1: the switch wins; per-course ticks still apply).
 * - Android is the only platform with `.online` cells. They are the 7.2.1 switches ("Share memories with online AI",
 *   "Knowledge online", "Send chat history online") plus the name sent to online AI, migrated with their current values.
 */
object ConsentPolicy {
    const val VERSION = 1
    const val PLATFORM = "android"

    val CELLS: Map<String, List<String>> = linkedMapOf(
        "assistant.memories.local" to listOf("windows", "android", "web"),
        "assistant.preferences.local" to listOf("windows", "android", "web"),
        "assistant.documents.local" to listOf("windows", "android"),
        "assistant.records.local" to listOf("windows", "android"),
        "study.memories.local" to listOf("windows", "android", "web"),
        "study.projects.local" to listOf("windows", "android"),
        "tasks.documents.local" to listOf("windows", "android"),
        "assistant.memories.online" to listOf("android"),
        "assistant.preferences.online" to listOf("android"),
        "assistant.documents.online" to listOf("android"),
        "assistant.chat_history.online" to listOf("android"),
        "providers.access.online" to listOf("windows", "android"),     // 7.3.2: "Allow online AI" (master switch)
        "voice.recognition.online" to listOf("android"),               // 7.3.2 (A4): Android's standard recognizer
        "backup.cloud.online" to listOf("android"),                    // 7.3.2: encrypted backups to Google Drive
        "search.semantic.local" to listOf("windows", "android", "web"),  // 7.3.4: local search by meaning
        "actions.propose.local" to listOf("windows", "android", "web"),  // 7.8: Abhi may propose actions (previewed, confirmed)
        "actions.suggest.local" to listOf("windows", "android", "web"),  // 8.0: the local AI may suggest one action (previewed, confirmed)
        "media.ocr.local" to listOf("windows"),                         // 9.9: Windows OCR (the phone has its own OCR prompt)
        "media.transcripts.local" to listOf("windows", "android", "web"),  // 9.9 (D7): keep transcripts you save (text and times only)
        "search.transcripts.local" to listOf("windows", "android", "web"),  // 9.9 dev.4 (D11)
        "live.info.online" to listOf("android"),                                   // 10.0 dev.4 (D10): weather and exchange rates
        "search.image_text.local" to listOf("windows"),  // 9.9 dev.4 (D11)
        "search.video_scenes.local" to listOf("windows"),  // 9.9 dev.4 (D11)
    )

    /** Plain-language text for the Privacy Center: module, title, what it allows. */
    class Label(val module: String, val title: String, val detail: String)
    val LABELS: Map<String, Label> = linkedMapOf(
        "assistant.memories.local" to Label("Assistant", "Your saved memories", "Relevant memories are added to the prompt of the AI on this phone."),
        "assistant.preferences.local" to Label("Assistant", "Your name", "The AI on this phone may address you by the name in Settings."),
        "assistant.documents.local" to Label("Assistant", "Your documents", "Your library, project documents and Knowledge may be searched when you ask about them. Files you attach or pick for a chat are always used."),
        "assistant.records.local" to Label("Assistant", "Your projects, to-dos and notes", "Project status, open to-dos and notes may be used to answer questions about your work."),
        "study.memories.local" to Label("Study", "Memories you tick for a course", "Only the goals and notes you tick in a course's Personal context are used, for that course only."),
        "study.projects.local" to Label("Study", "Projects you tick for a course", "Only the projects you tick in a course's Personal context are used, for that course only."),
        "tasks.documents.local" to Label("Tasks", "Documents you pick for a task", "An AI task reads only the document, project or text you choose for it, nothing else."),
        // 10.4.0-dev.2 (H5): since 9.0 the AI Privacy Firewall sends online AI only the current question, whatever these say
        "assistant.memories.online" to Label("Online AI", "Relevant memories", "Not sent: online AI gets only your current question (AI Privacy Firewall), whatever this says."),
        "assistant.preferences.online" to Label("Online AI", "Your name", "Not sent: online AI gets only your current question (AI Privacy Firewall), whatever this says."),
        "assistant.documents.online" to Label("Online AI", "Your documents", "Not sent: online AI gets only your current question (AI Privacy Firewall), whatever this says."),
        "assistant.chat_history.online" to Label("Online AI", "Earlier messages of the chat", "Not sent: online AI gets only your current message, so ask follow-ups as full questions (AI Privacy Firewall)."),
        "providers.access.online" to Label("Online AI", "Allow online AI", "Lets answers come from an online AI (your own key or your Abhify server). Off: everything stays on this phone."),
        "voice.recognition.online" to Label("Speech", "Online speech recognition", "When this phone can't recognise speech itself, Android's standard recognizer may send your audio to its provider (usually Google). Off: voice stops instead."),
        "search.semantic.local" to Label("Search", "Local semantic search", "Lets search find your chats and memories by meaning on this phone (memories also follow their own permission). Nothing leaves the phone. Off: nothing is indexed."),
        "actions.propose.local" to Label("Abhi actions", "Abhi may propose actions", "When your own words ask for it (for example \"add goal ...\" or \"start focus 25 min\"), Abhi shows a preview of one action for you to confirm. Each action type also has its own switch in Abhi actions; all start off. Every action can be undone. Off: nothing is ever proposed."),
        "actions.suggest.local" to Label("Abhi actions", "Abhi's AI may suggest actions", "Only for messages that start like a request (for example \"remind me to call the dentist tomorrow\") and only when no fixed phrase matched: Abhi's AI model on this device suggests one action from your switched-on action types, shown as a preview for you to confirm. The model never runs anything, never saves memories, and nothing is sent online. Needs \"Abhi may propose actions\" too. Off: only fixed phrases are used."),
        "media.transcripts.local" to Label("Audio and video", "Keep transcripts you save", "Transcripts you import or transcribe on this phone (text and times only, never the audio) stay in Transcripts and your Library, with sections, search and export. Off: a transcript is shown once and not kept; saved ones stay until you delete them."),
        "search.transcripts.local" to Label("Search", "Search my transcripts", "Lets search find lines in your transcripts on this phone, with their times. Needs \"Local semantic search\" too. Off: transcripts aren't searched (they still appear as Library documents)."),
        "live.info.online" to Label("Live information", "Weather and exchange rates", "Lets the phone ask Open-Meteo for the weather of the place you set and Frankfurter for exchange rates. Only the place or the currencies are sent, never your questions or anything personal. Off: no live information is fetched."),
        "backup.cloud.online" to Label("Backups", "Encrypted backups to Google Drive", "Lets you upload backups you start (or schedule) to your Google Drive, always encrypted with your passphrase. Off: backups stay on this phone or a folder you choose."),
    )

    /** Shown as sensitive in the permission review: anything that can leave the phone, memories and documents. */
    fun sensitive(cell: String): Boolean = cell.endsWith(".online") || cell == "assistant.memories.local" || cell == "assistant.documents.local"

    fun offered(platform: String = PLATFORM): List<String> = CELLS.filterValues { platform in it }.keys.toList()

    /** 10.5.0 (owner decision 2): switches retired because they changed nothing. Since 9.0 the AI Privacy Firewall sends an
     *  online AI only the current question, so "share memories online" had no effect. The cell stays in [CELLS] and its
     *  stored value stays readable (older backups and the shared consent cases are unchanged), but it is never shown,
     *  never written again and always counts as off. */
    val RETIRED = setOf("assistant.memories.online")
    fun shown(platform: String = PLATFORM): List<String> = offered(platform).filter { it !in RETIRED }

    fun memoryGated(cell: String): Boolean { val p = cell.split("."); return p.getOrNull(1) == "memories" || p.getOrNull(0) == "study" }

    /** Grants that reproduce the 7.2.1 behaviour of [platform]. [legacy]: the 7.2.1 switches (only the stored ones). */
    fun migrate(platform: String, existing: Boolean, legacy: Map<String, Boolean> = emptyMap()): Map<String, Boolean?> {
        val out = LinkedHashMap<String, Boolean?>()
        for (cell in offered(platform)) out[cell] = when (cell) {
            "assistant.memories.local" -> if (existing) true else null
            "assistant.memories.online" -> legacy["online_ai_memories"] ?: false
            "assistant.documents.online" -> legacy["knowledge_online"] ?: false
            "assistant.chat_history.online" -> legacy["online_history"] ?: existing
            "assistant.preferences.online" -> existing
            "providers.access.online" -> if (platform == "android") legacy["online_ai_allowed"] ?: false else (if (existing) true else null)
            "voice.recognition.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.ocr.local", "media.transcripts.local",
            "search.transcripts.local", "search.image_text.local", "search.video_scenes.local" -> null       // always an explicit yes before first use
            "live.info.online" -> if (existing) legacy["rt_enabled"] ?: true else null              // 10.0 dev.4 (D10): an existing phone keeps its setting
            "backup.cloud.online" -> if (existing) legacy["drive_connected"] ?: false else false
            else -> true
        }
        return out
    }

    /** A store from an earlier 7.3 build gains the cells it lacks (upgrade rules); existing choices are untouched. */
    fun extend(platform: String, grants: Map<String, Boolean?>, existing: Boolean, legacy: Map<String, Boolean> = emptyMap()): Map<String, Boolean?> {
        val out = LinkedHashMap(grants)
        migrate(platform, existing, legacy).forEach { (c, v) -> if (!out.containsKey(c)) out[c] = v }
        return out
    }

    fun allowsIn(grants: Map<String, Boolean?>?, cell: String, memoryOn: Boolean, platform: String = PLATFORM): Boolean {
        if (grants == null || platform !in (CELLS[cell] ?: emptyList())) return false
        if (memoryGated(cell) && !memoryOn) return false
        return grants[cell] == true
    }

    class Event(val t: Long, val action: String, val cell: String)

    fun setIn(grants: Map<String, Boolean?>, cell: String, value: Boolean, now: Long, platform: String = PLATFORM): Pair<Map<String, Boolean?>, Event> {
        require(platform in (CELLS[cell] ?: emptyList())) { "That permission isn't available on this device." }
        return (LinkedHashMap(grants).apply { put(cell, value) } as Map<String, Boolean?>) to Event(now, if (value) "grant" else "revoke", cell)
    }

    /** The grants of a stored consent, or null when unreadable (then everything is denied). */
    fun parse(text: String?): Map<String, Boolean?>? {
        if (text == null) return null
        val o = runCatching { JSONObject(text) }.getOrNull() ?: return null
        if (o.optInt("version", -1) != VERSION || !o.has("version")) return null
        val g = o.optJSONObject("grants") ?: return null
        val out = LinkedHashMap<String, Boolean?>()
        for (k in g.keys()) {
            val v = g.get(k)
            out[k] = when { v == JSONObject.NULL -> null; v is Boolean -> v; else -> return null }
        }
        return out
    }

    fun serialize(grants: Map<String, Boolean?>, now: Long): String {
        val g = JSONObject(); grants.forEach { (k, v) -> g.put(k, v ?: JSONObject.NULL) }
        return JSONObject().put("version", VERSION).put("grants", g).put("updated_at", now).toString()
    }
}

/**
 * This phone's consent (SharedPreferences key "consent_v1", included in backups). Read on every request: a revoke applies to
 * the next answer. The legacy 7.2.1 switches are written too, so reinstalling 7.2.1 keeps the same choices.
 */
class ConsentStore(private val prefs: SharedPreferences, private val memoryOn: () -> Boolean, private val now: () -> Long = System::currentTimeMillis) {
    companion object {
        const val KEY = "consent_v1"
        const val AUDIT_KEY = "consent_audit_v1"
        /** 7.2.1 preference that mirrors each online cell (kept in sync for rollback). */
        val LEGACY = mapOf("assistant.memories.online" to "online_ai_memories", "assistant.documents.online" to "knowledge_online",
            "assistant.chat_history.online" to "online_history", "providers.access.online" to "online_ai_allowed",
            "live.info.online" to "rt_enabled")   // 10.0 dev.4: the switch and the live-information setting stay the same
        /** Read for migration only (Drive connection state is not a consent and is never written from here). */
        val LEGACY_READ_ONLY = listOf("drive_connected")
    }

    /** First 7.3 start: an existing install keeps its 7.2.1 behaviour; a new one is asked once about memories. */
    private fun legacy(): Map<String, Boolean> = (LEGACY.values + LEGACY_READ_ONLY).filter { prefs.contains(it) }.associateWith { prefs.getBoolean(it, false) }

    fun ensureInitialized(existing: Boolean): String {
        if (prefs.contains(KEY)) {
            val g = load() ?: return "unavailable"
            val more = ConsentPolicy.extend(ConsentPolicy.PLATFORM, g, true, legacy())      // 7.3.2: cells added in this version
            if (more.size == g.size) return "kept"
            write(more); audit(ConsentPolicy.Event(now(), "extend", (more.keys - g.keys).sorted().joinToString(",")))
            return "extended"
        }
        val legacy = legacy()
        write(ConsentPolicy.migrate(ConsentPolicy.PLATFORM, existing, legacy))
        audit(ConsentPolicy.Event(now(), "migrate", if (existing) "existing" else "new"))
        return "created"
    }

    /** Current grants, or null when unreadable. Missing (init didn't run) = the 7.2.1 behaviour of an existing install. */
    fun load(): Map<String, Boolean?>? {
        if (!prefs.contains(KEY)) return ConsentPolicy.migrate(ConsentPolicy.PLATFORM, true, legacy())
        return ConsentPolicy.parse(prefs.getString(KEY, null))
    }

    fun ok(): Boolean = load() != null

    fun allows(cell: String): Boolean = ConsentPolicy.allowsIn(load(), cell, memoryOn())

    fun undecided(): List<String> = load()?.let { g -> ConsentPolicy.offered().filter { g[it] == null } } ?: emptyList()

    fun set(cell: String, value: Boolean) {
        val g = load() ?: throw IllegalStateException("Your privacy settings couldn't be read. Use Reset to start again from safe defaults.")
        val (next, ev) = ConsentPolicy.setIn(g, cell, value, now())
        write(next)
        LEGACY[cell]?.let { prefs.edit().putBoolean(it, value).apply() }
        audit(ev)
    }

    fun reset() { write(ConsentPolicy.migrate(ConsentPolicy.PLATFORM, false)); audit(ConsentPolicy.Event(now(), "reset", "*")) }

    /** Restore from a backup (BR-019): on-phone choices come back as saved; an online permission can only stay as it is or
     *  be turned off, never on (a restore must never start sending anything online). Unreadable backups change nothing. */
    fun restoreFrom(text: String?): Boolean {
        val saved = ConsentPolicy.parse(text) ?: return false
        val current = load() ?: ConsentPolicy.migrate(ConsentPolicy.PLATFORM, false)
        val merged = LinkedHashMap<String, Boolean?>()
        for (cell in ConsentPolicy.offered()) merged[cell] =
            if (cell.endsWith(".online")) (current[cell] == true && saved[cell] == true) else (if (saved.containsKey(cell)) saved[cell] else current[cell])
        write(merged)
        LEGACY.forEach { (cell, key) -> prefs.edit().putBoolean(key, merged[cell] == true).apply() }
        audit(ConsentPolicy.Event(now(), "restore", "*"))
        return true
    }

    /** Who set each cell's current value and when (same rules as consent.py / consent.js). */
    fun provenance(): Map<String, Pair<String, Long?>> {
        var out = HashMap<String, Pair<String, Long?>>()
        for (e in auditLog()) when (e.action) {
            "grant", "revoke" -> out[e.cell] = "you" to e.t
            "migrate" -> { val by = if (e.cell == "new") "new install default" else "kept from the previous version"; out = HashMap(ConsentPolicy.offered().associateWith { by to e.t }) }
            "reset" -> out = HashMap(ConsentPolicy.offered().associateWith { "reset to safe defaults" to e.t })
            "extend" -> e.cell.split(",").filter { it.isNotBlank() }.forEach { out[it] = "added in this version" to e.t }
        }
        return out
    }

    /** Grants and revokes of the last 30 days, newest first. */
    fun recentChanges(days: Int = 30): List<ConsentPolicy.Event> =
        auditLog().filter { (it.action == "grant" || it.action == "revoke") && it.t >= now() - days * 86_400_000L }.takeLast(10).reversed()

    fun auditLog(): List<ConsentPolicy.Event> = runCatching {
        val a = org.json.JSONArray(prefs.getString(AUDIT_KEY, "[]"))
        (0 until a.length()).map { a.getJSONObject(it).let { o -> ConsentPolicy.Event(o.getLong("t"), o.getString("action"), o.getString("cell")) } }
    }.getOrDefault(emptyList())

    private fun write(grants: Map<String, Boolean?>) { prefs.edit().putString(KEY, ConsentPolicy.serialize(grants, now())).apply() }

    private fun audit(e: ConsentPolicy.Event) {
        runCatching {
            val a = org.json.JSONArray(prefs.getString(AUDIT_KEY, "[]"))
            a.put(org.json.JSONObject().put("t", e.t).put("action", e.action).put("cell", e.cell))
            val keep = org.json.JSONArray(); val from = maxOf(0, a.length() - 200)
            for (i in from until a.length()) keep.put(a.get(i))
            prefs.edit().putString(AUDIT_KEY, keep.toString()).apply()
        }
    }
}
