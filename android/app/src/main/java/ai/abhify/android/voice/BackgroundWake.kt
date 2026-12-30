package ai.abhify.android.voice

import ai.abhify.android.R
import ai.abhify.android.graph
import ai.abhify.android.music.AndroidMusicPlatform
import ai.abhify.android.music.AndroidVolume
import ai.abhify.android.music.ApprovedMusicAppRegistry
import ai.abhify.android.music.MusicCommandRouter
import ai.abhify.android.music.MusicIntent
import ai.abhify.android.music.PrefsKeyValue
import ai.abhify.android.music.VolumeController
import ai.abhify.android.music.VolumeIntent
import ai.abhify.android.music.VolumeRequest
import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.BatteryManager
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 9.2.0-dev.5 (owner-approved 2026-12-16): "Hey Abhi" while other apps are open. The rules, kept pure so they are tested
 * without a phone. Replaces the 7.1.1 rule "the microphone is released when you leave the app" ONLY while the switch in
 * Settings → Assistant & voice is on (off by default).
 */
object BackgroundWakePolicy {
    /** At or below this battery level (and not charging) background listening stops by itself. */
    const val LOW_BATTERY = 15
    /** How long Abhi listens for the command after hearing its name. */
    const val COMMAND_MS = 6000
    /** After this many microphone errors in a row it stops (and says why in Settings). */
    const val MAX_ERRORS = 5

    fun lowBattery(percent: Int, charging: Boolean): Boolean = !charging && percent in 0..LOW_BATTERY

    /** Why background listening can't run (null = it can). Vosk only: the phone's own recogniser may send audio to Google. */
    fun blocker(s: VoiceSettings, voskInstalled: Boolean, micGranted: Boolean, batteryPercent: Int, charging: Boolean): String? = when {
        !s.backgroundWake -> "off"
        !s.enabled -> "Turn on the voice assistant first."
        !s.wakeWord -> "Turn on the wake word first."
        !voskInstalled -> "Install the offline wake word first (background listening uses only the on-phone Vosk engine)."
        !micGranted -> "Allow the microphone first."
        lowBattery(batteryPercent, charging) -> "Battery is at $batteryPercent%: background listening waits until it is above $LOW_BATTERY% or charging."
        else -> null
    }

    sealed class Action {
        data class Volume(val req: VolumeRequest) : Action()
        data class Music(val req: MusicIntent.Request) : Action()
        /** Anything else: never answered in the background (no AI runs there); offered as a notification that opens Abhify. */
        data class Ask(val text: String) : Action()
        object Nothing : Action()
    }

    /** What to do with the command heard after the name. Only volume and music run in the background. */
    fun route(heard: String, assistant: String, music: (String) -> MusicIntent.Request?): Action {
        val t = heard.trim()
        if (MusicIntent.strip(t, assistant).isBlank()) return Action.Nothing
        VolumeIntent.parse(t, assistant)?.let { return Action.Volume(it) }
        music(t)?.let { return Action.Music(it) }
        return Action.Ask(t)
    }
}

/**
 * The foreground service (type microphone) that listens for the name while Abhify is NOT on screen. It is started while
 * the app is open (Android only allows a microphone service to start then) and pauses its microphone whenever the app is
 * on screen (the app's own wake word takes over). A permanent notification says it is listening and has Stop.
 * Audio is processed by Vosk on the phone; the command text is used only for volume/music, or shown in a notification.
 */
class BackgroundWakeService : Service() {
    companion object {
        private const val CHANNEL = "wake_background"
        private const val NOTE_ID = 41
        private const val ASK_ID = 42
        const val ACTION_STOP = "ai.abhify.android.wake.STOP"
        /** A command that isn't music/volume: opens Abhify with it in the chat box (not sent). */
        const val EXTRA_PROMPT = "abhify_wake_prompt"
        /** 10.3 P1: what the Personal Vocabulary changed in that command (shown under the message box; never silent). */
        const val EXTRA_VOCAB_NOTE = "abhify_wake_vocab_note"

        @Volatile private var instance: BackgroundWakeService? = null
        /** The app is on screen: the service keeps its notification but doesn't use the microphone. */
        @Volatile var appVisible = true; private set
        val running get() = instance != null
        /** Why it stopped by itself (low battery, errors, Android refused): shown in Settings until it starts again. */
        @Volatile var lastStop: String? = null
        /** Called on the main thread when it starts or stops (Settings refreshes). */
        @Volatile var onChanged: (() -> Unit)? = null

        fun start(context: Context): Boolean = runCatching {
            lastStop = null
            ContextCompat.startForegroundService(context, Intent(context, BackgroundWakeService::class.java)); true
        }.getOrElse { lastStop = "Android didn't allow it to start (${it.javaClass.simpleName})."; false }

        fun stop(context: Context) { runCatching { context.stopService(Intent(context, BackgroundWakeService::class.java)) } }

        /** Main thread: the app came on screen (true) or left it (false). */
        fun setAppVisible(visible: Boolean) { appVisible = visible; instance?.visibilityChanged() }

        fun batteryOf(i: Intent?): Pair<Int, Boolean> {
            val level = i?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
            val scale = i?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
            val plugged = (i?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0) != 0
            return (if (level >= 0 && scale > 0) level * 100 / scale else 100) to plugged
        }
    }

    private val main = Handler(Looper.getMainLooper())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val vosk get() = graph.vosk
    private val router by lazy { MusicCommandRouter(AndroidMusicPlatform(this), ApprovedMusicAppRegistry(PrefsKeyValue(this))) }
    private val volume by lazy { VolumeController(AndroidVolume(this)) }
    private var voice: Voice? = null
    private var listening = false
    private var busy = false                  // handling a command (listening for it, acting, speaking)
    private var errors = 0
    private var foregroundOn = false

    private val battery = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val (pct, charging) = batteryOf(i)
            if (BackgroundWakePolicy.lowBattery(pct, charging))
                stopSelfWith("Stopped by itself: battery at $pct%. It starts again the next time you open Abhify with more than ${BackgroundWakePolicy.LOW_BATTERY}% or while charging.")
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            // the notification's Stop turns the switch off (clear and lasting); it can be turned on again in Settings
            val p = graph.prefs
            val s = VoiceSettings.fromJson(p.getString("voice_settings", null))
            p.edit().putString("voice_settings", s.copy(backgroundWake = false).toJson()).apply()
            stopSelfWith("Turned off from the notification.")
            return START_NOT_STICKY
        }
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            stopSelfWith("The microphone permission is off."); return START_NOT_STICKY
        }
        if (!foregroundOn) {
            createChannel()
            val ok = runCatching {
                ServiceCompat.startForeground(this, NOTE_ID, status(false), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE); true
            }.getOrElse { lastStop = "Android didn't allow background listening (${it.javaClass.simpleName})."; false }
            if (!ok) { stopSelf(); return START_NOT_STICKY }
            foregroundOn = true
            instance = this
            ContextCompat.registerReceiver(this, battery, IntentFilter(Intent.ACTION_BATTERY_CHANGED), ContextCompat.RECEIVER_NOT_EXPORTED)
            onChanged?.invoke()
        }
        visibilityChanged()
        // not sticky: if Android ends the app, a microphone service may not restart from the background
        return START_NOT_STICKY
    }

    fun visibilityChanged() {
        if (appVisible) { pauseMic(); return }
        main.postDelayed({ if (!appVisible) listenForName() }, 800)          // the app's own listener has stopped by then
    }

    private fun pauseMic() {
        listening = false; busy = false
        runCatching { vosk.stop() }
        voice?.stopSpeaking()
        notifyStatus(false)
    }

    private fun listenForName() {
        if (appVisible || listening || busy || instance == null) return
        listening = true
        scope.launch {
            val err = withContext(Dispatchers.IO) { vosk.prepare() }
            if (!listening || appVisible) { listening = false; return@launch }
            if (err != null) { stopSelfWith(err); return@launch }
            notifyStatus(false)
            vosk.start(graph.assistantName, onHit = { main.post { listening = false; onName() } },
                onError = { msg -> main.post {
                    listening = false
                    if (++errors >= BackgroundWakePolicy.MAX_ERRORS) stopSelfWith("Stopped by itself: $msg")
                    else main.postDelayed({ listenForName() }, 3000)
                } })
        }
    }

    /** The name was heard: a short tone, then listen for the command (up to 6 s). */
    private fun onName() {
        if (appVisible) return
        errors = 0; busy = true
        notifyStatus(true)
        runCatching { android.media.ToneGenerator(android.media.AudioManager.STREAM_MUSIC, 70).apply {
            startTone(android.media.ToneGenerator.TONE_PROP_BEEP, 150); main.postDelayed({ release() }, 400) } }
        main.postDelayed({
            if (appVisible) { busy = false; return@postDelayed }
            vosk.listenCommand(BackgroundWakePolicy.COMMAND_MS) { text -> main.post { act(text) } }
        }, 300)
    }

    private fun act(raw: String) {
        if (appVisible) { busy = false; return }
        val name = graph.assistantName
        // 10.3 P1: the Personal Vocabulary corrects the command before it is routed (on this phone; the heard text is kept)
        val fix = runCatching { VocabStore.of(graph.prefs).correct(raw) }.getOrNull()
        val heard = fix?.text ?: raw
        when (val a = BackgroundWakePolicy.route(heard, name) { t -> MusicIntent.parse(t, name) { router.knows(it) } }) {
            is BackgroundWakePolicy.Action.Nothing -> done(null)
            is BackgroundWakePolicy.Action.Volume -> done(volume.handle(a.req))
            is BackgroundWakePolicy.Action.Music -> scope.launch { done(withContext(Dispatchers.IO) { router.handle(a.req) }.text) }
            is BackgroundWakePolicy.Action.Ask -> { askNotification(a.text, fix?.let { VocabCore.explain(it) }); done("Tap the notification to ask me that in Abhify.") }
        }
    }

    /** Says [reply] (if speaking is on) and listens for the name again. Music replies are not saved anywhere. */
    private fun done(reply: String?) {
        notifyStatus(false)
        val s = VoiceSettings.fromJson(graph.prefs.getString("voice_settings", null))
        if (reply == null || !s.speaks || appVisible) { busy = false; listenForName(); return }
        val v = voice ?: Voice(applicationContext).also { voice = it }
        v.picked = VoiceSettings.Style.entries.associateWith { s.picked(it) }
        v.setRate(s.rate); v.setPitch(s.pitch)
        var finished = false
        fun resume() { if (finished) return; finished = true; busy = false; main.postDelayed({ listenForName() }, 400) }
        v.onSpeaking = { on -> if (!on) main.post { resume() } }
        v.onSpeakError = { main.post { resume() } }
        v.speakParts(listOf(reply), "wake")
        main.postDelayed({ resume() }, 15_000)                                 // never stuck if the engine stays silent
    }

    private fun askNotification(text: String, vocabNote: String? = null) {
        val open = Intent(this, ai.abhify.android.ui.MainActivity::class.java).putExtra(EXTRA_PROMPT, text.take(300))
            .apply { vocabNote?.let { putExtra(EXTRA_VOCAB_NOTE, it.take(400)) } }
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val n = NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_mic)
            .setContentTitle("Ask ${graph.assistantName}").setContentText("“$text”: tap to open it in Abhify (not sent yet)")
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE).setAutoCancel(true)
            .setContentIntent(PendingIntent.getActivity(this, 2, open, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)).build()
        runCatching { getSystemService(NotificationManager::class.java).notify(ASK_ID, n) }
    }

    private fun createChannel() {
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, "Hey Abhi in other apps", NotificationManager.IMPORTANCE_LOW).apply { setShowBadge(false) })
    }

    private fun status(hearing: Boolean): Notification {
        val name = graph.assistantName
        val stop = PendingIntent.getService(this, 1, Intent(this, BackgroundWakeService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE)
        val open = PendingIntent.getActivity(this, 0, Intent(this, ai.abhify.android.ui.MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_mic)
            .setContentTitle(if (hearing) "$name is listening…" else "$name is listening for “Hey $name”")
            .setContentText(if (appVisible) "Paused while Abhify is open. Works in other apps." else "Music and volume by voice. Audio stays on this phone.")
            .setOngoing(true).setOnlyAlertOnce(true).setSilent(true).setContentIntent(open)
            .addAction(0, "Stop", stop).build()
    }

    private fun notifyStatus(hearing: Boolean) {
        if (!foregroundOn) return
        runCatching { getSystemService(NotificationManager::class.java).notify(NOTE_ID, status(hearing)) }
    }

    private fun stopSelfWith(reason: String) { lastStop = reason; stopSelf() }

    override fun onDestroy() {
        instance = null; listening = false; busy = false
        main.removeCallbacksAndMessages(null)
        runCatching { vosk.stop() }
        runCatching { unregisterReceiver(battery) }
        voice?.release(); voice = null
        scope.cancel()
        if (foregroundOn) ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        foregroundOn = false
        onChanged?.invoke()
        super.onDestroy()
    }
}
