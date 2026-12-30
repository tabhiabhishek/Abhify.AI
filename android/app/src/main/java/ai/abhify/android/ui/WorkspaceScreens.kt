package ai.abhify.android.ui

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.agent.WorkflowEngine
import ai.abhify.android.agent.WorkspaceView
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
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
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

/**
 * 9.7 dev.3: the Agent Workspace on the phone: Agents (the directory and "make a plan"), Active, Approvals, History
 * (finished workflows plus AI tasks, the project agent's runs and Abhi actions) and Reports. A plan is shown first;
 * nothing runs until Start. Cancel and Delete ask first. Everything stays on this phone, except Research's approved
 * news words.
 */
@Composable
fun AgentsScreen(vm: AppViewModel) {
    val ws = vm.workspace
    val list = ws.workflows                                  // newest first, refreshed by the engine
    val waiting = list.filter { it.status == "waiting_approval" && it.waitingFor != null }
    val projectWaiting = vm.agent.waiting.value
    val approvals = waiting.size + if (projectWaiting != null) 1 else 0
    Column(Modifier.fillMaxSize()) {
        ScreenTitle("Agents", { vm.back() })
        PageBody {
            Muted97("Agents plan first, ask before anything that goes online or saves, and never delete, send or spend. Workflows stay on this phone.")
            // five names: no icons, so more of them fit a small phone (the row scrolls, with a fade, when they don't)
            SegmentedTabs(listOf("Agents", "Active", "Approvals" + if (approvals > 0) " ($approvals)" else "", "History", "Reports"), ws.tab.value) {
                ws.tab.value = it; ws.openId.value = null
            }
            ws.message.value?.let { InfoNote(it) }
            when (ws.tab.value) {
                0 -> AgentsTab(vm, ws)
                1 -> {
                    val active = list.filter { WorkspaceView.isActive(it.status) }
                    if (active.isEmpty()) EmptyState("⏳", "No active workflows", "Make a plan in Agents.")   // 10.4 (P5)
                    active.forEach { WorkflowCard(vm, ws, it, expanded = it.id == ws.openId.value || it.status == "running") }
                }
                2 -> {
                    if (approvals == 0) EmptyState("✋", "Nothing is waiting for you", "When an agent needs your yes (to search recent news or to save), it waits here.")
                    projectWaiting?.let { p ->
                        SettingsGroup("Project agent") {
                            Text("“${p.subject}” is waiting for your approval. Nothing has been changed yet.", style = MaterialTheme.typography.bodyMedium)
                            FlowRow97 { OutlinedButton({ vm.agent.resumeWaiting() }) { Text("Open it") } }
                        }
                    }
                    waiting.forEach { WorkflowCard(vm, ws, it, expanded = false) }
                    Muted97("Abhi actions ask in the chat where you asked for them.")
                }
                3 -> HistoryTab(vm, ws)
                else -> ReportsTab(ws)
            }
        }
    }
}

@Composable private fun Muted97(t: String) = Text(t, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)

@OptIn(ExperimentalLayoutApi::class)
@Composable private fun FlowRow97(content: @Composable () -> Unit) =
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) { content() }

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AgentsTab(vm: AppViewModel, ws: WorkspaceState) {
    val cat = ws.catalog
    val mine = cat.agents.filter { WorkflowEngine.PLATFORM in it.platforms }
    var request by rememberSaveable { mutableStateOf("") }
    var agentId by rememberSaveable { mutableStateOf<String?>(null) }
    var useAi by rememberSaveable { mutableStateOf(true) }
    var source by rememberSaveable { mutableStateOf("") }
    var sourceLabel by rememberSaveable { mutableStateOf("") }
    var showSource by rememberSaveable { mutableStateOf(false) }
    SettingsGroup("New workflow") {
        OutlinedTextField(request, { request = it.take(2000) }, Modifier.fillMaxWidth(), label = { Text("What should an agent do?") },
            placeholder = { Text("e.g. Explain this Python function") }, minLines = 2)
        Text("Agent", style = MaterialTheme.typography.labelMedium)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(agentId == null, { agentId = null }, { Text("Choose for me") })
            mine.forEach { a -> FilterChip(agentId == a.id, { agentId = a.id }, { Text("${a.glyph} ${a.name}") }) }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(useAi, { useAi = it }, modifier = Modifier.semantics { contentDescription = "Let the AI plan the steps" })
            Text("Let the AI plan the steps", style = MaterialTheme.typography.bodyMedium)
        }
        TextButton({ showSource = !showSource }) { Text(if (showSource) "Hide the text to work on" else "Add text for the agent to work on (optional)") }
        if (showSource) {
            OutlinedTextField(sourceLabel, { sourceLabel = it.take(120) }, Modifier.fillMaxWidth(), label = { Text("What it is (e.g. job description)") }, singleLine = true)
            OutlinedTextField(source, { source = it.take(20_000) }, Modifier.fillMaxWidth(), label = { Text("Paste the text here") }, minLines = 3)
        }
        Button({ ws.plan(request.trim(), agentId, source, sourceLabel.trim(), useAi) }, enabled = request.trim().length >= 3 && !ws.planning.value) {
            Text(if (ws.planning.value) "Planning…" else "Make a plan")
        }
        Muted97("You see the plan first; nothing runs until you tap Start. Agents use this phone's model. Only the Research agent may look up recent news, with the exact words shown to you, after you say yes each time.")
        if (ws.engine.full) Muted97("The workflow history is full (${WorkflowEngine.MAX_WORKFLOWS}). Each new workflow removes the oldest; delete ones you no longer need.")
    }
    val size = ws.modelSize()
    ws.modelName()?.let { Muted97("Model in use: $it") }
    mine.forEach { a -> AgentProfile(cat, a, WorkflowCore.modelOk(cat, a.id, size), mine) }
    val elsewhere = cat.agents.filter { WorkflowEngine.PLATFORM !in it.platforms }
    if (elsewhere.isNotEmpty()) Muted97("On other apps only: " + elsewhere.joinToString { "${it.glyph} ${it.name}" } + ".")
    var showNever by remember { mutableStateOf(false) }
    TextButton({ showNever = !showNever }) { Text(if (showNever) "Hide what no agent may do" else "What no agent may ever do") }
    if (showNever) cat.never.forEach { Muted97("• " + (WorkspaceView.NEVER_WORDS[it] ?: it)) }
}

@Composable
private fun AgentProfile(cat: WorkflowCore.Catalog, a: WorkflowCore.Agent, modelOk: Boolean?, mine: List<WorkflowCore.Agent>) {
    var open by rememberSaveable(a.id) { mutableStateOf(false) }
    SettingsGroup(null) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("${a.glyph} ${a.name}", style = MaterialTheme.typography.titleSmall)
                Muted97(a.purpose)
            }
            if (modelOk == false) StatusTag("Needs a bigger model", 1)
        }
        TextButton({ open = !open }) { Text(if (open) "Less" else "What it does") }
        if (open) {
            Text("Does: " + a.does.joinToString("; "), style = MaterialTheme.typography.bodySmall)
            Text("Never does: " + a.neverDoes.joinToString("; "), style = MaterialTheme.typography.bodySmall)
            Muted97(if (a.online == "ask_each_time") "May look up recent news with public words only, after you say yes each time." else "Never goes online.")
            if (modelOk == false) Muted97("Works best with a model of ${a.minModelB}B or more; the one in use is smaller, so answers may be weaker.")
            if (a.delegates.isNotEmpty()) Muted97("Can ask for help from: " + a.delegates.joinToString { d -> mine.firstOrNull { it.id == d }?.name ?: d } + ".")
            Muted97("Steps: " + a.steps.joinToString(" · ") { cat.stepTypes[it]?.label ?: it })
        }
    }
}

private val STEP_ICON = mapOf("pending" to "○", "running" to "◔", "done" to "✓", "failed" to "✕", "skipped" to "–", "cancelled" to "✕")

@Composable
private fun WorkflowCard(vm: AppViewModel, ws: WorkspaceState, w: WorkflowEngine.Workflow, expanded: Boolean) {
    val a = ws.catalog.agents.firstOrNull { it.id == w.agent }
    val running = ws.engine.isRunning(w.id)
    var confirm by remember { mutableStateOf<String?>(null) }
    SettingsGroup(null) {
        Text("${a?.glyph ?: "🤖"} ${a?.name ?: w.agent} · ${w.title}", style = MaterialTheme.typography.titleSmall)
        val done = w.steps.count { it.status == "done" }
        Muted97("${WorkspaceView.statusWords(if (w.status == "completed") w.outcome ?: w.status else w.status)} · $done/${w.steps.size} steps · " +
            java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT).format(java.util.Date(w.createdAt)))
        w.note?.let { Muted97(it) }
        if (w.status == "waiting_approval") w.steps.firstOrNull { it.id == w.waitingFor }?.let { s ->
            Text("Abhi asks before this step:", style = MaterialTheme.typography.labelLarge)
            Text(s.approvalText ?: s.title, style = MaterialTheme.typography.bodyMedium)
            s.query?.let { Text("These exact words would be searched in recent news: “$it”", style = MaterialTheme.typography.bodySmall) }
            FlowRow97 {
                Button({ ws.act { approve(w.id, s.id, true) } }) { Text("Yes, do it") }
                OutlinedButton({ ws.act { approve(w.id, s.id, false) } }) { Text("No, skip it") }
            }
        }
        if (expanded) w.steps.forEach { s ->
            Row(verticalAlignment = Alignment.Top) {
                Text(STEP_ICON[s.status] ?: "○", Modifier.semantics { contentDescription = s.status })
                Column(Modifier.weight(1f).padding(start = 8.dp)) {
                    Text(s.title, style = MaterialTheme.typography.bodyMedium)
                    Muted97(s.status + if (s.risk.isNotEmpty() && s.risk != "draft") " · ${s.risk.replace('_', ' ')}" else "")
                    s.error?.let { Muted97(it) }
                    s.result?.let { r ->
                        var show by remember(s.id) { mutableStateOf(false) }
                        TextButton({ show = !show }) { Text(if (show) "Hide result" else "Show result") }
                        if (show) MarkdownText(r.take(6000))
                    }
                    if ((s.status == "failed" || s.status == "skipped") && w.status in setOf("failed", "paused", "completed") && !running)
                        TextButton({ ws.act { retry(w.id, s.id) } }) { Text("Retry from here") }
                }
            }
        } else TextButton({ ws.openId.value = w.id; if (ws.tab.value != 3) ws.tab.value = 1 }) { Text("Show steps") }
        FlowRow97 {
            WorkspaceView.buttons(w.status, running).forEach { b ->
                when (b) {
                    "start" -> Button({ ws.act { start(w.id) } }) { Text("Start") }
                    "resume" -> Button({ ws.act { start(w.id) } }) { Text("Resume") }
                    "pause" -> OutlinedButton({ ws.act { pause(w.id) }; ws.message.value = "It will pause after the current step." }) { Text("Pause after this step") }
                    "cancel" -> OutlinedButton({ confirm = "cancel" }) { Text("Cancel") }
                    "delete" -> TextButton({ confirm = "delete" }) { Text("Delete") }
                }
            }
        }
    }
    confirm?.let { c ->
        AlertDialog({ confirm = null },
            title = { Text(if (c == "cancel") "Cancel this workflow?" else "Delete this workflow?") },
            text = { DialogText(if (c == "cancel") "Finished steps keep their results; it can't be started again." else "Its steps and report leave the workspace. Anything it saved stays where it was saved.") },
            confirmButton = { TextButton({ confirm = null; if (c == "cancel") ws.act { cancel(w.id) } else ws.act { delete(w.id); if (ws.openId.value == w.id) ws.openId.value = null } }) { Text(if (c == "cancel") "Cancel it" else "Delete") } },
            dismissButton = { TextButton({ confirm = null }) { Text("Keep") } })
    }
}

@Composable
private fun HistoryTab(vm: AppViewModel, ws: WorkspaceState) {
    ws.openId.value?.let { id -> ws.workflows.firstOrNull { it.id == id }?.let { w ->
        TextButton({ ws.openId.value = null }) { Text("← History") }
        WorkflowCard(vm, ws, w, expanded = true)
        return
    } }
    val (tasks, runs, acts) = remember(ws.workflows.size) { ws.otherHistory() }
    val rows = WorkspaceView.history(ws.workflows, tasks, runs, acts)
    if (rows.isEmpty()) EmptyState("🕘", "Nothing here yet", "Finished workflows, AI tasks, project agent runs and Abhi actions appear here.")
    val fmt = java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT)
    rows.take(100).forEach { r ->
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(r.title, style = MaterialTheme.typography.bodyMedium)
                Muted97("${WorkspaceView.KIND_WORDS[r.kind]} · ${WorkspaceView.statusWords(r.status)} · ${fmt.format(java.util.Date(r.at))}")
            }
            when (r.kind) {
                "workflow" -> TextButton({ ws.openId.value = r.id }) { Text("Open") }
                "task" -> TextButton({ vm.go(AppViewModel.Route.TASKS) }) { Text("AI tasks") }
                "action" -> TextButton({ vm.go(AppViewModel.Route.ACTIONS) }) { Text("Abhi actions") }
            }
        }
    }
    Muted97("Nothing is deleted from here. AI tasks open in AI tasks, Abhi actions (with Undo) in Abhi actions.")
}

@Composable
private fun ReportsTab(ws: WorkspaceState) {
    val done = ws.workflows.filter { it.status == "completed" && it.report != null }
    if (done.isEmpty()) EmptyState("📄", "No reports yet", "A workflow that finishes writes its report here.")
    val fmt = java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT)
    done.forEach { w ->
        var open by rememberSaveable(w.id) { mutableStateOf(false) }
        SettingsGroup(null) {
            Text(w.title, style = MaterialTheme.typography.titleSmall)
            Muted97(fmt.format(java.util.Date(w.finishedAt ?: w.updatedAt)) + " · " + WorkspaceView.statusWords(w.outcome))
            TextButton({ open = !open }) { Text(if (open) "Hide the report" else "Read the report") }
            if (open) {
                MarkdownText(w.report!!.take(20_000))
                Muted97(if (w.sent.isEmpty()) "Nothing left this phone." else "Searched in recent news: " + w.sent.joinToString { "“$it”" })
                if (w.delegations > 0) Muted97("Other agents asked: ${w.delegations}")
                Text("Audit trail", style = MaterialTheme.typography.labelLarge)
                val t = java.text.DateFormat.getTimeInstance(java.text.DateFormat.SHORT)
                w.audit.forEach { e -> Muted97("${t.format(java.util.Date(e.at))} · ${e.event}${e.step?.let { " ($it)" } ?: ""}${if (e.detail.isNotEmpty()) ": ${e.detail}" else ""}") }
            }
        }
    }
}

/** 9.7 dev.4: the chat asked for an agent: plan it as a workflow (shown in Agents, nothing runs until Start) or just answer. */
@Composable
fun AgentOfferDialog(vm: AppViewModel) {
    val (_, o) = vm.agentOffer.value ?: return
    val name = o.agent?.let { id -> vm.workspace.catalog.agents.firstOrNull { it.id == id }?.name }
    AlertDialog({ vm.declineAgentOffer() },
        title = { Text("Plan this with an agent?") },
        text = { DialogText("Abhi can plan “${o.request.take(300)}” as a workflow with ${name?.let { "the $it agent" } ?: "the agent that fits"}. " +
            "You'll see the plan first in Agents; nothing runs until you tap Start.") },
        confirmButton = { TextButton({ vm.acceptAgentOffer() }) { Text("Plan it") } },
        dismissButton = { TextButton({ vm.declineAgentOffer() }) { Text("Just answer") } })
}
