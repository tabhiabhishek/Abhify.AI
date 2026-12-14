package ai.abhify.android.ui

import ai.abhify.android.chat.tasks
import ai.abhify.android.chat.workspaces
import ai.abhify.android.productivity.FocusCore
import ai.abhify.android.productivity.IcsCore
import ai.abhify.android.productivity.ProductivityStore
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

/* 7.4 on this phone: Calendar (.ics import, preview, selective import, edit/delete) and Focus Mode (Pomodoro + custom, pause,
   resume, cancel, task link, history, daily/weekly statistics). Files on this phone only: nothing is synced or sent. */

/** A previewed file: kept in memory only, so "Import selected" re-parses exactly what was previewed. */
private data class Preview(val name: String, val text: String, val result: IcsCore.Result, val dups: List<Boolean>)
@Composable private fun Muted(t: String) = Text(t, style = MaterialTheme.typography.bodyMedium, color = LocalExtra.current.muted)

private fun whenText(e: Map<String, Any?>): String {
    val s = e["start"] as String
    return if (e["all_day"] == true) "$s (all day)" else s.replace('T', ' ').take(16) +
        when { e["tz_unresolved"] == true -> " (time zone not in the file)"; e["tzid"] != null && e["tzid"] != "UTC" -> " ${e["tzid"]}"; e["tzid"] == "UTC" -> " UTC"; else -> "" }
}

@Composable
fun CalendarScreen(vm: AppViewModel) {
    val store = vm.productivity
    var version by remember { mutableStateOf(0) }
    var preview by remember { mutableStateOf<Preview?>(null) }
    var chosen by remember { mutableStateOf(setOf<String>()) }
    var message by remember { mutableStateOf<String?>(null) }
    var editing by remember { mutableStateOf<Map<String, Any?>?>(null) }
    var deleting by remember { mutableStateOf<Map<String, Any?>?>(null) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) runCatching { vm.getApplication<android.app.Application>().contentResolver.openInputStream(uri)!!.use { it.readBytes().take(5_000_000).toByteArray().toString(Charsets.UTF_8) } }
            .onSuccess { text -> val (r, dups) = store.preview(text); preview = Preview(uri.lastPathSegment?.substringAfterLast('/') ?: "calendar.ics", text, r, dups)
                chosen = r.events.filterIndexed { i, _ -> !dups[i] }.map { it["key"] as String }.toSet() }
            .onFailure { message = "That file couldn't be read." }
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle("Calendar", { vm.back() })
        PageBody {
            Muted("Import events from an .ics file (exported from any calendar app). They stay on this phone; nothing is synced.")
            Button({ picker.launch(arrayOf("text/calendar", "text/x-vcalendar", "application/octet-stream", "*/*")) }) { Text("Import .ics file…") }
            message?.let { InfoNote(it) }
            preview?.let { (name, text, r, dups) ->
                SettingsGroup("Preview: ${r.events.size} event(s)" + (r.name?.let { " · $it" } ?: "")) {
                    r.errors.forEach { Text("⚠ ${it["message"]}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.warn) }
                    r.events.forEachIndexed { i, e -> val k = e["key"] as String
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(k in chosen, { chosen = if (it) chosen + k else chosen - k }, enabled = !dups[i])
                            Column { Text(e["title"] as String, style = MaterialTheme.typography.bodyMedium)
                                Text(whenText(e) + (if (e["rrule"] != null) " · repeats" else "") + (if (dups[i]) " · already imported" else ""),
                                    style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted) }
                        } }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button({ val (a, s) = store.import(text, chosen, name); message = "Imported $a event(s)" + (if (s > 0) ", $s duplicate(s) skipped." else "."); preview = null; version++ },
                            enabled = chosen.isNotEmpty()) { Text("Import ${chosen.size} selected") }
                        OutlinedButton({ preview = null }) { Text("Cancel") }
                    }
                }
            }
            val events = remember(version) { store.events().sortedWith(compareBy({ ProductivityStore.sortKey(it) }, { it["start"] as String })) }
            if (events.isEmpty() && preview == null) EmptyState("📅", "No events yet", "Import an .ics file to see your events here.")
            events.forEach { e -> Glass {
                Text(e["title"] as String, style = MaterialTheme.typography.titleSmall)
                Text(whenText(e) + ((e["location"] as String?)?.takeIf { it.isNotBlank() }?.let { " · $it" } ?: ""), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                if (e["rrule"] != null) Text("Next: " + IcsCore.expand(e, 3).joinToString(", ") { it.replace('T', ' ').take(16) }, style = MaterialTheme.typography.bodySmall)
                Row { TextButton({ editing = e }) { Text("Edit") }; TextButton({ deleting = e }) { Text("Delete", color = LocalExtra.current.bad) } }
            } }
        }
    }
    editing?.let { e -> var t by remember(e) { mutableStateOf(e["title"] as String) }; var l by remember(e) { mutableStateOf(e["location"] as String? ?: "") }
        var d by remember(e) { mutableStateOf(e["description"] as String? ?: "") }
        AlertDialog(onDismissRequest = { editing = null }, title = { Text("Edit event") }, text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            OutlinedTextField(t, { t = it.take(300) }, label = { Text("Title") }, singleLine = true)
            OutlinedTextField(l, { l = it.take(300) }, label = { Text("Location") }, singleLine = true)
            OutlinedTextField(d, { d = it.take(2000) }, label = { Text("Description") }, minLines = 2) } },
            confirmButton = { TextButton({ store.editEvent(e["id"] as String, t, l, d); editing = null; version++ }) { Text("Save") } },
            dismissButton = { TextButton({ editing = null }) { Text("Cancel") } }) }
    deleting?.let { e -> AlertDialog(onDismissRequest = { deleting = null }, title = { Text("Delete this event?") }, text = { DialogText(e["title"] as String) },
        confirmButton = { TextButton({ store.deleteEvent(e["id"] as String); deleting = null; version++ }) { Text("Delete", color = LocalExtra.current.bad) } },
        dismissButton = { TextButton({ deleting = null }) { Text("Cancel") } }) }
}


private fun mmss(ms: Long): String { val s = maxOf(0, ms / 1000); return "%d:%02d".format(s / 60, s % 60) }
private val KIND_LABEL = mapOf("focus" to "Focus", "short_break" to "Short break", "long_break" to "Long break")

@Composable
fun FocusScreen(vm: AppViewModel) {
    val store = vm.productivity
    var data by remember { mutableStateOf(store.focus()) }
    var tick by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(data.current?.state) { while (data.current?.state == "running") { delay(1000); tick = System.currentTimeMillis()
        if (FocusCore.remaining(data.current!!, tick) <= 0) data = store.focus() } }
    fun run(f: () -> Unit) { error = null; runCatching(f).onFailure { error = it.message } }
    val next = FocusCore.nextKind(data.history, data.settings)
    var kind by remember(next) { mutableStateOf(next) }
    var minutes by remember(kind, data.settings) { mutableStateOf((data.settings[kind] ?: 25).toString()) }
    var label by remember { mutableStateOf("") }
    var task by remember { mutableStateOf<FocusCore.Task?>(null) }
    val todos = remember { runCatching { vm.g.db.workspaces().flatMap { w -> vm.g.db.tasks(w.id).filter { !it.done }.take(5).map { FocusCore.Task("project_todo", it.id.toString(), "${w.name}: ${it.title}".take(160)) } }.take(15) }.getOrDefault(emptyList()) }
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle("Focus", { vm.back() })
        PageBody {
            error?.let { InfoNote(it) }
            val cur = data.current
            if (cur != null) Glass {
                Text(KIND_LABEL[cur.kind] + (if (cur.label.isNotBlank()) " · ${cur.label}" else "") + (cur.task?.let { " · ${it.title}" } ?: ""), style = MaterialTheme.typography.titleSmall)
                Text(mmss(FocusCore.remaining(cur, tick)), style = MaterialTheme.typography.displayMedium)
                Text(if (cur.state == "paused") "Paused" else "Running · keeps time even if you close the app", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (cur.state == "running") Button({ run { data = store.act("pause") } }) { Text("Pause") } else Button({ run { data = store.act("resume") } }) { Text("Resume") }
                    OutlinedButton({ run { data = store.act("cancel") } }) { Text("Cancel") }
                }
            } else SettingsGroup("Start a session") {
                Text("Suggested next: ${KIND_LABEL[next]}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) { FocusCore.KINDS.forEach { k -> FilterChip(kind == k, { kind = k }, { Text(KIND_LABEL.getValue(k)) }) } }
                OutlinedTextField(minutes, { minutes = it.filter(Char::isDigit).take(3) }, label = { Text("Minutes (1–240)") }, singleLine = true)
                if (kind == "focus") {
                    OutlinedTextField(label, { label = it.take(120) }, label = { Text("What are you focusing on? (optional)") }, singleLine = true)
                    if (todos.isNotEmpty()) { Text("Link a to-do (optional, nothing in it changes)", style = MaterialTheme.typography.labelLarge)
                        todos.forEach { t -> Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(task == t, { task = if (it) t else null }); Text(t.title, style = MaterialTheme.typography.bodySmall) } } }
                }
                Button({ run { data = store.start(kind, minutes.toIntOrNull(), label, task); tick = System.currentTimeMillis() } }) { Text("Start ${KIND_LABEL[kind]}") }
            }
            val st = FocusCore.stats(data.history, System.currentTimeMillis(), java.util.TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60_000)
            SettingsGroup("Your focus") {
                Text("Today: ${st.todayMinutes} min in ${st.todaySessions} session(s) · Last 7 days: ${st.weekMinutes} min", style = MaterialTheme.typography.bodyMedium)
                Text("Daily minutes (oldest → today): " + st.week.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                data.history.asReversed().take(10).forEach { h -> Text("${KIND_LABEL[h.kind]} · ${h.state} · ${FocusCore.elapsed(h, h.endedAt ?: h.startedAt) / 60_000} min" +
                    (if (h.label.isNotBlank()) " · ${h.label}" else "") + (h.task?.let { " · ${it.title}" } ?: ""), style = MaterialTheme.typography.bodySmall) }
            }
            SettingsGroup("Pomodoro lengths") {
                var f by remember(data.settings) { mutableStateOf(data.settings.getValue("focus").toString()) }
                var sb by remember(data.settings) { mutableStateOf(data.settings.getValue("short_break").toString()) }
                var lb by remember(data.settings) { mutableStateOf(data.settings.getValue("long_break").toString()) }
                var every by remember(data.settings) { mutableStateOf(data.settings.getValue("long_every").toString()) }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedTextField(f, { f = it.filter(Char::isDigit).take(3) }, label = { Text("Focus") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(sb, { sb = it.filter(Char::isDigit).take(3) }, label = { Text("Short") }, singleLine = true, modifier = Modifier.weight(1f)) }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedTextField(lb, { lb = it.filter(Char::isDigit).take(3) }, label = { Text("Long") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(every, { every = it.filter(Char::isDigit).take(2) }, label = { Text("Long every") }, singleLine = true, modifier = Modifier.weight(1f)) }
                OutlinedButton({ run { data = store.settings(mapOf("focus" to (f.toIntOrNull() ?: 0), "short_break" to (sb.toIntOrNull() ?: 0),
                    "long_break" to (lb.toIntOrNull() ?: 0), "long_every" to (every.toIntOrNull() ?: 0))) } }) { Text("Save lengths") }
            }
        }
    }
}
