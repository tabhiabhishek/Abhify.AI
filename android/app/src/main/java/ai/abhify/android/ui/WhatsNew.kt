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
    const val VERSION = "9.6"
    /** The card's revision, stored when "Got it" is pressed: the app version, so each new build shows its news once. */
    val REV: String = ai.abhify.android.BuildConfig.VERSION_NAME
    const val PREF = "whats_new_seen"
    val ITEMS = listOf(
        "Remembers your earlier chats" to "relevant parts of your other chats, your goals and today's agenda help answers, on this phone only (never sent online). Listed under each answer; switch it off in Personal memory.",
        "Hindi and Hinglish" to "ask in Hindi or Hinglish and Abhi answers in the same language. Memory checks and corrections (\"nahi, mera matlab…\") understand them too.",
        "Smarter memory" to "possible contradictions and near-duplicates are pointed out (you decide), each memory says why it's useful, and \"no, I meant…\" is used at once.",
        "Your Home, your way" to "Settings → Appearance → Home: hide or move every card; new Next 7 days, Learning progress and Recently changed cards.",
        "New course" to "Study → Generative & Agentic AI Engineer: LLMs, RAG, vector databases, AI agents, MCP and LLMOps. If a model can't start, the one that worked last time is one tap away.",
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
            OutlinedButton({ vm.dismissWhatsNew(); vm.tab.value = AppViewModel.Tab.STUDY }) { Text("Open Study") }   // 9.6: the new course
        }
    }
}
