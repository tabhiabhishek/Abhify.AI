package ai.abhify.android

import ai.abhify.android.MusicControl91Test.FakePlatform
import ai.abhify.android.MusicControl91Test.MemKV
import ai.abhify.android.music.ApprovedMusicAppRegistry
import ai.abhify.android.music.MusicCmd
import ai.abhify.android.music.MusicCommandRouter
import ai.abhify.android.music.MusicIntent
import ai.abhify.android.music.NO_ACCESS_TEXT
import ai.abhify.android.music.Outcome
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 9.3 (owner's phone, sideloaded APK, Android 13+): "next track" kept sending the owner to "Allow restricted settings" and
 * the track never changed, because next/previous/pause needed Notification access. Without access they now go as a media
 * button (headset-style, no permission). Simulated platform; the real phone is checked by the owner.
 */
class MusicMediaKey93Test {
    /** The fake platform plus a media button that records what was pressed. */
    private class KeyPlatform(var keyWorks: Boolean = true) : MusicControl91Test.FakePlatform() {
        val keys = mutableListOf<MusicCmd>()
        override fun mediaKey(cmd: MusicCmd): Boolean { if (keyWorks) keys += cmd; return keyWorks }
    }

    private fun router(p: FakePlatform) = MusicCommandRouter(p, ApprovedMusicAppRegistry(MemKV()), sleep = {})

    @Test fun withoutAccessNextPreviousPauseAndPlayGoAsAMediaButton() {
        val p = KeyPlatform().apply { access = false }
        val r = router(p)
        for ((said, cmd) in listOf("next track" to MusicCmd.NEXT, "previous song" to MusicCmd.PREVIOUS, "pause the music" to MusicCmd.PAUSE, "resume music" to MusicCmd.PLAY)) {
            val req = MusicIntent.parse(said)!!
            assertEquals(said, cmd, req.cmd)
            val out = r.handle(req)
            assertEquals(said, Outcome.SENT, out.outcome)
            assertTrue(said, out.text.contains("like a headset button") && out.text.contains("can't see the song or confirm"))   // honest: not confirmed
            assertFalse(said, out.text.contains("Allow restricted settings"))                                                    // no settings detour
        }
        assertEquals(listOf(MusicCmd.NEXT, MusicCmd.PREVIOUS, MusicCmd.PAUSE, MusicCmd.PLAY), p.keys)
    }

    @Test fun withAccessTheApprovedSessionPathIsUnchanged() {
        val p = KeyPlatform().apply { access = true }
        router(p).handle(MusicIntent.parse("next track")!!)
        assertTrue(p.keys.isEmpty())                                                     // the session path (with track info) is used
    }

    @Test fun whatNeedsAccessStillSaysSoWithBothAndroidSteps() {
        val p = KeyPlatform().apply { access = false }
        val r = router(p)
        val now = r.handle(MusicIntent.parse("what's playing")!!)
        assertEquals(Outcome.NO_ACCESS, now.outcome)
        assertTrue(p.keys.isEmpty())
        // both steps: allowing restricted settings alone doesn't turn access on (the owner allowed it and was asked again)
        assertTrue(NO_ACCESS_TEXT.contains("1. Android Settings → Apps → Abhify.AI → ⋮ → Allow restricted settings") &&
            NO_ACCESS_TEXT.contains("2. Then go back and turn on Notification access"))
        assertTrue(NO_ACCESS_TEXT.contains("Next, previous, pause and play work without it"))
        // a media button that can't be sent falls back to the honest "needs access" answer
        val q = KeyPlatform(keyWorks = false).apply { access = false }
        assertEquals(Outcome.NO_ACCESS, router(q).handle(MusicIntent.parse("next track")!!).outcome)
    }

    @Test fun theMediaButtonNeedsNoNewPermission() {
        val src = File("src/main/java/ai/abhify/android/music/AndroidMusic.kt").readText()
        assertTrue(src.contains("audio.dispatchMediaKeyEvent(android.view.KeyEvent(t, t, android.view.KeyEvent.ACTION_DOWN, code, 0))"))
        assertTrue(src.contains("audio.dispatchMediaKeyEvent(android.view.KeyEvent(t, t, android.view.KeyEvent.ACTION_UP, code, 0))"))
        val manifest = File("src/main/AndroidManifest.xml").readText()
        assertFalse(manifest.contains("MEDIA_CONTENT_CONTROL") || manifest.contains("QUERY_ALL_PACKAGES") || manifest.contains("BIND_ACCESSIBILITY_SERVICE"))
        // the access screen explains it is optional and the two Android steps
        val screen = File("src/main/java/ai/abhify/android/ui/Music91.kt").readText()
        assertTrue(screen.contains("next, previous, pause and play already work without it") && screen.contains("step 1 alone doesn't turn it on"))
    }
}
