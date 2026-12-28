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
    const val VERSION = "9.9"
    /** The card's revision, stored when "Got it" is pressed: the app version, so each new build shows its news once. */
    val REV: String = ai.abhify.android.BuildConfig.VERSION_NAME
    const val PREF = "whats_new_seen"
    val ITEMS = listOf(            // 9.9.0
        "Share to Abhify" to "share a photo, screenshot, PDF or text from another app: it opens in Chat, read on this phone. Hindi text in images: Settings → Documents.",
        "Transcripts" to "More → Transcripts: add a subtitle or transcript file, or transcribe a recording on this phone when it can (Android 13+, on-device only); sections, search and export.",
        "Chart this" to "a CSV, Excel or pasted table, or text read from an image, as a bar, line or pie chart on this phone; no AI model, nothing sent.",
        "Take a photo" to "Text from an image → Take a photo uses your camera app; Abhify has no camera permission and the photo is deleted after reading.",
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
            OutlinedButton({ vm.dismissWhatsNew(); vm.go(AppViewModel.Route.TRANSCRIPTS) }) { Text("Open Transcripts") }   // 9.9: Multimodal 2.0
        }
    }
}
