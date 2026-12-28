package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.brain.ConsentPolicy
import ai.abhify.android.media.AudioChunks
import ai.abhify.android.media.MediaCore
import ai.abhify.android.media.PhoneSupport
import ai.abhify.android.media.Resampler
import ai.abhify.android.media.TranscriptDoc
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.9 dev.3 (phone): transcripts kept as Library documents in the Windows app's .md layout, the pieces audio is split
 *  into, resampling to 16 kHz mono, and when the phone may transcribe a file itself (D8, revised). */
@Suppress("UNCHECKED_CAST")
class Transcripts99Test {
    private val root: File = run {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/media_cases.json").isFile) d = d.parentFile
        d!!
    }
    private val cases = WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/media_cases.json").readText())) as Map<String, Any?>
    private fun num(v: Any?) = (v as Number).toDouble()

    @Test fun theMarkdownIsTheSameAsTheWindowsApps() {
        for (c in cases["markdown"] as List<Map<String, Any?>>) {
            val r = c["record"] as Map<String, Any?>
            val segs = (r["segments"] as List<Map<String, Any?>>).map { MediaCore.Segment(num(it["start"]), num(it["end"]), it["text"] as String) }
            val scenes = (r["scenes"] as List<Map<String, Any?>>).map { TranscriptDoc.Scene(num(it["start"]), num(it["end"]), it["text"] as String?) }
            val md = TranscriptDoc.markdown(r["name"] as String, segs, r["timed"] as Boolean, r["language"] as String?, num(r["duration"]), scenes)
            assertEquals(r["name"].toString(), c["markdown"], md)
            val back = TranscriptDoc.read(md)                                       // a saved transcript reads back with its times
            assertEquals(r["timed"], back.timed)
            if (back.timed) assertEquals(segs.map { kotlin.math.floor(it.start) }, back.segments.map { it.start })   // .md keeps whole seconds
        }
        assertEquals("a b c d", TranscriptDoc.fileBase("a/b: c?  d")); assertEquals("lecture week 3", TranscriptDoc.name("lecture   week 3.mp4"))
    }

    @Test fun audioIsSplitAtPausesIntoShortPieces() {
        val f = AudioChunks.FRAME_MS
        fun frames(ms: Int, level: Float) = FloatArray(ms / f) { level }
        // 6 s speech, 0.6 s pause, 3 s speech, 1 s pause, 30 s speech, 2 s silence
        val levels = frames(6000, 0.2f) + frames(600, 0.001f) + frames(3000, 0.2f) + frames(1000, 0.001f) + frames(30000, 0.2f) + frames(2000, 0.001f)
        val pieces = AudioChunks.split(levels)
        assertTrue(pieces.all { (it.last + 1 - it.first) * f <= AudioChunks.MAX_MS })
        assertEquals(0, pieces[0].first)
        val firstEnd = (pieces[0].last + 1) * f
        assertTrue("cut inside the first pause: $firstEnd", firstEnd in 6000..6600)              // a pause after 4 s ends a piece
        assertTrue(pieces.zipWithNext().all { (a, b) -> a.last + 1 == b.first || b.first > a.last })   // in order, never overlapping
        val covered = pieces.sumOf { it.last + 1 - it.first } * f
        assertTrue("speech kept: $covered", covered >= 39_000)
        assertEquals(emptyList<IntRange>(), AudioChunks.split(frames(5000, 0.0f)))              // silence alone: nothing to recognise
        assertEquals(emptyList<IntRange>(), AudioChunks.split(FloatArray(0)))
    }

    @Test fun resamplingKeepsTimeAndMixesToMono() {
        val r = Resampler(48_000, 2, 16_000)
        val second = ShortArray(48_000 * 2) { i -> if (i % 2 == 0) 1000 else 3000 }               // L=1000, R=3000 for 1 s
        var out = 0; var last: Short = 0
        for (k in 0 until 10) { val o = r.push(second.copyOfRange(k * 9600, (k + 1) * 9600)); out += o.size; if (o.isNotEmpty()) last = o.last() }
        assertTrue("16 kHz for 1 s: $out", out in 15_998..16_000)
        assertEquals(2000.toShort(), last)                                                      // the mean of both channels
        val same = Resampler(16_000, 1, 16_000).push(shortArrayOf(1, 2, 3, 4))
        assertEquals(listOf<Short>(1, 2, 3, 4), same.toList())
        val cd = Resampler(44_100, 1, 16_000); var n = 0
        for (k in 0 until 10) n += cd.push(ShortArray(4410) { 500 }).size                       // 1 s of 44.1 kHz in 10 buffers
        assertTrue("44.1 kHz to 16 kHz: $n", n in 15_998..16_000)
        assertEquals(0.008f, AudioChunks.silenceLevel(FloatArray(100)), 0f)
        assertTrue(AudioChunks.silenceLevel(FloatArray(90) { 0.2f } + FloatArray(10) { 0.001f }) in 0.015f..0.03f)   // mostly speech: still finds the pauses
    }

    @Test fun thePhoneTranscribesOnlyWhenItCan() {
        assertFalse(PhoneSupport.decide(32, true, null, "b1").ok)
        assertTrue(PhoneSupport.decide(32, true, null, "b1").reason.contains("Android 13"))
        assertFalse(PhoneSupport.decide(35, false, null, "b1").ok)
        assertTrue(PhoneSupport.decide(35, true, null, "b1").ok)
        assertFalse(PhoneSupport.decide(35, true, "b1", "b1").ok)                                // refused on this build: import only
        assertTrue(PhoneSupport.decide(35, true, "b1", "b2").ok)                                 // after an Android update: tried again
        assertEquals("hi-IN", PhoneSupport.languageTag("hi", "en-GB")); assertEquals("en-GB", PhoneSupport.languageTag("en", "en-GB"))
        assertEquals("en-IN", PhoneSupport.languageTag("en", "hi-IN")); assertEquals("hi-IN", PhoneSupport.languageTag("auto", "hi-IN"))
    }

    @Test fun chartThisFoldsSmallPieSlicesAndReadsFiles() {                                   // 9.9 dev.5
        val rows = MediaCore.rowsFromText("Item,Amount\nRent,12000\nFood,6000\nTravel,3000\nFees,2500\nBooks,800\nPhone,600\nGym,500\nGifts,400\nMisc,300\nTea,100")
        val pie = MediaCore.chartSeries(rows, "pie")!!
        val sl = ai.abhify.android.ui.ChartKit.pieSlices(pie)
        assertEquals(8, sl.size); assertEquals("Other (3)", sl.last().label); assertEquals(800.0, sl.last().value, 0.0); assertEquals(8, sl.last().slot)
        assertEquals(listOf(1, 2, 3, 4, 5, 6, 7), sl.dropLast(1).map { it.slot })                // fixed order, never cycled
        assertEquals(5.0, ai.abhify.android.ui.ChartKit.niceStep(17.0), 0.0); assertEquals(500.0, ai.abhify.android.ui.ChartKit.niceStep(2000.0), 0.0)
        assertEquals(listOf(listOf("Month", "Sales"), listOf("Jan", "10")), ai.abhify.android.ui.ChartKit.rows("t.csv", "Month,Sales\nJan,10".toByteArray()))
        assertEquals(listOf(listOf("Jan", "1,250")), ai.abhify.android.ui.ChartKit.rows("t.txt", "Jan 1,250".toByteArray()))
        assertEquals(8, ai.abhify.android.ui.ChartKit.LIGHT.size); assertEquals(8, ai.abhify.android.ui.ChartKit.DARK.size)
    }

    @Test fun onlyTheOnDeviceRecognizerAndNoNewPermission() {
        val src = File("src/main/java/ai/abhify/android/media/PhoneTranscriber.kt").readText()
        assertTrue("createOnDeviceSpeechRecognizer" in src && "EXTRA_AUDIO_SOURCE" in src)
        assertFalse("never the standard (possibly online) recognizer", "createSpeechRecognizer(" in src)
        assertTrue("pcm.delete()" in src)                                                         // the decoded audio is deleted
        val manifest = File("src/main/AndroidManifest.xml").readText()
        assertEquals(1, Regex("<uses-permission[^>]*RECORD_AUDIO").findAll(manifest).count())      // the existing permission, not a new one
        assertFalse("READ_MEDIA_AUDIO" in manifest || "READ_MEDIA_VIDEO" in manifest)             // files come from the system picker
        assertEquals(listOf("windows", "android", "web"), ConsentPolicy.CELLS[TranscriptDoc.CELL])
        val screen = File("src/main/java/ai/abhify/android/ui/TranscriptsScreen.kt").readText()
        assertTrue("if (!allowed()) { message.value" in screen)                                    // nothing is kept without the permission
        val search = File("src/main/java/ai/abhify/android/ui/V40State.kt").readText()                 // 9.9 dev.4 (D11)
        assertTrue("g.consent.allows(\"search.semantic.local\") && g.consent.allows(\"search.transcripts.local\")" in search)
        assertEquals(listOf("windows", "android", "web"), ConsentPolicy.CELLS["search.transcripts.local"])
        assertEquals(listOf("windows"), ConsentPolicy.CELLS["search.video_scenes.local"])
        assertTrue("transcript" in ai.abhify.android.workspace.ResearchCore.KINDS)
    }
}
