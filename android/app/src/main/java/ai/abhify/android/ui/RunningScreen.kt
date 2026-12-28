package ai.abhify.android.ui

import ai.abhify.android.SetupController
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * 10.0 dev.2 (approved plan 2.1; roadmap 7.7 "agents are inspectable and cancellable"): Running now on the phone. One list of
 * what is working in the background, each with Cancel and the page it belongs to: agent workflows (running, paused or
 * waiting for your answer), an AI task, another AI job, a model download, a transcription and a document import.
 */
object RunningNow {
    data class Item(val kind: String, val id: String, val title: String, val status: String, val progress: Int?, val open: AppViewModel.Route?)

    val KIND = mapOf("workflow" to "Agent workflow", "task" to "AI task", "ai" to "AI", "download" to "Download", "transcribe" to "Transcription", "import" to "Document")
    val STATUS = mapOf("running" to "running", "paused" to "paused", "waiting_approval" to "waiting for your answer", "downloading" to "downloading")

    /** Work waiting for your answer first, then running work, then the rest; by title within each. */
    fun order(items: List<Item>): List<Item> = items.sortedWith(compareBy<Item>({
        when (it.status) { "waiting_approval" -> 0; "running", "downloading" -> 1; else -> 2 } }, { it.title }))

    fun pct(done: Long, total: Long): Int? = if (total > 0) ((done * 100) / total).toInt().coerceIn(0, 100) else null
}

private fun items(vm: AppViewModel): List<RunningNow.Item> {
    val out = ArrayList<RunningNow.Item>()
    runCatching {
        for (w in vm.workspace.engine.all()) if (w.status in listOf("running", "paused", "waiting_approval")) {
            val done = w.steps.count { it.status == "done" || it.status == "skipped" }
            out += RunningNow.Item("workflow", w.id, w.title.ifBlank { w.request.take(80) }, w.status,
                if (w.steps.isEmpty()) null else done * 100 / w.steps.size, AppViewModel.Route.AGENTS)
        }
    }
    if (vm.tasks.running) out += RunningNow.Item("task", "task", vm.tasks.current.value?.title ?: "AI task", "running", null, AppViewModel.Route.TASKS)
    vm.taskBusy.value?.let { if (!vm.tasks.running) out += RunningNow.Item("ai", "ai", it, "running", null, null) }
    when (val s = vm.g.setup.state.value) {
        is SetupController.State.Downloading -> out += RunningNow.Item("download", s.modelId, "Downloading ${s.modelId}", "downloading", RunningNow.pct(s.done, s.total), AppViewModel.Route.MODELS)
        is SetupController.State.Verifying -> out += RunningNow.Item("download", s.modelId, "Checking ${s.modelId}", "running", null, AppViewModel.Route.MODELS)
        else -> {}
    }
    vm.transcripts.busy.value?.let { out += RunningNow.Item("transcribe", "transcribe", it, "running", (vm.transcripts.progress.value * 100).toInt(), AppViewModel.Route.TRANSCRIPTS) }
    vm.studio.importing.value?.let { out += RunningNow.Item("import", "import", it, "running", null, null) }
    return RunningNow.order(out)
}

private fun cancel(vm: AppViewModel, i: RunningNow.Item) {
    when (i.kind) {
        "workflow" -> vm.viewModelScope.launch { runCatching { vm.workspace.engine.cancel(i.id) } }
        "task" -> vm.tasks.cancel()
        "ai" -> vm.cancelTask()
        "download" -> vm.g.setup.cancel(i.id)
        "transcribe" -> vm.transcripts.stop()
        "import" -> vm.studio.cancelImport()
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RunningScreen(vm: AppViewModel) {
    var tick by remember { mutableIntStateOf(0) }
    val setup by vm.g.setup.state.collectAsState()
    LaunchedEffect(Unit) { while (true) { delay(2000); tick++ } }                   // refreshes while the screen is open
    val list = remember(tick, setup) { items(vm) }
    Column(Modifier.fillMaxSize()) {
        ScreenTitle("Running now", { vm.back() })
        PageBody {
            Text("Everything working in the background on this phone. Cancel stops it; work done so far is kept where the feature keeps it.",
                style = MaterialTheme.typography.bodySmall)
            if (list.isEmpty()) Text("Nothing is running in the background right now.", style = MaterialTheme.typography.bodyMedium)
            list.forEach { i ->
                Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                    Text(i.title, style = MaterialTheme.typography.titleSmall)
                    Text("${RunningNow.KIND[i.kind] ?: i.kind} · ${RunningNow.STATUS[i.status] ?: i.status}" + (i.progress?.let { " · $it%" } ?: ""),
                        style = MaterialTheme.typography.bodySmall)
                    i.progress?.let { p -> LinearProgressIndicator({ p / 100f }, Modifier.fillMaxWidth()) }
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        i.open?.let { r -> OutlinedButton({ vm.go(r) }) { Text("Open") } }
                        OutlinedButton({ cancel(vm, i); tick++ }) { Text("Cancel") }
                    }
                }
            }
        }
    }
}
