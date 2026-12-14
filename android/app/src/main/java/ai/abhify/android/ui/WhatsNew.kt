package ai.abhify.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp

/** 8.13 (owner): a short "What's new" card on Home, once after an update. Never on a new install; "Got it" hides it for good. */
object WhatsNew {
    const val VERSION = "9.0"
    /** Shown again for the updated 9.0 (owner): the card's revision, stored when "Got it" is pressed. */
    const val REV = "9.0-r2"
    const val PREF = "whats_new_seen"
    val ITEMS = listOf(
        "AI Privacy Firewall" to "always on: nothing personal is ever sent online. See its decisions in Settings → Privacy.",
        "Ask before online" to "Abhi asks before sending a question online, and tries your other providers if one doesn't answer.",
        "New phone models" to "Qwen3.5 4B, Gemma 4 E2B and Phi-4-mini in Model Hub (choose one; not yet measured on phones). Large models now start on 8 GB phones.",
        "Your style" to "a new opening, Home as tiles, accent colours and the Compact layout in Settings → Appearance.",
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
            OutlinedButton({ vm.dismissWhatsNew(); vm.g.prefs.edit().putString("settings_cat", "appearance").apply(); vm.go(AppViewModel.Route.SETTINGS) }) { Text("Appearance") }
        }
    }
}
