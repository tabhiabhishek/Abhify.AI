package ai.abhify.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import ai.abhify.android.BuildConfig
import ai.abhify.android.SetupController
import ai.abhify.android.cloud.Account
import ai.abhify.android.device.DeviceProbe
import ai.abhify.android.model.CatalogModel
import ai.abhify.android.model.Compatibility
import ai.abhify.android.sync.SyncStatus
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.text.DateFormat
import kotlinx.coroutines.launch
import androidx.compose.foundation.relocation.bringIntoViewRequester
import java.util.Date

@Composable
private fun Page(title: String, vm: AppViewModel, content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle(title, { vm.back() })
        androidx.compose.runtime.CompositionLocalProvider(LocalRowAccent provides PageIdentity.of(title)?.first) { PageBody(content = content) }
    }
}

private val FOLDERS = listOf("Personal", "Learning", "Work", "Documents")

private fun date(ms: Long) = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date(ms))

@Composable
internal fun Confirm(title: String, text: String, ok: String, onOk: () -> Unit, onDismiss: () -> Unit) =
    AlertDialog(onDismissRequest = onDismiss, title = { Text(title) }, text = { DialogText(text) },
        confirmButton = { Button({ onDismiss(); onOk() }) { Text(ok) } }, dismissButton = { TextButton(onDismiss) { Text("Cancel") } })

// ---------------------------------------------------------------------- history
@Composable
fun HistoryScreen(vm: AppViewModel, exportAll: () -> Unit) = Page("Conversation history", vm) {
    LaunchedEffect(vm.historyQuery.value) { vm.loadHistory() }
    var del by remember { mutableStateOf<Long?>(null) }
    var renaming by remember { mutableStateOf<Pair<Long, String>?>(null) }
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    LaunchedEffect(vm.historyFolder.value) { vm.loadHistory() }
    var saveAs by remember { mutableStateOf<Pair<Long, String>?>(null) }      // conversation id, "md" | "txt"
    var pdfFor by remember { mutableStateOf<Long?>(null) }                     // v4.4: conversation id to save as PDF
    val pdfSaver = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.CreateDocument("application/pdf")) { uri ->
        val id = pdfFor; pdfFor = null
        if (uri != null && id != null) scope.launch {
            runCatching {
                val bytes = vm.conversationPdf(id)
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { ctx.contentResolver.openOutputStream(uri)?.use { it.write(bytes) } ?: error("couldn't open the file") }
            }.onSuccess { android.widget.Toast.makeText(ctx, "Saved as PDF", android.widget.Toast.LENGTH_SHORT).show() }
             .onFailure { android.widget.Toast.makeText(ctx, "Couldn't save the PDF: ${it.message}", android.widget.Toast.LENGTH_LONG).show() }
        }
    }
    val saver = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.CreateDocument("text/plain")) { uri ->
        val req = saveAs; saveAs = null
        if (uri != null && req != null) scope.launch {
            val md = vm.conversationMarkdown(req.first)
            val out = if (req.second == "txt") md.replace(Regex("""\*\*(.+?)\*\*"""), "$1").replace(Regex("(?m)^# "), "") else md
            runCatching { ctx.contentResolver.openOutputStream(uri)?.use { it.write(out.toByteArray(Charsets.UTF_8)) } }
                .onSuccess { android.widget.Toast.makeText(ctx, "Saved", android.widget.Toast.LENGTH_SHORT).show() }
                .onFailure { android.widget.Toast.makeText(ctx, "Couldn't save: ${it.message}", android.widget.Toast.LENGTH_LONG).show() }
        }
    }
    LaunchedEffect(vm.historyArchived.value, vm.historyFrom.value, vm.historyTo.value, vm.historyPages.intValue) { vm.loadHistory() }
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        androidx.compose.material3.FilterChip(!vm.historyArchived.value, { vm.historyArchived.value = false; vm.historyPages.intValue = 1 }, { Text("Active") })
        androidx.compose.material3.FilterChip(vm.historyArchived.value, { vm.historyArchived.value = true; vm.historyPages.intValue = 1 }, { Text("Archived") })
    }
    Field(vm.historyQuery.value, { vm.historyQuery.value = it }, "Search titles and messages (active and archived)")
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Field(vm.historyFrom.value, { vm.historyFrom.value = it.take(10) }, "From", modifier = Modifier.weight(1f))
        Field(vm.historyTo.value, { vm.historyTo.value = it.take(10) }, "To", modifier = Modifier.weight(1f))
    }
    Text("Dates as year-month-day, e.g. 2026-11-01.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)   // 9.2 UI audit
    Row(Modifier.fadingScrollRow(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {      // 9.2: one row
        (listOf<String?>(null) + FOLDERS).forEach { f -> androidx.compose.material3.FilterChip(vm.historyFolder.value == f, { vm.historyFolder.value = f }, { Text(f ?: "All") }) }
    }
    OutlinedButton(exportAll) { Text("Export all (JSON)") }                                  // 9.2 UI audit: the note under it, not squeezed beside it
    Text("Exports chats and memories only, never keys or settings.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    // 10.4 (P1/P5): a list-shaped skeleton until the first load; "No conversations yet" only when there really are none
    val filtering = vm.historyQuery.value + vm.historyFrom.value + vm.historyTo.value + (vm.historyFolder.value ?: "")
    StateView(LoadState.of(vm.historyLoaded.value, vm.conversations.size, filtering), "💬", "No conversations yet", "Your chats appear here.",
        searchHint = "Try other words or dates.", skeleton = { SkeletonList(4) })
    vm.conversations.forEach { c ->
        Glass(onClick = { vm.loadConversation(c.id); vm.tab.value = AppViewModel.Tab.CHAT; vm.home() }) {
            if (renaming?.first == c.id) {
                Field(renaming!!.second, { renaming = c.id to it.take(80) }, "Title")
                Row { Button({ vm.rename(c.id, renaming!!.second); renaming = null }) { Text("Save") }; TextButton({ renaming = null }) { Text("Cancel") } }
            } else {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text((if (c.pinned) "📌 " else "") + c.title.ifBlank { "Chat" }, style = MaterialTheme.typography.titleSmall)
                        Text(date(c.updatedAt) + " · " + (c.folder ?: "Personal") + if (c.archived) " · archived" else "", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                        c.summary?.let { Text(it, style = MaterialTheme.typography.bodySmall, maxLines = 6, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis) }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                    TextButton({ vm.pin(c.id, !c.pinned) }) { Text(if (c.pinned) "Unpin" else "Pin") }
                    TextButton({ renaming = c.id to c.title }) { Text("Rename") }
                    TextButton({ scope.launch { val md = vm.conversationMarkdown(c.id)
                        ctx.startActivity(android.content.Intent.createChooser(android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain").putExtra(android.content.Intent.EXTRA_TEXT, md), "Share chat")) } }) { Text("Share") }
                    TextButton({ del = c.id }) { Text("Delete", color = LocalExtra.current.bad) }
                }
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                    var folderMenu by remember { mutableStateOf(false) }
                    Box {
                        TextButton({ folderMenu = true }) { Text("Folder ▾") }
                        androidx.compose.material3.DropdownMenu(folderMenu, { folderMenu = false }) {
                            FOLDERS.forEach { f -> androidx.compose.material3.DropdownMenuItem({ Text(f) }, { folderMenu = false; vm.setFolder(c.id, f.takeIf { it != "Personal" }) }) }
                        }
                    }
                    TextButton({ vm.summarizeChat(c.id) }, enabled = vm.taskBusy.value == null) { Text("Summarize") }
                    TextButton({ saveAs = c.id to "md"; saver.launch((c.title.ifBlank { "chat" }).take(40) + ".md") }) { Text("Save .md") }
                    TextButton({ saveAs = c.id to "txt"; saver.launch((c.title.ifBlank { "chat" }).take(40) + ".txt") }) { Text("Save .txt") }
                    TextButton({ pdfFor = c.id; pdfSaver.launch((c.title.ifBlank { "chat" }).take(40) + ".pdf") }) { Text("Save .pdf") }
                    TextButton({ vm.archive(c.id, !c.archived) }) { Text(if (c.archived) "Restore" else "Archive") }
                    TextButton({ vm.drive.uploadConversation(c) }, enabled = vm.drive.busy.value == null) { Text("☁ To Drive") }
                }
            }
        }
    }
    if (vm.historyMore.value) TextButton({ vm.historyPages.intValue++ }) { Text("Load more") }
    del?.let { id -> Confirm("Delete this conversation?", "It is removed from this phone (and, if sync is on, from your other devices).", "Delete", { vm.deleteConversation(id) }) { del = null } }
}

// ---------------------------------------------------------------------- models
@Composable
fun ModelsScreen(vm: AppViewModel, askNotifications: () -> Unit) = Page("Model Hub", vm) {
    // 9.0 Model Hub (phone): the model list comes first, and every card has its own button (Download, Use for chat, or
    // "in use"); the details of the model in use and the performance numbers follow. Same checks and confirmations as before.
    val state by vm.g.setup.state.collectAsStateWithLifecycle()
    val d = vm.device.value
    val leftover = remember(state) { vm.g.setup.leftover() }
    var confirm by remember { mutableStateOf<CatalogModel?>(null) }
    var removeId by remember { mutableStateOf<String?>(null) }
    val clip = LocalClipboardManager.current
    val busy = state is SetupController.State.Downloading || state is SetupController.State.Verifying || state is SetupController.State.SelfTesting
    val inst = vm.g.store.active()
    val others = remember(vm.modelRev.intValue, inst?.id) { vm.g.store.installed().filter { it.id != inst?.id && vm.g.store.modelFile(it.id).exists() } }

    SettingsGroup("This phone") {
        Text("${d.manufacturer} ${d.model} · Android ${d.release} (API ${d.sdkInt})", style = MaterialTheme.typography.bodyMedium)
        Text("${d.socModel} · ${DeviceProbe.cpuSummary(d)}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        Text("RAM %.1f GB (%d MB free) · %.1f GB free storage · GPU: %s".format(d.totalRamMb / 1024.0, d.availRamMb, d.freeStorageMb / 1024.0,
            d.vulkanVersion?.let { "Vulkan $it (used only after Test GPU)" } ?: "not reported"), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    }

    when (val s = state) {
        is SetupController.State.Downloading -> Progress("Downloading ${vm.g.catalog.byId(s.modelId)?.name}", s.done, s.total) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { OutlinedButton(vm::pauseDownload) { Text("Pause") }; TextButton({ vm.cancelDownload(s.modelId) }) { Text("Cancel") } }
        }
        is SetupController.State.Verifying -> BusyCard("Checking the download (size and SHA-256)…")
        is SetupController.State.SelfTesting -> BusyCard("Testing the model with a real answer on this phone…")
        is SetupController.State.Installed -> Glass {
            Text("✅ Ready", fontWeight = FontWeight.Bold, color = LocalExtra.current.ok)
            Text("The model passed its test: ${s.detail}")
            GradientButton("Start chatting", vm::finishSetup, Modifier.fillMaxWidth())
        }
        is SetupController.State.Failed -> Glass {
            Text("Setup did not finish", fontWeight = FontWeight.Bold, color = LocalExtra.current.bad); Text(s.reason)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button({ vm.g.catalog.byId(s.modelId)?.let { vm.startDownload(it) } }) { Text(if (s.canResume) "Try again" else "Download again") }
                TextButton({ vm.cancelDownload(s.modelId) }) { Text("Discard") }
            }
        }
        is SetupController.State.Paused -> Progress("Paused: ${s.reason}", s.done, s.total) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { Button({ vm.g.catalog.byId(s.modelId)?.let { vm.startDownload(it) } }) { Text("Resume") }; TextButton({ vm.cancelDownload(s.modelId) }) { Text("Cancel download") } }
        }
        SetupController.State.Idle -> leftover?.let { (m, bytes) ->
            Progress("A download of ${m.name} was interrupted", bytes, m.sizeBytes) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { Button({ vm.startDownload(m) }) { Text("Resume") }; TextButton({ vm.cancelDownload(m.id) }) { Text("Discard") } }
            }
        }
    }

    // 9.0 (owner): three tabs keep the hub tidy: the chat models to download or switch, every model the app uses with what is
    // in memory now, and the model in use with its speed
    var tab by remember { mutableStateOf(vm.g.prefs.getInt("hub_tab", 0).coerceIn(0, 2)) }
    SegmentedTabs(listOf("Chat models", "All models", "In use"), tab, accent = Accent.SYSTEM) { tab = it; vm.g.prefs.edit().putInt("hub_tab", it).apply() }

    if (tab == 1) {
        GroupTitle("Every model the app uses")
        Text("What each model does and whether it is in memory now. Models load by themselves when needed.",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        val rows = remember(vm.modelRev.intValue, vm.engine.value, vm.wakeListening.value) { vm.modelInventory() }
        rows.forEach { r ->
            Glass {
                Text(r.name, fontWeight = FontWeight.SemiBold)
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Pill(r.status, if (r.running) LocalExtra.current.ok else MaterialTheme.colorScheme.tertiary)
                }
                Text(r.role, style = MaterialTheme.typography.bodyMedium)
                Text(r.detail, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            }
        }
        SettingsGroup("Memory") {
            Text("Free now: ${d.availRamMb} MB of %.1f GB. Before a large model starts, the app unloads the previous model and its helpers by itself.".format(d.totalRamMb / 1024.0),
                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            GradientButton("Free memory now", vm::freeModelMemory, Modifier.fillMaxWidth(), enabled = !vm.generating.value)
            vm.freeResult.value?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.ok) }
            // 9.6 dev.4: optional; the model starts again (a few seconds) with the next question
            Text("Unload the model when it hasn't been used for", style = MaterialTheme.typography.bodyMedium)
            Row(Modifier.horizontalScroll(androidx.compose.foundation.rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(0, 5, 15, 30).forEach { m -> FilterChip(vm.idleUnloadMin.intValue == m, { vm.setIdleUnload(m) }, { Text(if (m == 0) "Never" else "$m min") }) }
            }
        }
    }

    if (tab == 0) {
    GroupTitle(if (inst == null) "Download an AI model (one time, then works offline)" else "Models for this phone")
    Text("Tap Download on a model. Each download is checked (size and SHA-256) and tested with a real answer before it is used.",
        style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    BestForCard(vm)                                                          // 10.3 P8: advice only; nothing switches or downloads by itself
    val speeds = remember { vm.modelSpeed() }
    val bestId = (vm.bestForPhone() ?: vm.recommended())?.id
    vm.compat().forEach { c ->
        val m = when (c) { is Compatibility.Ok -> c.model; is Compatibility.No -> c.model }
        val ok = c is Compatibility.Ok
        val inUse = m.id == inst?.id
        val installed = others.any { it.id == m.id }
        Glass {
            Text(m.name, fontWeight = FontWeight.SemiBold)
            // 9.0: the labels sit on their own line under the name, so a long name never wraps beside them
            val best = m.id == bestId
            if (best || inUse || installed)
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    if (best) Pill("best for this phone", LocalExtra.current.ok)   // 8.2.1
                    if (inUse) Pill("in use", LocalExtra.current.ok)
                    else if (installed) Pill("installed")
                }
            Text("${m.sizeMb} MB download · ${m.quantization} · ${m.license}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            Text(modelFacts(m), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)   // 9.1 Phase 2
            Text(m.notes, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            (speeds[m.name] ?: speeds[m.id])?.let { sp ->                                      // 8.8: measured on this phone
                Text("Speed on this phone: ${sp["tps"]} tokens/s · first words after ${sp["first_s"] ?: "–"} s · ${sp["answers"]} answer(s)",
                    style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.ok) }
            when (c) {
                is Compatibility.No -> c.reasons.forEach { Text("✗ $it", color = LocalExtra.current.bad, style = MaterialTheme.typography.bodySmall) }
                is Compatibility.Ok -> c.warnings.forEach { Text("⚠ $it", color = LocalExtra.current.warn, style = MaterialTheme.typography.bodySmall) }
            }
            when {
                inUse -> {}
                installed -> Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    GradientButton("Use for chat", { vm.pickModel(ai.abhify.android.ai.ModelChoices.deviceKey(m.id)) }, Modifier.weight(1f),
                        enabled = !vm.generating.value, busy = vm.modelSwitching.value != null)
                    TextButton({ removeId = m.id }) { Text("Remove", color = LocalExtra.current.bad) }
                }
                ok -> GradientButton("Download (${m.sizeMb} MB)…", { confirm = m }, Modifier.fillMaxWidth(), enabled = !busy)
            }
        }
    }
    vm.modelPickError.value?.let { Text(it, color = LocalExtra.current.bad, style = MaterialTheme.typography.bodyMedium) }
    if (vm.compat().none { it is Compatibility.Ok }) Text("No model fits this phone. Nothing will be downloaded.", color = LocalExtra.current.bad)
    }

    if (tab == 2 && inst == null) Text("No model is installed yet. Download one in Chat models.", color = LocalExtra.current.muted)
    if (tab == 2 && inst != null) {
        val m = vm.activeModel()
        GroupTitle("Model in use")
        Glass {
            Row(verticalAlignment = Alignment.CenterVertically) { Text(m?.name ?: inst.id, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f)); Pill("in use", LocalExtra.current.ok) }
            Text("Used by chat on this phone and for new chats (the default). Switch any time from the model chip above the chat box.",
                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            Text("Version ${inst.version.take(12)} · SHA-256 ${inst.sha256.take(16)}…\nRuntime ${inst.runtime}\n${vm.g.threads()} threads · ${if (vm.g.gpuEnabled) "GPU (checked on this phone)" else "CPU"} · test: ${inst.selfTest}",
                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            Text("Context size", style = MaterialTheme.typography.labelLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { (m?.contextOptions ?: listOf(inst.context)).forEach { c -> FilterChip(inst.context == c, { vm.setContext(c) }, { Text("$c") }) } }
            if (m != null && ai.abhify.android.model.ModelSelector.lite(m))                // 9.0
                Text("Large model: it runs in memory-saving mode on this phone. A smaller context size uses less memory.",
                    style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                OutlinedButton(vm::runBenchmark, enabled = !vm.toolBusy.value) { Text("Benchmark") }
                OutlinedButton(vm::verifyModel, enabled = !vm.toolBusy.value) { Text("Check file") }
                OutlinedButton(vm::checkGpu, enabled = !vm.toolBusy.value) { Text("Test GPU") }
            }
            // 9.7: Benchmark + a timed 5-step agent run, compared with the 9.6.0 numbers (same model and settings only)
            OutlinedButton(vm::runSpeedCheck, enabled = !vm.toolBusy.value) { Text("Speed check") }
            Text("Speed check runs Benchmark, then times a 5-step agent task, and compares with this app's 9.6.0 numbers when the model and settings match. It takes a few minutes; nothing is sent.",
                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            vm.interruptedNotice.value?.let { n ->                                    // 9.1: a start that never finished
                Text(n, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.warn)
                TextButton({ vm.interruptedNotice.value = null }) { Text("OK") }
            }
            if (remember(vm.modelRev.intValue, inst.id) { vm.startBlocked(inst.id) }) {
                Text("${m?.name ?: inst.id} isn't started by itself any more: it stopped the app while starting. Free memory first (All models → Free memory now) or choose a smaller model.",
                    style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.bad)
                OutlinedButton({ vm.retryBlockedModel(inst.id) }) { Text("Try starting again") }
            }
            vm.toolResult.value?.let { r ->
                SelectionContainer { Text(r, style = MaterialTheme.typography.bodySmall) }
                TextButton({ clip.setText(AnnotatedString(r)) }) { Text("Copy result") }
            }
            TextButton({ removeId = inst.id }) { Text("Remove this model", color = LocalExtra.current.bad) }
        }
    }

    // 4.6 performance on this phone: only values the app measures (engine memory, Android's free RAM, the last answer's speed)
    if (tab == 2 && inst != null) SettingsGroup("Performance on this phone", accent = Accent.STUDY) {
        val loaded = vm.g.engine.loaded != null
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatTile(if (loaded) "${vm.g.engine.currentMemoryMb()} MB" else "–", if (loaded) "app memory now" else "model not loaded", Modifier.weight(1f), accent = Accent.STUDY)
            StatTile("${d.availRamMb} MB", "free RAM", Modifier.weight(1f), accent = Accent.DOCS)
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatTile(vm.lastSpeed.value?.let { "%.1f".format(it.tokensPerSecond) } ?: "–", vm.lastSpeed.value?.let { "tokens/s · ${it.source}" } ?: "no answer yet", Modifier.weight(1f), accent = Accent.CHAT)
            StatTile(if (loaded) "${vm.g.engine.peakMemoryMb()} MB" else "–", "peak app memory", Modifier.weight(1f), accent = Accent.MEMORY)
        }
        Text("${vm.g.threads()} threads · ${vm.g.backendLabel()} · measured by the app; Benchmark below runs a fixed test.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        TextButton(vm::refreshDevice) { Text("Refresh") }
    }

    // 9.1: every installed model side by side: MEASURED on this phone (Benchmark) apart from the catalog's ESTIMATES
    if (tab == 2) {
        PerfCenterCard(vm, inst?.let { vm.g.catalog.byId(it.id)?.name ?: it.id })   // 10.2 (P5)
        val bench = remember(vm.modelRev.intValue) { ai.abhify.android.ai.BenchStats.all(vm.g.prefs) }
        val gpuCmp = remember(vm.modelRev.intValue) { ai.abhify.android.ai.BenchStats.gpuAll(vm.g.prefs) }
        val installedModels = remember(vm.modelRev.intValue) { vm.g.store.installed().filter { vm.g.store.modelFile(it.id).exists() }.mapNotNull { vm.g.catalog.byId(it.id) } }
        if (installedModels.isNotEmpty()) {
            GroupTitle("Compare models on this phone")
            Text("Measured values come from Benchmark and Test GPU on this phone (run them with each model in use). Estimates come from the catalog and are labelled.",
                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            installedModels.forEach { m ->
                val b = bench[m.id]
                Glass {
                    Text(m.name, fontWeight = FontWeight.SemiBold)
                    if (b == null) Text("Measured: not yet. Use this model, then tap Benchmark.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                    else {
                        fun ok(v: Boolean?) = when (v) { true -> "✓"; false -> "✗"; null -> "–" }
                        Text("Measured: load %s · first words %s · %s tokens/s".format(
                            b.loadMs?.let { "%.1f s".format(it / 1000.0) } ?: "–", b.firstTokenMs?.let { "%.1f s".format(it / 1000.0) } ?: "–",
                            b.tps?.let { "%.1f".format(it) } ?: "–"), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.ok)
                        Text("Measured: peak memory ${b.peakMb ?: "–"} MB · given back ${b.releasedMb ?: "–"} MB · Hindi ${ok(b.hindiOk)} · long context ${ok(b.longContextOk)} · stable ${ok(b.stable)}",
                            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.ok)
                        if (b.tempStartC != null || b.thermal != null)                             // 9.1 Phase 2
                            Text("Measured: battery ${b.tempStartC ?: "?"} → ${b.tempEndC ?: "?"} °C · thermal ${ai.abhify.android.ai.BenchStats.thermalLabel(b.thermal)}",
                                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.ok)
                        if (b.emulator == true) Text("⚠ Measured on an emulator, not on a phone.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.warn)
                    }
                    gpuCmp[m.id]?.let { c ->                                                     // 9.1 Phase 2: Test GPU, same workload
                        fun s(x: ai.abhify.android.ai.BenchStats.Side) = "%.1f tok/s, first words %.1f s".format(x.tps, x.firstTokenMs / 1000.0)
                        Text("Measured CPU vs GPU: CPU ${s(c.cpu)} · GPU ${c.gpu?.let { s(it) } ?: "failed to start"} · same answer ${if (c.sameAnswer) "✓" else "✗"} · " +
                            if (c.gpuChosen) "GPU in use" else "CPU in use", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.ok)
                    }
                    Text("Estimated (catalog): about ${m.estimatedRuntimeMb} MB while running · ${m.sizeMb} MB file" +
                        (if (m.strengths.isNotEmpty()) " · strengths: ${m.strengths.joinToString()} (publisher)" else ""),
                        style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                }
            }
        }
    }

    confirm?.let { m -> AlertDialog(onDismissRequest = { confirm = null }, title = { Text("Download ${m.name}?") },
        text = { DialogText("Size: ${m.sizeMb} MB (${m.sizeBytes} bytes), one time. Wi-Fi recommended.\nMemory while running: about ${m.estimatedRuntimeMb} MB.\n" +
            "Source: ${m.source}\nVersion: ${m.version.take(12)}\nLicense: ${m.license}\nChecked with SHA-256 ${m.sha256.take(16)}… then tested with a real answer.\n\n" +
            "After this the AI works offline. Your current model (if any) stays until the new one passes its test.") },
        confirmButton = { Button({ confirm = null; askNotifications(); vm.startDownload(m) }) { Text("Download") } },
        dismissButton = { TextButton({ confirm = null }) { Text("Not now") } }) }
    removeId?.let { id -> Confirm("Remove the AI model?", "Frees its storage. Chats and memories are kept. You can download it again later.", "Remove", { vm.removeModel(id) }) { removeId = null } }
}

/** 9.1 Phase 2: the catalog facts of a phone model in one line (estimates and publisher claims are labelled as such). */
internal fun modelFacts(m: ai.abhify.android.model.CatalogModel): String = buildString {
    append("${m.parameters} parameters · context up to ${m.contextOptions.maxOrNull() ?: m.defaultContext} tokens · about ${m.estimatedRuntimeMb} MB memory (estimate)")
    if (m.strengths.isNotEmpty()) append(" · good at ${m.strengths.joinToString()} (publisher)")
}

@Composable
private fun Progress(title: String, done: Long, total: Long, actions: @Composable () -> Unit) = Glass {
    Text(title, fontWeight = FontWeight.SemiBold)
    LinearProgressIndicator(progress = { if (total > 0) done.toFloat() / total else 0f }, modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)))
    Text("%d of %d MB".format(done / 1048576, total / 1048576), color = LocalExtra.current.muted, style = MaterialTheme.typography.bodySmall)
    actions()
}

@Composable
private fun BusyCard(text: String) = BusyBanner(text)                                    // 5.6: one loading style everywhere

// ---------------------------------------------------------------------- account
@Composable
fun AccountScreen(vm: AppViewModel) = Page("Account", vm) {
    var name by remember { mutableStateOf(vm.g.userName) }
    var confirm by remember { mutableStateOf<String?>(null) }
    var pwCurrent by remember { mutableStateOf("") }
    var pwNew by remember { mutableStateOf("") }
    var deletePw by remember { mutableStateOf("") }
    val acct = vm.account.value
    SettingsGroup("Local profile (this phone)") {
        Field(name, { name = it.take(40); vm.g.userName = name }, "Your name")
        Text("Works with no account. Chats, memories and progress are stored on this phone.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    }
    when (acct) {
        is Account.SignedIn -> {
            LaunchedEffect(Unit) { vm.loadSessions() }
            SettingsGroup("Online account") {
                Text("${acct.session.displayName} · ${acct.session.email}\nServer: ${acct.session.serverUrl}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                vm.linked()?.let { Text("Linked to this profile since ${date(it.linkedAt)}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted) }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton({ vm.logout() }) { Text("Sign out") }
                    OutlinedButton({ confirm = "unlink" }) { Text("Unlink") }
                }
            }
            SettingsGroup("Signed-in devices") {
                vm.sessions.forEach { s ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(s.optString("device_name") + if (s.optBoolean("current")) "  (this phone)" else "")
                            Text("Last seen ${date(s.optLong("last_seen_at") * 1000)}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                        }
                        if (!s.optBoolean("current")) TextButton({ vm.endSession(s.getString("id")) }) { Text("Sign out", color = LocalExtra.current.bad) }
                    }
                }
            }
            SettingsGroup("Change password") {
                Field(pwCurrent, { pwCurrent = it }, "Current password", password = true)
                Field(pwNew, { pwNew = it }, "New password", password = true)
                Button({ vm.changePassword(pwCurrent, pwNew); pwCurrent = ""; pwNew = "" }, enabled = pwCurrent.isNotBlank() && pwNew.isNotBlank()) { Text("Change password") }
            }
            Glass {
                Text("Delete account", fontWeight = FontWeight.SemiBold, color = LocalExtra.current.bad)
                Text("Deletes the online account and all cloud copies. Everything on this phone stays.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                Field(deletePw, { deletePw = it }, "Password to confirm", password = true)
                OutlinedButton({ confirm = "delete" }, enabled = deletePw.isNotBlank(), border = BorderStroke(1.dp, LocalExtra.current.bad)) { Text("Delete my account", color = LocalExtra.current.bad) }
            }
        }
        is Account.Expired -> Glass {
            Text("Sign-in expired", fontWeight = FontWeight.SemiBold, color = LocalExtra.current.warn)
            Text("${acct.email}: sign in again to use online AI and sync. Everything on this phone still works.", style = MaterialTheme.typography.bodySmall)
            GradientButton("Sign in again", { vm.server.value = acct.serverUrl; vm.go(AppViewModel.Route.LOGIN) }, Modifier.fillMaxWidth())
        }
        Account.SignedOut -> SettingsGroup("Online account (optional)") {
            Text("An account adds online AI and optional sync between your devices. The app works fully without one.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            GradientButton("Sign in", { vm.go(AppViewModel.Route.LOGIN) }, Modifier.fillMaxWidth())
            TextButton({ vm.go(AppViewModel.Route.REGISTER) }) { Text("Create an account") }
        }
    }
    Message(vm.authError.value, true); Message(vm.authInfo.value, false)
    when (confirm) {
        "unlink" -> Confirm("Unlink this phone?", "Signs out and disconnects this profile from the account. Every chat and memory stays on this phone; sync stops.", "Unlink", { vm.unlink() }) { confirm = null }
        "delete" -> Confirm("Delete your online account?", "This permanently deletes the account and its cloud data. This phone's data is not touched. This can't be undone.", "Delete account", { vm.deleteAccount(deletePw); deletePw = "" }) { confirm = null }
    }
}

// ---------------------------------------------------------------------- sync & network
@Composable
fun SyncScreen(vm: AppViewModel) = Page("Sync & network", vm) {
    LaunchedEffect(Unit) { vm.loadSyncScreen() }
    var confirmDelete by remember { mutableStateOf(false) }
    var confirmEnable by remember { mutableStateOf(false) }
    val signedIn = vm.account.value is Account.SignedIn
    SettingsGroup("Status") {
        StatusLine(vm.status())
        Text("Internet: ${if (vm.online.value) "connected" else "offline"} · Account: ${when (vm.account.value) { is Account.SignedIn -> "signed in"; is Account.Expired -> "sign-in expired"; else -> "not signed in" }}",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        Text("Having internet doesn't mean your Abhify server is reachable; errors from the server are shown separately.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        when (val s = vm.sync.value) {
            is SyncStatus.Done -> Text("Last sync ${date(s.at)}: ↑${s.report.pushed} ↓${s.report.pulled}" + if (s.report.conflictsResolved > 0) " · ${s.report.conflictsResolved} conflicts" else "",
                style = MaterialTheme.typography.bodySmall)
            is SyncStatus.Failed -> Text("Last attempt ${date(s.at)} failed: ${s.message}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.bad)
            else -> {}
        }
        if (vm.pending.intValue > 0) Text("${vm.pending.intValue} changes on this phone not uploaded yet", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.warn)
    }
    SettingsGroup("Cloud sync") {
        if (!signedIn) Text("Sign in to an account to sync between devices. Without sync, everything stays on this phone.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        SwitchRow("Sync with my account", "Off by default. Local data always works without it.", vm.syncOn.value, enabled = signedIn) { on -> if (on) confirmEnable = true else vm.setSync(false) }
        SwitchRow("Conversations", null, vm.g.syncKind("conversation"), enabled = signedIn) { vm.setSyncKind("conversation", it) }
        SwitchRow("Memories", null, vm.g.syncKind("memory"), enabled = signedIn) { vm.setSyncKind("memory", it) }
        SwitchRow("Preferences (theme, AI mode, read aloud)", null, vm.g.syncKind("preference"), enabled = signedIn) { vm.setSyncKind("preference", it) }
        SwitchRow("Only on Wi-Fi", null, vm.wifiOnly.value, enabled = signedIn) { vm.setWifiOnly(it) }
        androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {      // 9.2 UI audit: no wrapped button
            Button(vm::syncNow, enabled = signedIn && vm.syncOn.value && vm.online.value) { Text("Sync now", maxLines = 1) }
            OutlinedButton({ confirmDelete = true }, enabled = signedIn) { Text("Delete cloud data", maxLines = 1) }
        }
        Text("Never uploaded: AI model files and documents.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    }
    if (vm.conflicts.isNotEmpty()) {
        SectionTitle("Edited on two devices (${vm.conflicts.size}): choose which to keep")
        vm.conflicts.forEach { c ->
            Glass {
                Text(c.kind.replaceFirstChar { it.uppercase() }, fontWeight = FontWeight.SemiBold)
                Text("This phone (${date(c.localAt)}): " + conflictText(c.local), style = MaterialTheme.typography.bodySmall)
                Text("Other device (${date(c.remoteAt)}): " + conflictText(c.remote), style = MaterialTheme.typography.bodySmall)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton({ vm.resolveConflict(c.id, true) }) { Text("Keep this phone's") }
                    OutlinedButton({ vm.resolveConflict(c.id, false) }) { Text("Keep other") }
                }
            }
        }
    }
    Message(vm.authError.value, true); Message(vm.authInfo.value, false)
    if (confirmEnable) { val p = vm.preview.value
        Confirm("Turn on cloud sync?", "These will be uploaded to your account and kept in sync with your other devices:\n" +
            "• ${p?.conversations ?: 0} conversations (${p?.messages ?: 0} messages)\n• ${p?.memories ?: 0} memories\n• preferences\n\n" +
            "Turn off any kind above first if you don't want it synced. Model files and documents are never uploaded.", "Turn on", { vm.setSync(true) }) { confirmEnable = false } }
    if (confirmDelete) Confirm("Delete cloud data?", "Deletes every cloud copy of your chats, memories and preferences, and turns sync off. Nothing on this phone is deleted.",
        "Delete cloud data", { vm.deleteCloudData() }) { confirmDelete = false }
}

private fun conflictText(o: org.json.JSONObject) = when {
    o.optBoolean("_deleted") -> "(deleted)"
    o.has("content") -> o.optString("content")
    o.has("title") -> o.optString("title")
    else -> o.optString("value")
}.take(160)

// ---------------------------------------------------------------------- privacy
@Composable
fun PrivacyScreen(vm: AppViewModel) = Page("Privacy", vm) {
    PrivacyFirewallCard(vm)                                       // 9.0: AI Privacy Firewall (always on)
    PrivacyCenterGroups(vm)                                       // 7.3 M1: one place for what each part of the app may use
    SettingsGroup("Online AI") {
        SwitchRow("Allow online AI", "When on, your current message (only when the AI Privacy Firewall finds nothing personal or unclear in it) can be answered online. Off: everything stays on this phone.",
            vm.onlineAllowed.value) { vm.setOnlineAllowed(it) }
        SwitchRow("Also send my memories to the online AI", "9.0: never. The AI Privacy Firewall keeps memories on this phone whatever this switch says.",
            false, enabled = false) { }
        SwitchRow("Use memories at all", "Off: nothing is remembered or added to prompts (on this phone or online).", vm.memoriesEnabled.value) { vm.setMemoriesEnabled(it) }
        NavRow("🔑", "AI providers and their data policies") { vm.go(AppViewModel.Route.PROVIDERS) }
    }
    SettingsGroup("What leaves this phone") {
        Text("• On-device answers: nothing.\n• Online answers (only if allowed): only your current message, Abhi's general instructions and public live results, and only after the AI Privacy Firewall finds nothing personal or unclear. Never your name, earlier messages, memories, documents, projects or attachments (9.0, whatever the older switches say). " +
            "They go to the provider shown above the message box: Gemini, Groq or OpenRouter with this phone's own key (directly, never via the Abhify server), or your Abhify server.\n" +
            "• API keys: stay on this phone, encrypted with the Android Keystore; never synced, backed up or exported.\n" +
            "• Cloud sync (only if you turn it on): the kinds you choose in Sync settings.\n• News: the app downloads public feeds; it sends nothing about you.\n" +
            "• Model download: a file request to the model publisher.\n• Never: AI model files, documents, your password (only tokens are kept, encrypted with the Android Keystore).",
            style = MaterialTheme.typography.bodySmall)
        Text("On this phone, data is in the app's private storage and excluded from Android cloud backups. The database file itself is not app-encrypted (the phone's storage encryption applies).",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    }
    ConversationDataGroup(vm)                                     // 5.4: where conversations live and how to delete them
    var wipe by remember { mutableStateOf(false) }
    OutlinedButton({ wipe = true }, border = BorderStroke(1.dp, LocalExtra.current.bad)) { Text("Delete all chats and memories on this phone", color = LocalExtra.current.bad) }
    if (wipe) Confirm("Delete all chats and memories?", "This can't be undone. If sync is on, they're also removed from your other devices.", "Delete", { vm.deleteAllChats() }) { wipe = false }
    var wipeStudio by remember { mutableStateOf(false) }
    OutlinedButton({ wipeStudio = true }, border = BorderStroke(1.dp, LocalExtra.current.bad)) { Text("Delete all documents, notes, tasks, plans, flashcards, career, study and saved-knowledge data", color = LocalExtra.current.bad) }
    if (wipeStudio) Confirm("Delete Documents, Learn and Work data?", "Your document library (with extracted text and resume versions), workspaces, notes, tasks, study plans, flashcards, job applications, " +
        "job descriptions, interview practice, study history and My Knowledge items are removed from this phone. " +
        "They were never synced. Chats, memories, keys and the AI model are not affected.", "Delete", { vm.deleteStudioData() }) { wipeStudio = false }
    Text("Your provider keys are deleted in AI providers (Remove or Reset). The downloaded AI model is removed in Model Hub.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
}

// ---------------------------------------------------------------------- settings
@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun SettingsScreen(vm: AppViewModel, withMic: (() -> Unit) -> Unit = { it() }) {
    // Since the stability milestone Settings is the one place for AI, models, performance and system configuration
    // (moved from More); the existing pages are opened, never duplicated.
    // 8.12 (owner): the groups are shown by category (one at a time), so each thing is easy to find
    var cat by remember { mutableStateOf(vm.g.prefs.getString("settings_cat", "appearance") ?: "appearance") }
    fun pickCat(id: String) { cat = id; vm.g.prefs.edit().putString("settings_cat", id).apply() }
    val openPart = remember { mutableStateOf<String?>(null) }                               // 9.2: "Jump to" opens a folded part
    // 9.2 (owner): every group can be jumped to ("Jump to: Name · Voice · Music"), and other screens can open one directly
    val reqs = remember { HashMap<String, androidx.compose.foundation.relocation.BringIntoViewRequester>() }
    fun req(k: String) = reqs.getOrPut(k) { androidx.compose.foundation.relocation.BringIntoViewRequester() }
    fun at(k: String) = Modifier.bringIntoViewRequester(req(k))
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    val viewH = with(androidx.compose.ui.platform.LocalDensity.current) { androidx.compose.ui.platform.LocalConfiguration.current.screenHeightDp.dp.toPx() * 0.8f }
    fun jump(k: String) = scope.launch {
        openPart.value = k; kotlinx.coroutines.delay(120)                               // a folded part opens first
        runCatching { req(k).bringIntoView(androidx.compose.ui.geometry.Rect(0f, 0f, 1f, viewH)) }
    }
    androidx.compose.runtime.LaunchedEffect(vm.settingsJump.value) {
        val j = vm.settingsJump.value ?: return@LaunchedEffect
        SETTINGS_SECTIONS.entries.firstOrNull { e -> e.value.any { it.first == j } }?.key?.let { pickCat(it) }
        openPart.value = j
        kotlinx.coroutines.delay(350)                                                  // let the category's groups appear first
        runCatching { req(j).bringIntoView(androidx.compose.ui.geometry.Rect(0f, 0f, 1f, viewH)) }
        vm.settingsJump.value = null
    }
    Column(Modifier.fillMaxSize().imePadding()) {
    ScreenTitle("Settings", { vm.back() })
    // 9.2 UI audit (owner 2026-12-16): the categories in one row that stays at the top (before: three rows of buttons
    // that scrolled away); the row scrolls sideways and keeps the chosen category in view.
    val catScroll = rememberScrollState()
    androidx.compose.runtime.LaunchedEffect(cat, catScroll.maxValue) {
        val i = SETTINGS_CATS.indexOfFirst { it.first == cat }
        if (i >= 0 && catScroll.maxValue > 0) catScroll.animateScrollTo(catScroll.maxValue * i / (SETTINGS_CATS.size - 1))
    }
    Row(Modifier.fillMaxWidth().fadingEdges(catScroll).horizontalScroll(catScroll).padding(horizontal = Dimens.gutter, vertical = 4.dp).semantics { contentDescription = "Settings categories" },
        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        SETTINGS_CATS.forEach { (id, label) -> ChoiceChip(label, cat == id) { pickCat(id) } }
    }
    androidx.compose.runtime.CompositionLocalProvider(LocalRowAccent provides PageIdentity.of("Settings")?.first, LocalCompactHelp provides true,
        LocalOpenPart provides openPart) { PageBody {
    // 9.2 UI audit: "Jump to" only where a category has three or more parts, in one row
    SETTINGS_SECTIONS[cat]?.takeIf { it.size >= 3 }?.let { secs ->
        Row(Modifier.fillMaxWidth().fadingScrollRow(), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Jump to:", style = MaterialTheme.typography.labelMedium, color = LocalExtra.current.muted)
            secs.forEach { (k, label) -> androidx.compose.material3.AssistChip({ jump(k) }, { Text(label, maxLines = 1) }) }
        }
    }
    // 9.0 (owner): AI & answers in clear groups: which AI answers, the models and providers, how it answers, then Home
    if (cat == "ai") SettingsGroup("AI", at("ai_mode"), accent = Accent.CHAT) {
        SegmentedTabs(ai.abhify.android.ai.AiMode.entries.map { it.label }, vm.aiMode.value.ordinal) { vm.setAiMode(ai.abhify.android.ai.AiMode.entries[it]) }
        Text(when (vm.aiMode.value) {
            ai.abhify.android.ai.AiMode.AUTO -> "Auto: your online provider when it is allowed and ready, otherwise the model on this phone."
            ai.abhify.android.ai.AiMode.DEVICE -> "This phone: answers come from the model on this phone, offline."
            ai.abhify.android.ai.AiMode.ONLINE -> "Online: answers come from your online provider (Privacy Firewall rules apply)."
        }, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        // 5.3 rule kept: the screens themselves open from More (one entry each); this line says where
        Text("Model Hub (every model, downloads, free memory), AI providers and Privacy are in More → AI & System.",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    }
    if (cat == "docs") MemoryProfileCard(vm, at("processing"), title = "Document processing")                    // 9.2 UI audit: one card (before: a card inside a card)
    // 8.8: moved here from More (it is a setting, and Settings is the one place for settings)
    if (cat == "docs") SettingsGroup("Documents and text recognition", at("ocr")) {
        HelpText("OCR engine: Google ML Kit, included in the app (no download). Images and their text stay on this phone; ML Kit sends anonymous usage statistics to Google.")
        val ocr = listOf<Pair<Boolean?, String>>(null to "Ask each time", true to "Allow", false to "Off")
        ChoiceRow(ocr.map { it.second }, ocr.indexOfFirst { it.first == vm.ocrAllowed.value }) { vm.setOcrAllowed(ocr[it].first) }
        // 9.9 (D4): which script text recognition reads
        Text("Text in images", style = MaterialTheme.typography.labelLarge)
        val scripts = listOf(false to "English", true to "Hindi and English")
        ChoiceRow(scripts.map { it.second }, scripts.indexOfFirst { it.first == vm.ocrHindi.value }) { vm.setOcrHindi(scripts[it].first) }
        HelpText(if (vm.ocrHindi.value) "Reads Hindi (Devanagari) and English text. For English-only pages, English can be a little more accurate." else "Reads English and other Latin-script text. Choose Hindi and English for Hindi (Devanagari) text.")
        androidx.compose.material3.OutlinedButton(vm::ocrSelfTest) { Text("Run OCR self-test") }
        vm.ocrTest.value?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
    }
    if (cat == "appearance") SettingsGroup("Appearance") {
        val themes = listOf("system" to "System", "light" to "Light", "dark" to "Dark")
        SegmentedTabs(themes.map { it.second }, themes.indexOfFirst { it.first == vm.theme.value }.coerceAtLeast(0)) { vm.setTheme(themes[it].first) }
        Text("Accent colour", style = MaterialTheme.typography.labelLarge)                // 8.12
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            ACCENTS.forEach { (id, c) ->
                val col = if (LocalExtra.current.dark) c.first else c.second
                Box(Modifier.size(36.dp).clip(androidx.compose.foundation.shape.CircleShape).background(col)
                    .border(if (vm.accent.value == id) 3.dp else 0.dp, MaterialTheme.colorScheme.onSurface, androidx.compose.foundation.shape.CircleShape)
                    .clickable(onClickLabel = "Accent $id") { vm.setAccent(id) }.semantics { contentDescription = "Accent colour $id"; selected = vm.accent.value == id })
            }
        }
        Text("Layout", style = MaterialTheme.typography.labelLarge)                        // 8.13: like the desktop's density
        SegmentedTabs(listOf("Comfortable", "Compact"), if (vm.compact.value) 1 else 0) { vm.setCompact(it == 1) }
        Text("Compact fits more on the screen; text keeps its size.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        Text("Text size", style = MaterialTheme.typography.labelLarge)
        val sizes = ai.abhify.android.settings.Personalization.TextSize.entries
        ChoiceRow(sizes.map { it.label }, sizes.indexOf(vm.textSize.value)) { vm.setTextSize(sizes[it]) }
        Text("On top of your phone's own font size.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        SwitchRow("Reduce animations", "Also follows your phone's \"Remove animations\" setting", vm.reduceMotion.value) { vm.setReduceMotion(it) }   // 10.0 dev.5
        SwitchRow("High contrast", "Stronger secondary text and lines", vm.highContrast.value) { vm.setHighContrast(it) }
        Text("Home", style = MaterialTheme.typography.labelLarge)                          // 8.12: choose what Home shows
        // 9.6 dev.3: every card can be shown or hidden and moved (Continue working and Suggestions keep their own switches below)
        val order = vm.homeOrder.value
        order.forEachIndexed { i, id ->
            val c = ai.abhify.android.hub.HomeLayout.card(id)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    if (id == "continue" || id == "suggestions") {
                        Text(c.title, style = MaterialTheme.typography.bodyLarge)
                        Text("Shown when switched on below.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                    } else SwitchRow(c.title, c.about, id !in vm.homeShow.value) { vm.setHomeCard(id, it) }
                }
                TextButton({ vm.moveHomeCard(id, -1) }, enabled = i > 0) { Text("↑", modifier = Modifier.semantics { contentDescription = "Move ${c.title} up" }) }
                TextButton({ vm.moveHomeCard(id, 1) }, enabled = i < order.size - 1) { Text("↓", modifier = Modifier.semantics { contentDescription = "Move ${c.title} down" }) }
            }
        }
        // 9.2 UI audit: the one place for these two (AI & answers links here); the fuller explanations from there
        SwitchRow("Suggestions", "From your projects, to-dos, study and corrections on this phone. No notifications, no AI runs in the background.",
            vm.companion.enabled.value) { vm.companion.setEnabled(it) }
        SwitchRow("Continue working on Home", "Your last chat, the project you last updated, an unfinished AI task and a study plan in progress (last 14 days).",
            vm.companion.continueEnabled.value) { vm.companion.setContinueEnabled(it) }
    }
    if (cat == "ai") SettingsGroup("Answer style", at("style")) {
        val people = ai.abhify.android.chat.PromptBuilder.Personality.entries
        ChoiceRow(people.map { it.label }, people.indexOf(vm.personality.value)) { vm.setPersonality(people[it]) }
        vm.personality.value.instruction.takeIf { it.isNotBlank() }?.let { HelpText(it) }
        // 5.1 adaptive responses: preferences added to every answer's instructions (Auto = nothing added, the previous behaviour)
        val rp = vm.responsePrefs.value
        val I = ai.abhify.android.intel.Intelligence
        Text("Detail", style = MaterialTheme.typography.labelLarge)
        val details = ai.abhify.android.intel.Intelligence.Detail.entries
        ChoiceRow(details.map { it.label }, details.indexOf(rp.detail)) { vm.setResponsePrefs(rp.copy(detail = details[it])) }
        Text("Technical depth", style = MaterialTheme.typography.labelLarge)
        val depths = ai.abhify.android.intel.Intelligence.Depth.entries
        ChoiceRow(depths.map { it.label }, depths.indexOf(rp.depth)) { vm.setResponsePrefs(rp.copy(depth = depths[it])) }
        Text("Explanation style", style = MaterialTheme.typography.labelLarge)
        val styles = ai.abhify.android.intel.Intelligence.Style.entries
        ChoiceRow(styles.map { it.label }, styles.indexOf(rp.style)) { vm.setResponsePrefs(rp.copy(style = styles[it])) }
        var lang by remember { mutableStateOf(rp.language) }
        OutlinedTextField(lang, { lang = it.take(30) }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Preferred language (empty = the language you write in)") },
            isError = lang.isNotBlank() && I.cleanLanguage(lang) == null)
        if (lang != rp.language) TextButton({ vm.setResponsePrefs(rp.copy(language = lang)) }, enabled = lang.isBlank() || I.cleanLanguage(lang) != null) { Text("Save language") }
        Text("Chat focus (Auto, Coding, Learning, Career, Research) is chosen in the chat bar.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        Text("Creativity (AI on this phone)", style = MaterialTheme.typography.labelLarge)
        val creat = ai.abhify.android.settings.Personalization.Creativity.entries
        ChoiceRow(creat.map { it.label }, creat.indexOf(vm.creativity.value)) { vm.setCreativity(creat[it]) }
        Text(vm.creativity.value.hint + " Online providers keep their own settings.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    }
    if (cat == "ai") SettingsGroup("Custom instructions", at("custom")) {
        var prompt by remember { mutableStateOf(vm.customPrompt.value) }
        var preview by remember { mutableStateOf<String?>(null) }
        SwitchRow("Use custom instructions", "Off keeps the text but doesn't add it to chats.", vm.customPromptEnabled.value) { vm.setCustomPromptEnabled(it) }
        androidx.compose.material3.OutlinedTextField(prompt, { prompt = it.take(1500) }, Modifier.fillMaxWidth(), minLines = 3, maxLines = 6,
            placeholder = { Text("e.g. Explain like I'm a beginner and give one code example.") }, supportingText = { Text("${prompt.length} / 1500") })
        androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Button({ vm.setCustomPrompt(prompt) }, enabled = prompt != vm.customPrompt.value) { Text(if (prompt == vm.customPrompt.value) "Saved" else "Save") }
            TextButton({ prompt = ""; vm.setCustomPrompt("") }) { Text("Clear") }
            TextButton({ vm.setCustomPrompt(prompt); preview = vm.instructionsPreview() }) { Text("Preview") }
        }
        Text("Added to every chat (on this phone and online) while turned on.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        preview?.let { pv -> androidx.compose.material3.AlertDialog(onDismissRequest = { preview = null }, confirmButton = { TextButton({ preview = null }) { Text("Close") } },
            title = { Text("What the AI is told") },
            text = { Box(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) { Text(pv, style = MaterialTheme.typography.bodyMedium) } }) }
    }
    // 9.2 UI audit (owner): the same two switches were here and in Appearance → Home; they are kept there, this links to them
    if (cat == "ai") SettingsGroup("Home suggestions", at("home")) {
        Text("Suggestions: ${if (vm.companion.enabled.value) "on" else "off"} · Continue working: ${if (vm.companion.continueEnabled.value) "on" else "off"}",
            style = MaterialTheme.typography.bodyMedium)
        TextButton({ pickCat("appearance") }) { Text("Change in Appearance → Home") }
    }
    if (cat == "assistant") Column(at("name")) { AssistantIdentityGroup(vm) }                // 7.1.0-dev.2 AI personalization: the assistant's name
    // 5.4 Voice & Conversation (replaces "Voice & audio": read aloud and speed are inside, now saved)
    if (cat == "assistant") VoiceSettingsGroup(vm, withMic) { k -> at(k) }             // 9.2: Voice, Wake word, Conversation
    if (cat == "assistant") Column(at("music")) { MusicSettingsGroup(vm) }                    // 9.1: approved music apps (Android only)
    if (cat == "live") Column(at("live")) { LiveInfoSettingsGroup(vm) }                      // 6.2 real-time information (what may be looked up, which services)
    if (cat == "live") Column(at("briefing")) { BriefingSettingsGroup(vm) }                      // next build: personal briefing (reminder off by default)
    // 9.2.0-dev.6 (owner): Settings → App → Storage & data (measured sizes, safe cleanup; saved content is never cleaned)
    if (cat == "app") SettingsGroup("Storage & data", at("storage")) {
        val r = vm.storage.scan.value
        Text(r?.let { "Abhify's folders: ${ai.abhify.android.storage.StorageCore.human(it.total)} (measured)" } ?: "What Abhify keeps on this phone, measured file by file.",
            style = MaterialTheme.typography.bodyMedium)
        NavRow("🗄", "Open Storage & data", "Sizes by type, clear temporary cache, models, logs, exports") { vm.go(AppViewModel.Route.STORAGE) }
    }
    if (cat == "app") SettingsGroup("Diagnostics", at("diag")) {
        val clip = androidx.compose.ui.platform.LocalClipboardManager.current
        OutlinedButton({ clip.setText(androidx.compose.ui.text.AnnotatedString(vm.providerDiagnostics() + "\n" + vm.securityDiagnostics())) }) { Text("Copy diagnostics (no keys)") }
        Text(vm.securityDiagnostics(), style = MaterialTheme.typography.bodyMedium, color = LocalExtra.current.muted)
        CrashReportPart(vm)
    }
    if (cat == "app") SettingsGroup("Learning progress", at("progress")) {
        OutlinedButton(vm::resetProgress) { Text("Reset quiz score") }
    }
    } }
    }
}

/** 8.12: the Settings categories (id, label), in order. */
val SETTINGS_CATS = listOf("appearance" to "🎨 Appearance", "ai" to "🧠 AI & answers", "assistant" to "🎙 Assistant & voice", "docs" to "📄 Documents",
    "live" to "🌐 Live & briefing", "app" to "⚙️ App")

/** 9.2 (owner): the groups inside each Settings category (key, label) for "Jump to:"; one group needs no jump row. */
val SETTINGS_SECTIONS = mapOf(
    "ai" to listOf("ai_mode" to "AI", "style" to "Answer style", "custom" to "Custom instructions", "home" to "Home suggestions"),
    "assistant" to listOf("name" to "Name", "voice" to "Voice", "wake" to "Wake word", "talk" to "Conversation", "vocab" to "Vocabulary", "music" to "Music"),
    "docs" to listOf("processing" to "Processing", "ocr" to "Text recognition"),
    "live" to listOf("live" to "Live information", "briefing" to "Briefing"),
    "app" to listOf("storage" to "Storage & data", "diag" to "Diagnostics", "progress" to "Learning progress"))

// ---------------------------------------------------------------------- about
@Composable
fun AboutScreen(vm: AppViewModel) = Page("About", vm) {
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        BrandLockup(112)
        Text("Version ${BuildConfig.VERSION_NAME}", style = MaterialTheme.typography.labelLarge, color = LocalExtra.current.muted)
    }
    SettingsGroup("Open-source components") {
        Text("• llama.cpp ${vm.g.catalog.runtime.version} (${vm.g.catalog.runtime.commit.take(8)}), MIT\n• AI models: Qwen2.5 Instruct (Apache-2.0), downloaded from the publisher\n" +
            "• Inter typeface v4.1, SIL Open Font License\n• AndroidX / Jetpack Compose, Apache-2.0", style = MaterialTheme.typography.bodySmall)
    }
}


// ---------------------------------------------------------------------- 7.3 M1: Privacy Center (unified consent)
/** Every permission of [ai.abhify.android.brain.ConsentPolicy] on this phone, grouped by module. Undecided ones (a new install:
 *  memories) are asked here with Allow / Don't allow; nothing undecided is used. Changes apply to the next answer. */
@Composable
fun PrivacyCenterGroups(vm: AppViewModel) {
    vm.consentVersion.value                                         // redraw after every change
    val store = vm.g.consent
    val grants = store.load()
    if (grants == null) {
        SettingsGroup("Privacy Center") {
            InfoNote("Your privacy settings couldn't be read, so none of your personal data is used anywhere until you reset them.")
            Button({ vm.resetConsent() }) { Text("Reset to safe defaults") }
        }
        return
    }
    vm.privacyMessage.value?.let { InfoNote(it) }
    val prov = store.provenance()
    val fmt = java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.MEDIUM, java.text.DateFormat.SHORT)
    fun origin(cell: String): String = prov[cell]?.let { (by, t) -> "Set by: $by" + (t?.let { " · " + fmt.format(java.util.Date(it)).replace(' ', '\u00A0').replace('\u202F', '\u00A0') } ?: "") } ?: "Set by: kept from the previous version"
    val cells = ai.abhify.android.brain.ConsentPolicy.shown()                  // 10.5.0: retired switches are not listed
    // 7.3.2 permission review: what is on, what is off, what is sensitive, and recent changes (no prompts; open it when you like)
    SettingsGroup("🔎 Review your permissions") {
        val on = cells.filter { grants[it] == true }; val off = cells.filter { grants[it] == false }; val open = cells.filter { grants[it] == null }
        Text("On: ${on.size} · Off: ${off.size}" + (if (open.isNotEmpty()) " · Not decided: ${open.size}" else ""), style = MaterialTheme.typography.bodyMedium)
        val sens = on.filter { ai.abhify.android.brain.ConsentPolicy.sensitive(it) }
        if (sens.isNotEmpty()) Text("Sensitive and on: " + sens.joinToString(", ") { ai.abhify.android.brain.ConsentPolicy.LABELS.getValue(it).let { l -> "${l.module}: ${l.title}" } },
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        Text("Speech recognition now: ${vm.voice.activeMethod}", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        val recent = store.recentChanges()
        if (recent.isEmpty()) Text("No changes in the last 30 days.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        else recent.forEach { ev -> Text("${fmt.format(java.util.Date(ev.t))}: ${if (ev.action == "grant") "allowed" else "turned off"} " +
            (ai.abhify.android.brain.ConsentPolicy.LABELS[ev.cell]?.let { "${it.module}: ${it.title}" } ?: ev.cell), style = MaterialTheme.typography.bodySmall) }
    }
    cells.groupBy { ai.abhify.android.brain.ConsentPolicy.LABELS[it]?.module ?: "Other" }.forEach { (module, ids) ->
        SettingsGroup(when (module) { "Assistant" -> "💬 Assistant (on this phone)"; "Study" -> "🎓 Study"; "Tasks" -> "✅ AI tasks"
            "Online AI" -> "🌐 Online AI (only when an online AI answers)"; "Speech" -> "🎙 Speech recognition"; "Backups" -> "☁ Backups"; else -> module }) {
            ids.forEach { cell ->
                val l = ai.abhify.android.brain.ConsentPolicy.LABELS.getValue(cell)
                val gated = ai.abhify.android.brain.ConsentPolicy.memoryGated(cell) && !vm.memoriesEnabled.value
                val badge = if (ai.abhify.android.brain.ConsentPolicy.sensitive(cell)) "Sensitive · " else ""
                val detail = l.detail + (if (gated) " Not used while personal memory is off." else "") + "\n" + badge + origin(cell)
                if (grants[cell] == null) {
                    Text(l.title + ": not decided yet, so it isn't used.", style = MaterialTheme.typography.bodyMedium)
                    Text(detail, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button({ vm.setConsent(cell, true) }) { Text("Allow") }
                        OutlinedButton({ vm.setConsent(cell, false) }) { Text("Don't allow") }
                    }
                } else SwitchRow(l.title, detail, grants[cell] == true) { vm.setConsent(cell, it) }
            }
        }
    }
    SettingsGroup("ℹ Not a switch") {
        Text(listOf("• Study progress is never given to the Assistant.", "• AI tasks never read documents you didn't pick.",
            "• A backup restore can never turn online sending on.", "• Nothing is synchronised between your devices automatically.").joinToString("\n"),
            style = MaterialTheme.typography.bodySmall)
    }
}

/**
 * 10.3 P8: "Best for…": for each kind of task, the best model INSTALLED on this phone and why (installed, fits this phone,
 * measured speed, the publisher's stated strengths). "Use this" switches only after the tap and only to an installed model;
 * a model that isn't installed is named as text, never downloaded from here.
 */
@Composable
fun BestForCard(vm: AppViewModel) {
    val advice = remember(vm.modelRev.intValue) { runCatching { vm.taskAdvice() }.getOrDefault(emptyList()) }
    if (advice.isEmpty()) return
    val active = vm.g.store.activeId()
    SettingsGroup("Best for…") {
        Text("Advice for each kind of task from what is known on this phone. Nothing switches or downloads by itself.",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        advice.forEach { a ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(a.task.label + (if (a.installed && a.name != null) ": ${a.name}" else ""), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                    Text(a.reason, style = MaterialTheme.typography.bodySmall, color = if (a.installed) LocalExtra.current.muted else LocalExtra.current.warn)
                }
                when {
                    !a.installed || a.id == null -> {}
                    a.id == active -> Pill("in use", LocalExtra.current.ok)
                    else -> TextButton({ vm.pickModel(ai.abhify.android.ai.ModelChoices.deviceKey(a.id)) }, enabled = !vm.generating.value && vm.modelSwitching.value == null) { Text("Use this") }
                }
            }
        }
    }
}
