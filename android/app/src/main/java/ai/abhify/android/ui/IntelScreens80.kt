package ai.abhify.android.ui

import ai.abhify.android.agent.OsCore
import ai.abhify.android.career.McqStore
import ai.abhify.android.chat.Workspace
import ai.abhify.android.chat.addWorkspace
import ai.abhify.android.chat.saveNote
import ai.abhify.android.chat.workspaces
import ai.abhify.android.docs.DocumentReader
import ai.abhify.android.docs.OcrNeeded
import ai.abhify.android.hub.HubCore
import ai.abhify.android.learn.StudyAndroid
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/* 8.0 on this phone: the Abhi overview (Today, monthly review, goals, skills, research, Abhi actions; voice-first mode), the
   multi-step plan dialog and the AI-suggestion check; 7.9: text from an image (on-phone text recognition, as for documents),
   then ask about it, save it as a note or add it to a research notebook. Everything stays on this phone. */

@Composable private fun Muted80(t: String) = Text(t, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
private fun offsetNow80() = java.util.TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60_000

// ---------------------------------------------------------------- 8.0 monthly review and overview
/** The monthly review from this phone's own records (Study, career practice, focus, goals, habits, the actions log). */
suspend fun monthlyReview(vm: AppViewModel): Map<String, Any?> = reviewInputs(vm).let { (inp, today) -> OsCore.monthly(inp, today) }

/** 8.3: this week vs the week before, from the same records as the monthly review. */
suspend fun weeklyReview(vm: AppViewModel): Map<String, Any?> = reviewInputs(vm).let { (inp, today) -> OsCore.weekly(inp, today) }

/** The review inputs (records on this phone only) and today's day number. */
private suspend fun reviewInputs(vm: AppViewModel): Pair<Map<String, Any?>, Long> = withContext(Dispatchers.IO) {
    val app = vm.getApplication<android.app.Application>()
    val now = System.currentTimeMillis(); val off = offsetNow80()
    val svc = StudyAndroid.service(app, StudyAndroid.NO_AI)
    val attempts = runCatching { McqStore(File(app.filesDir, "career_mcq.json")).load().attempts }.getOrDefault(emptyList())
    val events = runCatching { svc.skillEvents(off) }.getOrDefault(emptyList()) +
        attempts.filter { it.at > 0 }.map { mapOf("day" to HubCore.today(it.at, off), "kind" to "answer", "n" to 1, "ok" to if (it.correct) 1 else 0) }
    val focus = runCatching { vm.productivity.focus().history }.getOrDefault(emptyList()).map { s ->
        mapOf("kind" to s.kind, "state" to s.state, "planned_ms" to s.plannedMs, "started_at" to s.startedAt, "paused_total_ms" to s.pausedTotalMs,
            "paused_at" to s.pausedAt, "ended_at" to s.endedAt) }
    val actions = runCatching { vm.actions.log() }.getOrDefault(emptyList()).map { mapOf("status" to it.status, "at" to it.at) }
    mapOf("offset" to off, "events" to events, "focus" to focus, "goals" to runCatching { vm.personalHub.goals() }.getOrDefault(emptyList()),
        "habits" to runCatching { vm.personalHub.habits() }.getOrDefault(emptyList()), "actions" to actions) to HubCore.today(now, off)
}

private class Overview(val hub: Map<String, Any?>, val monthly: Map<String, Any?>, val weekly: Map<String, Any?>, val skills: Map<String, Any?>?, val notebooks: List<Map<String, Any?>>,
                       val actions: ai.abhify.android.agent.ActionsStore.Settings)

@Suppress("UNCHECKED_CAST")
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun OverviewScreen(vm: AppViewModel, withMic: (() -> Unit) -> Unit) {
    var data by remember { mutableStateOf<Overview?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var version by remember { mutableIntStateOf(0) }
    var conn by remember { mutableStateOf<Map<String, Any?>?>(null) }
    var connBusy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(version) {
        runCatching {
            Overview(hubInputs(vm), monthlyReview(vm), weeklyReview(vm), runCatching { skillsSummary(vm).first }.getOrNull(),
                withContext(Dispatchers.IO) { runCatching { vm.research.notebooks() }.getOrDefault(emptyList()) }, withContext(Dispatchers.IO) { vm.actions.settings() })
        }.onSuccess { data = it }.onFailure { error = it.message ?: "Couldn't build the overview." }
    }
    Column(Modifier.fillMaxSize()) {
        ScreenTitle("Abhi overview", { vm.back() }) { TextButton({ version++ }) { Text("Refresh") } }
        PageBody {
            Muted80("Everything Abhi keeps for you, in one place, from what is stored on this phone. Nothing is sent anywhere.")
            error?.let { InfoNote(it) }
            val d = data
            if (d == null && error == null) LinearProgressIndicator(Modifier.fillMaxWidth())
            if (d != null) {
                val now = System.currentTimeMillis(); val off = offsetNow80(); val t = HubCore.today(now, off)
                val habits = (d.hub["habits"] as? List<Map<String, Any?>>).orEmpty().filter { it["archived"] != true }
                val due = habits.filter { HubCore.habitStats(it, t).dueToday }
                val agenda = runCatching { HubCore.agenda((d.hub["events"] as? List<Map<String, Any?>>).orEmpty(), now, off) }.getOrDefault(emptyList())
                SettingsGroup("Today") {
                    if (agenda.isEmpty()) Muted80("Nothing on the calendar today.")
                    agenda.take(5).forEach { Text("${if (it.allDay) "All day" else it.start ?: ""} · ${it.title}", style = MaterialTheme.typography.bodySmall) }
                    Text("Focus today: ${(d.hub["focus"] as? Map<String, Any?>)?.get("today_minutes") ?: 0} min · Habits still due: " +
                        (if (due.isEmpty()) "none" else due.joinToString(", ") { it["title"] as String }), style = MaterialTheme.typography.bodySmall)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedButton({ vm.go(AppViewModel.Route.GOALS) }) { Text("Goals & habits") }
                        OutlinedButton({ vm.go(AppViewModel.Route.FOCUS) }) { Text("Focus") }
                        OutlinedButton({ vm.go(AppViewModel.Route.CALENDAR) }) { Text("Calendar") }
                    }
                }
                // 8.3: this week vs the week before (the same records, a 7-day window)
                val w = d.weekly
                val wl = w["learning"] as Map<String, Any?>; val wf = w["focus"] as Map<String, Any?>; val wh = w["habits"] as Map<String, Any?>
                fun wdiff(a: Any?, b: Any?): String { val x = (a as Number).toLong() - (b as Number).toLong(); return if (x == 0L) "" else " (${if (x > 0) "+" else ""}$x)" }
                SettingsGroup("This week · ${w["from"]} – ${w["to"]}") {
                    (w["highlights"] as List<String>).forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
                    Text("Study days ${(wl["this"] as Map<String, Any?>)["active_days"]}${wdiff((wl["this"] as Map<String, Any?>)["active_days"], (wl["last"] as Map<String, Any?>)["active_days"])} · " +
                        "focus ${(wf["this"] as Map<String, Any?>)["minutes"]} min${wdiff((wf["this"] as Map<String, Any?>)["minutes"], (wf["last"] as Map<String, Any?>)["minutes"])} · " +
                        "habit check-ins ${wh["this"]}${wdiff(wh["this"], wh["last"])} · goals completed ${w["goals_done"]}", style = MaterialTheme.typography.bodySmall)
                    Muted80("Numbers in brackets: compared with the week before.")
                }
                val m = d.monthly
                val lt = (m["learning"] as Map<String, Any?>)["this"] as Map<String, Any?>; val ll = (m["learning"] as Map<String, Any?>)["last"] as Map<String, Any?>
                val ft = (m["focus"] as Map<String, Any?>)["this"] as Map<String, Any?>; val fl = (m["focus"] as Map<String, Any?>)["last"] as Map<String, Any?>
                val goals = m["goals"] as Map<String, Any?>
                fun diff(a: Any?, b: Any?): String { val x = (a as Number).toLong() - (b as Number).toLong(); return if (x == 0L) "" else " (${if (x > 0) "+" else ""}$x)" }
                SettingsGroup("Monthly review · ${m["from"]} – ${m["to"]}") {
                    (m["highlights"] as List<String>).forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
                    Text("Study days ${lt["active_days"]}${diff(lt["active_days"], ll["active_days"])} · lessons ${lt["lessons"]}${diff(lt["lessons"], ll["lessons"])} · " +
                        "focus ${ft["minutes"]} min${diff(ft["minutes"], fl["minutes"])} · goals completed ${goals["done_recent"]} · Abhi actions ${(m["actions"] as Map<String, Any?>)["done"]}",
                        style = MaterialTheme.typography.bodySmall)
                    val hs = (m["habits"] as List<Map<String, Any?>>).take(5)
                    if (hs.isNotEmpty()) Muted80("Habits (last 30 days): " + hs.joinToString(" · ") { h -> "${h["title"]} " + (h["rate_30"]?.let { "$it%" } ?: "${h["week_done"]}/${h["week_target"]} this week") })
                    Muted80("Numbers in brackets: compared with the 30 days before.")
                }
                SettingsGroup("Goals") {
                    Text("${goals["active"]} active" + ((goals["overdue"] as Number).toLong().takeIf { it > 0 }?.let { " · $it past the target date" } ?: "") +
                        (goals["avg_progress"]?.let { " · average progress $it%" } ?: ""), style = MaterialTheme.typography.bodySmall)
                }
                SettingsGroup("Skills") {
                    val sk = d.skills; val rows = (sk?.get("skills") as? List<*>).orEmpty()
                    if (sk == null || rows.isEmpty()) Muted80("No practice recorded yet. Study lessons and quizzes build your skills.")
                    else {
                        Text("Overall ${sk["overall"]} · ${rows.size} skill(s) with practice", style = MaterialTheme.typography.bodySmall)
                        (sk["strongest"] as? List<*>)?.takeIf { it.isNotEmpty() }?.let { Muted80("Strongest: ${it.joinToString(", ")}") }
                        (sk["focus"] as? List<*>)?.takeIf { it.isNotEmpty() }?.let { Muted80("Focus next: ${it.joinToString(", ")}") }
                    }
                    OutlinedButton({ vm.go(AppViewModel.Route.SKILLS) }) { Text("My skills") }
                }
                SettingsGroup("Research") {
                    Text("${d.notebooks.size} notebook(s)" + d.notebooks.take(3).joinToString(", ", prefix = if (d.notebooks.isEmpty()) "" else ": ") { "${it["title"]}" },
                        style = MaterialTheme.typography.bodySmall)
                    OutlinedButton({ vm.go(AppViewModel.Route.RESEARCH) }) { Text("Research") }
                }
                // 8.5: Connections between your own items, with the reason for each link (computed on request, nothing stored)
                SettingsGroup("Connections") {
                    val cn = conn
                    if (cn == null) {
                        Muted80("Find chats, notes, memories and research that talk about the same things, with the reason for each link.")
                        OutlinedButton({ scope.launch { connBusy = true; conn = runCatching { vm.hub.connections() }.getOrNull() ?: mapOf("links" to emptyList<Any>(), "items" to emptyMap<String, Any>(), "scanned" to 0); connBusy = false } },
                            enabled = !connBusy) { Text(if (connBusy) "Finding…" else "Find connections") }
                    } else {
                        // 8.9 quality: links you hid ("not useful") are remembered on this phone and never shown again
                        var hidden by remember { mutableStateOf(vm.g.prefs.getStringSet("connections_hidden_v1", emptySet()).orEmpty()) }
                        val links = (cn["links"] as? List<Map<String, Any?>>).orEmpty().filter { "${it["a"]}|${it["b"]}" !in hidden }
                        val its = (cn["items"] as? Map<String, Map<String, Any?>>).orEmpty()
                        if (links.isEmpty()) Muted80("No connections yet (${cn["scanned"]} items checked). Links appear when two items share at least two distinctive words.")
                        links.forEach { l ->
                            val a = its[l["a"]].orEmpty(); val b = its[l["b"]].orEmpty()
                            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                TextButton({ vm.hub.openConnection(a["kind"] as? String, a["ref"]) }) { Text("${a["title"]}".take(40)) }
                                Text("↔", modifier = Modifier.align(Alignment.CenterVertically))
                                TextButton({ vm.hub.openConnection(b["kind"] as? String, b["ref"]) }) { Text("${b["title"]}".take(40)) }
                            }
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                androidx.compose.foundation.layout.Box(Modifier.weight(1f)) { Muted80("${l["reason"]}") }
                                TextButton({ hidden = hidden + "${l["a"]}|${l["b"]}"; vm.g.prefs.edit().putStringSet("connections_hidden_v1", hidden).apply() }) { Text("Hide") }
                            }
                        }
                        if (links.isNotEmpty()) Muted80("${links.size} link(s) from ${cn["scanned"]} items, computed on this phone from shared words.")
                    }
                }
                SettingsGroup("Abhi actions") {
                    Text(if (d.actions.permission) "On · ${d.actions.enabled.count { it.value }} action type(s) switched on" + (if (d.actions.suggest) " · AI suggestions on" else "")
                        else "Off (nothing is ever proposed)", style = MaterialTheme.typography.bodySmall)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedButton({ vm.go(AppViewModel.Route.ACTIONS) }) { Text("Abhi actions") }
                        if (vm.voiceSettings.value.enabled) Button({ withMic { vm.voiceState.startFirst() } }, modifier = Modifier.semantics { contentDescription = "Start voice-first mode" }) { Text("🎙 Voice-first mode") }
                    }
                    Muted80("Voice-first mode: talk with Abhi hands-free; it listens again after each answer until you say “stop” or “goodbye”. Actions still need a tap on Do it.")
                }
            }
        }
    }
}

// ---------------------------------------------------------------- 8.0 plans and the suggestion check (shown over the chat)
@Suppress("UNCHECKED_CAST")
@Composable
fun ActionPlanDialog(vm: AppViewModel) {
    val pl = vm.actionPlan.value ?: return
    val steps = pl["steps"] as List<Map<String, Any?>>
    var selected by remember(pl) { mutableStateOf(steps.indices.filter { steps[it]["id"] != null }.toSet()) }
    val result = vm.planResult.value
    AlertDialog(onDismissRequest = { vm.declinePlan() },
        title = { Text(pl["title"] as String) },
        text = { Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (result != null) { result.forEach { Text(it, style = MaterialTheme.typography.bodySmall) }; Muted80("Undo any step in Abhi actions.") }
            else {
                Muted80("Abhi can do these steps for you. Nothing happens until you tap the button; each step can be undone in Abhi actions.")
                steps.forEachIndexed { i, st ->
                    if (st["id"] != null) Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(i in selected, { on -> selected = if (on) selected + i else selected - i }, modifier = Modifier.semantics { contentDescription = st["preview"] as String })
                        Text(st["preview"] as String, style = MaterialTheme.typography.bodySmall)
                    } else Muted80("— ${st["preview"]} (this action type is switched off in Abhi actions)")
                }
            }
        } },
        confirmButton = { if (result == null) TextButton({ vm.applyPlan(selected) }) { Text("Do the selected steps") } else TextButton({ vm.actionPlan.value = null; vm.planResult.value = null }) { Text("Close") } },
        dismissButton = { if (result == null) TextButton({ vm.declinePlan() }) { Text("Not now") } else TextButton({ vm.actionPlan.value = null; vm.planResult.value = null; vm.go(AppViewModel.Route.ACTIONS) }) { Text("Abhi actions") } })
}

@Composable
fun ActionCheckingDialog(vm: AppViewModel) {
    if (!vm.actionChecking.value) return
    AlertDialog(onDismissRequest = { },
        title = { Text("Checking your request…") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            LinearProgressIndicator(Modifier.fillMaxWidth())
            Muted80("The AI on this phone is checking whether Abhi can do this for you. Nothing is done without your tap; nothing is sent.")
        } },
        confirmButton = { TextButton({ vm.skipSuggestion() }) { Text("Skip, just answer") } })
}

// ---------------------------------------------------------------- 7.9 text from an image
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ImageTextScreen(vm: AppViewModel) {
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    var name by remember { mutableStateOf<String?>(null) }
    var text by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf<String?>(null) }
    var picking by remember { mutableStateOf(false) }
    var lastDoc by remember { mutableStateOf<ai.abhify.android.docs.DocText?>(null) }
    fun read(uri: android.net.Uri, ocr: Boolean?) {
        scope.launch {
            busy = true; note = null
            try {
                val r = withContext(Dispatchers.IO) { DocumentReader.read(vm.g, uri, ocr) { } }
                name = r.doc.name; text = r.doc.text; lastDoc = r.doc
                note = if (r.doc.text.isBlank()) "No text was found. Try a sharper, well-lit photo taken straight on." else null
            } catch (e: OcrNeeded) { vm.ocrAsk.value = AppViewModel.OcrAsk(e.name, e.pages) { allow -> read(uri, allow) } }
            catch (e: Exception) { note = e.message ?: "This image couldn't be read." }
            busy = false
        }
    }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) read(uri, null) }
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle("Text from an image", { vm.back() })
        PageBody {
            Muted80("Pick a photo or screenshot (JPEG, PNG or WebP). Its text is read on this phone with text recognition (it asks first, as for documents); the image isn't kept.")
            Button({ picker.launch(arrayOf("image/jpeg", "image/png", "image/webp")) }, enabled = !busy) { Text("Choose an image…") }
            if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            note?.let { InfoNote(it) }
            if (name != null) {
                Text(name!!, style = MaterialTheme.typography.titleSmall)
                OutlinedTextField(text, { text = it.take(20_000) }, label = { Text("Text found (you can correct it)") }, minLines = 4, modifier = Modifier.fillMaxWidth())
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Button({ lastDoc?.let { d -> vm.attachment.value = d.copy(text = text); vm.tab.value = AppViewModel.Tab.CHAT; vm.home() } }, enabled = text.isNotBlank()) { Text("Ask about it in chat") }
                    OutlinedButton({
                        runCatching {
                            val ws = vm.chatWorkspace.value ?: vm.g.db.workspaces().firstOrNull() ?: Workspace(vm.g.db.addWorkspace("Inbox", "project"), "Inbox", "project")
                            vm.g.db.saveNote(null, ws.id, "From ${name}".take(120), text); "Saved as a note in \"${ws.name}\"."
                        }.fold({ note = it }, { note = "Couldn't save the note: ${it.message}" })
                    }, enabled = text.isNotBlank()) { Text("Save as a note") }
                    OutlinedButton({ picking = true }, enabled = text.isNotBlank()) { Text("Add to research") }
                    OutlinedButton({ clipboard.setText(AnnotatedString(text)); note = "Copied." }, enabled = text.isNotBlank()) { Text("Copy") }
                }
            }
        }
    }
    if (picking) {
        val nbs = remember { runCatching { vm.research.notebooks() }.getOrDefault(emptyList()) }
        AlertDialog(onDismissRequest = { picking = false }, title = { Text("Add to a research notebook") }, text = { Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (nbs.isEmpty()) Muted80("No notebooks yet. Create one in Research first.")
            nbs.forEach { nb -> TextButton({
                runCatching { vm.research.pin(nb["id"] as String, mapOf("kind" to "note", "ref" to "image:${(name + text).hashCode()}", "title" to "Text from ${name}", "excerpt" to text.take(1200))) }
                    .fold({ note = "Added to \"${nb["title"]}\"." }, { note = "Couldn't add it: ${it.message}" })
                picking = false }) { Text(nb["title"] as String) } }
        } }, confirmButton = { TextButton({ picking = false }) { Text("Cancel") } })
    }
}

// ---------------------------------------------------------------- 8.0 Home: a better AI model for this phone (Part 9)
/** Shown only when [ai.abhify.android.model.ModelSelector.upgrade] finds a catalog model (pinned URL + SHA-256) that passes
 *  every compatibility check, is comfortable on this phone right now and is larger than the active one. Dismiss and Remind me
 *  later (7 days) are remembered; Install opens AI models, where the download asks for confirmation as before. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ModelUpgradeCard(vm: AppViewModel) {
    val prefs = vm.g.prefs
    var hidden by remember { mutableStateOf(false) }
    // 8.2.1: a better model already on the phone is offered first (one tap, no download); otherwise a larger catalog model
    val installedIds = remember(vm.modelRev.intValue) { runCatching { vm.g.store.installed().map { it.id }.toSet() }.getOrDefault(emptySet()) }
    val switchRec = remember(vm.modelRev.intValue) {
        runCatching { ai.abhify.android.model.ModelSelector.switchTo(vm.g.catalog, vm.device.value, installedIds, vm.g.store.activeId()) }.getOrNull()
    }
    if (!hidden && switchRec != null && !vm.g.prefs.getStringSet("model_rec_dismissed", emptySet())!!.contains("switch:" + switchRec.id)) {
        SettingsGroup("Use your better model") {
            Text("${switchRec.name} is already on this phone and suits it. It answers noticeably better than the model in use.", style = MaterialTheme.typography.bodySmall)
            Muted80("Needs about ${switchRec.estimatedRuntimeMb} MB of memory while answering · offline")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Button({ vm.pickModel("device:${switchRec.id}"); hidden = true }) { Text("Use ${switchRec.name}") }
                TextButton({ vm.g.prefs.edit().putStringSet("model_rec_dismissed", vm.g.prefs.getStringSet("model_rec_dismissed", emptySet())!! + ("switch:" + switchRec.id)).apply(); hidden = true }) { Text("Dismiss") }
            }
        }
        return
    }
    val rec = remember(vm.modelRev.intValue) {
        runCatching {
            ai.abhify.android.model.ModelSelector.upgrade(vm.g.catalog, vm.device.value, installedIds, vm.g.store.activeId())
        }.getOrNull()
    }
    if (hidden || rec == null) return
    if (prefs.getStringSet("model_rec_dismissed", emptySet())!!.contains(rec.id)) return
    if (prefs.getLong("model_rec_later_${rec.id}", 0L) > System.currentTimeMillis()) return
    val active = vm.g.store.activeId()?.let { id -> vm.g.catalog.models.firstOrNull { it.id == id }?.name } ?: "none"
    SettingsGroup("A better AI model is available for your device") {
        Text("Compatible with this phone. Nothing is downloaded or changed until you choose.", style = MaterialTheme.typography.bodySmall)
        Muted80("Model: ${rec.name} (${rec.parameters}, ${rec.quantization}) · download about ${"%.1f".format(java.util.Locale.ROOT, rec.sizeBytes / 1e9)} GB")
        Muted80("Runs on this phone (offline) · needs about ${rec.estimatedRuntimeMb} MB of memory · licence ${rec.license}")
        Muted80("Current model: $active")
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Button({ vm.go(AppViewModel.Route.MODELS) }) { Text("Install model") }
            OutlinedButton({ vm.go(AppViewModel.Route.MODELS) }) { Text("View details") }
            TextButton({ prefs.edit().putLong("model_rec_later_${rec.id}", System.currentTimeMillis() + 7 * 86_400_000L).apply(); hidden = true }) { Text("Remind me later") }
            TextButton({ prefs.edit().putStringSet("model_rec_dismissed", prefs.getStringSet("model_rec_dismissed", emptySet())!! + rec.id).apply(); hidden = true }) { Text("Dismiss") }
        }
    }
}
