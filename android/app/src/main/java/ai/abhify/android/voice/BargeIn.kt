package ai.abhify.android.voice

/**
 * 8.11 voice interruption (barge-in): "has the user started talking while Abhi speaks?" Same rule as the Web app
 * (frontend/voice-core.js) and the reference (backend/tests/make_barge_cases.py); checked against barge_cases.json.
 * The microphone runs with Android's echo canceller (VOICE_COMMUNICATION + AcousticEchoCanceler); this is the second guard so
 * Abhi doesn't hear itself: the first 300 ms learn the level that is there anyway and only a level clearly above it
 * (3x, at least 0.02), held for 300 ms, counts. Pure: no audio here.
 */
class BargeIn {
    enum class Out { CALIBRATING, QUIET, RISING, BARGE }

    private var start = -1.0; private var floor = -1.0; private var run = -1.0; private var lastHi = 0.0

    /** [level]: RMS of the microphone (0..1); [now]: ms. */
    fun feed(level: Double, now: Double): Out {
        if (start < 0) start = now
        if (now - start < CALIB_MS) { floor = if (floor < 0) level else floor * 0.7 + level * 0.3; return Out.CALIBRATING }
        val f = minOf(maxOf(floor, 0.0), FLOOR_CAP)
        val thr = maxOf(MIN_LEVEL, f * FACTOR)
        if (level >= thr) {
            if (run < 0) run = now
            lastHi = now
            return if (now - run >= MIN_MS) Out.BARGE else Out.RISING
        }
        if (run >= 0 && now - lastHi <= GAP_MS) return Out.RISING
        run = -1.0
        floor = f * 0.95 + level * 0.05
        return Out.QUIET
    }

    companion object {
        const val MIN_LEVEL = 0.02; const val FACTOR = 3.0; const val MIN_MS = 300.0; const val CALIB_MS = 300.0
        const val GAP_MS = 120.0; const val FLOOR_CAP = 0.08

        /** RMS of 16-bit samples, 0..1. */
        fun rms(buf: ShortArray, n: Int): Double {
            if (n <= 0) return 0.0
            var sum = 0.0
            for (i in 0 until n) { val v = buf[i] / 32768.0; sum += v * v }
            return kotlin.math.sqrt(sum / n)
        }
    }
}

/**
 * The microphone watcher used while Abhi speaks in a voice conversation (foreground only: it exists only while the
 * conversation panel is open and speech is playing). Uses the RECORD_AUDIO permission the conversation already has; only
 * the level is computed, nothing is kept or sent. [onBarge] runs once, on the watcher's thread.
 */
class BargeWatcher(private val onBarge: () -> Unit) {
    @Volatile private var running = false
    private var thread: Thread? = null

    @android.annotation.SuppressLint("MissingPermission")
    fun start() {
        if (running) return
        running = true
        thread = Thread({
            val rate = 16000
            val size = maxOf(android.media.AudioRecord.getMinBufferSize(rate, android.media.AudioFormat.CHANNEL_IN_MONO, android.media.AudioFormat.ENCODING_PCM_16BIT), 3200)
            val rec = runCatching { android.media.AudioRecord(android.media.MediaRecorder.AudioSource.VOICE_COMMUNICATION, rate, android.media.AudioFormat.CHANNEL_IN_MONO,
                android.media.AudioFormat.ENCODING_PCM_16BIT, size) }.getOrNull()
            if (rec == null || rec.state != android.media.AudioRecord.STATE_INITIALIZED) { rec?.release(); running = false; return@Thread }
            val aec = if (android.media.audiofx.AcousticEchoCanceler.isAvailable()) runCatching { android.media.audiofx.AcousticEchoCanceler.create(rec.audioSessionId)?.apply { enabled = true } }.getOrNull() else null
            val det = BargeIn(); val buf = ShortArray(800)                     // 50 ms at 16 kHz
            val t0 = System.nanoTime(); var barged = false
            try {
                rec.startRecording()
                while (running) {
                    val n = rec.read(buf, 0, buf.size)
                    if (n <= 0) continue
                    if (det.feed(BargeIn.rms(buf, n), (System.nanoTime() - t0) / 1e6) == BargeIn.Out.BARGE) { running = false; barged = true; break }
                }
            } catch (_: Exception) { running = false }
            finally { runCatching { rec.stop() }; rec.release(); runCatching { aec?.release() } }
            if (barged) onBarge()                                              // after the microphone is released, so listening can open it
        }, "abhify-barge").apply { isDaemon = true; start() }
    }

    fun stop() { running = false; thread = null }
    val active get() = running
}
