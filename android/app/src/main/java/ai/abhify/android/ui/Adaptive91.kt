package ai.abhify.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/**
 * 9.1 Adaptive AI: "another installed model suits this better" above the chat box. One tap uses it for the next messages
 * (the same switch as the model chip, with its memory checks and rollback); ✕ hides it for this conversation.
 */
@Composable
fun ModelSuggestionBar(vm: AppViewModel) {
    val s = vm.modelSuggestion.value ?: return
    Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp)) {
        Glass {
            Text("💡 ${s.task.label}: try ${s.name}", fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
            Text(s.reason + " Loading it takes a few seconds; your current model stays installed.",
                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                GradientButton("Use ${s.name}", vm::useSuggestedModel, Modifier.weight(1f), enabled = !vm.generating.value && vm.modelSwitching.value == null)
                TextButton(vm::dismissSuggestion) { Text("Not now") }
            }
        }
    }
}
