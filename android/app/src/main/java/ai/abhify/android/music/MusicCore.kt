package ai.abhify.android.music

/**
 * 9.1 Personal music control (Android only). Abhify controls the user's OWN music app through Android's standard media
 * sessions; it never plays music itself. Every app must be approved one by one (Allow / Deny / Revoke); approval is bound to
 * the package and its signing certificate. Nothing here touches the network, the AI, memory or backups: music commands are
 * matched on the phone and answered by the app. This file is pure logic (no Android classes) so every rule is unit-tested
 * with simulated sessions; [AndroidMusic.kt] supplies the real media sessions.
 */
enum class MusicCmd(val label: String) { PLAY("Play"), PAUSE("Pause"), NEXT("Next"), PREVIOUS("Previous"), NOW_PLAYING("What's playing"), OPEN("Open"), SEEK("Seek"),
    /** 9.2.0-dev.5: "play <song> [on <app>]": the words go only to that music app (Android's "play from search"). */
    SEARCH("Play song") }
enum class Cap(val label: String) { PLAY("Play"), PAUSE("Pause"), NEXT("Next"), PREVIOUS("Previous"), SEEK("Seek"), METADATA("Song details") }
enum class PlayState { PLAYING, PAUSED, STOPPED, BUFFERING, ERROR, NONE }

data class Track(val title: String?, val artist: String?, val album: String?, val durationMs: Long?, val hasArt: Boolean)
data class SessionSnapshot(val pkg: String?, val label: String, val caps: Set<Cap>, val state: PlayState, val track: Track?, val positionMs: Long?)
data class AppIdentity(val pkg: String, val label: String, val certSha256: String?, val versionCode: Long)

/** One live media session of another app. */
interface MediaSessionHandle {
    fun snapshot(): SessionSnapshot
    /** Sends the command; true = handed to the app's media session (not yet a confirmation). */
    fun send(cmd: MusicCmd, seekMs: Long? = null): Boolean
}

/** What Android provides (real: AndroidMusicPlatform; tests: simulated). */
interface MusicPlatform {
    /** Android's Notification access is on for Abhify (needed only to see media sessions). */
    fun accessEnabled(): Boolean
    /** The active media sessions; empty without access. */
    fun sessions(): List<MediaSessionHandle>
    /** Package identity (label, signing certificate, version), or null when Android doesn't let Abhify see the package. */
    fun identity(pkg: String): AppIdentity?
    /** Opens the app ([pkg] null = Android's default music app). */
    fun open(pkg: String?): Boolean
    /**
     * 9.2: asks [pkg] to start playing through Android's standard "play from search" request (an empty [query] = "play some
     * music"); false when the app doesn't accept that request. Like [open], it only starts the app: nothing is read or saved.
     */
    fun playFromSearch(pkg: String, query: String): Boolean = false
    /**
     * 9.2 (owner's phone, ReVanced): the music/video apps Android already lets Abhify see (media browser apps, the named ones),
     * as (package, label). Used only to match a spoken app name; nothing is read from them.
     */
    fun installedMusicApps(): List<Pair<String, String>> = emptyList()
    /**
     * 9.3 (owner's phone: "next track" kept asking for restricted settings): a media button press (next, previous,
     * play/pause) sent the way a headset button is, to the app Android says is playing. Needs no permission and no
     * Notification access; Abhify can't see which app it reached or confirm the result. false when it couldn't be sent.
     */
    fun mediaKey(cmd: MusicCmd): Boolean = false
}

interface KeyValue { fun get(key: String): String?; fun put(key: String, value: String?) }

/** Music apps Abhify can open by name (also listed in the manifest's <queries>; no broad package visibility). */
object KnownMusicApps {
    val APPS = linkedMapOf(
        "com.spotify.music" to "Spotify",
        "com.google.android.apps.youtube.music" to "YouTube Music",
        "com.amazon.mp3" to "Amazon Music",
        "com.apple.android.music" to "Apple Music",
        "com.jio.media.jiobeats" to "JioSaavn",
        "in.krosbits.musicolet" to "Musicolet",
        "com.maxmpz.audioplayer" to "Poweramp",
        "com.google.android.youtube" to "YouTube",                                     // 9.2 (owner's phone): the YouTube app itself
    )
    private val ALIASES = mapOf("yt music" to "com.google.android.apps.youtube.music", "yt" to "com.google.android.youtube",
        "amazon" to "com.amazon.mp3", "apple" to "com.apple.android.music", "saavn" to "com.jio.media.jiobeats", "jio saavn" to "com.jio.media.jiobeats")

    /** 9.2: "YouTube" and "YouTube Music" stand in for each other when only one of them is installed. */
    val SIBLINGS = mapOf("com.google.android.youtube" to "com.google.android.apps.youtube.music",
        "com.google.android.apps.youtube.music" to "com.google.android.youtube")

    /** Lower-case words of a name or package ("app.revanced.android.youtube" -> app, revanced, android, youtube). */
    fun words(s: String): List<String> = s.lowercase().split(Regex("[^a-z0-9]+")).filter { it.isNotEmpty() }

    private val FILLER = setOf("the", "my", "app", "application", "player")
    /** 10.1.0-dev.3 (owner: "open google" opened YouTube): vendor and platform parts of a package name are not the app's name. */
    private val VENDOR = setOf("com", "org", "net", "in", "io", "co", "app", "apps", "android", "google", "mobile", "media")

    /**
     * 9.2 (owner's phone): the candidates whose label or package contain EVERY word the user said ("youtube revanced" matches
     * app.revanced.android.youtube, not com.google.android.youtube). Best first: the label said exactly, then the shortest label.
     */
    fun match(name: String, candidates: List<Pair<String, String>>): List<String> {
        val n = name.trim().lowercase()
        ALIASES[n.replace(Regex("^(?:the|my)\\s+"), "").replace(Regex("\\s+app$"), "")]?.let { a -> if (candidates.any { it.first == a }) return listOf(a) }
        val all = words(n).filter { it !in FILLER }
        val said = all.filter { it.length > 2 }.ifEmpty { all }            // "re vanced": the stray "re" is dropped
        if (said.isEmpty()) return emptyList()
        return candidates.distinctBy { it.first }.filter { (pkg, label) ->
            val have = words(label) + words(pkg).filter { it !in VENDOR }
            said.all { w -> have.any { similar(w, it) } }
        }.sortedWith(compareBy({ if (words(it.second).filter { w -> w !in FILLER } == said) 0 else 1 }, { words(it.second).size }))
            .map { it.first }
    }

    private fun pairs(w: String) = (0 until w.length - 1).map { w.substring(it, it + 2) }

    /**
     * 9.2 (owner's phone): a spoken word against a word of an app's name or package, tolerant of speech recognition
     * ("revengeance", "revance", "vance" for "revanced"): equal; a part of it (4+ letters); the same first 3 letters (both 6+);
     * or similar letter pairs (Dice ≥ 0.55, both 5+). Short words must be equal, so "yt" or "jio" never match by accident.
     */
    fun similar(spoken: String, word: String): Boolean {
        if (spoken == word) return true
        if (spoken.length >= 4 && word.contains(spoken)) return true
        if (spoken.length >= 6 && word.length >= 6 && spoken.take(3) == word.take(3)) return true
        if (spoken.length < 5 || word.length < 5) return false
        val a = pairs(spoken); val b = pairs(word).toMutableList(); val n = a.size + b.size
        var common = 0
        for (x in a) { val i = b.indexOf(x); if (i >= 0) { common++; b.removeAt(i) } }
        return 2.0 * common / n >= 0.55
    }

    /** The package for a spoken app name, or null. */
    fun byName(name: String): String? {
        val n = name.trim().lowercase().replace(Regex("^(?:the|my)\\s+"), "").replace(Regex("\\s+app$"), "").trim()
        if (n.isEmpty()) return null
        return APPS.entries.firstOrNull { it.value.lowercase() == n }?.key ?: ALIASES[n] ?: APPS.entries.firstOrNull { n in it.value.lowercase() || it.value.lowercase() in n }?.key
    }
}

/** Natural music commands (English, plus a few common Hindi/Hinglish ones). Nothing else is treated as a music command. */
object MusicIntent {
    /** [query]: only for [MusicCmd.SEARCH] (the song/artist words; handed to the music app only, never saved or logged). */
    data class Request(val cmd: MusicCmd, val app: String? = null, val query: String? = null)

    private const val APP = "(?:\\s+(?:on|in|with|from)\\s+(.{2,30}?))?"
    private const val SOME_MUSIC = "(?:\\s+(?:my|the|some|a))?\\s+(?:music|songs?|playlist|playback|something|gaana|gaane)"
    private val RULES: List<Pair<Regex, MusicCmd>> = listOf(
        // 9.2 (owner, on the phone): "open YouTube and play some music" = start music in that app
        "(?:open|launch|start|go to)\\s+(.{2,30}?)\\s+(?:and|&|then|and then)\\s+(?:play|start|put on)$SOME_MUSIC" to MusicCmd.PLAY,
        "(?:play|start|resume|continue|put on)$SOME_MUSIC$APP" to MusicCmd.PLAY,
        "(?:resume|unpause)$APP" to MusicCmd.PLAY,
        // 9.2 (owner's phone): "resume playing", "continue playing", "start playing the music"
        "(?:resume|continue|unpause|keep|start)\\s+(?:playing|the playback)(?:\\s+(?:the\\s+|my\\s+)?(?:music|song|songs))?$APP" to MusicCmd.PLAY,
        "(?:gaana|gaane|music)\\s+(?:chalao|bajao|lagao|shuru karo)" to MusicCmd.PLAY,
        "(?:pause|stop)(?:\\s+(?:my|the))?\\s+(?:music|song|playback|songs)$APP" to MusicCmd.PAUSE,
        "pause$APP" to MusicCmd.PAUSE,
        "(?:gaana|gaane|music)\\s+(?:roko|band karo|rok do)" to MusicCmd.PAUSE,
        "(?:(?:play\\s+(?:the\\s+)?)?next\\s+(?:song|track)|skip(?:\\s+(?:this|the))?(?:\\s+(?:song|track))?)$APP" to MusicCmd.NEXT,
        "agla\\s+gaana" to MusicCmd.NEXT,
        "(?:(?:play\\s+(?:the\\s+)?)?previous\\s+(?:song|track)|go\\s+back\\s+(?:a|one)\\s+(?:song|track)|last\\s+song)$APP" to MusicCmd.PREVIOUS,
        "pichla\\s+gaana" to MusicCmd.PREVIOUS,
        "(?:what(?:'s| is)\\s+playing(?:\\s+now)?|what\\s+song\\s+is\\s+(?:this|playing)|which\\s+song\\s+is\\s+(?:this|playing)|what\\s+am\\s+i\\s+listening\\s+to|now\\s+playing)$APP" to MusicCmd.NOW_PLAYING,
        "kaun\\s*sa\\s+gaana\\s+(?:chal raha hai|baj raha hai)" to MusicCmd.NOW_PLAYING,
        "open\\s+(?:my\\s+|the\\s+)?music(?:\\s+app)?" to MusicCmd.OPEN,
    ).map { (p, c) -> Regex("^(?:$p)[.!?]*$", RegexOption.IGNORE_CASE) to c }
    // 9.2.0-dev.5 (owner): "play <song> [on <app>]". Without an app, only phrasings that clearly mean a song or an artist
    // ("play the song X", "play X songs", "play X by Y"), so "play a game" or "play chess with me" stay with the AI.
    private val SEARCH_RULES: List<Regex> = listOf(
        "play\\s+(?:the\\s+)?(?:song|track)\\s+(.{2,60}?)$APP",
        "play\\s+(?:some\\s+|a\\s+few\\s+)?(?:songs?|music|tracks?)\\s+(?:by|from|of)\\s+(.{2,60}?)$APP",
        "play\\s+(.{2,60}?\\s+(?:songs?|gaane|gaana|tracks|album|playlist))$APP",
        "play\\s+(.{2,40}?\\s+by\\s+.{2,40}?)$APP",
        "(.{2,60}?)\\s+(?:gaana|gaane|song)\\s+(?:chalao|bajao|lagao|sunao)",
    ).map { Regex("^(?:$it)[.!?]*$", RegexOption.IGNORE_CASE) }
    /** "play <anything> on <app>": a song request only when <app> is a music app on this phone. */
    private val SEARCH_ON_APP = Regex("^play\\s+(.{2,60}?)\\s+(?:on|in|with|from)\\s+(.{2,30}?)[.!?]*$", RegexOption.IGNORE_CASE)
    private val NOT_MUSIC = Regex("(?i)\\b(?:game|games|quiz|chess|cards?|ludo|cricket|football|myself|yourself|with me|with us|a joke|role|pretend|a trick)\\b")
    private val LEAD_FILL = Regex("(?i)^(?:something|some songs?|a song|songs?|music|tracks?)\\s+(?:by|from|of)\\s+")

    /** Greetings, the assistant's name and polite openings/endings removed (shared with [VolumeIntent]). */
    fun strip(utterance: String, assistant: String = "Abhi"): String {
        // 9.2: greetings as speech recognition writes them ("hay abhi"), and polite openings ("can you", "could you please")
        val lead = Regex("^(?:(?:hey|hay|hai|hei|hy|hi|hii|hiya|heya|hello|helo|ok|okay|yo)[,!.]?\\s+)?(?:(?:${Regex.escape(assistant)}|abhi|abhify|abi|abby|abbi|avi)[,.!]?\\s*)?" +
            "(?:(?:please|pls|kindly|can you|could you|would you|will you|can u)\\s+)*", RegexOption.IGNORE_CASE)
        return utterance.trim().replace(Regex("\\s+"), " ").replace(lead, "").trim().replace(TAIL, "").trim()
    }

    private fun search(t: String, knownApp: (String) -> Boolean): Request? {
        fun ok(q: String) = q.isNotBlank() && !NOT_MUSIC.containsMatchIn(q)
        fun clean(q: String) = q.trim().replace(LEAD_FILL, "").trim().trim('"', '\'', '\u201c', '\u201d')
        for (re in SEARCH_RULES) re.matchEntire(t)?.let { m ->
            val q = clean(m.groupValues[1]); val app = m.groupValues.getOrNull(2)?.trim()?.takeIf { it.isNotEmpty() }
            if (ok(q) && (app == null || knownApp(app))) return Request(MusicCmd.SEARCH, app, q)
        }
        SEARCH_ON_APP.matchEntire(t)?.let { m ->
            val q = clean(m.groupValues[1]); val app = m.groupValues[2].trim()
            if (ok(q) && knownApp(app)) return Request(MusicCmd.SEARCH, app, q)
        }
        return null
    }

    private val OPEN_APP = Regex("^(?:open|launch|start|go to)\\s+(.{2,30}?)[.!?]*$", RegexOption.IGNORE_CASE)
    private val TAIL = Regex("(?:[,\\s]+(?:please|pls|for me|now|na))+[.!?]*$", RegexOption.IGNORE_CASE)

    /** The music request in [utterance], or null. [assistant] is the assistant's name ("Abhi"), which may lead the command. */
    fun parse(utterance: String, assistant: String = "Abhi", knownApp: (String) -> Boolean = { KnownMusicApps.byName(it) != null }): Request? {
        val t = strip(utterance, assistant)
        if (t.isEmpty() || t.length > 100) return null
        if (t.length <= 80) for ((re, cmd) in RULES) re.matchEntire(t)?.let { m -> return Request(cmd, m.groupValues.getOrNull(1)?.trim()?.takeIf { it.isNotEmpty() }) }
        search(t, knownApp)?.let { return it }                                        // 9.2.0-dev.5: "play <song> [on <app>]"
        if (t.length > 80) return null
        // 9.2: "open <app>" is a music command when the app is a known music app or one found on this phone (e.g. InterTune)
        OPEN_APP.matchEntire(t)?.let { m -> if (knownApp(m.groupValues[1].trim())) return Request(MusicCmd.OPEN, m.groupValues[1].trim()) }
        return null
    }
}

/** Per-app decisions, saved on this phone only (its own preferences file: not in backups, never synced). */
class ApprovedMusicAppRegistry(private val kv: KeyValue) {
    enum class Decision { ALLOWED, DENIED }
    enum class Access { ALLOWED, DENIED, UNDECIDED, CHANGED }
    data class Entry(val pkg: String, val label: String, val decision: Decision, val certSha256: String?, val versionCode: Long, val at: Long)

    fun all(): List<Entry> = runCatching {
        val o = org.json.JSONObject(kv.get(KEY) ?: "{}")
        o.keys().asSequence().map { k -> o.getJSONObject(k).let { e ->
            Entry(k, e.optString("label", k), Decision.valueOf(e.getString("decision")), e.optString("cert").ifEmpty { null }, e.optLong("version"), e.optLong("at"))
        } }.toList()
    }.getOrDefault(emptyList())

    fun entry(pkg: String) = all().firstOrNull { it.pkg == pkg }

    private fun write(entries: List<Entry>) {
        val o = org.json.JSONObject()
        entries.forEach { e -> o.put(e.pkg, org.json.JSONObject().put("label", e.label).put("decision", e.decision.name)
            .put("cert", e.certSha256 ?: "").put("version", e.versionCode).put("at", e.at)) }
        kv.put(KEY, o.toString())
    }

    /** Binds the approval to [id]'s signing certificate; an identity without one can't be approved. */
    fun allow(id: AppIdentity, now: Long) {
        require(id.certSha256 != null) { "no signing certificate to bind the approval to" }
        write(all().filter { it.pkg != id.pkg } + Entry(id.pkg, id.label, Decision.ALLOWED, id.certSha256, id.versionCode, now))
    }
    fun deny(pkg: String, label: String, now: Long) = write(all().filter { it.pkg != pkg } + Entry(pkg, label, Decision.DENIED, null, 0, now))
    /** Back to "not decided": Abhify can't control it until it is allowed again. */
    fun revoke(pkg: String) { write(all().filter { it.pkg != pkg }); if (preferred == pkg) preferred = null }

    var preferred: String?
        get() = kv.get(PREFERRED)?.ifEmpty { null }
        set(v) = kv.put(PREFERRED, v)

    /**
     * Access for [pkg] given its current [id]. An allowed app whose signing certificate changed (a different publisher under
     * the same name) loses its approval and must be allowed again; a normal update (same certificate) keeps it.
     */
    fun check(pkg: String, id: AppIdentity?): Access {
        val e = entry(pkg) ?: return Access.UNDECIDED
        if (e.decision == Decision.DENIED) return Access.DENIED
        if (id != null && e.certSha256 != null && id.certSha256 != null && id.certSha256 != e.certSha256) { revoke(pkg); return Access.CHANGED }
        if (id != null && id.versionCode != e.versionCode) write(all().filter { it.pkg != pkg } + e.copy(versionCode = id.versionCode))
        return Access.ALLOWED
    }

    companion object { const val KEY = "music_apps_v1"; const val PREFERRED = "music_preferred" }
}

/** What happened, in increasing certainty: sent to the app, accepted (state moved), confirmed (the asked-for state seen). */
enum class Outcome { NO_ACCESS, NO_APPROVED_APP, NEEDS_APPROVAL, DENIED, ASK_WHICH, NO_SESSION, UNSUPPORTED, FAILED, SENT, ACCEPTED, CONFIRMED, INFO, OPENED }
data class MusicResult(val outcome: Outcome, val text: String, val pkg: String? = null)

/** Only app identity, command and result: no titles, artists or listening history. Kept in memory only. */
data class MusicLogEntry(val pkg: String?, val cmd: MusicCmd, val outcome: Outcome)

/** 9.3: commands a media button can carry without Notification access (headset-style; nothing is read). */
val MEDIA_KEY_CMDS = setOf(MusicCmd.NEXT, MusicCmd.PREVIOUS, MusicCmd.PAUSE, MusicCmd.PLAY)

/** 9.3: honest reply for a media button: sent, not confirmed (without access Abhify can't see what is playing). */
fun mediaKeyReply(cmd: MusicCmd): String = when (cmd) {
    MusicCmd.NEXT -> "⏭ Sent \"next track\""
    MusicCmd.PREVIOUS -> "⏮ Sent \"previous track\""
    MusicCmd.PAUSE -> "⏸ Sent \"pause\""
    else -> "▶ Sent \"play\""
} + " to the app that's playing, like a headset button. Without Music access I can't see the song or confirm it changed; " +
    "that's optional (Settings → Assistant & voice → Music)."

/** 9.2/9.3: what to do when a command really needs Notification access (what's playing, a named app, seeking): both Android steps. */
const val NO_ACCESS_TEXT = "For this I need Android's Notification access for Abhify (used only to find music sessions; notifications are never read). " +
    "Next, previous, pause and play work without it. To turn it on: Settings → Assistant & voice → Music → Allow. If Android shows the switch " +
    "greyed out (\"Restricted setting\"), it takes two steps: 1. Android Settings → Apps → Abhify.AI → ⋮ → Allow restricted settings. " +
    "2. Then go back and turn on Notification access for \"Abhify music control\" (allowing restricted settings alone doesn't turn it on)."

class MusicCommandRouter(
    private val platform: MusicPlatform,
    private val registry: ApprovedMusicAppRegistry,
    private val sleep: (Long) -> Unit = { Thread.sleep(it) },
    private val now: () -> Long = { System.currentTimeMillis() },
) {
    val log = ArrayDeque<MusicLogEntry>()
    private fun logged(cmd: MusicCmd, r: MusicResult): MusicResult {
        log.addLast(MusicLogEntry(r.pkg, cmd, r.outcome)); while (log.size > 30) log.removeFirst(); return r
    }

    /** A live session with its package, its access and its snapshot. Sessions without a package name are ignored. */
    data class Live(val handle: MediaSessionHandle, val snap: SessionSnapshot, val pkg: String, val access: ApprovedMusicAppRegistry.Access)

    fun live(): List<Live> = if (!platform.accessEnabled()) emptyList() else platform.sessions().mapNotNull { h ->
        val s = runCatching { h.snapshot() }.getOrNull() ?: return@mapNotNull null
        val pkg = s.pkg?.takeIf { it.isNotBlank() } ?: return@mapNotNull null        // unknown identity: never controlled
        val access = registry.check(pkg, platform.identity(pkg))
        // 9.1: an app that isn't allowed shares nothing beyond its name and controls with Abhify (no song details are read)
        Live(h, if (access == ApprovedMusicAppRegistry.Access.ALLOWED) s else s.copy(track = null, positionMs = null), pkg, access)
    }

    private fun name(pkg: String?, live: List<Live> = emptyList()): String =
        pkg?.let { p -> live.firstOrNull { it.pkg == p }?.snap?.label ?: registry.entry(p)?.label ?: KnownMusicApps.APPS[p] ?: p } ?: "your music app"

    private fun capFor(cmd: MusicCmd) = when (cmd) {
        MusicCmd.PLAY -> Cap.PLAY; MusicCmd.PAUSE -> Cap.PAUSE; MusicCmd.NEXT -> Cap.NEXT; MusicCmd.PREVIOUS -> Cap.PREVIOUS
        MusicCmd.SEEK -> Cap.SEEK; MusicCmd.NOW_PLAYING -> Cap.METADATA; MusicCmd.OPEN, MusicCmd.SEARCH -> null
    }

    private var appsCache: Pair<Long, List<Pair<String, String>>>? = null

    /** 9.2: the apps a spoken name can mean: the named music apps that are installed + the media apps Android lets Abhify see. */
    private fun candidates(): List<Pair<String, String>> {
        appsCache?.let { (at, list) -> if (now() - at < 30_000) return list }
        val list = (KnownMusicApps.APPS.entries.filter { platform.identity(it.key) != null }.map { it.key to it.value } +
            runCatching { platform.installedMusicApps() }.getOrDefault(emptyList())).distinctBy { it.first }
        appsCache = now() to list
        return list
    }

    /** True when [name] means an app on this phone (used to recognise "open <app>" for apps Abhify doesn't know by name). */
    fun knows(name: String): Boolean = KnownMusicApps.byName(name) != null || KnownMusicApps.match(name, candidates()).isNotEmpty()

    /**
     * 9.2 (owner's phone): the package the user meant. Every spoken word must match the app's label or package, so "YouTube
     * ReVanced" is never the original YouTube. Several matches (e.g. "YouTube" with both installed): the one playing, then
     * one with a session, then an approved one, then the preferred one, then the best name match.
     */
    fun resolveApp(name: String, live: List<Live>): String? {
        val m = KnownMusicApps.match(name, candidates() + live.map { it.pkg to it.snap.label })
        if (m.size > 1) {
            val allowed = registry.all().filter { it.decision == ApprovedMusicAppRegistry.Decision.ALLOWED }.map { it.pkg }.toSet()
            return m.firstOrNull { p -> live.any { it.pkg == p && it.snap.state == PlayState.PLAYING } }
                ?: m.firstOrNull { p -> live.any { it.pkg == p } } ?: m.firstOrNull { it in allowed }
                ?: m.firstOrNull { it == registry.preferred } ?: m.first()
        }
        return m.firstOrNull() ?: KnownMusicApps.byName(name)?.let(::installed)
    }

    /** 9.2: the named app, or its stand-in (YouTube ↔ YouTube Music) when only that one is installed. */
    private fun installed(pkg: String): String {
        if (platform.identity(pkg) != null) return pkg
        return KnownMusicApps.SIBLINGS[pkg]?.takeIf { platform.identity(it) != null } ?: pkg
    }

    fun handle(req: MusicIntent.Request, seekMs: Long? = null): MusicResult = logged(req.cmd, run {
        val target = req.app?.let { a -> resolveApp(a, live()) }
        if (req.app != null && target == null) return@run MusicResult(Outcome.FAILED, "I don't know a music app called \"${req.app}\" on this phone.")
        if (req.cmd == MusicCmd.OPEN) return@run open(target ?: registry.preferred)
        if (req.cmd == MusicCmd.SEARCH) return@run search(req.query.orEmpty(), target)
        // 9.2: "play music on YouTube" with no media access yet: the app can still be asked to start (it just can't be confirmed)
        if (req.cmd == MusicCmd.PLAY && target != null && !platform.accessEnabled()) return@run start(target, canVerify = false)
        // 9.3 (owner's phone): without Notification access, next / previous / pause / play still work as a media button
        // (like a headset button) for whatever is playing. Access stays optional: it adds "what's playing", artwork,
        // confirmation and choosing an app.
        if (!platform.accessEnabled() && req.cmd in MEDIA_KEY_CMDS && target == null && platform.mediaKey(req.cmd))
            return@run MusicResult(Outcome.SENT, mediaKeyReply(req.cmd))
        if (!platform.accessEnabled()) return@run MusicResult(Outcome.NO_ACCESS, NO_ACCESS_TEXT)
        val live = live()
        val pool = if (target != null) live.filter { it.pkg == target } else live
        val allowed = pool.filter { it.access == ApprovedMusicAppRegistry.Access.ALLOWED }
        // 9.2 (owner): "open YouTube and play some music" while that app isn't playing: start it. Only an app the user NAMED is
        // started (9.1 rule kept: a plain "play music" never opens an app by itself), and never a denied one.
        if (req.cmd == MusicCmd.PLAY && pool.isEmpty() && target != null) return@run start(target, canVerify = true)
        if (allowed.isEmpty()) {
            pool.firstOrNull { it.access == ApprovedMusicAppRegistry.Access.DENIED }?.let { return@run MusicResult(Outcome.DENIED,
                "You chose not to let Abhify control ${it.snap.label}. You can change that in Settings → Music.", it.pkg) }
            pool.firstOrNull { it.access != ApprovedMusicAppRegistry.Access.DENIED }?.let { return@run MusicResult(Outcome.NEEDS_APPROVAL,
                (if (it.access == ApprovedMusicAppRegistry.Access.CHANGED) "${it.snap.label} changed its publisher signature, so its approval was removed. " else "") +
                    "${it.snap.label} is open, but Abhify isn't allowed to control it yet. Allow it in Settings → Assistant & voice → Music.", it.pkg) }
            if (registry.all().none { it.decision == ApprovedMusicAppRegistry.Decision.ALLOWED })
                return@run MusicResult(Outcome.NO_APPROVED_APP, "No music app is approved yet. Play something in your music app, then allow it in Settings → Assistant & voice → Music.")
            val app = target ?: registry.preferred ?: registry.all().firstOrNull { it.decision == ApprovedMusicAppRegistry.Decision.ALLOWED }?.pkg
            return@run MusicResult(Outcome.NO_SESSION, "${name(app)} has no active music session right now. Say \"open ${name(app)}\", start a song there, then I can control it.", app)
        }
        val pick: Live = when {
            allowed.size == 1 -> allowed[0]
            else -> allowed.filter { it.snap.state == PlayState.PLAYING }.singleOrNull()
                ?: allowed.firstOrNull { it.pkg == registry.preferred }
                ?: return@run MusicResult(Outcome.ASK_WHICH, "Which app: ${allowed.joinToString(" or ") { it.snap.label }}? " +
                    "Say for example \"${req.cmd.label.lowercase()} on ${allowed[0].snap.label}\", or choose a preferred app in Settings → Music.")
        }
        val cap = capFor(req.cmd)
        if (cap != null && cap !in pick.snap.caps && !(req.cmd == MusicCmd.NOW_PLAYING && pick.snap.track != null))
            return@run MusicResult(Outcome.UNSUPPORTED, "${pick.snap.label} doesn't offer ${cap.label} through Android's media controls.", pick.pkg)
        if (req.cmd == MusicCmd.NOW_PLAYING) return@run nowPlaying(pick)
        if (!runCatching { pick.handle.send(req.cmd, seekMs) }.getOrDefault(false))
            return@run MusicResult(Outcome.FAILED, "${pick.snap.label} didn't take the ${req.cmd.label} command.", pick.pkg)
        verify(req.cmd, pick)
    })

    private fun open(pkg: String?): MusicResult {
        if (pkg != null && registry.entry(pkg)?.decision == ApprovedMusicAppRegistry.Decision.DENIED)
            return MusicResult(Outcome.DENIED, "You chose not to let Abhify use ${name(pkg)}. You can change that in Settings → Music.", pkg)
        return if (platform.open(pkg)) MusicResult(Outcome.OPENED, "Opening ${name(pkg)}.", pkg)
        else MusicResult(Outcome.FAILED, if (pkg != null) "${name(pkg)} isn't installed on this phone (or can't be opened)." else "No music app could be opened.", pkg)
    }

    /**
     * 9.2: starts music in [pkg]: Android's "play from search" request when the app accepts it, otherwise the app is opened.
     * Confirmed only when its session is seen playing (within 4 s); otherwise it says exactly what was done.
     */
    private fun start(pkg: String, canVerify: Boolean, query: String = ""): MusicResult {
        val n = name(pkg)
        val what = if (query.isBlank()) "" else " \"$query\""
        if (registry.entry(pkg)?.decision == ApprovedMusicAppRegistry.Decision.DENIED)
            return MusicResult(Outcome.DENIED, "You chose not to let Abhify use $n. You can change that in Settings → Assistant & voice → Music.", pkg)
        if (platform.playFromSearch(pkg, query)) {
            if (canVerify) repeat(16) {
                sleep(250)
                if (live().any { it.pkg == pkg && it.snap.state == PlayState.PLAYING })
                    return MusicResult(Outcome.CONFIRMED, if (query.isBlank()) "Playing on $n." else "Asked $n for$what. It's playing now.", pkg)
            }
            return MusicResult(Outcome.SENT, (if (query.isBlank()) "Asked $n to start playing" else "Asked $n to play$what") + (if (canVerify) ", but it hasn't started yet. If nothing plays, pick something in $n."
                else ". (I can't confirm it until music access is on: Settings → Assistant & voice → Music.)"), pkg)
        }
        return if (platform.open(pkg)) MusicResult(Outcome.OPENED, "Opened $n. It doesn't take a \"play\" request from other apps, so " +
            (if (query.isBlank()) "pick something to play there" else "search for$what there") + "; then I can pause, skip or tell you what's playing.", pkg)
        else MusicResult(Outcome.FAILED, "$n isn't installed on this phone (or can't be opened).", pkg)
    }

    /**
     * 9.2.0-dev.5: "play <song> [on <app>]". The words go only to that one app through Android's "play from search" request
     * (never to an AI, never saved: the log keeps only the command type). Without a named app: the approved app that is
     * playing, then the preferred app, then the only approved app; otherwise it asks which app. A denied app is never used.
     */
    private fun search(query: String, named: String?): MusicResult {
        if (query.isBlank()) return MusicResult(Outcome.FAILED, "Which song should I play?")
        val allowedPkgs = registry.all().filter { it.decision == ApprovedMusicAppRegistry.Decision.ALLOWED }.map { it.pkg }
        val pkg = named
            ?: live().firstOrNull { it.access == ApprovedMusicAppRegistry.Access.ALLOWED && it.snap.state == PlayState.PLAYING }?.pkg
            ?: registry.preferred?.takeIf { registry.entry(it)?.decision != ApprovedMusicAppRegistry.Decision.DENIED }
            ?: allowedPkgs.singleOrNull()
            ?: return MusicResult(Outcome.ASK_WHICH, "Which app should play \"$query\"? Say for example \"play $query on YouTube Music\", " +
                "or choose a preferred music app in Settings → Assistant & voice → Music.")
        return start(pkg, canVerify = platform.accessEnabled(), query = query)
    }

    private fun nowPlaying(l: Live): MusicResult {
        val t = l.snap.track
        val state = when (l.snap.state) { PlayState.PLAYING -> "playing"; PlayState.PAUSED -> "paused"; PlayState.BUFFERING -> "loading"; PlayState.STOPPED -> "stopped"; else -> "idle" }
        if (t == null || t.title.isNullOrBlank()) return MusicResult(Outcome.INFO, "${l.snap.label} is $state, but it doesn't share the song details.", l.pkg)
        val by = listOfNotNull(t.artist?.takeIf { it.isNotBlank() }?.let { " by $it" }, t.album?.takeIf { it.isNotBlank() }?.let { " ($it)" }).joinToString("")
        val pos = if (l.snap.positionMs != null && t.durationMs != null && t.durationMs > 0) " · ${clock(l.snap.positionMs)} of ${clock(t.durationMs)}" else ""
        return MusicResult(Outcome.INFO, "${l.snap.label} ($state): ${t.title}$by$pos.", l.pkg)
    }

    /** Watches the session for up to 2 s: confirmed only when the asked-for state is seen; never claims more than happened. */
    private fun verify(cmd: MusicCmd, l: Live): MusicResult {
        val before = l.snap
        var moved = false
        repeat(8) {
            sleep(250)
            val s = runCatching { l.handle.snapshot() }.getOrNull() ?: return@repeat
            val done = when (cmd) {
                MusicCmd.PLAY -> s.state == PlayState.PLAYING
                MusicCmd.PAUSE -> s.state == PlayState.PAUSED || s.state == PlayState.STOPPED
                MusicCmd.NEXT, MusicCmd.PREVIOUS -> s.track?.title != before.track?.title ||
                    (s.positionMs != null && before.positionMs != null && s.positionMs + 3000 < before.positionMs)
                MusicCmd.SEEK -> s.positionMs != before.positionMs
                else -> false
            }
            if (done) return MusicResult(Outcome.CONFIRMED, when (cmd) {
                MusicCmd.PLAY -> "Playing on ${l.snap.label}."; MusicCmd.PAUSE -> "Paused ${l.snap.label}."
                MusicCmd.NEXT -> "Skipped to the next song on ${l.snap.label}."; MusicCmd.PREVIOUS -> "Went back on ${l.snap.label}."
                else -> "Done on ${l.snap.label}."
            }, l.pkg)
            if (s.state != before.state || s.state == PlayState.BUFFERING) moved = true
        }
        return if (moved) MusicResult(Outcome.ACCEPTED, "${l.snap.label} accepted ${cmd.label}; it hasn't finished changing yet.", l.pkg)
        else MusicResult(Outcome.SENT, "Sent ${cmd.label} to ${l.snap.label}, but Android hasn't shown a change yet.", l.pkg)
    }

    companion object {
        fun clock(ms: Long): String { val s = ms / 1000; return "%d:%02d".format(s / 60, s % 60) }
    }
}
