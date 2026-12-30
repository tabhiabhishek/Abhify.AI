package ai.abhify.android.ui

import ai.abhify.android.backup.Backup
import ai.abhify.android.backup.Storage
import ai.abhify.android.storage.Cat as StorageCat
import ai.abhify.android.chat.MemoryItem
import ai.abhify.android.drive.DriveApi
import ai.abhify.android.drive.DriveStatus
import ai.abhify.android.memory.MemoryKit
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import java.text.DateFormat
import java.util.Date

@Composable
internal fun Screen(vm: AppViewModel, title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle(title, { vm.back() })
        TaskStatus(vm)
        androidx.compose.runtime.CompositionLocalProvider(LocalRowAccent provides PageIdentity.of(title)?.first) { PageBody(content = content) }
    }
}
@Composable private fun Muted(t: String) = Text(t, style = MaterialTheme.typography.bodyMedium, color = LocalExtra.current.muted)
internal fun when_(ms: Long) = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date(ms))

/** "Save to a file" helper: the system picker chooses where; the text/bytes are written only after it returns. */
@Composable
private fun rememberSaver(onDone: (String) -> Unit): (String, ByteArray) -> Unit {
    val ctx = LocalContext.current; val scope = rememberCoroutineScope()
    var pending by remember { mutableStateOf<ByteArray?>(null) }
    val l = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("*/*")) { uri ->
        val b = pending; pending = null
        if (uri != null && b != null) scope.launch {
            onDone(runCatching { kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { ctx.contentResolver.openOutputStream(uri)?.use { it.write(b) } ?: error("couldn't open") }
                "Saved (${Storage.human(b.size.toLong())})." }.getOrElse { "Couldn't save: ${it.message}" })
        }
    }
    return { name, bytes -> pending = bytes; l.launch(name) }
}

/**
 * 10.1 (owner): saves a backup with the system picker, then READS IT BACK and checks it ([Backup.check]) before saying
 * "saved" and adding it to History. If the check fails nothing is recorded and the message says so.
 */
@Composable
private fun rememberBackupSaver(b: BackupState, onDone: (String) -> Unit): (String, ByteArray, List<String>) -> Unit {
    val ctx = LocalContext.current; val scope = rememberCoroutineScope()
    var pending by remember { mutableStateOf<Triple<ByteArray, List<String>, String?>?>(null) }
    val l = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        val p = pending; pending = null
        if (uri != null && p != null) scope.launch {
            val (bytes, cats, pass) = p
            val problem = runCatching {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    ctx.contentResolver.openOutputStream(uri, "wt")?.use { it.write(bytes) } ?: error("couldn't open the file")
                    Backup.check(ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() }, bytes, pass)
                }
            }.getOrElse { "Couldn't save: ${it.message}" }
            if (problem == null) { b.record("This phone (file)", cats, bytes); onDone("Saved and checked (${Storage.human(bytes.size.toLong())}${if (pass != null) ", encrypted" else ", NOT encrypted"}).") }
            else onDone("Not saved: $problem")
        }
    }
    return { name, bytes, cats -> pending = Triple(bytes, cats, b.passFor(bytes)); l.launch(name) }
}

// ====================================================================== personal memory
@Composable
fun PersonalMemoryScreen(vm: AppViewModel) {
    val m = vm.memory
    LaunchedEffect(Unit) { m.load() }
    var adding by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<MemoryItem?>(null) }
    var deleting by remember { mutableStateOf<MemoryItem?>(null) }
    var clearAll by remember { mutableStateOf(false) }
    var merging by remember { mutableStateOf(false) }
    var mergeGroup by remember { mutableStateOf<List<MemoryItem>?>(null) }
    var pendingMerge by remember { mutableStateOf(false) }
    val save = rememberSaver { vm.studio.message.value = it }
    Screen(vm, "Memory") {
        Glass {
            Text("Personal memory stores selected information that helps Abhify.AI personalize responses. It is separate from your complete chat history and learning documents.",
                style = MaterialTheme.typography.bodyMedium)
            Muted("Only memories related to your question are given to the AI on this phone (shown under each answer). Online AI never gets them (AI Privacy Firewall). Stored on this phone.")
            SwitchRow("Use personal memory", "Off: nothing is stored from chats and no memory is used.", vm.memoriesEnabled.value) { vm.setMemoriesEnabled(it) }
            // 9.6 dev.2 (owner decision D2)
            SwitchRow("Use my earlier chats as context", "Relevant parts of your other chats help answers on this phone. Listed under each answer; never sent online.",
                vm.earlierChats.value) { vm.setEarlierChats(it) }
            // 9.6 dev.3: optional "never used" review (a suggestion only; nothing is deleted)
            Text("Suggest reviewing memories never used in an answer after", style = MaterialTheme.typography.bodyMedium)
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(0, 30, 60, 90, 180).forEach { d -> FilterChip(vm.memoryUnusedDays.intValue == d, { vm.setMemoryUnusedDays(d) }, { Text(if (d == 0) "Off" else "$d days") }) }
            }
            Text("${m.items.size} ${if (m.items.size == 1) "memory" else "memories"} · ${Storage.human(m.bytes.value)} · last backup: " + (m.lastBackup()?.let { when_(it.createdAt) + " (" + it.location + ")" } ?: "never"),
                style = MaterialTheme.typography.labelLarge)
        }
        if (m.items.isNotEmpty()) MemoryOverview(vm)
        WeeklyMemoryCard(vm)                                          // 7.3.3
        MemoryReviewCard(vm) { mergeGroup = it }
        androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Button({ adding = true }) { Text("＋ Add") }
            OutlinedButton(m::suggestFromChat, enabled = vm.taskBusy.value == null) { Text("Suggest from current chat") }
            if (m.groups().isNotEmpty()) OutlinedButton({ merging = true }) { Text("Merge duplicates (${m.groups().size})") }
        }
        Field(m.query.value, { m.query.value = it }, "Search memories")
        androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            FilterChip(m.category.value == null, { m.category.value = null }, { Text("All") })
            MemoryKit.CATEGORIES.forEach { c -> val n = m.items.count { it.category == c }; if (n > 0) FilterChip(m.category.value == c, { m.category.value = c }, { Text("$c ($n)") }) }
        }
        if (m.candidates.isNotEmpty()) CandidatesCard(vm)
        val list = m.visible()
        // 10.4 (P1/P5): a skeleton until the first load, so "No memories yet" never flashes
        if (list.isEmpty()) StateView(LoadState.of(m.loaded.value || m.items.isNotEmpty(), list.size, if (m.items.isEmpty()) "" else "filtered"), "🧠", "No memories yet",
            "Add one, say \"remember that …\" in chat, or let the AI suggest some from a chat (you approve each).",
            searchHint = "Try another word or category.", skeleton = { SkeletonList(3) })
        list.forEach { it2 ->
            Glass(onClick = { editing = it2 }) {
                Text(it2.content, style = MaterialTheme.typography.bodyLarge)
                Text("${it2.category} · " + listOf("low", "normal", "high")[(it2.importance - 1).coerceIn(0, 2)] + " importance · added " + when_(it2.createdAt) + " · updated " + when_(it2.updatedAt) +
                    (it2.lastUsedAt?.let { " · last used " + when_(it) + " (${it2.useCount}×)" } ?: " · not used yet") +
                    (it2.expiresAt?.let { e -> if (it2.expired()) " · expired" else " · expires " + DateFormat.getDateInstance().format(Date(e)) } ?: ""),
                    style = MaterialTheme.typography.bodySmall, color = if (it2.expired()) LocalExtra.current.warn else LocalExtra.current.muted)
                Text("💡 " + ai.abhify.android.memory.MemoryCorrections.whyUseful(it2), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)   // 9.6 dev.3
                MemoryProvenance(vm, it2)
                Row { TextButton({ editing = it2 }) { Text("Edit") }; TextButton({ deleting = it2 }) { Text("Delete", color = LocalExtra.current.bad) } }
            }
        }
        SettingsGroup("Export and backup") {
            androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                OutlinedButton({ save("abhify-memory.json", m.exportJson().toByteArray()) }) { Text("Export JSON") }
                OutlinedButton({ save("abhify-memory.md", m.exportMd().toByteArray()) }) { Text("Export Markdown") }
                OutlinedButton({ vm.backup.toDrive(memoryOnly = true) }, enabled = vm.drive.busy.value == null) { Text("Back up to Drive") }
            }
            Muted("Export JSON / Markdown is not encrypted: anyone who gets that file can read your memories. Use Backup & restore for an encrypted backup.")   // 10.1 (B6)
            Muted("A memory backup contains only your memories. Backups for Google Drive are always encrypted: set a passphrase (8+ characters) in Backup & restore first. Nothing is uploaded automatically.")
            if (m.items.isNotEmpty()) TextButton({ clearAll = true }) { Text("Delete all memories", color = LocalExtra.current.bad) }
        }
    }
    editing?.let { e -> MemoryDialog(e, onClose = { editing = null }) { c, cat, imp, days -> m.update(e, c, cat, imp, days); editing = null } }
    if (adding) MemoryDialog(null, onClose = { adding = false }) { c, cat, imp, days -> m.add(c, cat, imp, days); adding = false }
    m.pending.value?.let { p -> if (p.conflictWith != null && !pendingMerge) AlertDialog(onDismissRequest = { m.pending.value = null }, title = { Text("This may contradict a memory") },
        text = { DialogText("Existing: \"${p.conflictWith.content}\"\n(${m.provenance(p.conflictWith)})\n\nNew: \"${p.content}\"\n\n" +
            (p.reasons.filterNot { it.startsWith("may contradict") }.takeIf { it.isNotEmpty() }?.let { "It also " + it.joinToString("; ") + ".\n\n" } ?: "") + "Nothing changes until you choose.") },
        confirmButton = { Column(horizontalAlignment = Alignment.End) {
            TextButton(m::replacePending) { Text("Replace the existing one") }
            TextButton(m::confirmPending) { Text("Keep both") }
            TextButton({ pendingMerge = true }) { Text("Merge…") } } },
        dismissButton = { TextButton({ m.pending.value = null }) { Text("Keep existing") } })
    else if (p.conflictWith == null) AlertDialog(onDismissRequest = { m.pending.value = null }, title = { Text("Save this memory?") },
        text = { DialogText("\"${p.content}\"\n\nIt " + p.reasons.joinToString("; ") + ". Save it only if you really want it remembered.") },
        confirmButton = { TextButton(m::confirmPending) { Text("Save anyway") } }, dismissButton = { TextButton({ m.pending.value = null }) { Text("Don't save") } }) }
    // merge for a conflict at add time: edit one text that replaces the existing memory
    m.pending.value?.takeIf { pendingMerge }?.let { p -> p.conflictWith?.let { old ->
        MemoryDialog(old.copy(content = old.content.trimEnd('.') + "; " + p.content), onClose = { pendingMerge = false; m.pending.value = null }) { c, cat, imp, days ->
            m.update(old, c, cat, imp, days); pendingMerge = false; m.pending.value = null } } }
    mergeGroup?.let { grp -> MemoryDialog(grp.first().copy(content = grp.joinToString("; ") { it.content.trimEnd('.') }), onClose = { mergeGroup = null }) { c, cat, imp, days ->
        m.update(grp.first(), c, cat, imp, days); grp.drop(1).forEach { m.delete(it) }; mergeGroup = null } }
    deleting?.let { d -> AlertDialog(onDismissRequest = { deleting = null }, title = { Text("Delete this memory?") }, text = { DialogText(d.content) },
        confirmButton = { TextButton({ m.delete(d); deleting = null }) { Text("Delete", color = LocalExtra.current.bad) } }, dismissButton = { TextButton({ deleting = null }) { Text("Cancel") } }) }
    if (clearAll) AlertDialog(onDismissRequest = { clearAll = false }, title = { Text(if (m.items.size == 1) "Delete the 1 memory?" else "Delete all ${m.items.size} memories?") },
        text = { DialogText("They are removed from this phone (and from your account if sync is on). Chats and documents are not affected.") },
        confirmButton = { TextButton({ vm.clearAllMemories(); clearAll = false; m.load() }) { Text("Delete all", color = LocalExtra.current.bad) } },
        dismissButton = { TextButton({ clearAll = false }) { Text("Cancel") } })
    if (merging) MergeDialog(vm) { merging = false }
}

@Composable
private fun MemoryDialog(m: MemoryItem?, onClose: () -> Unit = {}, onSave: (String, String, Int, Int?) -> Unit) {
    var text by remember(m?.id) { mutableStateOf(m?.content.orEmpty()) }
    var cat by remember(m?.id) { mutableStateOf(m?.category ?: "General") }
    var imp by remember(m?.id) { mutableIntStateOf(m?.importance ?: 2) }
    var days by remember(m?.id) { mutableStateOf("") }
    AlertDialog(onDismissRequest = onClose, title = { Text(if (m == null) "Add memory" else "Edit memory") },
        text = { Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            OutlinedTextField(text, { text = it.take(300) }, label = { Text("A short fact (e.g. I prefer PyTorch examples)") }, minLines = 2)
            Text("Category", style = MaterialTheme.typography.labelLarge)
            androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                MemoryKit.CATEGORIES.forEach { c -> FilterChip(cat == c, { cat = c }, { Text(c) }) } }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) { listOf(1 to "Low", 2 to "Normal", 3 to "High").forEach { (v, l) -> FilterChip(imp == v, { imp = v }, { Text(l) }) } }
            OutlinedTextField(days, { days = it.filter(Char::isDigit).take(4) }, label = { Text("Expires after N days (optional)") }, singleLine = true)
        } },
        confirmButton = { TextButton({ onSave(text, cat, imp, days.toIntOrNull()) }, enabled = text.isNotBlank()) { Text("Save") } },
        dismissButton = { TextButton(onClose) { Text("Cancel") } })
}

@Composable
private fun CandidatesCard(vm: AppViewModel) {
    val m = vm.memory
    val clash = remember(m.candidates.size) { m.candidates.map { ai.abhify.android.memory.MemoryReview.conflictWith(it.content, m.items, m.related) } }
    val picked = remember(m.candidates.size) { mutableStateListOf<Int>().apply { m.candidates.forEachIndexed { i, c -> if (c.sensitive.isEmpty() && c.duplicateOf == null && clash[i] == null) add(i) } } }
    SettingsGroup("Suggested memories (nothing is saved until you approve)") {
        m.candidates.forEachIndexed { i, c ->
            Row(verticalAlignment = Alignment.Top) {
                Checkbox(i in picked, { on -> if (on) picked += i else picked -= i }, Modifier.semantics { contentDescription = "Keep: ${c.content}" })
                Column {
                    Text(c.content, style = MaterialTheme.typography.bodyMedium); Text(c.category, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                    c.duplicateOf?.let { Text("Similar to an existing memory: \"${it.take(80)}\"", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.warn) }
                    if (c.sensitive.isNotEmpty()) Text("Looks like a ${c.sensitive.joinToString()}: not selected", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.warn)
                    clash.getOrNull(i)?.let { Text("May contradict: \"${it.content.take(80)}\" — not selected; add it with ＋ Add to choose replace / keep both / merge", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.warn) }
                }
            }
        }
        Row { Button({ m.approve(picked.map { m.candidates[it] }) }, enabled = picked.isNotEmpty()) { Text("Save ${picked.size} selected") }
            TextButton({ m.candidates.clear() }) { Text("Discard") } }
    }
}

@Composable
private fun MergeDialog(vm: AppViewModel, onClose: () -> Unit) {
    val groups = vm.memory.groups()
    var idx by remember { mutableIntStateOf(0) }
    val g = groups.getOrNull(idx) ?: run { onClose(); return }
    var keep by remember(idx) { mutableStateOf(g.first().content) }
    AlertDialog(onDismissRequest = onClose, title = { Text("Merge similar memories (${idx + 1} of ${groups.size})") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            g.forEach { Text("• ${it.content}", style = MaterialTheme.typography.bodyMedium) }
            OutlinedTextField(keep, { keep = it.take(300) }, label = { Text("Keep this text") }, minLines = 2)
        } },
        confirmButton = { TextButton({ vm.memory.merge(g, keep); if (idx + 1 >= groups.size) onClose() else idx++ }) { Text("Merge") } },
        dismissButton = { TextButton({ if (idx + 1 >= groups.size) onClose() else idx++ }) { Text("Skip") } })
}

// ====================================================================== Google Drive
@Composable
fun DriveScreen(vm: AppViewModel) {
    val d = vm.drive
    LaunchedEffect(Unit) { d.loadFiles(); if (d.connected.value && d.rootState.value == "unknown") d.check() }
    DriveAuthHost(vm)
    val ctx = LocalContext.current; val scope = rememberCoroutineScope()
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) scope.launch {
        runCatching { kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
            val name = ctx.contentResolver.query(uri, null, null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(c.getColumnIndexOrThrow(android.provider.OpenableColumns.DISPLAY_NAME)) else null } ?: "file"
            Triple(name, ctx.contentResolver.getType(uri), ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes() }) }
        }.onSuccess { (n, mime, b) -> if (b.size > 25 * 1024 * 1024) d.message.value = "$n is larger than 25 MB." else d.uploadFile(n, mime, b) }
         .onFailure { d.message.value = "Couldn't read the file: ${it.message}" } } }
    var trashing by remember { mutableStateOf<DriveApi.Item?>(null) }
    Screen(vm, "Google Drive") {
        DriveStatusCard(vm)
        d.busy.value?.let { BusyBanner(it + (d.progress.value?.let { p -> " · ${(p * 100).toInt()}%" } ?: "")) }
        d.message.value?.let { Text(it, color = if (it.contains("fail", true) || it.contains("couldn't", true) || it.contains("isn't configured", true)) LocalExtra.current.bad else MaterialTheme.colorScheme.tertiary) }
        // v3.5: the background upload queue
        val waiting = d.files.filter { it.status in setOf(DriveStatus.PENDING_UPLOAD, DriveStatus.CONFLICT, DriveStatus.FAILED, DriveStatus.CANCELLED) }
        if (waiting.isNotEmpty() || d.uploading.value != null) Glass {
            Text("Upload queue (${waiting.size})", style = MaterialTheme.typography.titleSmall)
            d.uploading.value?.let { (n, f) -> Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp); Spacer(Modifier.width(8.dp))
                Text("Uploading $n" + (f?.let { " · ${(it * 100).toInt()}%" } ?: ""), Modifier.weight(1f), style = MaterialTheme.typography.bodySmall) } }
            waiting.forEach { f -> Column(Modifier.padding(vertical = 2.dp)) {
                Text("${f.name} → ${f.folder}" + (f.size?.let { " · ${Storage.human(it)}" } ?: ""), style = MaterialTheme.typography.bodyMedium)
                Text(DriveStatus.label(f.status) + (if (f.attempts > 0) " · attempt ${f.attempts}" else "") + (f.error?.let { " · $it" } ?: ""),
                    style = MaterialTheme.typography.bodySmall, color = if (f.status == DriveStatus.PENDING_UPLOAD) LocalExtra.current.muted else LocalExtra.current.warn)
                Row {
                    if (f.status == DriveStatus.CONFLICT) TextButton({ d.conflict.value = f }) { Text("Resolve…") }
                    if (f.status == DriveStatus.FAILED || f.status == DriveStatus.CANCELLED || (f.status == DriveStatus.PENDING_UPLOAD && f.error != null)) TextButton({ d.retry(f) }) { Text("Retry") }
                    TextButton({ d.forget(f) }) { Text("Remove") }
                }
            } }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Switch(d.wifiOnly.value, d::setWifiOnly); Spacer(Modifier.width(8.dp)); Text("Upload on Wi-Fi only", Modifier.weight(1f))
                if (waiting.any { it.status == DriveStatus.PENDING_UPLOAD }) TextButton(d::cancelAll) { Text("Cancel uploads") }
            }
            Muted("Uploads continue in the background, also after you close Abhify, whenever there is a connection. Android decides the exact moment. " +
                "Remove only takes an item off this list; nothing is deleted on the phone or on Drive.")
        }
        if (d.connected.value) {
            SettingsGroup("Upload (your choice; sent in the background)") {
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    OutlinedButton({ picker.launch(arrayOf("*/*")) }, enabled = d.busy.value == null) { Text("A file → Imports") }
                    OutlinedButton(d::uploadNotes, enabled = d.busy.value == null) { Text("All notes → Exports") }
                    OutlinedButton({ vm.backup.toDrive() }, enabled = d.busy.value == null) { Text("App backup → Backups") }
                }
                Muted("Library documents: Documents tab → a document → \"☁ To Drive\". Chats: History → \"☁ To Drive\". Memory: Personal memory → Back up to Drive.")
            }
            d.remote.entries.sortedBy { it.key }.forEach { (folder, items) ->
                Glass {
                    Text("Abhify.AI / $folder (${items.size})", style = MaterialTheme.typography.titleSmall)
                    if (items.isEmpty()) Muted("Empty.")
                    items.forEach { it2 -> Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) { Text(it2.name, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(listOfNotNull(it2.size?.let { s -> Storage.human(s) }, it2.modified?.take(16)?.replace('T', ' ')).joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted) }
                        TextButton({ d.download(folder, it2) }, enabled = d.busy.value == null) { Text(if (folder.endsWith("Backups")) "Restore…" else "Download") }
                        TextButton({ trashing = it2 }) { Text("Delete", color = LocalExtra.current.bad) }
                    } }
                }
            }
        }
        if (d.files.isNotEmpty()) SettingsGroup("Upload history and status") {
            d.files.take(40).forEach { f -> Column(Modifier.padding(vertical = 2.dp)) {
                Text("${f.name} → ${f.folder}", style = MaterialTheme.typography.bodyMedium)
                Text(DriveStatus.label(f.status) + (f.error?.let { " · $it" } ?: "") + " · " + when_(f.updatedAt), style = MaterialTheme.typography.bodySmall,
                    color = when (f.status) { DriveStatus.SYNCED -> LocalExtra.current.ok; DriveStatus.FAILED, DriveStatus.CONFLICT -> LocalExtra.current.warn; else -> LocalExtra.current.muted })
                Row { if (f.status == DriveStatus.FAILED || f.status == DriveStatus.CANCELLED) TextButton({ d.retry(f) }) { Text("Retry") }
                    TextButton({ d.forget(f) }) { Text("Remove from list") } }
            } }
            Muted("Status only. Deleting here never deletes a file on the phone or on Drive.")
        }
        DriveMigrationCard(vm)
    }
    d.conflict.value?.let { c -> AlertDialog(onDismissRequest = { d.conflict.value = null }, title = { Text("\"${c.name}\" is already on Drive") },
        text = { DialogText("A different file with this name is in Abhify.AI/${c.folder} (modified ${c.driveModified?.take(16)?.replace('T', ' ') ?: "?"}). Nothing was changed. Keep both (upload as a numbered copy) or replace the Drive file?") },
        confirmButton = { TextButton({ d.resolve(c, replace = false) }) { Text("Keep both") } },
        dismissButton = { androidx.compose.foundation.layout.FlowRow { TextButton({ d.resolve(c, replace = true) }) { Text("Replace on Drive") }; TextButton({ d.conflict.value = null }) { Text("Later") } } }) }
    trashing?.let { t -> AlertDialog(onDismissRequest = { trashing = null }, title = { Text("Delete \"${t.name}\" on Google Drive?") },
        text = { DialogText("It moves to Drive's trash (restorable there for 30 days). Nothing on this phone is deleted.") },
        confirmButton = { TextButton({ d.trash(t); trashing = null }) { Text("Delete on Drive", color = LocalExtra.current.bad) } },
        dismissButton = { TextButton({ trashing = null }) { Text("Cancel") } }) }
}

// ====================================================================== storage
/** 9.2.0-dev.6 Storage & data (owner 2026-12-16): measured sizes, separate safe actions, saved content protected. */
@Composable
fun StorageScreen(vm: AppViewModel) {
    val s = vm.storage
    LaunchedEffect(Unit) { s.measure(); vm.backup.loadHistory() }
    val core = ai.abhify.android.storage.StorageCore
    var keepCrash by remember { mutableStateOf(true) }
    val chosen = remember { mutableStateListOf<String>() }
    var removing by remember { mutableStateOf<Pair<String, String>?>(null) }      // "model:<id>" / "search" / "speech" → name
    Screen(vm, "Storage & data") {
        val scan = s.scan.value
        s.busy.value?.let { b -> Row(verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(Modifier.size(20.dp)); Spacer(Modifier.width(8.dp)); Text(b, Modifier.weight(1f)); TextButton(s::cancel) { Text("Stop") } } }
        s.result.value?.let { Glass { Text(it, style = MaterialTheme.typography.bodyMedium) } }
        // 9.6 dev.1 (B7): the start-up database check, and a kept copy of a damaged database (only when there is something to say)
        remember { ai.abhify.android.chat.DbSafety.status(vm.g.prefs) }?.let { Glass { Text("⚠ $it", style = MaterialTheme.typography.bodyMedium) } }
        if (scan == null) return@Screen
        Glass {
            val sys = s.system.value
            Text("Abhify on this phone: ${core.human(sys?.total ?: scan.total)}", style = MaterialTheme.typography.titleLarge)
            if (sys != null) {
                Muted("Android's figures: app ${core.human(sys.appBytes)} (the installed app and its compiled code) · data ${core.human(sys.dataBytes)} (of which cache ${core.human(sys.cacheBytes)}).")
                val unseen = sys.dataBytes - scan.total
                if (unseen > (1L shl 20)) Muted("${core.human(unseen)} of the data is counted by Android but can't be measured file by file by the app (not classified).")
            } else Muted("Android didn't give its own figures on this phone; the sizes below are Abhify's own measurement of its folders.")
            Spacer(Modifier.height(6.dp))
            StorageCat.entries.forEach { c -> val b = scan.bytes(c); if (b > 0 || c == StorageCat.MODELS) Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text((if (c in StorageCat.protectedCats) "🔒 " else "") + c.label, style = MaterialTheme.typography.bodyMedium)
                    Text(c.what, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
                }
                Text(core.human(b), fontWeight = FontWeight.SemiBold)
            } }
            if (s.dbParts.value.isNotEmpty()) {
                Spacer(Modifier.height(6.dp))
                Text("Inside the database (stored text, approximate):", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                s.dbParts.value.forEach { (k, v) -> Row { Text("  $k", Modifier.weight(1f), style = MaterialTheme.typography.bodySmall); Text(core.human(v), style = MaterialTheme.typography.bodySmall) } }
            }
            Muted("Measured now, file by file. 🔒 = never removed by a cleanup here.")
        }
        // 9.2 dev.8 (owner): where the space goes, in plain words, and the manual encrypted backup
        SettingsGroup("Where the space goes") {
            val active = vm.g.store.activeId()
            val models = scan.items(StorageCat.MODELS).filter { (id, _) -> vm.g.catalog.byId(id) != null }
                .map { (id, b) -> ai.abhify.android.storage.StorageTips.Model(id, vm.g.catalog.byId(id)!!.name, b, id == active) }
            val personal = scan.bytes(StorageCat.DATABASE) + scan.bytes(StorageCat.SAVED) + scan.bytes(StorageCat.PROJECTS) + scan.bytes(StorageCat.DRIVE)
            ai.abhify.android.storage.StorageTips.lines(s.system.value?.total ?: scan.total, models, personal).forEach {
                Text(it, style = MaterialTheme.typography.bodyMedium) }
            NavRow("💾", "Back up to my Google Drive", "Encrypted, started by you") { vm.go(AppViewModel.Route.BACKUP) }
        }
        val idle = s.busy.value == null
        SettingsGroup("Clean up safely") {
            Button({ s.preview(StorageState.Req.Cache) }, enabled = idle) { Text("Clear temporary cache only (${core.human(scan.bytes(StorageCat.CACHE))})") }
            Muted("Safe: removes only files Abhify can fetch or make again. Your saved content is never included.")
            if (scan.bytes(StorageCat.LEFTOVER) > 0) OutlinedButton({ s.preview(StorageState.Req.Leftovers) }, enabled = idle) {
                Text("Remove unfinished downloads (${core.human(scan.bytes(StorageCat.LEFTOVER))})") }
            OutlinedButton({ s.preview(StorageState.Req.Index) }, enabled = idle) { Text("Rebuild search indexes (${core.human(scan.bytes(StorageCat.INDEX) + s.vectorBytes.value)})") }
            Muted("The indexes are made again from your documents, chats and notes, which are kept.")
        }
        SettingsGroup("Logs and diagnostics") {
            Muted("Kept so a problem can be reported: the last crash report and the voice pipeline log (events only, no personal text). Nothing is uploaded.")
            Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(!keepCrash, { keepCrash = !it }); Text("Also delete the last crash report", style = MaterialTheme.typography.bodyMedium) }
            OutlinedButton({ s.preview(StorageState.Req.Logs(keepCrash)) }, enabled = idle && scan.bytes(StorageCat.LOGS) > 0) { Text("Delete logs (${core.human(scan.bytes(StorageCat.LOGS))})") }
        }
        SettingsGroup("Downloaded models") {
            scan.items(StorageCat.MODELS).filter { it.first != "model records" }.forEach { (id, b) ->
                val search = id == "semantic search model"
                val name = if (search) "Semantic search model" else vm.g.catalog.byId(id)?.name ?: id
                val block = if (search) null else s.modelBlock(id)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(name, style = MaterialTheme.typography.bodyMedium)
                        Text(core.human(b) + " · " + (if (!search && id == vm.g.store.activeId()) "in use" else "installed") + (block?.let { " · $it" } ?: ""),
                            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                    }
                    TextButton({ removing = (if (search) "search" else "model:$id") to name }, enabled = idle && block == null) { Text("Remove") }
                }
            }
            if (scan.bytes(StorageCat.SPEECH) > 0) Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Speech engine (wake word)", style = MaterialTheme.typography.bodyMedium)
                    Text(core.human(scan.bytes(StorageCat.SPEECH)), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                }
                TextButton({ removing = "speech" to "the speech engine" }, enabled = idle) { Text("Remove") }
            }
            Muted("A removed model has to be downloaded again to use it. The model in use can't be removed here.")
            NavRow("📦", "Model Hub", vm.activeModel()?.name ?: "No model") { vm.go(AppViewModel.Route.MODELS) }
        }
        SettingsGroup("Exports and backups") {
            val exports = scan.entries.filter { it.cat == StorageCat.EXPORTS }
            if (exports.isEmpty()) Muted("No exported files are kept in the app.")
            exports.forEach { e -> Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(e.rel in chosen, { if (it) chosen += e.rel else chosen -= e.rel })
                Text(e.rel.substringAfterLast('/'), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(core.human(e.size), style = MaterialTheme.typography.bodySmall)
            } }
            if (exports.isNotEmpty()) OutlinedButton({ s.preview(StorageState.Req.Exports(chosen.toSet())) }, enabled = idle && chosen.isNotEmpty()) { Text("Delete selected (${chosen.size})") }
            val last = vm.backup.history.firstOrNull()
            Muted("Backups are saved where you chose (a folder or Google Drive), outside the app's storage, and are never deleted here." +
                (last?.let { " Latest: ${it.location} · ${core.human(it.size)}." } ?: " No backup yet."))
            NavRow("💾", "Backup & restore", null) { vm.go(AppViewModel.Route.BACKUP) }
        }
        SettingsGroup("Saved content (never cleaned automatically)") {
            NavRow("💬", "Conversations", "Delete or archive in History") { vm.historyArchived.value = false; vm.go(AppViewModel.Route.HISTORY) }
            NavRow("🗄", "Archived conversations", "Delete or restore in History") { vm.historyArchived.value = true; vm.go(AppViewModel.Route.HISTORY) }
            NavRow("🧠", "Memories", null) { vm.go(AppViewModel.Route.MEMORIES) }
            NavRow("📚", "Documents", "Documents tab") { vm.tab.value = AppViewModel.Tab.DOCS; vm.home() }
            NavRow("📁", "Projects", null) { vm.go(AppViewModel.Route.PROJECTS) }
            NavRow("🚩", "Goals & habits", null) { vm.go(AppViewModel.Route.GOALS) }
            NavRow("☁", "Google Drive", if (vm.drive.connected.value) "Connected" else "Not connected") { vm.go(AppViewModel.Route.DRIVE) }
        }
    }
    s.pending.value?.let { p ->
        val plan = p.plan
        val canRun = plan.blocked == null && (plan.delete.isNotEmpty() || p.req == StorageState.Req.Index)
        AlertDialog(onDismissRequest = { s.pending.value = null }, title = { Text(plan.title + "?") },
            text = { Box(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) { DialogText(plan.blocked?.let { "Can't do this now: $it" } ?: buildString {
                append("Deletes ${plan.delete.size} file(s), about ${core.human(plan.bytes)} (estimated; measured again afterwards).")
                plan.delete.take(5).forEach { append("\n• ${it.rel.substringAfterLast('/')} (${core.human(it.size)})") }
                if (plan.delete.size > 5) append("\n• and ${plan.delete.size - 5} more")
                if (p.req == StorageState.Req.Index) append("\n• the semantic search vectors inside the database (${core.human(s.vectorBytes.value)})")
                append("\n\n${plan.keeps}\n\nCan't be undone. ${plan.consequence}")
            }) } },
            confirmButton = { if (canRun) TextButton({ s.confirm(); chosen.clear() }) { Text("Delete") } },
            dismissButton = { TextButton({ s.pending.value = null }) { Text(if (canRun) "Cancel" else "Close") } })
    }
    removing?.let { (what, name) -> AlertDialog(onDismissRequest = { removing = null }, title = { Text("Remove $name?") },
        text = { DialogText(when (what) {
            "search" -> "Search uses keywords until you download it again (Knowledge). Your documents and the stored vectors are kept."
            "speech" -> "\"Hey Abhi\" stops (also in other apps) until you download the speech engine again. Nothing else changes."
            else -> "Your chats and settings are kept. To use $name again you download it again in Model Hub." } + " Can't be undone.") },
        confirmButton = { TextButton({ when (what) { "search" -> s.removeSearchModel(); "speech" -> s.removeSpeech()
            else -> s.removeModel(what.removePrefix("model:")) }; removing = null }) { Text("Remove") } },
        dismissButton = { TextButton({ removing = null }) { Text("Cancel") } }) }
}

// ====================================================================== backup and restore
@Composable
fun BackupScreen(vm: AppViewModel) {
    val b = vm.backup
    LaunchedEffect(Unit) { b.loadHistory() }
    val ctx = LocalContext.current; val scope = rememberCoroutineScope()
    val save = rememberBackupSaver(b) { b.message.value = it }
    val opener = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) scope.launch {
        runCatching { kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes() } } }
            .onSuccess { b.load(it, "backup file") }.onFailure { b.message.value = "Couldn't read the file: ${it.message}" } } }
    Screen(vm, "Backup & restore") {
        SettingsGroup("Create a backup") {
            Backup.CATEGORIES.keys.forEach { c -> Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(c in b.selected, { on -> if (on) b.selected += c else b.selected -= c }); Text(c) } }
            OutlinedTextField(b.passphrase.value, { b.passphrase.value = it }, Modifier.fillMaxWidth(), label = { Text("Passphrase (8+ characters)") },
                visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(), singleLine = true)
            Muted("Backups are encrypted with this passphrase. Keep it safe: if you forget it, nobody can open the backup, not even Abhify. Never included: API keys, Google tokens, passwords, signing keys, the AI model.")
            // 10.1 (owner): saving without encryption is a separate, explicit choice with a warning; never a fallback
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(b.plaintext.value, { b.plaintext.value = it }); Text("Save without encryption (file only)")
            }
            if (b.plaintext.value) Text("Warning: anyone who gets this file can read everything in it (chats, memories, notes). Uploads to Google Drive stay encrypted.",
                color = LocalExtra.current.warn, style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button({ b.fileProblem()?.let { b.message.value = it } ?: scope.launch {
                        try { val cats = b.selected.toList(); val (n, bytes) = b.create(cats); save(n, bytes, cats) } catch (e: IllegalArgumentException) { b.message.value = e.message } } },
                    enabled = b.selected.isNotEmpty()) { Text("Save to a file") }
                OutlinedButton({ b.toDrive() }, enabled = b.selected.isNotEmpty() && vm.drive.busy.value == null) { Text("Upload to Drive") }
            }
        }
        b.message.value?.let { Text(it, color = MaterialTheme.colorScheme.tertiary) }
        ScheduleCard(vm)
        SettingsGroup("Restore") {
            Muted("Restore only ADDS: what you already have stays, and items already present are skipped. Nothing is overwritten or deleted.")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton({ opener.launch(arrayOf("application/json", "application/octet-stream", "*/*")) }) { Text("Open a backup file") }
                OutlinedButton({ vm.go(AppViewModel.Route.DRIVE) }) { Text("From Google Drive") }
            }
        }
        b.loaded.value?.let { l -> RestoreCard(vm, l) }
        b.result.value?.let { Glass { Text("✓ $it", color = LocalExtra.current.ok) } }
        if (b.history.isNotEmpty()) SettingsGroup("Recent backups") {
            b.history.forEach { h -> Text("${when_(h.createdAt)} · ${if (h.auto) "scheduled" else "manual"} · ${h.location} · ${Storage.human(h.size)}" + (if (h.encrypted) " · encrypted" else "") +
                " · " + when (h.status) { "ok" -> "✓ saved"; "queued" -> "waiting to upload (see Google Drive)"; "removed" -> "removed by retention"; else -> "✗ failed" } +
                (h.error?.let { "\n  $it" } ?: "") + "\n  ${h.categories}", style = MaterialTheme.typography.bodySmall,
                color = if (h.status == "failed") LocalExtra.current.warn else MaterialTheme.colorScheme.onSurface) }
        }
    }
}

@Composable
private fun RestoreCard(vm: AppViewModel, l: BackupState.Loaded) {
    val b = vm.backup
    val p = l.parsed
    var cats by remember(l) { mutableStateOf(p?.categories?.filter { it != "Settings" }?.toSet() ?: emptySet()) }
    var settings by remember(l) { mutableStateOf(false) }
    Glass {
        Text("Backup: ${l.name}", style = MaterialTheme.typography.titleSmall)
        if (p == null) {
            Text("⚠ ${l.error}", color = LocalExtra.current.bad)
            if (l.error?.contains("passphrase", true) == true) {
                OutlinedTextField(b.passphrase.value, { b.passphrase.value = it }, label = { Text("Passphrase") }, singleLine = true,
                    visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation())
                Button(b::retryWithPassphrase) { Text("Open") }
            }
            return@Glass
        }
        Text("Made ${when_(p.createdAt)} by Abhify ${p.appVersion} · integrity: " + if (p.intact) "✓ OK" else "✗ FAILED (${p.integrity.filterValues { !it }.keys.joinToString()})",
            color = if (p.intact) LocalExtra.current.ok else LocalExtra.current.bad)
        l.preview.forEach { pl -> Text("${pl.table}: ${pl.total} in backup · ${pl.new} new · ${pl.existing} already here", style = MaterialTheme.typography.bodySmall) }
        Text("Restore", style = MaterialTheme.typography.labelLarge)
        p.categories.filter { it != "Settings" }.forEach { c -> Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(c in cats, { on -> cats = if (on) cats + c else cats - c }); Text(c) } }
        if ("Settings" in p.categories) Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(settings, { settings = it })
            Text("Also apply settings (AI mode, theme, style…; never privacy switches or keys)") }
        Button({ b.restore(cats.toList(), settings) }, enabled = p.intact && (cats.isNotEmpty() || settings) && b.busy.value == null) { Text("Restore selected (add only)") }
    }
}

/** v3.5: scheduled backups (off until the user turns them on). */
@Composable
private fun ScheduleCard(vm: AppViewModel) {
    val b = vm.backup
    var cfg by remember { mutableStateOf(b.schedule.value) }
    var pass by remember { mutableStateOf("") }
    val ctx = LocalContext.current
    val folderPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri -> if (uri != null) {
        runCatching { ctx.contentResolver.takePersistableUriPermission(uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION or android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION) }
        val name = runCatching { android.provider.DocumentsContract.getTreeDocumentId(uri).substringAfter(':').ifBlank { "chosen folder" } }.getOrDefault("chosen folder")
        cfg = cfg.copy(folderUri = uri.toString(), folderName = name) } }
    Glass {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Scheduled backups", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
            Switch(cfg.enabled, { cfg = cfg.copy(enabled = it) })
        }
        Muted("Off by default. Android runs scheduled work at about the chosen time — sometimes later (deep sleep, low battery). Only the categories you tick are included.")
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(!cfg.weekly, { cfg = cfg.copy(weekly = false) }, { Text("Daily") }); FilterChip(cfg.weekly, { cfg = cfg.copy(weekly = true) }, { Text("Weekly") })
        }
        if (cfg.weekly) Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun").forEachIndexed { i, d -> FilterChip(cfg.weekday == i + 1, { cfg = cfg.copy(weekday = i + 1) }, { Text(d) }) } }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("About"); TextButton({ cfg = cfg.copy(hour = (cfg.hour + 23) % 24) }, Modifier.semantics { contentDescription = "One hour earlier" }) { Text("−") }
            Text("%02d:00".format(cfg.hour), fontWeight = FontWeight.SemiBold); TextButton({ cfg = cfg.copy(hour = (cfg.hour + 1) % 24) }, Modifier.semantics { contentDescription = "One hour later" }) { Text("+") }
        }
        Text("Include", style = MaterialTheme.typography.labelLarge)
        Backup.CATEGORIES.keys.forEach { c -> Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(c in cfg.categories, { on -> cfg = cfg.copy(categories = if (on) cfg.categories + c else cfg.categories - c) }); Text(c) } }
        Text("Save to", style = MaterialTheme.typography.labelLarge)
        if (cfg.driveRemoved) Muted("This schedule used to upload to Google Drive. Since 7.2 scheduled backups stay on this phone; to put a backup on Drive, use \"Upload to Drive\" above (always encrypted).")
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(cfg.folderUri != null, { on -> if (on) folderPicker.launch(null) else cfg = cfg.copy(folderUri = null, folderName = null) })
            Text("A folder on this phone" + (cfg.folderName?.let { ": $it" } ?: ""), Modifier.weight(1f))
            if (cfg.folderUri != null) TextButton({ folderPicker.launch(null) }) { Text("Change") }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Keep the newest"); TextButton({ cfg = cfg.copy(keep = (cfg.keep - 1).coerceAtLeast(1)) }, Modifier.semantics { contentDescription = "Keep one fewer" }) { Text("−") }
            Text("${cfg.keep}", fontWeight = FontWeight.SemiBold); TextButton({ cfg = cfg.copy(keep = (cfg.keep + 1).coerceAtMost(30)) }, Modifier.semantics { contentDescription = "Keep one more" }) { Text("+") }
            Text("per place")
        }
        // 10.1 (owner decision): the existing keep-N retention stays; it is spelled out so nobody is surprised
        Muted("Keeps the newest ${cfg.keep} scheduled backups in each place (default 5). When a new scheduled backup has been saved and checked, " +
            "older scheduled ones beyond ${cfg.keep} are removed: deleted from the phone folder, or moved to Google Drive's trash. " +
            "Only backups Abhify made for this schedule count; manual backups and other files are never touched, and the newest always stays. " +
            "The Windows app never deletes backups on its own.")
        OutlinedTextField(pass, { pass = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(if (b.schedulePassSet.value) "Passphrase is saved (type to change)" else "Passphrase (8+, required)") },
            visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation())
        Muted("Scheduled backups are always encrypted. The passphrase is stored encrypted with this phone's Keystore so backups can run unattended. Without it, a backup can't be restored — keep it somewhere safe. Forgetting it pauses the schedule.")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button({ if (b.saveSchedule(cfg, pass.ifEmpty { null })) pass = "" }) { Text("Save schedule") }
            OutlinedButton(b::backupNow, enabled = cfg.categories.isNotEmpty()) { Text("Back up now") }
            if (b.schedulePassSet.value) TextButton(b::forgetSchedulePassphrase) { Text("Forget passphrase") }
        }
        b.nextRun()?.let { Text("Next: about " + java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.MEDIUM, java.text.DateFormat.SHORT).format(java.util.Date(it)),
            style = MaterialTheme.typography.bodySmall) }
        b.lastRun()?.let { (t, ok, err) -> Text("Last scheduled run: ${when_(t)} · " + if (ok) "✓ OK" else "✗ ${err ?: "failed"}", style = MaterialTheme.typography.bodySmall,
            color = if (ok) LocalExtra.current.ok else LocalExtra.current.warn) }
    }
}
