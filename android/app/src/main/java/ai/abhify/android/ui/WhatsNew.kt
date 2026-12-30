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
    const val VERSION = "10.4"
    /** The card's revision, stored when "Got it" is pressed: the app version, so each new build shows its news once. */
    val REV: String = ai.abhify.android.BuildConfig.VERSION_NAME
    const val PREF = "whats_new_seen"
    val ITEMS = listOf(            // 10.4.0: UI/UX & accessibility (10.1's backup news kept)
        "Steadier pages" to "loading placeholders look like what is coming, and History, Memory, Study, Career and Search no longer flash \"nothing here\" before they load. Offline and errors look different from empty, with Try again.",
        "Quicker switches" to "lesson and exercise done, pin, archive and favourites show at once; if saving fails the change is undone and you're told. Deleting still asks first. Reduce animations keeps pages still.",
        "Encrypted backups" to "unchanged from 10.1: a backup needs a passphrase (or an explicit \"Save without encryption\") and is checked before it says saved.",
        "Forgot the passphrase?" to "nobody can open that backup, not even Abhify. Keep it somewhere safe, apart from the file.",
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
