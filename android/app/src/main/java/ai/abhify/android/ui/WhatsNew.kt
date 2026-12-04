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
    const val PREF = "whats_new_seen"
    val ITEMS = listOf(
        "New look" to "a new opening, Home as tiles and Settings in categories.",
        "Your style" to "accent colours, text size and the new Compact layout in Settings → Appearance.",
        "Your Home" to "choose which Home cards show.",
        "Voices" to "star the voices you like; only those are listed.",
    )

    /** Pure: due when this version wasn't seen yet and the app was already set up before (an update, not a new install). */
    fun due(seen: String?, onboarded: Boolean, version: String = VERSION): Boolean = seen != version && (seen != null || onboarded)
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
