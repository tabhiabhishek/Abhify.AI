package ai.abhify.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp

/**
 * 8.13 (owner): a short "What's new" card on Home after an update. Never on a new install; "Got it" hides it until the next
 * build. 9.2 (owner): the card shows THIS version's features and comes back once for every new build (REV changes per build).
 */
object WhatsNew {
    const val VERSION = "9.3"
    /** The card's revision, stored when "Got it" is pressed: the app version, so each new build shows its news once. */
    val REV: String = ai.abhify.android.BuildConfig.VERSION_NAME
    const val PREF = "whats_new_seen"
    val ITEMS = listOf(
        "Hey Abhi in other apps" to "optional (off by default): Settings → Assistant & voice → \"Also listen in other apps\". A notification shows while it listens; speech stays on this phone.",
        "Music by voice" to "\"play Kesariya on YouTube\", \"pause\", \"next\", \"volume up\", \"what's playing\": your own music apps (YouTube, ReVanced, InterTune, JioSaavn, Music…), each one only after you Allow it.",
        "Knowledge graph" to "Abhi overview → Connections: how your notes, projects, goals and documents link up; confirm, hide or link items yourself.",
        "Models by name" to "Say or type \"switch to qwen 1.5b\"; optional cloud help (Settings → AI providers) asks before sending one question that needs current information.",
        "Storage & data" to "Settings → App → Storage & data: what uses space (mostly the AI models), safe cleanups, and an encrypted backup to your own Drive that you start.",
    )

    /** Pure: due when this revision wasn't seen yet and the app was already set up before (an update, not a new install). */
    fun due(seen: String?, onboarded: Boolean, version: String = REV): Boolean = seen != version && (seen != null || onboarded)
}

/** 8.13: the compact layout: spacing and controls about 10 % tighter, text unchanged (the font scale is compensated). */
object Layout {
    const val COMPACT = 0.9f
    fun density(base: Float, compact: Boolean): Float = if (compact) base * COMPACT else base
    fun fontScale(scaled: Float, compact: Boolean): Float = scaled / (if (compact) COMPACT else 1f)
}

@Composable
fun WhatsNewCard(vm: AppViewModel) {
    if (!vm.whatsNew.value) return
    BentoCard("✨", "What's new in Abhify.AI ${WhatsNew.VERSION}", accent = Accent.CHAT) {
        WhatsNew.ITEMS.forEach { (title, text) ->
            Text("• $title · $text", style = MaterialTheme.typography.bodyMedium)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(vm::dismissWhatsNew) { Text("Got it") }
            OutlinedButton({ vm.dismissWhatsNew(); vm.openSettingsAt("music") }) { Text("Music settings") }   // 9.2
        }
    }
}
