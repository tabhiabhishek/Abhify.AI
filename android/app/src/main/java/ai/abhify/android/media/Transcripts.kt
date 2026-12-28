package ai.abhify.android.media

/**
 * 9.9 dev.3: transcripts on the phone (pure rules; tested on the JVM).
 * - [TranscriptDoc]: a transcript is kept in the Library as a document of kind "Transcript" whose text is the same Markdown
 *   the Windows app exports (backend transcripts.markdown; pinned by media_cases.json "markdown"), so it is searchable,
 *   indexed for "Ask your documents", and imports back with its times. Additive: a new value in the existing kind column.
 * - [AudioChunks]: decoded audio is split at pauses into short pieces, each recognised on its own, so each line has an
 *   exact start time.
 * - [Resampler]: any decoded rate and channel count to 16 kHz mono PCM, as the recognizer is told.
 * - [PhoneSupport]: whether this phone can transcribe a file on the device (D8, revised 2026-12-23): checked each time,
 *   so an Android update or a better phone turns it on with nothing to reinstall.
 */
object TranscriptDoc {
    const val KIND = "Transcript"
    const val CELL = "media.transcripts.local"
    val IMPORT_EXT = setOf("srt", "vtt", "txt", "md")
    const val IMPORT_MAX_BYTES = 5 * 1024 * 1024

    data class Scene(val start: Double, val end: Double, val text: String? = null)

    fun markdown(name: String, segments: List<MediaCore.Segment>, timed: Boolean, language: String?, duration: Double, scenes: List<Scene> = emptyList()): String {
        if (!timed) return "# Transcript: $name\n\n" + segments.joinToString("\n\n") { it.text } + "\n"
        val secs = MediaCore.sections(segments)
        val head = "# Transcript: $name\n\n_Length ${MediaCore.clock(duration)} · language ${language ?: "unknown"}_\n\n"
        val outline = if (secs.size > 1) "_Sections: " + secs.joinToString(" · ") { "${it.time} ${it.title}" } + "_\n\n" else ""
        val sc = if (scenes.isNotEmpty()) "_Scenes: " + scenes.joinToString(" · ") { "${MediaCore.clock(it.start)}${if (it.text != null) " ${it.text}" else ""}" } + "_\n\n" else ""
        return head + outline + sc + segments.joinToString("\n") { "[${MediaCore.clock(it.start)}] ${it.text}" } + "\n"
    }

    /** A saved transcript's text back into lines with times (or untimed paragraphs). */
    fun read(text: String): MediaCore.Transcript = MediaCore.parseTranscript(text)

    /** The document name for an imported or transcribed file: no extension, at most 200 characters. */
    fun name(file: String): String = file.substringBeforeLast('.').replace(Regex("\\s+"), " ").trim().take(200).ifEmpty { "Transcript" }

    /** A file name for an export: no characters other apps' file systems refuse, at most 80 characters. */
    fun fileBase(name: String): String = name.replace(Regex("[\\\\/:*?\"<>|]+"), " ").replace(Regex("\\s+"), " ").trim().take(80).ifEmpty { "transcript" }

    fun duration(segments: List<MediaCore.Segment>): Double = segments.maxOfOrNull { it.end } ?: 0.0
}

/** Splits audio into pieces at pauses. [levels] = loudness (RMS, 0..1) of each [frameMs] frame. Returns frame ranges [from, to). */
object AudioChunks {
    const val FRAME_MS = 30
    const val MIN_MS = 4_000          // a piece is at least this long before a pause may end it ...
    const val MAX_MS = 20_000         // ... and never longer than this
    const val PAUSE_MS = 300          // the silence that counts as a pause
    const val SPEECH_MS = 240         // a piece with less sound than this is skipped (silence)

    /** Below this a frame counts as quiet: 10% of the way from the noise floor (5th percentile) to typical speech (90th). */
    fun silenceLevel(levels: FloatArray): Float {
        if (levels.isEmpty()) return 0.008f
        val sorted = levels.sorted()
        fun pct(p: Double) = sorted[(sorted.size * p).toInt().coerceAtMost(sorted.size - 1)]
        val floor = pct(0.05)
        return maxOf(0.008f, floor + (pct(0.9) - floor) * 0.1f)
    }

    fun split(levels: FloatArray, frameMs: Int = FRAME_MS, minMs: Int = MIN_MS, maxMs: Int = MAX_MS, pauseMs: Int = PAUSE_MS): List<IntRange> {
        val quiet = silenceLevel(levels)
        val minF = minMs / frameMs; val maxF = maxMs / frameMs; val pauseF = maxOf(1, pauseMs / frameMs); val speechF = maxOf(1, SPEECH_MS / frameMs)
        val out = ArrayList<IntRange>()
        var start = 0; var run = 0; var i = 0
        fun emit(end: Int) {
            if (end > start && (start until end).count { levels[it] >= quiet } >= speechF) out += start until end
            start = end
        }
        while (i < levels.size) {
            run = if (levels[i] < quiet) run + 1 else 0
            val len = i + 1 - start
            if (len >= minF && run >= pauseF) { emit(i + 1 - run / 2); run = 0 }
            else if (len >= maxF) { emit(i + 1); run = 0 }
            i++
        }
        emit(levels.size)
        return out
    }
}

/** Streaming linear resampler and down-mixer to mono 16-bit PCM. */
class Resampler(private val inRate: Int, private val channels: Int, private val outRate: Int = 16_000) {
    private val step = inRate.toDouble() / outRate
    private var t = 0.0                 // position of the next output sample, in input frames (global)
    private var base = 0L               // global index of the current buffer's first frame
    private var prev = 0.0              // the last mono sample of the previous buffer

    /** [pcm] interleaved 16-bit samples ([channels] per frame). Returns the mono samples at [outRate]. */
    fun push(pcm: ShortArray, count: Int = pcm.size): ShortArray {
        val frames = count / channels
        if (frames == 0) return ShortArray(0)
        val mono = DoubleArray(frames) { f -> var s = 0.0; for (c in 0 until channels) s += pcm[f * channels + c]; s / channels }
        val out = ArrayList<Short>((frames / step).toInt() + 2)
        val end = base + frames - 1
        while (t <= end) {
            val i = kotlin.math.floor(t).toLong(); val frac = t - i
            val s0 = if (i < base) prev else mono[(i - base).toInt()]
            val s1 = if (i + 1 <= end) mono[(i + 1 - base).toInt()] else if (frac == 0.0) s0 else break
            out += (s0 + (s1 - s0) * frac).toInt().coerceIn(-32768, 32767).toShort()
            t += step
        }
        prev = mono[frames - 1]; base += frames
        return out.toShortArray()
    }
}

/** D8 (revised): whether the phone can transcribe an audio file on the device, and why not. */
object PhoneSupport {
    const val MIN_SDK = 33            // Android 13: the recognizer can read an audio file instead of the microphone

    data class Decision(val ok: Boolean, val reason: String)

    /**
     * [sdk] Android version; [onDevice] the phone has an on-device recognizer; [failedOn] the system build on which a
     * file transcription last failed for lack of support (null = never), [build] this system build.
     */
    fun decide(sdk: Int, onDevice: Boolean, failedOn: String?, build: String): Decision = when {
        sdk < MIN_SDK -> Decision(false, "Transcribing a recording on the phone needs Android 13 or later (this phone has an older version). Add a subtitle or transcript file instead, or transcribe it with Abhify on your computer.")
        !onDevice -> Decision(false, "This phone has no on-device speech recognizer, so recordings can't be transcribed on it (Abhify never sends audio online). Add a subtitle or transcript file instead, or use Abhify on your computer.")
        failedOn != null && failedOn == build -> Decision(false, "This phone's speech recognizer didn't accept audio files last time. Add a subtitle or transcript file instead. After an Android update Abhify tries again by itself.")
        else -> Decision(true, "Transcribed on this phone by its own on-device speech recognizer. The audio isn't kept or sent anywhere.")
    }

    /** The recognizer's language tag for the choice ("auto" = the phone's language). */
    fun languageTag(choice: String, phone: String): String = when (choice) { "hi" -> "hi-IN"; "en" -> if (phone.startsWith("en")) phone else "en-IN"; else -> phone }
}
