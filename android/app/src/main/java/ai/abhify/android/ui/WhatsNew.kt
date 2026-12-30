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
    const val VERSION = "10.5"
    /** The card's revision, stored when "Got it" is pressed: the app version, so each new build shows its news once. */
    val REV: String = ai.abhify.android.BuildConfig.VERSION_NAME
    const val PREF = "whats_new_seen"
    val ITEMS = listOf(            // 10.5.0: Study (10.4's Recovery Kit and privacy news and 10.1's backup news kept)
        "Course from my notes" to "Study → Custom: paste your notes or read a .txt or .md file, and the AI on this phone drafts the course outline. Your notes are never sent online; only the outline is saved.",
        "Practice that adapts" to "practice questions get harder when you get most right and easier when you miss many, and the page tells you why. Module tests stay at the same level.",
        "Encrypted backups" to "unchanged from 10.1: a backup needs a passphrase (or an explicit \"Save without encryption\") and is checked before it says saved.",
        "Personal Recovery Kit" to "More → Personal Recovery Kit saves an encrypted backup and a printable guide to a folder you choose, with a Recovery Key shown once. Lose the key and nobody can open the kit, not even Abhify.",   // 10.4.0-dev.3
        "Clearer privacy" to "online AI gets your current question only, and the settings now say so. Deleting a course also clears its Due today items.",   // 10.4.0-dev.2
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
            OutlinedButton({ vm.dismissWhatsNew(); vm.go(AppViewModel.Route.BACKUP) }) { Text("Open Backup & restore") }   // 10.1: Security and Recovery
        }
    }
}
