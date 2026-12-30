package ai.abhify.android.voice

/**
 * 10.3 P2: the Chat composer's microphone as a small state machine (pure, unit-tested). Press and hold to talk: listening
 * starts on press and stops (then the words are processed) on release. A short tap still works as before: tap to start,
 * tap again to stop. Sliding off the button while holding cancels (nothing is inserted). The text always goes into the
 * message box; it is never sent by itself.
 *
 * Listening → Processing (between release and the recognizer's result) → Done (inserted) → Idle.
 */
class PushToTalk(private val holdMs: Long = HOLD_MS) {
    enum class State { IDLE, LISTENING, PROCESSING, DONE }
    /** What the screen must do after an event. */
    enum class Effect { NONE, START, STOP, CANCEL }

    var state = State.IDLE; private set
    /** true after a short tap started listening: the next tap stops it (the old tap-to-talk). */
    var tapMode = false; private set
    private var pressedAt = 0L

    fun press(now: Long): Effect = when (state) {
        State.IDLE, State.DONE -> { state = State.LISTENING; tapMode = false; pressedAt = now; Effect.START }
        State.LISTENING -> { pressedAt = now; Effect.NONE }                  // the second tap of tap mode: stops on release
        State.PROCESSING -> Effect.NONE
    }

    fun release(now: Long): Effect {
        if (state != State.LISTENING) return Effect.NONE
        if (tapMode || now - pressedAt >= holdMs) { state = State.PROCESSING; tapMode = false; return Effect.STOP }
        tapMode = true; return Effect.NONE                                       // a short tap: keep listening until the next tap
    }

    /** Slid away from the button while holding, or Cancel: the recording is dropped. */
    fun cancel(): Effect = if (state == State.LISTENING || state == State.PROCESSING) { state = State.IDLE; tapMode = false; Effect.CANCEL } else Effect.NONE

    /** The recognizer finished by itself while listening (end of speech): the words are being processed. */
    fun recognizerStopped() { if (state == State.LISTENING) { state = State.PROCESSING; tapMode = false } }
    /** The words were inserted into the message box. */
    fun inserted() { if (state != State.IDLE) state = State.DONE; tapMode = false }
    /** Nothing was heard, an error, or the Done note was shown long enough. */
    fun reset() { state = State.IDLE; tapMode = false }

    /** Accessible text for the button and the status row. */
    fun label(): String = when (state) {
        State.IDLE -> "Hold to talk"
        State.LISTENING -> if (tapMode) "Listening. Tap to stop" else "Listening. Release to stop, slide away to cancel"
        State.PROCESSING -> "Processing what you said"
        State.DONE -> "Done: your words are in the message box"
    }

    companion object { const val HOLD_MS = 350L }
}
