package ai.abhify.android.voice

/**
 * 7.1.1: Android SpeechRecognizer error codes → one sentence that says what to do. Plain ints (the platform constants'
 * values) so the mapping is unit-tested on the JVM. Every code has a message; nothing here can throw.
 */
object VoiceErrors {
    const val NETWORK_TIMEOUT = 1; const val NETWORK = 2; const val AUDIO = 3; const val SERVER = 4; const val CLIENT = 5
    const val SPEECH_TIMEOUT = 6; const val NO_MATCH = 7; const val BUSY = 8; const val PERMISSIONS = 9; const val TOO_MANY = 10
    const val SERVER_DISCONNECTED = 11; const val LANGUAGE_NOT_SUPPORTED = 12; const val LANGUAGE_UNAVAILABLE = 13
    const val CANNOT_CHECK_SUPPORT = 14; const val CANNOT_LISTEN_TO_DOWNLOAD_EVENTS = 15

    /** Failures of the on-device recogniser after which Android's standard recogniser is tried once instead. */
    val ON_DEVICE_FALLBACK = setOf(SERVER, CLIENT, SERVER_DISCONNECTED, LANGUAGE_NOT_SUPPORTED, LANGUAGE_UNAVAILABLE, CANNOT_CHECK_SUPPORT,
        CANNOT_LISTEN_TO_DOWNLOAD_EVENTS)

    const val NO_RECOGNIZER = "This phone has no speech recognizer. Install or enable \"Speech Recognition & Synthesis from Google\" (or another recognizer) in Android settings, or type your question."
    const val START_FAILED = "The microphone couldn't be started. Another app may be using it; close it and tap the microphone again."
    const val NOT_HEARD = "I didn't catch that. Tap the microphone and try again."
    /** 7.3.1/7.3.2 privacy: speech can't be recognised on the phone and online recognition is not allowed. */
    const val ON_DEVICE_FAILED = "On-device speech recognition isn't working on this phone (an offline language pack may be missing), so nothing was sent anywhere. " +
        "Install the offline language in Android speech settings, type your question, or turn on Online speech recognition in Settings → Privacy (audio may then go to the recognizer's provider)."
    const val ONLINE_SPEECH_OFF = "This phone can't recognise speech by itself and Online speech recognition is off, so nothing was sent. " +
        "Type your question, install an offline speech language in Android settings, or turn it on in Settings → Privacy."
    const val CONSENT_UNREADABLE = "Your privacy settings couldn't be read, so the microphone wasn't used online. Open Settings → Privacy to reset them."
    /** Not shown: tells the view model to ask for the online-speech permission (nothing was started). */
    const val NEEDS_ONLINE_CONSENT = "__abhify_needs_online_speech_consent__"

    /** 7.3.2 (A4): what the recogniser may do. Online use only with an explicit yes; anything unclear stops (never a silent fallback). */
    enum class Start { ON_DEVICE, STANDARD, ASK, REFUSE, UNREADABLE, NO_RECOGNIZER }

    /** Before listening. [mode]: "ON_DEVICE" (the phone has an on-device recogniser), "PREFER_OFFLINE" (only the standard one), "NONE". */
    fun startDecision(mode: String, onDeviceBroken: Boolean, grant: Boolean?, readable: Boolean): Start = when {
        mode == "NONE" -> Start.NO_RECOGNIZER
        mode == "ON_DEVICE" && !onDeviceBroken -> Start.ON_DEVICE
        else -> online(grant, readable)
    }

    /** After the on-device recogniser failed ([error] null = it couldn't even be created). Null = an ordinary error (no switch at all). */
    fun failureDecision(error: Int?, grant: Boolean?, readable: Boolean): Start? =
        if (error != null && error !in ON_DEVICE_FALLBACK) null else online(grant, readable)

    private fun online(grant: Boolean?, readable: Boolean): Start = when {
        !readable -> Start.UNREADABLE
        grant == true -> Start.STANDARD
        grant == null -> Start.ASK
        else -> Start.REFUSE
    }

    fun message(s: Start, onDeviceFailed: Boolean): String? = when (s) {
        Start.ASK -> NEEDS_ONLINE_CONSENT
        Start.REFUSE -> if (onDeviceFailed) ON_DEVICE_FAILED else ONLINE_SPEECH_OFF
        Start.UNREADABLE -> CONSENT_UNREADABLE
        Start.NO_RECOGNIZER -> NO_RECOGNIZER
        else -> null
    }

    /** "com.google.android.tts/…" -> "Google"; unknown -> a plain description. */
    fun providerLabel(serviceComponent: String?): String = when {
        serviceComponent.isNullOrBlank() -> "Android's default speech service (on most phones, Google)"
        serviceComponent.contains("google", ignoreCase = true) -> "Google (Android's speech service)"
        serviceComponent.contains("samsung", ignoreCase = true) -> "Samsung (Android's speech service)"
        else -> serviceComponent.substringBefore('/')
    }

    fun message(code: Int): String = when (code) {
        NO_MATCH, SPEECH_TIMEOUT -> NOT_HEARD
        PERMISSIONS -> "Abhify needs the microphone permission. Allow it in Android Settings → Apps → Abhify → Permissions, then tap the microphone again."
        NETWORK, NETWORK_TIMEOUT -> "Speech recognition on this phone needs the internet (no offline speech pack is installed). Connect, or install an offline language in Android speech settings."
        AUDIO -> "The microphone couldn't record. Check that no other app is using it, then try again."
        BUSY -> "The speech recognizer is busy. Wait a moment and tap the microphone again."
        TOO_MANY -> "The speech service is getting too many requests. Wait a minute and try again."
        LANGUAGE_NOT_SUPPORTED, LANGUAGE_UNAVAILABLE -> "Speech recognition isn't available for this language on this phone. Choose English in Voice settings, or install the language in Android speech settings."
        SERVER, SERVER_DISCONNECTED, CLIENT, CANNOT_CHECK_SUPPORT, CANNOT_LISTEN_TO_DOWNLOAD_EVENTS -> "The speech recognizer stopped unexpectedly. Tap the microphone to try again."
        else -> "Speech recognition failed (code $code). Tap the microphone to try again."
    }
}
