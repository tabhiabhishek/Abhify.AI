package ai.abhify.android

import ai.abhify.android.MusicControl91Test.FakePlatform
import ai.abhify.android.MusicControl91Test.FakeSession
import ai.abhify.android.MusicControl91Test.MemKV
import ai.abhify.android.music.AppIdentity
import ai.abhify.android.music.ApprovedMusicAppRegistry
import ai.abhify.android.music.Cap
import ai.abhify.android.music.KnownMusicApps
import ai.abhify.android.music.MusicCmd
import ai.abhify.android.music.MusicCommandRouter
import ai.abhify.android.music.MusicIntent
import ai.abhify.android.music.Outcome
import ai.abhify.android.music.PlayState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * 9.2 (owner's phone, 2026-12-15 ADB report): YouTube ReVanced (app.revanced.android.youtube) next to the original YouTube
 * (com.google.android.youtube, enabled) and InterTune (dev.skye.intertune). The report showed: Android lets Abhify see all three;
 * ReVanced and InterTune accept "play from search"; ReVanced's session offers play, pause, next, previous and seek; Abhify's
 * Notification access was OFF. Root causes fixed here: "youtube revanced" opened the original YouTube (only the word "youtube"
 * was matched), apps not known by name (InterTune) weren't recognised, and "resume playing" went to the AI.
 * SIMULATED: these tests use a fake platform with the phone's packages; they are not a physical-device test.
 */
class MusicReVanced92Test {
    private val YT = "com.google.android.youtube"; private val RV = "app.revanced.android.youtube"; private val IT = "dev.skye.intertune"
    private val MP = "com.miui.player"

    /** [rvLabel]: what Android calls ReVanced (it may be just "YouTube"). */
    private fun setup(rvLabel: String = "YouTube"): Triple<FakePlatform, ApprovedMusicAppRegistry, MusicCommandRouter> {
        val p = FakePlatform().apply {
            installed = setOf(YT, RV, IT, MP); searchable = setOf(YT, RV, IT)
            certs[YT] = "c-yt"; certs[RV] = "c-rv"; certs[IT] = "c-it"
            apps = listOf(YT to "YouTube", RV to rvLabel, IT to "InterTune", MP to "Music")
        }
        val reg = ApprovedMusicAppRegistry(MemKV())
        return Triple(p, reg, MusicCommandRouter(p, reg, sleep = {}))
    }
    private fun parse(r: MusicCommandRouter, t: String) = MusicIntent.parse(t, "Abhi") { r.knows(it) }
    private fun allow(reg: ApprovedMusicAppRegistry, pkg: String, cert: String) = reg.allow(AppIdentity(pkg, pkg, cert, 1), 1)

    @Test fun theSixSentencesFromThePhoneTestAreMusicCommands() {
        val (_, _, r) = setup()
        assertEquals(MusicCmd.OPEN, parse(r, "Hey Abhi, open YouTube ReVanced.")!!.cmd)
        assertEquals(MusicCmd.PLAY, parse(r, "hey abhi play some music on youtube revanced")!!.cmd)
        assertEquals(MusicCmd.PAUSE, parse(r, "Hey Abhi, pause the music.")!!.cmd)
        assertEquals(MusicCmd.PLAY, parse(r, "Hey Abhi, resume playing.")!!.cmd)                  // went to the AI before
        assertEquals(MusicCmd.NOW_PLAYING, parse(r, "Hey Abhi, what's playing?")!!.cmd)
        assertEquals(MusicCmd.NEXT, parse(r, "Hey Abhi, play the next track.")!!.cmd)
        for (t in listOf("continue playing", "keep playing", "start playing the music", "resume playing on youtube revanced"))
            assertEquals(t, MusicCmd.PLAY, MusicIntent.parse(t)!!.cmd)
        for (t in listOf("start the car", "keep going with the plan", "continue the story"))
            assertNull(t, MusicIntent.parse(t))
    }

    @Test fun youtubeRevancedIsNeverTheOriginalYouTube() {
        for (label in listOf("YouTube", "YouTube ReVanced")) {                                   // whatever Android calls it
            val (p, _, r) = setup(label)
            assertEquals(Outcome.OPENED, r.handle(parse(r, "open youtube revanced")!!).outcome)
            assertEquals(listOf<String?>(RV), p.opened)
            assertEquals(RV, r.resolveApp("the YouTube ReVanced app", emptyList()))
        }
    }

    @Test fun appsNotKnownByNameAreFoundOnThePhone() {
        val (p, _, r) = setup()
        assertNull(MusicIntent.parse("open intertune"))                                         // the static list doesn't know it
        assertEquals(Outcome.OPENED, r.handle(parse(r, "open intertune")!!).outcome)
        assertEquals(listOf<String?>(IT), p.opened)
        assertNull(parse(r, "open telegram"))                                                   // not a music app: stays with the AI
        assertNull(parse(r, "open settings"))
    }

    @Test fun plainYoutubePrefersThePlayingAppThenTheApprovedOne() {
        val (p, reg, r) = setup()
        assertEquals(YT, r.resolveApp("youtube", emptyList()))                                    // nothing playing or approved: the original
        allow(reg, RV, "c-rv")
        assertEquals(RV, r.resolveApp("youtube", emptyList()))                                   // the approved one
        p.sessions += FakeSession(YT, "YouTube", state = PlayState.PLAYING)
        reg.revoke(RV)
        assertEquals(YT, r.resolveApp("youtube", r.live()))                                       // the one playing now
    }

    @Test fun playOnRevancedWithoutAccessIsAskedButNeverClaimed() {
        val (p, _, r) = setup()
        p.access = false
        val res = r.handle(parse(r, "hey abhi play some music on youtube revanced")!!)
        assertEquals(Outcome.SENT, res.outcome); assertEquals(listOf(RV), p.searched)
        assertFalse(res.text.startsWith("Playing"))                                              // no confirmation without access
    }

    @Test fun withoutAccessTheReplyExplainsRestrictedSettings() {
        val (p, _, r) = setup()
        p.access = false
        val res = r.handle(parse(r, "pause the music")!!)
        assertEquals(Outcome.NO_ACCESS, res.outcome); assertTrue(res.text.contains("Allow restricted settings"))
    }

    @Test fun approvedRevancedSessionIsControlledAndConfirmed() {
        val (p, reg, r) = setup()
        // the phone's session: PAUSED, actions = play, pause, next, previous, seek
        val s = FakeSession(RV, "YouTube", caps = setOf(Cap.PLAY, Cap.PAUSE, Cap.NEXT, Cap.PREVIOUS, Cap.SEEK, Cap.METADATA)).also { p.sessions += it }
        assertEquals(Outcome.NEEDS_APPROVAL, r.handle(parse(r, "resume playing")!!).outcome); assertTrue(s.sent.isEmpty())
        allow(reg, RV, "c-rv")
        assertEquals(Outcome.CONFIRMED, r.handle(parse(r, "resume playing")!!).outcome); assertEquals(PlayState.PLAYING, s.state)
        assertEquals(Outcome.CONFIRMED, r.handle(parse(r, "pause the music")!!).outcome); assertEquals(PlayState.PAUSED, s.state)
        assertEquals(Outcome.CONFIRMED, r.handle(parse(r, "play the next track")!!).outcome)
        assertEquals(Outcome.INFO, r.handle(parse(r, "what's playing")!!).outcome)
        assertEquals(listOf(MusicCmd.PLAY, MusicCmd.PAUSE, MusicCmd.NEXT), s.sent)
    }

    @Test fun approvalIsBoundToTheRightPackage() {
        val (p, reg, r) = setup()
        allow(reg, YT, "c-yt")                                                                   // the ORIGINAL YouTube allowed
        val s = FakeSession(RV, "YouTube").also { p.sessions += it }
        assertEquals(Outcome.NEEDS_APPROVAL, r.handle(parse(r, "pause the music on youtube revanced")!!).outcome)
        assertTrue(s.sent.isEmpty())                                                              // ReVanced still needs its own Allow
    }

    @Test fun unsupportedControlsAreSaidNotFaked() {
        val (p, reg, r) = setup()
        val s = FakeSession(RV, "YouTube", caps = setOf(Cap.PLAY, Cap.PAUSE)).also { p.sessions += it }
        allow(reg, RV, "c-rv")
        assertEquals(Outcome.UNSUPPORTED, r.handle(parse(r, "play the next track")!!).outcome); assertTrue(s.sent.isEmpty())
    }

    @Test fun openingIsNeverReportedAsPlaying() {
        val (p, _, r) = setup()
        val res = r.handle(parse(r, "open youtube revanced")!!)
        assertEquals(Outcome.OPENED, res.outcome); assertFalse(res.text.contains("Playing")); assertTrue(p.sessions.isEmpty())
    }

    @Test fun twoPlayingSessionsTheNamedOneIsUsed() {
        val (p, reg, r) = setup()
        val yt = FakeSession(YT, "YouTube", state = PlayState.PLAYING).also { p.sessions += it }
        val rv = FakeSession(RV, "YouTube", state = PlayState.PLAYING).also { p.sessions += it }
        allow(reg, YT, "c-yt"); allow(reg, RV, "c-rv")
        assertEquals(Outcome.ASK_WHICH, r.handle(parse(r, "pause the music")!!).outcome)          // unnamed: it asks, never guesses
        assertEquals(Outcome.CONFIRMED, r.handle(parse(r, "pause the music on youtube revanced")!!).outcome)
        assertTrue(yt.sent.isEmpty()); assertEquals(listOf(MusicCmd.PAUSE), rv.sent)
    }

    @Test fun matchNeedsEveryWordAndPrefersTheExactName() {
        val c = listOf("com.google.android.youtube" to "YouTube", "app.revanced.android.youtube" to "YouTube ReVanced",
            "com.google.android.apps.youtube.music" to "YouTube Music")
        assertEquals(listOf("com.google.android.youtube"), KnownMusicApps.match("youtube", c).take(1))
        assertEquals(listOf("app.revanced.android.youtube"), KnownMusicApps.match("youtube revanced", c))
        assertEquals(listOf("com.google.android.apps.youtube.music"), KnownMusicApps.match("yt music", c))
        assertTrue(KnownMusicApps.match("spotify", c).isEmpty())
    }

    /** 9.2 (owner's screenshots, dev.3): what speech recognition and typing really produced; all went to the AI before. */
    @Test fun theScreenshotSentencesReachMusicControl() {
        val (p, _, r) = setup()
        p.access = false
        for (t in listOf("hai abhi open YouTube revengeance app and play some music", "hai abhi open YouTube vance app and play some music")) {
            val req = parse(r, t)!!
            assertEquals(t, MusicCmd.PLAY, req.cmd)
            assertEquals(t, RV, r.resolveApp(req.app!!, emptyList()))                             // ReVanced, never the original
        }
        val m = parse(r, "hai abhi open music app and play some music")!!
        assertEquals(MusicCmd.PLAY, m.cmd); assertEquals(MP, r.resolveApp(m.app!!, emptyList()))   // the phone's Music player
        assertEquals(Outcome.OPENED, r.handle(m).outcome); assertEquals(listOf<String?>(MP), p.opened)   // it can't take "play": opened, not "Playing"
        for (t in listOf("hy abhi pause the music", "hiya abi what's playing", "hai, Abhi, play the next track")) assertTrue(t, parse(r, t) != null)
    }

    @Test fun speechRecognitionSpellingsOfRevanced() {
        val (_, _, r) = setup()
        for (name in listOf("youtube revanced", "youtube revance", "youtube re vanced", "youtube revenge", "YouTube revengeance", "youtube vance"))
            assertEquals(name, RV, r.resolveApp(name, emptyList()))
        assertEquals(IT, r.resolveApp("outertune", emptyList()))                                    // the app's other name
        assertNull(r.resolveApp("telegram", emptyList()))
        assertFalse(KnownMusicApps.similar("yt", "youtube")); assertFalse(KnownMusicApps.similar("music", "magic"))
    }
}
