package ai.abhify.android

import ai.abhify.android.MusicControl91Test.FakePlatform
import ai.abhify.android.MusicControl91Test.FakeSession
import ai.abhify.android.MusicControl91Test.MemKV
import ai.abhify.android.music.AppIdentity
import ai.abhify.android.music.ApprovedMusicAppRegistry
import ai.abhify.android.music.KnownMusicApps
import ai.abhify.android.music.MusicCmd
import ai.abhify.android.music.MusicCommandRouter
import ai.abhify.android.music.MusicIntent
import ai.abhify.android.music.Outcome
import ai.abhify.android.music.PlayState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * 9.2 regression: on the owner's phone "hay abhi can you open the YouTube prevents and play some music" went to the AI
 * ("as an AI language model I can't…"). Simulated sessions; the real apps are checked on the phone.
 */
class MusicFix92Test {
    private val YT = "com.google.android.youtube"; private val YTM = "com.google.android.apps.youtube.music"; private val SPOTIFY = "com.spotify.music"

    private fun setup(installed: Set<String>): Triple<FakePlatform, ApprovedMusicAppRegistry, MusicCommandRouter> {
        val p = FakePlatform().apply { this.installed = installed; installed.forEach { certs[it] = "c-$it" } }
        val reg = ApprovedMusicAppRegistry(MemKV())
        return Triple(p, reg, MusicCommandRouter(p, reg, sleep = {}))
    }

    @Test fun theOwnersSentenceIsAMusicCommand() {
        val r = MusicIntent.parse("hay abhi can you open the YouTube prevents and play some music")!!
        assertEquals(MusicCmd.PLAY, r.cmd); assertEquals(YT, KnownMusicApps.byName(r.app!!))
        fun c(t: String) = MusicIntent.parse(t)
        assertEquals(MusicCmd.PLAY, c("Hey Abhi, could you please play some music on Spotify for me")!!.cmd)
        assertEquals(MusicCmd.PLAY, c("open youtube music and play songs")!!.cmd)
        assertEquals(YTM, KnownMusicApps.byName(c("open youtube music and play songs")!!.app!!))
        assertEquals(MusicCmd.OPEN, c("hi abhi open the YouTube app")!!.cmd)
        assertEquals(YT, KnownMusicApps.byName(c("hi abhi open the YouTube app")!!.app!!))
        assertEquals(MusicCmd.PLAY, c("play something")!!.cmd)
        assertEquals(MusicCmd.PAUSE, c("abhi pause the music please")!!.cmd)
        // still not music: ordinary chat stays with the AI
        for (t in listOf("I gave you access about YouTube", "can you open the door and play a game", "what is the history of music",
            "hey abhi can you explain how YouTube recommends videos", "open settings"))
            assertNull(t, c(t)?.takeIf { it.app == null || KnownMusicApps.byName(it.app!!) != null })
    }

    @Test fun namedAppIsStartedWithPlayFromSearchAndConfirmedWhenItPlays() {
        val (p, _, r) = setup(setOf(YT))
        p.searchable = setOf(YT)
        p.onSearch = { pkg -> p.sessions += FakeSession(pkg, "YouTube", state = PlayState.PLAYING) }
        val out = r.handle(MusicIntent.parse("hay abhi can you open the YouTube prevents and play some music")!!)
        assertEquals(Outcome.CONFIRMED, out.outcome); assertEquals(listOf(YT), p.searched)
        assertEquals("Playing on YouTube.", out.text.replace("com.google.android.youtube", "YouTube"))
    }

    @Test fun startedButNotSeenPlayingIsReportedHonestly() {
        val (p, _, r) = setup(setOf(SPOTIFY)); p.searchable = setOf(SPOTIFY)
        val out = r.handle(MusicIntent.parse("play music on spotify")!!)
        assertEquals(Outcome.SENT, out.outcome); assertTrue(out.text.contains("hasn't started yet"))
    }

    @Test fun appWithoutPlayFromSearchIsOpenedAndSaysSo() {
        val (p, _, r) = setup(setOf(YT))                                                              // YouTube doesn't take the request
        val out = r.handle(MusicIntent.parse("open youtube and play some music")!!)
        assertEquals(Outcome.OPENED, out.outcome); assertEquals(listOf<String?>(YT), p.opened); assertTrue(out.text.contains("pick something"))
    }

    @Test fun youtubeAndYoutubeMusicStandInForEachOther() {
        val (p, _, r) = setup(setOf(YTM)); p.searchable = setOf(YTM)
        r.handle(MusicIntent.parse("open youtube and play some music")!!)
        assertEquals(listOf(YTM), p.searched)                                                         // only YouTube Music is installed
        assertEquals(Outcome.OPENED, r.handle(MusicIntent.Request(MusicCmd.OPEN, "YouTube")).outcome); assertEquals(listOf<String?>(YTM), p.opened)
    }

    @Test fun deniedAppIsNeverStartedAndPlainPlayStillOpensNothing() {
        val (p, reg, r) = setup(setOf(YT, SPOTIFY)); p.searchable = setOf(YT, SPOTIFY)
        reg.deny(YT, "YouTube", 1)
        assertEquals(Outcome.DENIED, r.handle(MusicIntent.parse("open youtube and play some music")!!).outcome)
        assertTrue(p.searched.isEmpty() && p.opened.isEmpty())
        reg.allow(AppIdentity(SPOTIFY, "Spotify", "c-$SPOTIFY", 1), 1)
        assertEquals(Outcome.NO_SESSION, r.handle(MusicIntent.parse("play music")!!).outcome)       // 9.1 rule: never opened by itself
        assertTrue(p.searched.isEmpty() && p.opened.isEmpty())
    }

    @Test fun anOpenButUnapprovedSessionStillNeedsApproval() {
        val (p, _, r) = setup(setOf(YT)); p.searchable = setOf(YT)
        val s = FakeSession(YT, "YouTube").also { p.sessions += it }
        assertEquals(Outcome.NEEDS_APPROVAL, r.handle(MusicIntent.parse("open youtube and play some music")!!).outcome)
        assertTrue(s.sent.isEmpty() && p.searched.isEmpty())
    }

    @Test fun withoutMediaAccessANamedAppCanStillBeAskedToPlay() {
        val (p, _, r) = setup(setOf(SPOTIFY)); p.searchable = setOf(SPOTIFY); p.access = false
        val out = r.handle(MusicIntent.parse("play music on spotify")!!)
        assertEquals(Outcome.SENT, out.outcome); assertTrue(out.text.contains("can't confirm"))
        assertEquals(Outcome.NO_ACCESS, r.handle(MusicIntent.parse("pause")!!).outcome)            // controlling still needs access
    }
}
