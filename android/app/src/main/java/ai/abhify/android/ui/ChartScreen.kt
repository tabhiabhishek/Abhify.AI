package ai.abhify.android.ui

import ai.abhify.android.docs.DocText
import ai.abhify.android.docs.Documents
import ai.abhify.android.media.MediaCore
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.background
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 9.9 dev.5: "Chart this" on the phone. A table (CSV, TSV, text or Excel's first sheet; pasted text; or text read from an
 * image) becomes a bar, line or pie chart with the shared chart rule (MediaCore.chartSeries), drawn here. Nothing is
 * stored or sent; no model is used. Colours: the same fixed categorical order as Windows and the Web, validated for
 * colour-blind separation on light and dark; values are in the legend and the table, never colour alone.
 */
object ChartKit {
    val LIGHT = listOf(0xFF2A78D6, 0xFFEB6834, 0xFF1BAF7A, 0xFFEDA100, 0xFFE87BA4, 0xFF008300, 0xFF6250D6, 0xFF9CA3AF).map { Color(it) }
    val DARK = listOf(0xFF3987E5, 0xFFD95926, 0xFF199E70, 0xFFC98500, 0xFFD55181, 0xFF008300, 0xFF9085E9, 0xFF6B7280).map { Color(it) }
    const val PIE_MAX = 7

    data class Slice(val label: String, val value: Double, val slot: Int)

    /** Pie slices: the largest PIE_MAX labels in table order, the rest folded into "Other" (8th, grey); as chart-ui.js. */
    fun pieSlices(c: MediaCore.Chart): List<Slice> {
        val vals = c.labels.indices.map { Triple(c.labels[it], c.series[0].values[it] ?: 0.0, it) }.filter { it.second > 0 }
        if (vals.size <= PIE_MAX + 1) return vals.mapIndexed { k, v -> Slice(v.first, v.second, k + 1) }
        val keep = vals.sortedByDescending { it.second }.take(PIE_MAX).map { it.third }.toSet()
        val main = vals.filter { it.third in keep }.mapIndexed { k, v -> Slice(v.first, v.second, k + 1) }
        val rest = vals.filter { it.third !in keep }
        return main + Slice("Other (${rest.size})", rest.sumOf { it.second }, 8)
    }

    fun niceStep(span: Double, n: Int = 4): Double {
        if (span <= 0) return 1.0
        val raw = span / n; val p = Math.pow(10.0, Math.floor(Math.log10(raw))); val f = raw / p
        return (if (f <= 1) 1.0 else if (f <= 2) 2.0 else if (f <= 5) 5.0 else 10.0) * p
    }

    fun fmt(v: Double?): String = if (v == null) "—" else if (v == Math.rint(v) && Math.abs(v) < 1e15) "%,d".format(v.toLong()) else "%,.2f".format(v)

    /** Rows from a picked file: Excel's first sheet, a CSV/TSV, or text. */
    fun rows(name: String, bytes: ByteArray): List<List<String>> {
        val ext = name.substringAfterLast('.', "").lowercase()
        return when (ext) {
            "xlsx" -> MediaCore.rowsFromCells(Documents.xlsx(bytes))
            "csv", "tsv" -> MediaCore.parseCsv(Documents.text(bytes))
            else -> MediaCore.rowsFromText(Documents.text(bytes))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ChartScreen(vm: AppViewModel) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    var paste by remember { mutableStateOf(vm.chartInput.value?.second ?: "") }
    var name by remember { mutableStateOf(vm.chartInput.value?.first ?: "") }
    var rows by remember { mutableStateOf(vm.chartInput.value?.second?.let { MediaCore.rowsFromText(it) }) }
    var kind by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
    var table by remember { mutableStateOf(false) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            note = null
            try {
                val n = ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null } ?: "table.csv"
                val bytes = withContext(Dispatchers.IO) { ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() } } ?: throw IllegalStateException("the file couldn't be opened")
                if (bytes.size > 10 * 1024 * 1024) { note = "The file is larger than 10 MB."; return@launch }
                rows = withContext(Dispatchers.Default) { ChartKit.rows(n, bytes) }; name = n
            } catch (e: Exception) { note = "Couldn't read the file: ${e.message}" }
        }
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle("Chart this", { vm.chartInput.value = null; vm.back() })
        PageBody {
            Text("Turn a table into a bar, line or pie chart on this phone. Nothing is stored or sent, and no AI model is used.", style = MaterialTheme.typography.bodySmall)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Button({ picker.launch(arrayOf("text/*", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream")) }) { Text("Choose a CSV, Excel or text file…") }
            }
            OutlinedTextField(paste, { paste = it.take(50_000) }, label = { Text("Or paste a table") }, minLines = 3, modifier = Modifier.fillMaxWidth())
            OutlinedButton({ if (paste.isBlank()) note = "Paste a table first." else { rows = MediaCore.rowsFromText(paste); name = "Pasted table"; note = null } }) { Text("Chart the pasted table") }
            SectionChips(listOf("Automatic", "Bar", "Line", "Pie"), listOf(null, "bar", "line", "pie").indexOf(kind)) { kind = listOf(null, "bar", "line", "pie")[it] }
            note?.let { InfoNote(it) }
            val r = rows
            val chart = r?.let { MediaCore.chartSeries(it, kind) }
            when {
                r == null -> Text("No table yet.", style = MaterialTheme.typography.bodySmall)
                chart == null -> InfoNote("No numbers to chart. The table needs at least one column of numbers, for example \"Month, Sales\" with a number on each row.")
                else -> {
                    Text(name, style = MaterialTheme.typography.titleSmall)
                    ChartCanvas(chart)
                    ChartLegend(chart)
                    Text(chart.text, style = MaterialTheme.typography.bodySmall)
                    val notes = listOfNotNull(if (chart.truncated) "Only the first ${MediaCore.CHART_MAX_POINTS} rows are drawn." else null,
                        if (chart.skipped > 0) "${chart.skipped} row(s) without numbers left out." else null,
                        if (kind == "pie" && chart.kind != "pie") "A pie needs one column of numbers with no negative values, so a bar chart is shown." else null)
                    if (notes.isNotEmpty()) Text(notes.joinToString(" "), style = MaterialTheme.typography.bodySmall)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedButton({ table = !table }) { Text(if (table) "Hide the table" else "Show the table") }
                        OutlinedButton({ clipboard.setText(AnnotatedString(chart.text)); note = "Copied." }) { Text("Copy the summary") }
                        OutlinedButton({
                            val csv = (listOf(chart.labelName.ifEmpty { "Label" }) + chart.series.map { it.name }).joinToString(", ") + "\n" +
                                chart.labels.indices.joinToString("\n") { i -> (listOf(chart.labels[i]) + chart.series.map { ChartKit.fmt(it.values[i]) }).joinToString(", ") }
                            vm.attachment.value = DocText("$name (table).csv", "CSV", csv.take(Documents.MAX_CHARS), false)
                            vm.tab.value = AppViewModel.Tab.CHAT; vm.home()
                        }) { Text("Ask about it in chat") }
                    }
                    if (table) chart.labels.indices.forEach { i ->
                        Text("${chart.labels[i]}: " + chart.series.joinToString(" · ") { "${it.name} ${ChartKit.fmt(it.values[i])}" }, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@Composable
private fun ChartCanvas(c: MediaCore.Chart) {
    val dark = MaterialTheme.colorScheme.surface.luminance() < 0.5f
    val pal = if (dark) ChartKit.DARK else ChartKit.LIGHT
    val grid = MaterialTheme.colorScheme.outlineVariant
    val surface = MaterialTheme.colorScheme.surface
    Canvas(Modifier.fillMaxWidth().height(220.dp).semantics { contentDescription = c.text }) {
        if (c.kind == "pie") {
            val sl = ChartKit.pieSlices(c); val total = sl.sumOf { it.value }.takeIf { it > 0 } ?: 1.0
            val d = minOf(size.width, size.height) * 0.9f; val tl = Offset((size.width - d) / 2, (size.height - d) / 2)
            var a0 = -90f
            sl.forEach { s ->
                val sweep = (s.value / total * 360).toFloat()
                drawArc(pal[s.slot - 1], a0, sweep, true, tl, Size(d, d))
                drawArc(surface, a0, sweep, true, tl, Size(d, d), style = Stroke(2.dp.toPx()))
                a0 += sweep
            }
            return@Canvas
        }
        val all = c.series.flatMap { it.values }.filterNotNull()
        var lo = minOf(0.0, all.minOrNull() ?: 0.0); var hi = maxOf(0.0, all.maxOrNull() ?: 1.0); if (lo == hi) hi = lo + 1
        val step = ChartKit.niceStep(hi - lo); lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step
        val n = c.labels.size.coerceAtLeast(1); val gw = size.width / n
        fun y(v: Double) = (size.height - ((v - lo) / (hi - lo)) * size.height).toFloat()
        var t = lo; while (t <= hi + step / 2) { drawLine(grid, Offset(0f, y(t)), Offset(size.width, y(t)), 1f); t += step }
        if (c.kind == "line") c.series.forEachIndexed { k, s ->
            val col = pal[k]; var prev: Offset? = null
            s.values.forEachIndexed { i, v ->
                if (v == null) { prev = null; return@forEachIndexed }
                val p = Offset(gw * (i + 0.5f), y(v)); prev?.let { drawLine(col, it, p, 2.dp.toPx()) }; prev = p
            }
            s.values.forEachIndexed { i, v -> if (v != null) { val p = Offset(gw * (i + 0.5f), y(v)); drawCircle(surface, 5.dp.toPx(), p); drawCircle(col, 4.dp.toPx(), p) } }
        } else {
            val inner = gw * 0.72f; val bw = maxOf(2f, inner / c.series.size - 2.dp.toPx()); val y0 = y(0.0)
            c.series.forEachIndexed { k, s -> s.values.forEachIndexed { i, v ->
                if (v == null) return@forEachIndexed
                val x = gw * i + (gw - inner) / 2 + k * (bw + 2.dp.toPx()); val top = minOf(y(v), y0)
                drawRoundRect(pal[k], Offset(x, top), Size(bw, maxOf(1f, Math.abs(y(v) - y0))), CornerRadius(2.dp.toPx()))
            } }
            drawLine(grid, Offset(0f, y0), Offset(size.width, y0), 2f)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ChartLegend(c: MediaCore.Chart) {
    val pal = if (MaterialTheme.colorScheme.surface.luminance() < 0.5f) ChartKit.DARK else ChartKit.LIGHT
    val items = if (c.kind == "pie") ChartKit.pieSlices(c).let { sl -> val tot = sl.sumOf { it.value }.takeIf { it > 0 } ?: 1.0
        sl.map { pal[it.slot - 1] to "${it.label} · ${ChartKit.fmt(it.value)} (${"%.1f".format(it.value / tot * 100)}%)" } }
        else if (c.series.size >= 2) c.series.mapIndexed { k, s -> pal[k] to s.name } else emptyList()
    if (c.kind != "pie" && c.labels.isNotEmpty()) Text("${c.labels.first()} … ${c.labels.last()}", style = MaterialTheme.typography.labelSmall)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        items.forEach { (col, label) ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(10.dp).background(col, RoundedCornerShape(2.dp)))
                Text(" $label", style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}
