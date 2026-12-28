package ai.abhify.android.media

import android.content.Context
import android.content.Intent
import android.media.AudioFormat
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.annotation.RequiresApi
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.BufferedOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile
import java.nio.ByteOrder
import kotlin.coroutines.resume

/**
 * 9.9 dev.3 (D8, revised 2026-12-23): an audio file, or a video's sound track, transcribed on this phone.
 * 1. Android's own MediaExtractor + MediaCodec decode it to 16 kHz mono PCM in the app's cache (deleted afterwards);
 *    nothing new is installed or downloaded.
 * 2. [AudioChunks] splits it at pauses; each piece goes to the phone's **on-device** recognizer through
 *    RecognizerIntent.EXTRA_AUDIO_SOURCE (Android 13+). The standard recognizer, which may send audio online, is never
 *    used for files. Each line gets its piece's start time.
 * Support differs between phones: when the recognizer refuses audio files the build is remembered ([PhoneSupport]) and
 * tried again after an Android update.
 */
class PhoneTranscriber(private val context: Context) {
    /** [permanent]: the recognizer itself refuses audio files (remembered until the next Android update), not a missing language. */
    class Unsupported(message: String, val permanent: Boolean) : Exception(message)

    data class Progress(val step: String, val done: Int, val total: Int)
    data class Result(val segments: List<MediaCore.Segment>, val duration: Double, val skipped: Int)

    fun onDeviceAvailable(): Boolean = Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context)

    companion object {
        const val RATE = 16_000
        const val MAX_SECONDS = 2 * 3600
        const val PIECE_TIMEOUT_MS = 90_000L
        private const val FATAL_CODES = "5,9,11,12,13,14"       // client, permissions, server gone, language, cannot check
    }

    /** Decodes [uri] into [out] (16 kHz mono 16-bit little-endian). Returns the loudness of each 30 ms frame. */
    suspend fun decode(uri: Uri, out: File, onProgress: (Progress) -> Unit): FloatArray = withContext(Dispatchers.IO) {
        val ex = MediaExtractor()
        try {
            ex.setDataSource(context, uri, null)
            val track = (0 until ex.trackCount).firstOrNull { ex.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true }
                ?: throw IllegalArgumentException("This file has no sound track.")
            ex.selectTrack(track)
            val fmt = ex.getTrackFormat(track)
            val totalUs = if (fmt.containsKey(MediaFormat.KEY_DURATION)) fmt.getLong(MediaFormat.KEY_DURATION) else 0L
            if (totalUs > MAX_SECONDS * 1_000_000L) throw IllegalArgumentException("Recordings up to 2 hours can be transcribed on the phone.")
            val codec = MediaCodec.createDecoderByType(fmt.getString(MediaFormat.KEY_MIME)!!)
            val levels = ArrayList<Float>()
            var frameSum = 0.0; var frameN = 0
            val frameLen = RATE * AudioChunks.FRAME_MS / 1000
            try {
                codec.configure(fmt, null, null, 0); codec.start()
                var rate = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE); var ch = fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                var rs = Resampler(rate, ch, RATE)
                val info = MediaCodec.BufferInfo()
                var inDone = false; var outDone = false
                BufferedOutputStream(FileOutputStream(out), 1 shl 16).use { os ->
                    while (!outDone) {
                        ensureActive()
                        if (!inDone) {
                            val ix = codec.dequeueInputBuffer(10_000)
                            if (ix >= 0) {
                                val n = ex.readSampleData(codec.getInputBuffer(ix)!!, 0)
                                if (n < 0) { codec.queueInputBuffer(ix, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM); inDone = true }
                                else { codec.queueInputBuffer(ix, 0, n, ex.sampleTime, 0); ex.advance() }
                            }
                        }
                        val ox = codec.dequeueOutputBuffer(info, 10_000)
                        when {
                            ox == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                                val f = codec.outputFormat
                                if (f.containsKey(MediaFormat.KEY_PCM_ENCODING) && f.getInteger(MediaFormat.KEY_PCM_ENCODING) != AudioFormat.ENCODING_PCM_16BIT)
                                    throw IllegalArgumentException("This audio format can't be read on the phone.")
                                rate = f.getInteger(MediaFormat.KEY_SAMPLE_RATE); ch = f.getInteger(MediaFormat.KEY_CHANNEL_COUNT); rs = Resampler(rate, ch, RATE)
                            }
                            ox >= 0 -> {
                                if (info.size > 0) {
                                    val buf = codec.getOutputBuffer(ox)!!.order(ByteOrder.LITTLE_ENDIAN)
                                    buf.position(info.offset); buf.limit(info.offset + info.size)
                                    val pcm = ShortArray(info.size / 2).also { buf.asShortBuffer().get(it) }
                                    val mono = rs.push(pcm)
                                    val bytes = ByteArray(mono.size * 2)
                                    for ((k, s) in mono.withIndex()) {
                                        bytes[2 * k] = (s.toInt() and 0xff).toByte(); bytes[2 * k + 1] = (s.toInt() shr 8 and 0xff).toByte()
                                        val v = s / 32768.0; frameSum += v * v; frameN++
                                        if (frameN == frameLen) { levels += kotlin.math.sqrt(frameSum / frameN).toFloat(); frameSum = 0.0; frameN = 0 }
                                    }
                                    os.write(bytes)
                                    if (levels.size * AudioChunks.FRAME_MS > MAX_SECONDS * 1000) throw IllegalArgumentException("Recordings up to 2 hours can be transcribed on the phone.")
                                    if (totalUs > 0 && levels.size % 300 == 0) onProgress(Progress("Reading the audio…", (info.presentationTimeUs / 1_000_000).toInt(), (totalUs / 1_000_000).toInt()))
                                }
                                codec.releaseOutputBuffer(ox, false)
                                if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) outDone = true
                            }
                        }
                    }
                }
            } finally { runCatching { codec.stop() }; codec.release() }
            if (frameN > 0) levels += kotlin.math.sqrt(frameSum / frameN).toFloat()
            levels.toFloatArray()
        } finally { ex.release() }
    }

    /** Transcribes [uri] on the device. Throws [Unsupported] when this phone's recognizer can't read audio files. */
    @RequiresApi(33)
    suspend fun transcribe(uri: Uri, languageTag: String, onProgress: (Progress) -> Unit): Result {
        val dir = File(context.cacheDir, "transcribe").apply { mkdirs(); listFiles()?.forEach { it.delete() } }   // only our own leftovers
        val pcm = File(dir, "audio.pcm")
        try {
            val levels = decode(uri, pcm, onProgress)
            val pieces = AudioChunks.split(levels)
            val frameBytes = RATE * AudioChunks.FRAME_MS / 1000 * 2
            val segs = ArrayList<MediaCore.Segment>(); var skipped = 0
            val rec = withContext(Dispatchers.Main) { SpeechRecognizer.createOnDeviceSpeechRecognizer(context) }
            try {
                RandomAccessFile(pcm, "r").use { raf ->
                    for ((k, p) in pieces.withIndex()) {
                        onProgress(Progress("Transcribing on this phone…", k, pieces.size))
                        val bytes = ByteArray((p.last + 1 - p.first) * frameBytes)
                        raf.seek(p.first.toLong() * frameBytes); val n = raf.read(bytes).coerceAtLeast(0)
                        val text = recognise(rec, bytes, n, languageTag, first = segs.isEmpty() && skipped == 0)
                        val start = p.first * AudioChunks.FRAME_MS / 1000.0; val end = (p.last + 1) * AudioChunks.FRAME_MS / 1000.0
                        if (text.isNullOrBlank()) skipped++ else segs += MediaCore.Segment(start, end, text.trim())
                    }
                }
            } finally { withContext(Dispatchers.Main) { rec.destroy() } }
            return Result(segs, levels.size * AudioChunks.FRAME_MS / 1000.0, skipped)
        } finally { pcm.delete() }
    }

    /** One piece through the on-device recognizer. Null = nothing recognised. */
    @RequiresApi(33)
    private suspend fun recognise(rec: SpeechRecognizer, bytes: ByteArray, size: Int, languageTag: String, first: Boolean): String? {
        val pipe = ParcelFileDescriptor.createPipe()
        val writer = Thread {
            runCatching { ParcelFileDescriptor.AutoCloseOutputStream(pipe[1]).use { it.write(bytes, 0, size) } }
        }
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, languageTag)
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, pipe[0])
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, RATE)
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
            putExtra(RecognizerIntent.EXTRA_SEGMENTED_SESSION, RecognizerIntent.EXTRA_AUDIO_SOURCE)   // keep going until the piece ends
        }
        val parts = StringBuilder()
        val outcome = withTimeoutOrNull(PIECE_TIMEOUT_MS) {
            withContext(Dispatchers.Main) {
                suspendCancellableCoroutine<Int> { cont ->
                    fun done(code: Int) { if (cont.isActive) cont.resume(code) }
                    fun take(b: Bundle?) { b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.let { if (it.isNotBlank()) parts.append(it.trim()).append(' ') } }
                    rec.setRecognitionListener(object : RecognitionListener {
                        override fun onReadyForSpeech(params: Bundle?) {}
                        override fun onBeginningOfSpeech() {}
                        override fun onRmsChanged(rmsdB: Float) {}
                        override fun onBufferReceived(buffer: ByteArray?) {}
                        override fun onEndOfSpeech() {}
                        override fun onPartialResults(partialResults: Bundle?) {}
                        override fun onEvent(eventType: Int, params: Bundle?) {}
                        override fun onSegmentResults(segmentResults: Bundle) { take(segmentResults) }
                        override fun onEndOfSegmentedSession() { done(0) }
                        override fun onResults(results: Bundle?) { take(results); done(0) }
                        override fun onError(error: Int) { done(error) }
                    })
                    cont.invokeOnCancellation { runCatching { rec.cancel() } }
                    rec.startListening(intent)
                    writer.start()
                }
            }
        }
        runCatching { pipe[0].close() }; writer.join(2_000)
        val code = outcome ?: run { withContext(Dispatchers.Main) { rec.cancel() }; -1 }
        return when {
            code == 0 -> parts.toString().trim().ifEmpty { null }
            code == SpeechRecognizer.ERROR_NO_MATCH || code == SpeechRecognizer.ERROR_SPEECH_TIMEOUT || code == -1 -> null
            code.toString() in FATAL_CODES.split(",") && first -> throw Unsupported(unsupportedText(code), code == SpeechRecognizer.ERROR_CLIENT || code == SpeechRecognizer.ERROR_CANNOT_CHECK_SUPPORT)
            code.toString() in FATAL_CODES.split(",") -> throw IllegalStateException("The phone's speech recognizer stopped (${code}). The lines read so far are kept.")
            else -> null
        }
    }

    private fun unsupportedText(code: Int) = when (code) {
        SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE ->
            "The phone's on-device recognizer doesn't have this language offline. Add it in Android settings (Google → Voice → Offline speech recognition), or choose another language."
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "The speech recognizer needs the microphone permission (Abhify already asks for it for voice chat); nothing is recorded."
        else -> "This phone's on-device speech recognizer doesn't accept audio files (code $code). Add a subtitle or transcript file instead."
    }
}
