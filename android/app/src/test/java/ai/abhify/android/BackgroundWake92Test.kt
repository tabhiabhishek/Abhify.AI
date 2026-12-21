package ai.abhify.android

import ai.abhify.android.music.ApprovedMusicAppRegistry
import ai.abhify.android.music.AppIdentity
import ai.abhify.android.music.MusicCmd
import ai.abhify.android.music.MusicCommandRouter
import ai.abhify.android.music.MusicIntent
import ai.abhify.android.music.Outcome
import ai.abhify.android.music.PlayState
import ai.abhify.android.music.VolumeController
import ai.abhify.android.music.VolumeDir
import ai.abhify.android.music.VolumeIntent
import ai.abhify.android.music.VolumePlatform
import ai.abhify.android.music.VolumeRequest
import ai.abhify.android.voice.BackgroundWakePolicy
import ai.abhify.android.voice.VoiceSettings
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.2.0-dev.5 (owner-approved 2026-12-16): background "Hey Abhi", "play <song> [on <app>]" and "volume up/down". */
class BackgroundWake92Test {
    private val known: (String) -> Boolean = { it.lowercase().replace(" app", "") in setOf("spotify", "youtube", "youtube music", "jiosaavn", "youtube revanced") }
    private fun music(t: String) = MusicIntent.parse(t, "Abhi", known)

    // ---------------------------------------------------------------- volume
    @Test fun volumeCommands() {
        for (t in listOf("volume up", "Hey Abhi, volume up", "turn the volume up", "turn it up", "increase the volume", "louder please", "can you raise the volume", "awaaz badhao"))
            assertEquals(t, VolumeDir.UP, VolumeIntent.parse(t)?.dir)
        for (t in listOf("volume down", "hay abhi volume down", "turn the volume down", "lower the volume", "quieter", "decrease volume", "awaaz kam karo"))
            assertEquals(t, VolumeDir.DOWN, VolumeIntent.parse(t)?.dir)
        assertEquals(VolumeDir.MUTE, VolumeIntent.parse("mute")?.dir)
        assertEquals(VolumeDir.UNMUTE, VolumeIntent.parse("unmute the volume")?.dir)
        assertEquals(VolumeRequest(VolumeDir.SET, 40), VolumeIntent.parse("set the volume to 40%"))
        assertEquals(VolumeRequest(VolumeDir.SET, 100), VolumeIntent.parse("volume to max"))
        assertEquals(VolumeRequest(VolumeDir.SET, 100), VolumeIntent.parse("volume 250 percent".replace("250 percent", "to 250 percent"))) // clamped
        for (t in listOf("what is volume in physics", "turn up the heat in this essay", "how loud is a jet", "pause the music", "tell me about the volume of a sphere"))
            assertNull(t, VolumeIntent.parse(t))
    }

    class FakeVolume(var lvl: Int, private val mx: Int = 15, private val locked: Boolean = false) : VolumePlatform {
        override fun level() = lvl
        override fun max() = mx
        override fun set(level: Int) { if (!locked) lvl = level }
    }

    @Test fun volumeController() {
        val v = FakeVolume(5); val c = VolumeController(v)
        assertEquals(2, c.step())
        assertEquals("Volume 47%.", c.handle(VolumeRequest(VolumeDir.UP))); assertEquals(7, v.lvl)
        c.handle(VolumeRequest(VolumeDir.DOWN)); assertEquals(5, v.lvl)
        assertEquals("Muted the media volume.", c.handle(VolumeRequest(VolumeDir.MUTE))); assertEquals(0, v.lvl)
        assertEquals("The volume is already off.", c.handle(VolumeRequest(VolumeDir.DOWN)))
        c.handle(VolumeRequest(VolumeDir.UNMUTE)); assertEquals(5, v.lvl)                       // back to the level before mute
        c.handle(VolumeRequest(VolumeDir.SET, 100)); assertEquals(15, v.lvl)
        assertEquals("The volume is already at maximum.", c.handle(VolumeRequest(VolumeDir.UP)))
        assertTrue(VolumeController(FakeVolume(5, locked = true)).handle(VolumeRequest(VolumeDir.UP)).startsWith("Android didn't change"))   // honest
        assertTrue(VolumeController(FakeVolume(0, mx = 0)).handle(VolumeRequest(VolumeDir.UP)).contains("doesn't let me"))
    }

    // ---------------------------------------------------------------- song search
    @Test fun songSearchParsing() {
        fun s(t: String) = music(t)?.takeIf { it.cmd == MusicCmd.SEARCH }
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, "Spotify", "Kesariya"), s("play Kesariya on Spotify"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, "youtube revanced", "tum hi ho"), s("hey abhi play tum hi ho on youtube revanced"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, null, "Kesariya"), s("play the song Kesariya"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, null, "Arijit Singh"), s("play songs by Arijit Singh"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, null, "Arijit Singh"), s("play something by Arijit Singh"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, null, "arijit singh songs"), s("please play arijit singh songs"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, null, "Shape of You by Ed Sheeran"), s("play Shape of You by Ed Sheeran"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, "jiosaavn", "lofi playlist"), s("play lofi playlist on jiosaavn"))
        assertEquals(MusicIntent.Request(MusicCmd.SEARCH, null, "kesariya"), s("kesariya gaana chalao"))
        // the 9.1/9.2 commands are unchanged
        assertEquals(MusicIntent.Request(MusicCmd.PLAY), music("play some music"))
        assertEquals(MusicIntent.Request(MusicCmd.PLAY, "spotify"), music("play music on spotify"))
        assertEquals(MusicCmd.NEXT, music("play the next song")?.cmd)
        assertEquals(MusicCmd.PREVIOUS, music("play the previous track")?.cmd)
        // not songs: stay with the AI
        for (t in listOf("play a game with me", "play chess", "play kesariya", "play chess on my computer", "let's play a quiz", "play a game by myself",
                "play the role of a teacher", "play football songs on spotify for my team quiz", "play cricket on youtube"))
            assertNull(t, s(t))
    }

    private fun router(): Triple<MusicControl91Test.FakePlatform, ApprovedMusicAppRegistry, MusicCommandRouter> {
        val p = MusicControl91Test.FakePlatform().apply { certs["com.spotify.music"] = "aa"; certs["com.jio.media.jiobeats"] = "bb" }
        val reg = ApprovedMusicAppRegistry(MusicControl91Test.MemKV())
        return Triple(p, reg, MusicCommandRouter(p, reg, sleep = {}))
    }

    @Test fun songSearchRouting() {
        val (p, reg, r) = router()
        val queries = mutableListOf<String>()
        val wrapped = object : ai.abhify.android.music.MusicPlatform by p {
            override fun playFromSearch(pkg: String, query: String): Boolean { queries += "$pkg|$query"; return p.playFromSearch(pkg, query) }
        }
        val r2 = MusicCommandRouter(wrapped, reg, sleep = {})
        p.searchable = setOf("com.spotify.music")
        // no app named, nothing approved: asks which app (nothing is sent anywhere)
        assertEquals(Outcome.ASK_WHICH, r2.handle(MusicIntent.Request(MusicCmd.SEARCH, null, "Kesariya")).outcome)
        assertTrue(queries.isEmpty())
        // named app: only that app gets the words
        p.onSearch = { pkg -> p.sessions += MusicControl91Test.FakeSession(pkg, "Spotify", state = PlayState.PLAYING) }
        val res = r2.handle(MusicIntent.Request(MusicCmd.SEARCH, "spotify", "Kesariya"))
        assertEquals(Outcome.CONFIRMED, res.outcome); assertEquals(listOf("com.spotify.music|Kesariya"), queries)
        assertTrue(res.text.contains("Kesariya"))
        // the log keeps the command type only, never the song
        assertTrue(r2.log.none { it.toString().contains("Kesariya") })
        // a denied app is never used
        reg.deny("com.jio.media.jiobeats", "JioSaavn", 1)
        assertEquals(Outcome.DENIED, r2.handle(MusicIntent.Request(MusicCmd.SEARCH, "jiosaavn", "x song")).outcome)
        // no app named, one approved: that one
        reg.allow(AppIdentity("com.spotify.music", "Spotify", "aa", 1), 1); p.sessions.clear(); queries.clear()
        r2.handle(MusicIntent.Request(MusicCmd.SEARCH, null, "Tum Hi Ho"))
        assertEquals(listOf("com.spotify.music|Tum Hi Ho"), queries)
        // an app without "play from search" is opened, and the reply says to search there
        p.searchable = emptySet()
        val o = r.handle(MusicIntent.Request(MusicCmd.SEARCH, "spotify", "Tum Hi Ho"))
        assertEquals(Outcome.OPENED, o.outcome); assertTrue(o.text.contains("search for \"Tum Hi Ho\""))
    }

    // ---------------------------------------------------------------- background policy
    @Test fun policy() {
        val on = VoiceSettings(wakeWord = true, backgroundWake = true)
        assertNull(BackgroundWakePolicy.blocker(on, voskInstalled = true, micGranted = true, batteryPercent = 80, charging = false))
        assertEquals("off", BackgroundWakePolicy.blocker(VoiceSettings(), true, true, 80, false))                 // off by default
        assertTrue(BackgroundWakePolicy.blocker(on.copy(wakeWord = false), true, true, 80, false)!!.contains("wake word"))
        assertTrue(BackgroundWakePolicy.blocker(on, false, true, 80, false)!!.contains("Vosk"))                  // Vosk only
        assertTrue(BackgroundWakePolicy.blocker(on, true, false, 80, false)!!.contains("microphone"))
        assertTrue(BackgroundWakePolicy.blocker(on, true, true, 12, false)!!.contains("12%"))
        assertNull(BackgroundWakePolicy.blocker(on, true, true, 12, true))                                       // charging
        assertTrue(BackgroundWakePolicy.lowBattery(15, false)); assertFalse(BackgroundWakePolicy.lowBattery(16, false))
        // the setting survives a save, and older settings read as off
        assertTrue(VoiceSettings.fromJson(on.toJson()).backgroundWake)
        assertFalse(VoiceSettings.fromJson("{\"wakeWord\":true}").backgroundWake)
    }

    @Test fun routing() {
        val m: (String) -> MusicIntent.Request? = { music(it) }
        assertTrue(BackgroundWakePolicy.route("volume up", "Abhi", m) is BackgroundWakePolicy.Action.Volume)
        assertTrue(BackgroundWakePolicy.route("pause the music", "Abhi", m) is BackgroundWakePolicy.Action.Music)
        assertTrue(BackgroundWakePolicy.route("play kesariya on spotify", "Abhi", m) is BackgroundWakePolicy.Action.Music)
        assertEquals(BackgroundWakePolicy.Action.Ask("what is the weather today"), BackgroundWakePolicy.route("what is the weather today", "Abhi", m))
        assertEquals(BackgroundWakePolicy.Action.Nothing, BackgroundWakePolicy.route("", "Abhi", m))
        assertEquals(BackgroundWakePolicy.Action.Nothing, BackgroundWakePolicy.route("hey abhi", "Abhi", m))
    }

    // ---------------------------------------------------------------- source guarantees
    @Test fun manifestAndSource() {
        val manifest = File("src/main/AndroidManifest.xml").readText()
        val svc = Regex("<service\\s+android:name=\"\\.voice\\.BackgroundWakeService\"[^>]*/>").find(manifest)?.value
        assertTrue(svc != null && svc.contains("android:exported=\"false\"") && svc.contains("android:foregroundServiceType=\"microphone\""))
        for (bad in listOf("SYSTEM_ALERT_WINDOW", "BIND_ACCESSIBILITY_SERVICE", "RECEIVE_BOOT_COMPLETED\" />", "WAKE_LOCK\" />")) assertFalse(bad, manifest.contains("android.permission.$bad"))
        val src = File("src/main/java/ai/abhify/android/voice/BackgroundWake.kt").readText()
        assertTrue(src.contains("START_NOT_STICKY") && !src.contains("START_STICKY\n"))                       // never restarts from the background
        assertTrue(src.contains("FOREGROUND_SERVICE_TYPE_MICROPHONE") && src.contains("\"Stop\", stop"))
        assertTrue(src.contains("if (appVisible) { pauseMic(); return }"))                                    // never two listeners
        for (bad in listOf("HybridAi", "chatFull", "SpeechRecognizer", "http", "db.", "memory")) assertFalse(bad, src.contains(bad))   // no AI, no cloud recogniser, no saving
        assertFalse(File("src/main/java/ai/abhify/android/music/VolumeCore.kt").readText().contains("http"))
        // the switch is off by default and is offered only with the wake word and Vosk
        assertTrue(File("src/main/java/ai/abhify/android/ui/VoiceScreens.kt").readText().contains("s.backgroundWake, enabled = s.wakeWord && vm.voskInstalled.value"))
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("BackgroundWakeService.setAppVisible(false)") && vm.contains("BackgroundWakeService.setAppVisible(true)"))
    }
}
