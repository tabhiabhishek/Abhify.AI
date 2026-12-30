package ai.abhify.android.ui

import ai.abhify.android.voice.PushToTalk
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

/** 10.3 P2: the composer microphone's state (the pure [PushToTalk] plus an observable copy for the screen). */
class ComposerMic {
    val ptt = PushToTalk()
    val state = mutableStateOf(PushToTalk.State.IDLE)
    fun sync() { state.value = ptt.state }
}

/**
 * 10.3 P2: press and hold to talk in the Chat composer (a tap still starts, and a second tap stops, as before). Listening →
 * Processing → Done; the words go into the message box and are never sent by themselves. Sliding away while holding cancels.
 * Uses the Voice settings' recognition language, like the conversation does.
 */
@Composable
fun PushToTalkMic(vm: AppViewModel, withMic: (() -> Unit) -> Unit, onText: (String) -> Unit) {
    val mic = vm.composerMic
    val st = mic.state.value
    val insert by rememberUpdatedState(onText)
    val askMic by rememberUpdatedState(withMic)
    fun start() = askMic {
        vm.startVoice(languageTag = vm.voiceSettings.value.recognitionTag(java.util.Locale.getDefault().toLanguageTag())) { heard ->
            insert(heard); mic.ptt.inserted(); mic.sync() }
    }
    fun apply(e: PushToTalk.Effect) {
        when (e) { PushToTalk.Effect.START -> start(); PushToTalk.Effect.STOP -> vm.stopVoice(); PushToTalk.Effect.CANCEL -> vm.cancelVoice(); PushToTalk.Effect.NONE -> {} }
        mic.sync()
    }
    fun tap() { val now = System.currentTimeMillis(); apply(mic.ptt.press(now)); apply(mic.ptt.release(now)) }
    // never stuck: the microphone didn't start (permission refused), an error, a result that never came, or Done shown long enough
    LaunchedEffect(st, vm.listening.value) {
        if (st == PushToTalk.State.LISTENING && !vm.listening.value) { delay(1500); if (mic.ptt.state == PushToTalk.State.LISTENING && !vm.listening.value) { mic.ptt.reset(); mic.sync() } }
        if (st == PushToTalk.State.PROCESSING) { delay(10_000); if (mic.ptt.state == PushToTalk.State.PROCESSING) { mic.ptt.reset(); mic.sync() } }
        if (st == PushToTalk.State.DONE) { delay(2500); if (mic.ptt.state == PushToTalk.State.DONE) { mic.ptt.reset(); mic.sync() } }
    }
    LaunchedEffect(vm.voiceError.value) { if (vm.voiceError.value != null && mic.ptt.state != PushToTalk.State.IDLE) { mic.ptt.reset(); mic.sync() } }
    val active = st == PushToTalk.State.LISTENING || vm.listening.value
    Box(Modifier.size(48.dp).clip(CircleShape)
        .background(if (active) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.secondaryContainer)
        .pointerInput(Unit) {
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false)
                apply(mic.ptt.press(System.currentTimeMillis()))
                val slop = 48.dp.toPx()
                var cancelled = false
                while (true) {
                    val ev = awaitPointerEvent()
                    val ch = ev.changes.firstOrNull { it.id == down.id } ?: break
                    if (!ch.pressed) { ch.consume(); break }
                    val p = ch.position
                    if (p.x < -slop || p.y < -slop || p.x > size.width + slop || p.y > size.height + slop) { cancelled = true; break }
                }
                apply(if (cancelled) mic.ptt.cancel() else mic.ptt.release(System.currentTimeMillis()))
            }
        }
        .semantics {
            role = Role.Button
            contentDescription = if (active) "Stop listening" else "Hold to talk"
            stateDescription = mic.ptt.label()
            onClick(label = if (active) "Stop listening" else "Talk (tap to start, tap again to stop)") { tap(); true }
        }, contentAlignment = Alignment.Center) {
        when {
            active -> Text("■", color = MaterialTheme.colorScheme.onTertiary)
            st == PushToTalk.State.PROCESSING -> Text("…", color = MaterialTheme.colorScheme.onSecondaryContainer)
            else -> Icon(painterResource(ai.abhify.android.R.drawable.ic_mic), null, tint = MaterialTheme.colorScheme.onSecondaryContainer, modifier = Modifier.size(22.dp))
        }
    }
}

/** 10.3 P2: Processing / Done in the composer's status row (Listening and errors keep their own row). */
@Composable
fun ComposerMicStatus(vm: AppViewModel) {
    val st = vm.composerMic.state.value
    if (vm.listening.value || vm.voiceError.value != null) return
    if (st != PushToTalk.State.PROCESSING && st != PushToTalk.State.DONE) return
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(if (st == PushToTalk.State.PROCESSING) "⏳ Processing what you said…" else "✓ Added to the message box. Check it, then tap Send.",
            Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite }, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.tertiary)
        if (st == PushToTalk.State.PROCESSING) TextButton({ vm.composerMic.ptt.cancel(); vm.composerMic.sync(); vm.cancelVoice() }) { Text("Cancel") }
    }
}

/** 10.3 P1: what the Personal Vocabulary corrected (or left as heard) in the last recognized words: shown, never silent. */
@Composable
fun VocabNoteRow(vm: AppViewModel) {
    val note = vm.vocabNote.value ?: return
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("📖 $note", Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite }, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        TextButton({ vm.vocabNote.value = null }) { Text("OK") }
    }
}

/** 10.3 P5/P6: the assistant's question with choices, or the find-to-delete preview with Open buttons. */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun AssistCardView(vm: AppViewModel) {
    val c = vm.assist.card.value ?: return
    Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp)) {
        Glass {
            c.asked?.let { Text("You: \u201c${it.take(120)}\u201d", style = MaterialTheme.typography.labelMedium, color = LocalExtra.current.muted) }
            Text(c.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            c.rows.forEach { (k, v) ->
                Text(k, style = MaterialTheme.typography.labelMedium, color = LocalExtra.current.muted)
                Text(v, style = MaterialTheme.typography.bodyMedium)
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                c.actions.forEach { a -> OutlinedButton(a.run) { Text(a.label, maxLines = 1) } }
                TextButton({ vm.assist.card.value = null }) { Text(if (c.actions.isEmpty()) "OK" else "Cancel") }
            }
        }
    }
}

/** 10.3 P7: a follow-up for an online model, written out in full for the user to send, edit or cancel (never sent by itself). */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun FollowupAskView(vm: AppViewModel) {
    val a = vm.assist.followAsk.value ?: return
    Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp)) {
        Glass {
            if (a.rewritten != null) {
                Text("Send as:", style = MaterialTheme.typography.labelMedium, color = LocalExtra.current.muted)
                Text(a.rewritten, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                Text("The online AI sees only this one message, not the conversation, so your follow-up is written out in full. Nothing is sent until you tap Send.",
                    style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    androidx.compose.material3.Button(vm.assist::sendRewritten) { Text("Send") }
                    OutlinedButton(vm.assist::editRewritten) { Text("Edit") }
                    TextButton(vm.assist::cancelFollowup) { Text("Cancel") }
                }
            } else {
                Text("Which one do you mean?", style = MaterialTheme.typography.titleSmall, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                Text(if (a.items.isEmpty()) "The online AI sees only this message, and I can't tell what \u201c${a.original.take(80)}\u201d refers to. Name it, or send it as it is."
                    else "The online AI sees only this message. Choose what \u201c${a.original.take(80)}\u201d refers to:", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    a.items.take(6).forEach { item -> OutlinedButton({ vm.assist.pick(item) }) { Text(item, maxLines = 1) } }
                    TextButton(vm.assist::editRewritten) { Text("Edit") }
                    TextButton(vm.assist::cancelFollowup) { Text("Cancel") }
                }
            }
        }
    }
}
