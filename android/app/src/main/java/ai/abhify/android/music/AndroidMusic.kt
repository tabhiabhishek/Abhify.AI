package ai.abhify.android.music

import android.app.SearchManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.SystemClock
import android.provider.MediaStore
import android.service.notification.NotificationListenerService
import androidx.core.app.NotificationManagerCompat
import java.security.MessageDigest

/**
 * 9.1: Android requires an enabled notification listener before an app may see other apps' media sessions
 * (MediaSessionManager.getActiveSessions). This service exists ONLY for that: it overrides no notification callback, so
 * it never receives, reads, stores or sends any notification. The user turns it on and off in Android's settings.
 */
class MediaSessionListener : NotificationListenerService() {
    override fun onListenerConnected() { connected = true }
    override fun onListenerDisconnected() { connected = false }
    companion object { @Volatile var connected = false }
}

/** The real media sessions (see [MusicPlatform]). Reads only what a session itself publishes; nothing is saved. */
class AndroidMusicPlatform(private val context: Context) : MusicPlatform {
    companion object { const val MEDIA_BROWSER = "android.media.browse.MediaBrowserService" }
    private val listener get() = ComponentName(context, MediaSessionListener::class.java)

    override fun accessEnabled(): Boolean =
        runCatching { NotificationManagerCompat.getEnabledListenerPackages(context).contains(context.packageName) }.getOrDefault(false)

    override fun sessions(): List<MediaSessionHandle> {
        if (!accessEnabled()) return emptyList()
        val msm = context.getSystemService(MediaSessionManager::class.java) ?: return emptyList()
        return runCatching { msm.getActiveSessions(listener) }.getOrElse { emptyList() }   // SecurityException when access was revoked
            .map { Handle(it, ::label) }
    }

    override fun identity(pkg: String): AppIdentity? = runCatching {
        val pm = context.packageManager
        val info = pm.getPackageInfo(pkg, PackageManager.GET_SIGNING_CERTIFICATES)
        val signers = info.signingInfo?.let { si -> if (si.hasMultipleSigners()) si.apkContentsSigners else si.signingCertificateHistory }
        val cert = signers?.firstOrNull()?.let { s -> MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).joinToString("") { "%02x".format(it) } }
        AppIdentity(pkg, info.applicationInfo?.loadLabel(pm)?.toString() ?: pkg, cert, info.longVersionCode)
    }.getOrNull()                                                                    // not visible to Abhify: null

    /** 9.1: installed apps offering Android's standard media browser service (visible through the manifest's narrow <queries>). */
    fun mediaApps(): List<String> = runCatching {
        context.packageManager.queryIntentServices(Intent(MEDIA_BROWSER), 0).mapNotNull { it.serviceInfo?.packageName }
            .filter { it != context.packageName }.distinct()
    }.getOrDefault(emptyList())

    /**
     * 9.2 (owner's phone): music apps Android already lets Abhify see: apps that accept "play from search" (e.g. YouTube,
     * YouTube ReVanced, InterTune) and media browser apps named like a music player. No new visibility is requested.
     */
    override fun installedMusicApps(): List<Pair<String, String>> = runCatching {
        val pm = context.packageManager
        val search = pm.queryIntentActivities(Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH), 0).mapNotNull { it.activityInfo?.packageName }
        val musicWord = Regex("(?i)music|player|tune|audio|song")
        // media browser apps that aren't music players (chat apps, browsers, Bluetooth) are left out unless named like one
        val browsers = mediaApps().map { it to label(it) }.filter { (p, l) -> musicWord.containsMatchIn(p) || musicWord.containsMatchIn(l) }
        (search.map { it to label(it) } + browsers).filter { it.first != context.packageName }.distinctBy { it.first }
    }.getOrDefault(emptyList())

    fun label(pkg: String): String = runCatching {
        val pm = context.packageManager
        pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString()
    }.getOrNull() ?: KnownMusicApps.APPS[pkg] ?: pkg

    override fun open(pkg: String?): Boolean = runCatching {
        val intent = pkg?.let { context.packageManager.getLaunchIntentForPackage(it) ?: return@runCatching false }
            ?: Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, Intent.CATEGORY_APP_MUSIC)
        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); true
    }.getOrDefault(false)

    /** 9.2: Android's standard "play from search" request, sent only to [pkg] (empty query with "any" focus = play some music). */
    override fun playFromSearch(pkg: String, query: String): Boolean = runCatching {
        val intent = Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH).setPackage(pkg)
            .putExtra(SearchManager.QUERY, query).putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*")
        if (intent.resolveActivity(context.packageManager) == null) return@runCatching false
        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); true
    }.getOrDefault(false)

    /**
     * 9.3: a media button press (down + up), routed by Android to the app currently playing, exactly like a headset or
     * Bluetooth button. No permission and no Notification access; nothing is read.
     */
    override fun mediaKey(cmd: MusicCmd): Boolean = runCatching {
        val code = when (cmd) {
            MusicCmd.NEXT -> android.view.KeyEvent.KEYCODE_MEDIA_NEXT
            MusicCmd.PREVIOUS -> android.view.KeyEvent.KEYCODE_MEDIA_PREVIOUS
            MusicCmd.PAUSE -> android.view.KeyEvent.KEYCODE_MEDIA_PAUSE
            MusicCmd.PLAY -> android.view.KeyEvent.KEYCODE_MEDIA_PLAY
            else -> return@runCatching false
        }
        val audio = context.getSystemService(Context.AUDIO_SERVICE) as android.media.AudioManager
        val t = SystemClock.uptimeMillis()
        audio.dispatchMediaKeyEvent(android.view.KeyEvent(t, t, android.view.KeyEvent.ACTION_DOWN, code, 0))
        audio.dispatchMediaKeyEvent(android.view.KeyEvent(t, t, android.view.KeyEvent.ACTION_UP, code, 0))
        true
    }.getOrDefault(false)

    /** Album artwork for the Music card only (kept in memory while shown, never saved). */
    fun artwork(pkg: String): Bitmap? = sessions().filterIsInstance<Handle>().firstOrNull { it.c.packageName == pkg }?.c?.metadata?.let { m ->
        m.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART) ?: m.getBitmap(MediaMetadata.METADATA_KEY_ART)
    }

    class Handle(val c: MediaController, private val label: (String) -> String) : MediaSessionHandle {
        override fun snapshot(): SessionSnapshot {
            val pb = c.playbackState
            val a = pb?.actions ?: 0L
            fun has(f: Long) = a and f != 0L
            val caps = buildSet {
                if (has(PlaybackState.ACTION_PLAY) || has(PlaybackState.ACTION_PLAY_PAUSE)) add(Cap.PLAY)
                if (has(PlaybackState.ACTION_PAUSE) || has(PlaybackState.ACTION_PLAY_PAUSE)) add(Cap.PAUSE)
                if (has(PlaybackState.ACTION_SKIP_TO_NEXT)) add(Cap.NEXT)
                if (has(PlaybackState.ACTION_SKIP_TO_PREVIOUS)) add(Cap.PREVIOUS)
                if (has(PlaybackState.ACTION_SEEK_TO)) add(Cap.SEEK)
                if (c.metadata != null) add(Cap.METADATA)
            }
            val state = when (pb?.state) {
                PlaybackState.STATE_PLAYING -> PlayState.PLAYING
                PlaybackState.STATE_PAUSED -> PlayState.PAUSED
                PlaybackState.STATE_STOPPED -> PlayState.STOPPED
                PlaybackState.STATE_BUFFERING, PlaybackState.STATE_CONNECTING, PlaybackState.STATE_SKIPPING_TO_NEXT,
                PlaybackState.STATE_SKIPPING_TO_PREVIOUS, PlaybackState.STATE_SKIPPING_TO_QUEUE_ITEM -> PlayState.BUFFERING
                PlaybackState.STATE_ERROR -> PlayState.ERROR
                else -> PlayState.NONE
            }
            val pos = pb?.let { p ->
                if (p.position < 0) null
                else if (p.state == PlaybackState.STATE_PLAYING) p.position + ((SystemClock.elapsedRealtime() - p.lastPositionUpdateTime) * p.playbackSpeed).toLong()
                else p.position
            }
            val track = c.metadata?.let { m ->
                Track(m.getString(MediaMetadata.METADATA_KEY_TITLE) ?: m.getString(MediaMetadata.METADATA_KEY_DISPLAY_TITLE),
                    m.getString(MediaMetadata.METADATA_KEY_ARTIST) ?: m.getString(MediaMetadata.METADATA_KEY_ALBUM_ARTIST),
                    m.getString(MediaMetadata.METADATA_KEY_ALBUM),
                    m.getLong(MediaMetadata.METADATA_KEY_DURATION).takeIf { it > 0 },
                    m.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART) != null || m.getBitmap(MediaMetadata.METADATA_KEY_ART) != null ||
                        !m.getString(MediaMetadata.METADATA_KEY_ALBUM_ART_URI).isNullOrBlank())
            }
            return SessionSnapshot(c.packageName, label(c.packageName), caps, state, track, pos)
        }

        override fun send(cmd: MusicCmd, seekMs: Long?): Boolean = runCatching {
            val t = c.transportControls
            when (cmd) {
                MusicCmd.PLAY -> t.play(); MusicCmd.PAUSE -> t.pause(); MusicCmd.NEXT -> t.skipToNext(); MusicCmd.PREVIOUS -> t.skipToPrevious()
                MusicCmd.SEEK -> t.seekTo(seekMs ?: return@runCatching false)
                else -> return@runCatching false
            }
            true
        }.getOrDefault(false)
    }
}

/** The registry's storage: its own preferences file (not the settings that backups copy). */
class PrefsKeyValue(context: Context) : KeyValue {
    private val p = context.getSharedPreferences("abhify_music", Context.MODE_PRIVATE)
    override fun get(key: String): String? = p.getString(key, null)
    override fun put(key: String, value: String?) { p.edit().apply { if (value == null) remove(key) else putString(key, value) }.apply() }
}

/**
 * 9.2.0-dev.5: the phone's media volume (the same as the volume keys; no permission). Android's own volume bar is shown so
 * the change is visible. Under Do Not Disturb or with some Bluetooth devices Android may limit it; the reply then says so.
 */
class AndroidVolume(context: Context) : VolumePlatform {
    private val audio = context.getSystemService(Context.AUDIO_SERVICE) as android.media.AudioManager
    private val stream = android.media.AudioManager.STREAM_MUSIC
    override fun level(): Int = audio.getStreamVolume(stream)
    override fun max(): Int = audio.getStreamMaxVolume(stream)
    override fun set(level: Int) = audio.setStreamVolume(stream, level.coerceIn(0, max()), android.media.AudioManager.FLAG_SHOW_UI)
}
