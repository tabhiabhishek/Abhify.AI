package ai.abhify.android.ui

import ai.abhify.android.device.PerfCenter
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/**
 * 10.2 (P5): the phone's Performance Center, in Models → In use. Only what Android measures reliably without any new
 * permission: memory (Android's own figures for the phone and for this app), app start-up and page drawing (timed by
 * this app), and the speed of on-device answers. Read when shown or on Refresh; nothing is sent or synced.
 */
@Composable
internal fun PerfCenterCard(vm: AppViewModel, modelName: String?) {
    var rev by remember { mutableIntStateOf(0) }
    val prefs = vm.g.prefs
    val h = remember(rev) { PerfCenter.all(prefs) }
    val mem = remember(rev) { runCatching { vm.g.memorySnapshot() }.getOrNull() }
    val appMb = remember(rev) { runCatching { android.os.Debug.getPss() / 1024 }.getOrNull() }   // KB -> MB, this app's processes
    val measuredAt = remember(rev) { java.text.DateFormat.getTimeInstance(java.text.DateFormat.SHORT).format(java.util.Date()) }
    val muted = LocalExtra.current.muted
    GroupTitle("Performance on this phone")
    Glass {
        Text("Measured on this phone; nothing is sent anywhere. Memory is read now ($measuredAt); the rest is the history kept on this phone.",
            style = MaterialTheme.typography.bodySmall, color = muted)
        Text("Model in use: ${modelName ?: "none yet"}", style = MaterialTheme.typography.bodyMedium)
        Text("Memory: ${mem?.let { "${it.availMb} MB free of %.1f GB".format(it.totalMb / 1024.0) } ?: "Not available"} · this app ${appMb?.let { "$it MB" } ?: "Not available"}",
            style = MaterialTheme.typography.bodyMedium)
        PerfCenter.KINDS.forEach { (k, label) ->
            val s = PerfCenter.summarize(h, k)
            val v = { x: Double? -> if (k == "model") (x?.let { "%.1f tokens/s".format(it) } ?: "–") else PerfCenter.fmtMs(x) }
            Text(if (s.count == 0) "$label: Not available yet" else "$label: median ${v(s.median)} · last ${v(s.last)} · ${s.count} measured",
                style = MaterialTheme.typography.bodySmall, fontWeight = if (s.count > 0) FontWeight.Medium else FontWeight.Normal,
                color = if (s.count > 0) MaterialTheme.colorScheme.onSurface else muted)
        }
        h.lastOrNull { it.k == "model" }?.detail?.let { d ->
            Text("Last answer: $d", style = MaterialTheme.typography.bodySmall, color = muted)
        }
        Text("CPU and GPU use aren't shown: Android doesn't let apps read them reliably without extra permissions.",
            style = MaterialTheme.typography.bodySmall, color = muted)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton({ rev++ }) { Text("Refresh") }
            TextButton({ PerfCenter.clear(prefs); rev++ }) { Text("Clear history") }
        }
    }
}
