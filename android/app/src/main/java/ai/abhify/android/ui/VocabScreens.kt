package ai.abhify.android.ui

import ai.abhify.android.voice.VocabCore
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/** 10.3 P1: the languages an entry can have (stored codes are the shared ones: en, hi, hinglish). */
val VOCAB_LANGS = listOf("en" to "English", "hi" to "Hindi", "hinglish" to "Hinglish")

/** The words shown under Settings → Voice → Personal vocabulary: what it does, honestly. */
const val VOCAB_HELP = "Used as a hint by Android's speech recognizer when it supports hints (Android 13+), and to correct words after recognition. " +
    "Corrections are shown; ambiguous ones are left as heard. Stays on this phone."

/**
 * 10.3 P1: Settings → Voice → Personal vocabulary: the list with add, edit and delete (delete asks first). Fields: the word or
 * phrase as it should be written, what it "sounds like" (comma separated, optional) and its language.
 */
@Composable
fun VocabSettingsGroup(vm: AppViewModel, at: (String) -> Modifier = { Modifier }) {
    val x = LocalExtra.current
    var rev by remember { mutableIntStateOf(0) }
    val list = remember(rev) { vm.vocab.all() }
    var editing by remember { mutableStateOf<Int?>(null) }                     // -1 = a new entry
    var deleting by remember { mutableStateOf<Int?>(null) }
    FoldingGroup("vocab", "Personal vocabulary", if (list.isEmpty()) "No words yet · names and terms the recognizer gets wrong" else "${list.size} word(s) · stays on this phone",
        at("vocab"), accent = Accent.CHAT) {
        HelpText(VOCAB_HELP)
        if (list.isEmpty()) Text("Add a name or term the microphone often mishears, for example \"PyTorch\" (sounds like: pie torch).",
            style = MaterialTheme.typography.bodySmall, color = x.muted)
        list.forEachIndexed { i, e ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(e.term, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
                    Text((if (e.soundsLike.isEmpty()) "No \"sounds like\"" else "Sounds like: " + e.soundsLike.joinToString(", ")) +
                        " · " + (VOCAB_LANGS.firstOrNull { it.first == e.lang }?.second ?: e.lang), style = MaterialTheme.typography.bodySmall, color = x.muted)
                }
                TextButton({ editing = i }, modifier = Modifier.semantics { contentDescription = "Edit ${e.term}" }) { Text("Edit") }
                TextButton({ deleting = i }, modifier = Modifier.semantics { contentDescription = "Delete ${e.term}" }) { Text("Delete", color = x.bad) }
            }
        }
        if (list.size < VocabCore.MAX_ENTRIES) TextButton({ editing = -1 }) { Text("+ Add a word") }
        else Text("The list is full (${VocabCore.MAX_ENTRIES}). Delete one to add another.", style = MaterialTheme.typography.bodySmall, color = x.warn)
    }
    editing?.let { idx ->
        VocabEditDialog(list.getOrNull(idx), onDismiss = { editing = null }) { term, sounds, lang ->
            val err = if (idx < 0) vm.vocab.add(term, sounds, lang) else vm.vocab.update(idx, term, sounds, lang)
            if (err == null) { editing = null; rev++ }
            err
        }
    }
    deleting?.let { idx ->
        val e = list.getOrNull(idx)
        if (e == null) deleting = null
        else AlertDialog(onDismissRequest = { deleting = null }, title = { Text("Delete \"${e.term}\"?") },
            text = { DialogText("It is removed from your vocabulary on this phone. Words already corrected stay as they are.") },
            confirmButton = { TextButton({ vm.vocab.remove(idx); deleting = null; rev++ }) { Text("Delete", color = LocalExtra.current.bad) } },
            dismissButton = { TextButton({ deleting = null }) { Text("Cancel") } })
    }
}

/** Add or edit one entry; [onSave] returns null when saved, else the reason to show (the dialog stays open). */
@Composable
fun VocabEditDialog(entry: VocabCore.Entry?, onDismiss: () -> Unit, onSave: (String, String, String) -> String?) {
    var term by remember { mutableStateOf(entry?.term.orEmpty()) }
    var sounds by remember { mutableStateOf(entry?.soundsLike.orEmpty().joinToString(", ")) }
    var lang by remember { mutableStateOf(entry?.lang ?: "en") }
    var error by remember { mutableStateOf<String?>(null) }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(if (entry == null) "Add a word" else "Edit \"${entry.term}\"") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(term, { term = it.take(VocabCore.MAX_TEXT); error = null }, label = { Text("Word or phrase (as it should be written)") }, singleLine = true)
                OutlinedTextField(sounds, { sounds = it.take(400); error = null }, label = { Text("Sounds like (comma separated, optional)") })
                Text("Language", style = MaterialTheme.typography.labelLarge)
                ChoiceRow(VOCAB_LANGS.map { it.second }, VOCAB_LANGS.indexOfFirst { it.first == lang }.coerceAtLeast(0)) { lang = VOCAB_LANGS[it].first }
                error?.let { Text(it, color = LocalExtra.current.bad, style = MaterialTheme.typography.bodySmall) }
            }
        },
        confirmButton = { TextButton({ error = onSave(term, sounds, lang) }) { Text("Save") } },
        dismissButton = { TextButton(onDismiss) { Text("Cancel") } })
}
