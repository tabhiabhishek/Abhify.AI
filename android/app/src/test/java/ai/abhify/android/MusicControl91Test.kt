package ai.abhify.android

import ai.abhify.android.music.AppIdentity
import ai.abhify.android.music.ApprovedMusicAppRegistry
import ai.abhify.android.music.ApprovedMusicAppRegistry.Access
import ai.abhify.android.music.Cap
import ai.abhify.android.music.KeyValue
import ai.abhify.android.music.MediaSessionHandle
import ai.abhify.android.music.MusicCmd
import ai.abhify.android.music.MusicCommandRouter
import ai.abhify.android.music.MusicIntent
import ai.abhify.android.music.MusicPlatform
import ai.abhify.android.music.Outcome
import ai.abhify.android.music.PlayState
import ai.abhify.android.music.SessionSnapshot
import ai.abhify.android.music.Track
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.1 music control with SIMULATED media sessions (real apps are checked on the owner's phone, not here). */
class MusicControl91Test {
    class MemKV : KeyValue { val m = HashMap<String, String>(); override fun get(key: String) = m[key]; override fun put(key: String, value: String?) { if (value == null) m.remove(key) else m[key] = value } }

    /** A simulated app session. [reacts] false: the app takes commands but nothing changes (not confirmed). */
    class FakeSession(var pkg: String?, val label: String, var caps: Set<Cap> = setOf(Cap.PLAY, Cap.PAUSE, Cap.NEXT, Cap.PREVIOUS, Cap.METADATA),
                      var state: PlayState = PlayState.PAUSED, var track: Track? = Track("Song A", "Artist", "Album", 200_000, true),
                      var reacts: Boolean = true, var accepts: Boolean = true, var buffering: Boolean = false) : MediaSessionHandle {
        val sent = mutableListOf<MusicCmd>()
        var pos = 60_000L
        override fun snapshot() = SessionSnapshot(pkg, label, caps, state, track, pos)
        override fun send(cmd: MusicCmd, seekMs: Long?): Boolean {
            if (!accepts) return false
            sent += cmd
            if (buffering) { state = PlayState.BUFFERING; return true }
            if (!reacts) return true
            when (cmd) {
                MusicCmd.PLAY -> state = PlayState.PLAYING; MusicCmd.PAUSE -> state = PlayState.PAUSED
                MusicCmd.NEXT -> track = track?.copy(title = "Song B"); MusicCmd.PREVIOUS -> pos = 0
                MusicCmd.SEEK -> pos = seekMs ?: pos; else -> {}
            }
            return true
        }
    }

    open class FakePlatform : MusicPlatform {
        var access = true
        val sessions = mutableListOf<FakeSession>()
        val certs = HashMap<String, String>()
        val opened = mutableListOf<String?>()
        var installed = setOf("com.spotify.music", "com.jio.media.jiobeats")
        override fun accessEnabled() = access
        override fun sessions(): List<MediaSessionHandle> = if (access) sessions.toList() else emptyList()
        override fun identity(pkg: String) = certs[pkg]?.let { AppIdentity(pkg, pkg, it, 1) }
        override fun open(pkg: String?): Boolean { if (pkg != null && pkg !in installed) return false; opened += pkg; return true }
        /** 9.2: apps that accept Android's "play from search"; [onSearch] simulates the app starting to play. */
        var searchable = setOf<String>()
        val searched = mutableListOf<String>()
        var onSearch: (String) -> Unit = {}
        override fun playFromSearch(pkg: String, query: String): Boolean {
            if (pkg !in installed || pkg !in searchable) return false
            searched += pkg; onSearch(pkg); return true
        }
        /** 9.2: music apps Android lets Abhify see, as (package, label). */
        var apps = listOf<Pair<String, String>>()
        override fun installedMusicApps() = apps
    }

    private val SPOTIFY = "com.spotify.music"; private val SAAVN = "com.jio.media.jiobeats"
    private fun setup(): Triple<FakePlatform, ApprovedMusicAppRegistry, MusicCommandRouter> {
        val p = FakePlatform().apply { certs[SPOTIFY] = "aa"; certs[SAAVN] = "bb" }
        val reg = ApprovedMusicAppRegistry(MemKV())
        return Triple(p, reg, MusicCommandRouter(p, reg, sleep = {}))
    }
    private fun req(cmd: MusicCmd, app: String? = null) = MusicIntent.Request(cmd, app)
    private fun allow(reg: ApprovedMusicAppRegistry, pkg: String, cert: String) = reg.allow(AppIdentity(pkg, pkg, cert, 1), 1)

    @Test fun commandsAreRecognised() {
        fun c(t: String) = MusicIntent.parse(t)?.cmd
        assertEquals(MusicCmd.PLAY, c("Abhi, play music.")); assertEquals(MusicCmd.PLAY, c("Play my music")); assertEquals(MusicCmd.PLAY, c("Resume music"))
        assertEquals(MusicCmd.PAUSE, c("Pause my music.")); assertEquals(MusicCmd.PAUSE, c("pause"))
        assertEquals(MusicCmd.NEXT, c("Next song.")); assertEquals(MusicCmd.NEXT, c("skip this song"))
        assertEquals(MusicCmd.PREVIOUS, c("Previous song.")); assertEquals(MusicCmd.NOW_PLAYING, c("What is playing?")); assertEquals(MusicCmd.NOW_PLAYING, c("what song is this"))
        assertEquals(MusicCmd.OPEN, c("Open Spotify.")); assertEquals("Spotify", MusicIntent.parse("Open Spotify")!!.app)
        assertEquals(MusicCmd.OPEN, c("open my music app")); assertEquals(MusicCmd.PLAY, c("gaana chalao")); assertEquals(MusicCmd.NEXT, c("agla gaana"))
        assertEquals("spotify", MusicIntent.parse("play music on spotify")!!.app)
        assertEquals(MusicCmd.PLAY, MusicIntent.parse("Jarvis, play music", "Jarvis")!!.cmd)          // the assistant's own name
        for (t in listOf("open settings", "what is the capital of France", "play a game with me", "next steps for my project", "pause and think about it"))
            assertNull(t, MusicIntent.parse(t))                                                     // ordinary questions stay with the AI
    }

    @Test fun firstTimeAppIsNotControlledUntilAllowed() {
        val (p, reg, r) = setup()
        val s = FakeSession(SPOTIFY, "Spotify").also { p.sessions += it }
        val first = r.handle(req(MusicCmd.PLAY))
        assertEquals(Outcome.NEEDS_APPROVAL, first.outcome); assertTrue(s.sent.isEmpty())             // never granted automatically
        allow(reg, SPOTIFY, "aa")
        assertEquals(Outcome.CONFIRMED, r.handle(req(MusicCmd.PLAY)).outcome); assertEquals(listOf(MusicCmd.PLAY), s.sent)
    }

    @Test fun deniedAndRevokedAppsAreRejected() {
        val (p, reg, r) = setup()
        val s = FakeSession(SPOTIFY, "Spotify").also { p.sessions += it }
        reg.deny(SPOTIFY, "Spotify", 1)
        assertEquals(Outcome.DENIED, r.handle(req(MusicCmd.PLAY)).outcome); assertEquals(Outcome.DENIED, r.handle(req(MusicCmd.OPEN, "Spotify")).outcome)
        allow(reg, SPOTIFY, "aa"); reg.revoke(SPOTIFY)
        assertEquals(Outcome.NEEDS_APPROVAL, r.handle(req(MusicCmd.PAUSE)).outcome); assertTrue(s.sent.isEmpty())
    }

    @Test fun approvalIsPerAppAndBoundToTheSigner() {
        val (p, reg, r) = setup()
        val saavn = FakeSession(SAAVN, "JioSaavn").also { p.sessions += it }
        allow(reg, SPOTIFY, "aa")                                                                     // approving Spotify…
        assertEquals(Outcome.NEEDS_APPROVAL, r.handle(req(MusicCmd.PLAY)).outcome)                  // …does not authorise JioSaavn
        assertTrue(saavn.sent.isEmpty())
        p.sessions.clear(); p.sessions += FakeSession(SPOTIFY, "Spotify")
        p.certs[SPOTIFY] = "evil"                                                                     // same name, different publisher
        assertEquals(Outcome.NEEDS_APPROVAL, r.handle(req(MusicCmd.PLAY)).outcome)
        assertNull(reg.entry(SPOTIFY))                                                                // approval removed
        p.certs[SPOTIFY] = "aa"; allow(reg, SPOTIFY, "aa")
        assertEquals(Access.ALLOWED, reg.check(SPOTIFY, AppIdentity(SPOTIFY, "Spotify", "aa", 2)))   // a normal update keeps it
        assertEquals(2L, reg.entry(SPOTIFY)!!.versionCode)
    }

    @Test fun unknownPackageIdentityIsNeverControlled() {
        val (p, reg, r) = setup()
        val anon = FakeSession(null, "Unknown").also { p.sessions += it }
        allow(reg, SPOTIFY, "aa")
        assertEquals(Outcome.NO_SESSION, r.handle(req(MusicCmd.PLAY)).outcome); assertTrue(anon.sent.isEmpty())
        assertTrue(r.live().isEmpty())
    }

    @Test fun noAccessOrAccessRevoked() {
        val (p, reg, r) = setup()
        p.sessions += FakeSession(SPOTIFY, "Spotify"); allow(reg, SPOTIFY, "aa")
        p.access = false
        val out = r.handle(req(MusicCmd.PLAY))
        assertEquals(Outcome.NO_ACCESS, out.outcome); assertTrue(out.text.contains("Notification access") && out.text.contains("never read"))
        assertEquals(Outcome.OPENED, r.handle(req(MusicCmd.OPEN, "Spotify")).outcome)              // opening an app needs no access
    }

    @Test fun noApprovedAppAndNoSession() {
        val (p, reg, r) = setup()
        assertEquals(Outcome.NO_APPROVED_APP, r.handle(req(MusicCmd.PLAY)).outcome)
        allow(reg, SPOTIFY, "aa")
        val out = r.handle(req(MusicCmd.PLAY))
        assertEquals(Outcome.NO_SESSION, out.outcome); assertTrue(out.text.contains("open"))       // offers to open the app
        assertTrue(p.opened.isEmpty())                                                                // never opened by itself
    }

    @Test fun severalSessionsAskOrPickThePlayingOrPreferredOne() {
        val (p, reg, r) = setup()
        val sp = FakeSession(SPOTIFY, "Spotify"); val sv = FakeSession(SAAVN, "JioSaavn"); p.sessions += sp; p.sessions += sv
        allow(reg, SPOTIFY, "aa"); allow(reg, SAAVN, "bb")
        val ask = r.handle(req(MusicCmd.PLAY))
        assertEquals(Outcome.ASK_WHICH, ask.outcome); assertTrue(ask.text.contains("Spotify") && ask.text.contains("JioSaavn"))
        assertEquals(Outcome.CONFIRMED, r.handle(req(MusicCmd.PLAY, "jiosaavn")).outcome); assertEquals(listOf(MusicCmd.PLAY), sv.sent)
        assertEquals(Outcome.CONFIRMED, r.handle(req(MusicCmd.PAUSE)).outcome); assertEquals(MusicCmd.PAUSE, sv.sent.last())   // the playing one
        reg.preferred = SPOTIFY
        assertEquals(Outcome.CONFIRMED, r.handle(req(MusicCmd.PLAY)).outcome); assertEquals(listOf(MusicCmd.PLAY), sp.sent)
    }

    @Test fun playPauseNextPreviousAreConfirmedOnlyWhenSeen() {
        val (p, reg, r) = setup()
        val s = FakeSession(SPOTIFY, "Spotify").also { p.sessions += it }; allow(reg, SPOTIFY, "aa")
        assertEquals("Playing on Spotify.", r.handle(req(MusicCmd.PLAY)).text)
        assertEquals("Paused Spotify.", r.handle(req(MusicCmd.PAUSE)).text)
        assertEquals(Outcome.CONFIRMED, r.handle(req(MusicCmd.NEXT)).outcome); assertEquals("Song B", s.track!!.title)
        assertEquals(Outcome.CONFIRMED, r.handle(req(MusicCmd.PREVIOUS)).outcome)
        s.reacts = false
        assertEquals(Outcome.SENT, r.handle(req(MusicCmd.NEXT)).outcome)                           // sent, not claimed as done
        s.reacts = true; s.buffering = true
        assertEquals(Outcome.ACCEPTED, r.handle(req(MusicCmd.PLAY)).outcome)
    }

    @Test fun failedUnsupportedAndMissingMetadata() {
        val (p, reg, r) = setup()
        val s = FakeSession(SPOTIFY, "Spotify", caps = setOf(Cap.PLAY, Cap.PAUSE), track = null).also { p.sessions += it }; allow(reg, SPOTIFY, "aa")
        assertEquals(Outcome.UNSUPPORTED, r.handle(req(MusicCmd.NEXT)).outcome)
        assertEquals(Outcome.UNSUPPORTED, r.handle(req(MusicCmd.SEEK), seekMs = 1000).outcome)      // seek not offered
        assertTrue(s.sent.isEmpty())
        val now = r.handle(req(MusicCmd.NOW_PLAYING))
        assertEquals(Outcome.UNSUPPORTED, now.outcome)                                               // no details: says so, invents nothing
        s.caps = s.caps + Cap.METADATA; s.track = Track(null, null, null, null, false)
        assertTrue(r.handle(req(MusicCmd.NOW_PLAYING)).text.contains("doesn't share the song details"))
        s.accepts = false
        assertEquals(Outcome.FAILED, r.handle(req(MusicCmd.PLAY)).outcome)
    }

    @Test fun whatIsPlayingUsesOnlyWhatTheAppShares() {
        val (p, reg, r) = setup()
        p.sessions += FakeSession(SPOTIFY, "Spotify", state = PlayState.PLAYING); allow(reg, SPOTIFY, "aa")
        assertEquals("Spotify (playing): Song A by Artist (Album) · 1:00 of 3:20.", r.handle(req(MusicCmd.NOW_PLAYING)).text)
    }

    @Test fun decisionsSurviveARestartAndTheLogHoldsNoSongs() {
        val kv = MemKV()
        ApprovedMusicAppRegistry(kv).apply { allow(AppIdentity(SPOTIFY, "Spotify", "aa", 1), 1); deny(SAAVN, "JioSaavn", 1); preferred = SPOTIFY }
        val again = ApprovedMusicAppRegistry(kv)                                                      // a new process reads the same file
        assertEquals(Access.ALLOWED, again.check(SPOTIFY, null)); assertEquals(Access.DENIED, again.check(SAAVN, null)); assertEquals(SPOTIFY, again.preferred)
        val p = FakePlatform().apply { certs[SPOTIFY] = "aa"; sessions += FakeSession(SPOTIFY, "Spotify", state = PlayState.PLAYING) }
        val r = MusicCommandRouter(p, again, sleep = {})
        r.handle(req(MusicCmd.NOW_PLAYING))
        assertFalse(r.log.toString().contains("Song A")); assertFalse(kv.m.values.joinToString().contains("Song A"))
    }

    @Test fun unapprovedAppsShareNoSongDetailsAndUnverifiableAppsCantBeApproved() {
        val (p, reg, r) = setup()
        p.sessions += FakeSession(SPOTIFY, "Spotify", state = PlayState.PLAYING)
        val l = r.live().single()
        assertEquals(Access.UNDECIDED, l.access); assertNull(l.snap.track); assertNull(l.snap.positionMs)   // nothing read before Allow
        allow(reg, SPOTIFY, "aa")
        assertEquals("Song A", r.live().single().snap.track!!.title)
        val noCert = runCatching { reg.allow(AppIdentity("x.player", "X", null, 1), 1) }
        assertTrue(noCert.isFailure); assertNull(reg.entry("x.player"))
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("can't be approved: Android doesn't let Abhify check its signature"))
    }

    @Test fun musicAnswersNeverReachAModel() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("!isMusicNote(it) }   // 9.1: music answers never reach a model"))       // private-chat history
        assertTrue(vm.contains("messages.filter { !isMusicNote(it) }.takeLast(5)"))                      // memory search context
        assertTrue(vm.contains("messages += UiMsg(null, \"user\", text, note = MUSIC_NOTE)"))
        val manifest = File("src/main/AndroidManifest.xml").readText()
        assertTrue(manifest.contains("<intent><action android:name=\"android.media.browse.MediaBrowserService\" /></intent>"))
        assertEquals(8, Regex("<package android:name=").findAll(manifest).count())   // 9.2: + the YouTube app (owner's phone)
    }

    @Test fun privacyAndPermissionsAreAsApproved() {
        val music = File("src/main/java/ai/abhify/android/music").listFiles()!!.joinToString("\n") { it.readText() }
        for (bad in listOf("onNotificationPosted", "getActiveNotifications", "StatusBarNotification", "http", "URL(", "GuardedHttp", "Socket"))
            assertFalse(bad, music.contains(bad))                                                     // no notification reading, no network
        val manifest = File("src/main/AndroidManifest.xml").readText()
        val perms = Regex("<uses-permission android:name=\"([^\"]+)\"").findAll(manifest).map { it.groupValues[1] }.toSet()
        assertEquals(setOf("android.permission.INTERNET", "android.permission.ACCESS_NETWORK_STATE", "android.permission.FOREGROUND_SERVICE",
            "android.permission.FOREGROUND_SERVICE_DATA_SYNC", "android.permission.POST_NOTIFICATIONS", "android.permission.RECORD_AUDIO",
            "android.permission.FOREGROUND_SERVICE_MICROPHONE"), perms)                                    // 9.2.0-dev.5 (owner-approved)
        for (bad in listOf("QUERY_ALL_PACKAGES", "BIND_ACCESSIBILITY_SERVICE", "SYSTEM_ALERT_WINDOW")) assertFalse(bad, manifest.contains(bad))
        assertTrue(manifest.contains("android:permission=\"android.permission.BIND_NOTIFICATION_LISTENER_SERVICE\""))
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        val typed = vm.substringAfter("internal fun handleMusicText(").substringBefore("private fun tool(")
        assertFalse(typed.contains("addMessage") || typed.contains("g.db."))                         // music answers are not saved
        assertTrue(vm.indexOf("handleMusicText(text)) return") < vm.indexOf("proposeAction(text)) return"))   // before any AI
        assertFalse(ai.abhify.android.backup.Backup.SETTINGS_WHITELIST.any { it.startsWith("music") })      // not in backups
        val voice = File("src/main/java/ai/abhify/android/ui/VoiceState.kt").readText()
        assertTrue(voice.indexOf("MusicIntent.parse(") in 0 until voice.indexOf("val m = AppActions.match(text, vm.g.assistantName)"))
        // 10.1.0-dev.3: typed app actions run after music and before any AI, too
        assertTrue(vm.indexOf("handleMusicText(text)) return") in 0 until vm.indexOf("voiceState.handleTyped(text)) return"))
    }
}
