package ai.abhify.android.ui

import android.content.Intent
import android.provider.Settings
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ai.abhify.android.music.ApprovedMusicAppRegistry.Access
import ai.abhify.android.music.Cap
import ai.abhify.android.music.MusicCmd
import ai.abhify.android.music.MusicCommandRouter
import ai.abhify.android.music.PlayState
import kotlinx.coroutines.delay

/**
 * 9.1 Settings → Assistant & voice → Music. Android's access status (explained before Android's settings open), every music
 * app Abhify can see with its own Allow / Deny / Revoke, the controls each one really offers, a preferred app and what is
 * playing on an approved app. Nothing here is saved except the decisions; nothing is sent anywhere.
 */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun MusicSettingsGroup(vm: AppViewModel) = SettingsGroup("Music", accent = Accent.CHAT) {
    val ctx = LocalContext.current
    var explain by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { while (true) { vm.refreshMusic(); delay(2500) } }        // live status while this group is on screen
    val access = vm.musicAccess.value
    Text("Abhi can control music apps you approve, one by one: play, pause, next, previous and what's playing. It never plays music itself, " +
        "and music commands are answered on this phone (never by an AI, never saved).", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Android media access", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        Pill(if (access) "On" else "Off", if (access) LocalExtra.current.ok else MaterialTheme.colorScheme.tertiary)
    }
    if (!access) OutlinedButton({ explain = true }) { Text("Turn on…") }
    else TextButton({ explain = true }, contentPadding = androidx.compose.foundation.layout.PaddingValues(0.dp)) { Text("How to turn it off") }

    val rows = vm.musicApps.value
    if (rows.isEmpty()) Text(if (access) "No music app found yet. Start a song in your music app; it appears here." else
        "Music apps appear here once media access is on and a song has played.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    val sameName = rows.groupBy { it.label.lowercase() }.filterValues { it.size > 1 }.keys      // 9.2: e.g. YouTube and YouTube ReVanced
    rows.forEach { r ->
        Glass {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(r.label, Modifier.weight(1f), fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Pill(when (r.access) { Access.ALLOWED -> "Allowed"; Access.DENIED -> "Denied"; Access.CHANGED -> "Ask again"; Access.UNDECIDED -> "Not decided" },
                    if (r.access == Access.ALLOWED) LocalExtra.current.ok else MaterialTheme.colorScheme.tertiary)
            }
            if (r.label.lowercase() in sameName || r.label == r.pkg) Text(r.pkg, style = MaterialTheme.typography.labelSmall, color = LocalExtra.current.muted)
            val s = r.live
            if (s == null) Text("Not playing now. Its controls are shown while it has a music session.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            else {
                Text("Controls it offers: " + (s.caps.joinToString { it.label }.ifEmpty { "none reported" }), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                // song details only for approved apps (an undecided app's session is not read further)
                if (r.access == Access.ALLOWED) NowPlaying(vm, r)
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                when (r.access) {
                    Access.ALLOWED -> {
                        TextButton({ vm.revokeMusicApp(r.pkg) }) { Text("Revoke", color = LocalExtra.current.bad) }
                        if (!r.preferred) TextButton({ vm.setPreferredMusic(r.pkg) }) { Text("Make preferred") }
                        else TextButton({ vm.setPreferredMusic(null) }) { Text("★ Preferred (tap to clear)") }
                    }
                    Access.DENIED -> TextButton({ vm.revokeMusicApp(r.pkg) }) { Text("Undo deny") }
                    else -> if (!r.verifiable) Text("Can't be approved: Android doesn't let Abhify check this app's signature.",
                        style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted) else {
                        Button({ vm.allowMusicApp(r.pkg, r.label) }) { Text("Allow") }
                        TextButton({ vm.denyMusicApp(r.pkg, r.label) }) { Text("Deny") }
                    }
                }
            }
        }
    }
    vm.musicResult.value?.let { Text("Last result: $it", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.ok) }   // 9.2: also from Chat

    if (explain) AlertDialog(onDismissRequest = { explain = false },
        title = { Text(if (access) "Turn off music access" else "Allow music control?") },
        text = { DialogText(if (access)
            "In Android's list, switch off \"Abhify music control\". Abhi then can't see or control any music app; your approvals stay until you revoke them here."
        else "Android shows other apps' music sessions only to apps with Notification access, so Android will call it that.\n\n" +
            "What Abhify does with it: it looks only for music sessions, and controls only the apps you allow here, one by one.\n" +
            "What it never does: read, save or send your notifications, messages or codes. The part of Abhify that Android connects " +
            "contains no notification handling at all.\n\n" +
            "Optional: next, previous, pause and play already work without it (like headset buttons). Access adds what's playing, artwork, and choosing an app.\n\n" +
            "On Android 13 and newer, an app installed from a file needs two steps: 1. App info → ⋮ → Allow restricted settings. " +
            "2. Back in Android's Notification access list, turn on \"Abhify music control\" (step 1 alone doesn't turn it on).\n\n" +
            "You can switch it off any time in the same Android screen.") },
        confirmButton = { Button({ explain = false
            runCatching { ctx.startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } }) {
            Text("Open Android settings") } },
        dismissButton = { TextButton({ explain = false }) { Text("Not now") } })
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun NowPlaying(vm: AppViewModel, r: AppViewModel.MusicAppRow) {
    val s = r.live ?: return
    val t = s.track
    val art = remember(t?.title) { runCatching { vm.musicPlatform.artwork(r.pkg) }.getOrNull() }
    Row(verticalAlignment = Alignment.CenterVertically) {
        art?.let { Image(it.asImageBitmap(), "Album artwork", Modifier.size(48.dp).clip(RoundedCornerShape(8.dp))); Spacer(Modifier.width(10.dp)) }
        Column(Modifier.weight(1f)) {
            Text(t?.title?.takeIf { it.isNotBlank() } ?: "No song details shared", style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            val sub = listOfNotNull(t?.artist?.takeIf { it.isNotBlank() }, t?.album?.takeIf { it.isNotBlank() }).joinToString(" · ")
            if (sub.isNotEmpty()) Text(sub, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
            val state = when (s.state) { PlayState.PLAYING -> "Playing"; PlayState.PAUSED -> "Paused"; PlayState.BUFFERING -> "Loading"; PlayState.STOPPED -> "Stopped"; PlayState.ERROR -> "Error"; PlayState.NONE -> "Idle" }
            val pos = if (s.positionMs != null && t?.durationMs != null) " · ${MusicCommandRouter.clock(s.positionMs)} / ${MusicCommandRouter.clock(t.durationMs)}" else ""
            Text(state + pos, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {                      // only the controls this app really offers
        if (Cap.PREVIOUS in s.caps) OutlinedButton({ vm.musicControl(r.label, MusicCmd.PREVIOUS) }) { Text("⏮") }
        if (s.state == PlayState.PLAYING && Cap.PAUSE in s.caps) OutlinedButton({ vm.musicControl(r.label, MusicCmd.PAUSE) }) { Text("⏸ Pause") }
        else if (s.state != PlayState.PLAYING && Cap.PLAY in s.caps) OutlinedButton({ vm.musicControl(r.label, MusicCmd.PLAY) }) { Text("▶ Play") }
        if (Cap.NEXT in s.caps) OutlinedButton({ vm.musicControl(r.label, MusicCmd.NEXT) }) { Text("⏭") }
    }
}
