package ai.abhify.android.ui

import ai.abhify.android.privacy.PrivacyFirewall
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import java.text.DateFormat
import java.util.Date

private val REASONS = mapOf("EMAIL" to "email address", "PHONE" to "phone number", "ADDRESS" to "address", "SECRET" to "password or key",
    "CARD_NUMBER" to "card number", "ID_NUMBER" to "ID number", "ACCOUNT_NUMBER" to "account number", "LOCAL_PATH" to "file path",
    "PERSONAL_IDENTIFIER" to "your name or project", "SENSITIVE_PERSONAL" to "personal health or money", "PERSONAL_REFERENCE" to "something personal",
    "PRIVATE_CONTEXT_REFERENCE" to "your earlier or private context", "NO_VALID_PASS" to "not inspected", "DESTINATION_NOT_ALLOWED" to "destination not approved",
    "INSPECTION_FAILED" to "inspection failed")

private fun why(reasons: List<String>) = reasons.map { it.substringBefore(':') }.map { r -> REASONS[r] ?: if (r == "PRIVATE_SOURCE") "private context" else r.lowercase().replace('_', ' ') }
    .distinct().joinToString(", ")

/** 9.0 Settings → Privacy → AI Privacy Firewall: always on; what may leave the phone; recent decisions; a synthetic self-test. */
@Composable
fun PrivacyFirewallCard(vm: AppViewModel) {
    var test by remember { mutableStateOf<String?>(null) }
    var rows by remember { mutableStateOf(PrivacyFirewall.activity().reversed()) }
    SettingsGroup("AI Privacy Firewall") {
        listOf("Privacy Firewall" to "Always ON", "Default AI processing" to "On this phone",
            "Online AI access" to if (vm.onlineAllowed.value) "On: public requests only, after the check" else "Off",
            "Your name, memories, documents, files and earlier messages" to "Never sent online",
            "Uncertain content" to "Always stays on this phone", "Online fallback and search" to "A fresh privacy check every time").forEach { (k, v) ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {          // 9.0: two even columns, both wrap
                Text(k, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                Text(v, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f), textAlign = androidx.compose.ui.text.style.TextAlign.End,
                    color = if (v == "Always ON") MaterialTheme.colorScheme.primary else LocalExtra.current.muted)
            }
        }
        Text("Every online request (your providers, your Abhify server, news search, weather) is checked on this phone first. Only your current message can be sent, " +
            "and only when it contains nothing personal or unclear. The check is deterministic: no AI decides it. No checker can find every personal detail, so anything unclear stays here.",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        SwitchRow("Ask before sending online", "Auto and the online backup ask first and show who receives your message. Online mode is your own choice.",
            vm.askBeforeOnline.value) { vm.setAskBeforeOnline(it) }
        Text("Daily limit of online AI requests (today: ${PrivacyFirewall.usedToday()})", style = MaterialTheme.typography.bodyMedium)
        androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf(10 to "10", 50 to "50", 200 to "200", 0 to "No limit").forEach { (n, l) ->
                androidx.compose.material3.FilterChip(vm.dailyLimit.value == n, { vm.setDailyLimit(n) }, { Text(l) }) }
        }
        androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton({
                test = runCatching {
                    val (ok, failed) = PrivacyFirewall.selfTest(vm.g.context.assets.open("privacy_cases.json").bufferedReader().readText())
                    if (failed.isEmpty()) "✓ All $ok privacy checks passed on this phone." else "⚠️ ${failed.size} checks failed: ${failed.joinToString()}"
                }.getOrElse { "The test couldn't run: ${it.message}" }
            }) { Text("Test Privacy Firewall") }
            OutlinedButton({ rows = PrivacyFirewall.activity().reversed() }) { Text("Recent decisions") }
        }
        test?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
        if (rows.isEmpty()) Text("No online requests yet. Only the time, destination, decision and reason are kept, on this phone; never what you wrote.",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        rows.take(15).forEach { e ->
            Text("${DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(e.ts * 1000))} · ${e.destination} · " +
                (if (e.decision == "ALLOWED") "Allowed (no personal context found)" else "Blocked (${why(e.reasons).ifBlank { e.classification }})"),
                style = MaterialTheme.typography.bodySmall)
        }
    }
}

/** 9.0: "Send this question online?" (Ask before sending online). Shown above everything while a question waits. */
@Composable
fun OnlineAskDialog(vm: AppViewModel) {
    val ask = vm.onlineAsk.value ?: return
    androidx.compose.material3.AlertDialog(
        onDismissRequest = { ask.reply.complete(false) },
        title = { Text("Send this question online?") },
        text = { DialogText("${ask.provider} would answer it. Only this message is sent (no earlier messages, memories or documents); the AI Privacy Firewall found nothing personal in it.\n\nOnline requests today: ${PrivacyFirewall.usedToday()}" +
            (if (PrivacyFirewall.dailyLimit > 0) " of ${PrivacyFirewall.dailyLimit}" else "") + ".") },
        confirmButton = { androidx.compose.material3.TextButton({ ask.reply.complete(true) }) { Text("Send online") } },
        dismissButton = { androidx.compose.material3.TextButton({ ask.reply.complete(false) }) { Text("Answer on this phone") } })
}
