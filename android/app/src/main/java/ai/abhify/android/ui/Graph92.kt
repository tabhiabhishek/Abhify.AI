package ai.abhify.android.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * 9.2 Phase 3: the knowledge graph on this phone (Abhi overview → Connections). Links the app records are shown apart from
 * suggestions (shared words, labelled as guesses); search, filters by source and date, "Related to" an item, a simple map,
 * and your corrections (confirm, hide, link two items, show hidden links again). Built on this phone; nothing is sent.
 */
private val GKIND = linkedMapOf("conversation" to "Chat", "memory" to "Memory", "document" to "Document", "project" to "Project", "note" to "Note",
    "task" to "To-do", "goal" to "Goal", "lesson" to "Lesson", "story" to "Story", "research" to "Research")
private val LINK_KIND = mapOf("yours" to "Added by you", "recorded" to "Recorded", "confirmed" to "Confirmed by you", "suggested" to "Suggested")
private val PREFIX = Regex("^(Project|Goal|Research|To-do): ")
private const val DAY = 86_400_000L

@OptIn(ExperimentalLayoutApi::class)
@Suppress("UNCHECKED_CAST")
@Composable
fun KnowledgeGraph92(vm: AppViewModel, startOpen: Boolean = false, startMap: Boolean = false) {
    val scope = rememberCoroutineScope()
    var started by remember { mutableStateOf(startOpen) }
    var q by remember { mutableStateOf("") }
    var kinds by remember { mutableStateOf(setOf<String>()) }
    var days by remember { mutableStateOf<Int?>(null) }
    var focus by remember { mutableStateOf<String?>(null) }
    var map by remember { mutableStateOf(startMap) }
    var rev by remember { mutableIntStateOf(0) }
    var res by remember { mutableStateOf<Map<String, Any?>?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var linking by remember { mutableStateOf(false) }
    var showHidden by remember { mutableStateOf(false) }
    var allItems by remember { mutableStateOf<List<Map<String, Any?>>>(emptyList()) }

    if (!started) {
        Muted(GraphText.INTRO)
        OutlinedButton({ started = true }) { Text("Explore connections") }
        return
    }
    LaunchedEffect(q, kinds, days, focus, rev) {
        if (q.isNotEmpty()) delay(300)
        busy = true; error = null                                       // 10.4: a new try clears the old error
        res = runCatching { vm.hub.graph(q, kinds.toList().ifEmpty { null }, days?.let { System.currentTimeMillis() - it * DAY }, null, focus) }
            .onFailure { error = it.message }.getOrNull()
        busy = false
    }
    fun correct(op: String, a: String, b: String, note: String = "", done: String) = scope.launch {
        runCatching { vm.hub.correct(op, a, b, note) }.onSuccess { vm.studio.message.value = done; rev++ }.onFailure { vm.studio.message.value = it.message }
    }
    val r = res
    val items = (r?.get("items") as? Map<String, Map<String, Any?>>).orEmpty()
    fun title(id: String) = ((items[id] ?: allItems.firstOrNull { it["id"] == id })?.get("title") as? String ?: id).replace(PREFIX, "").take(50)
    fun kindOf(id: String) = ((items[id] ?: allItems.firstOrNull { it["id"] == id })?.get("kind") as? String) ?: id.substringBefore(':')

    OutlinedTextField(q, { q = it.take(200) }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Search links by topic or title") })
    val sources = (r?.get("sources") as? Map<String, Int>).orEmpty()
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        GKIND.filter { (k, _) -> (sources[k] ?: 0) > 0 }.forEach { (k, label) ->
            FilterChip(k in kinds, { kinds = if (k in kinds) kinds - k else kinds + k }, { Text("$label (${sources[k]})") }) }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        listOf(null to "Any time", 7 to "7 days", 30 to "30 days", 365 to "12 months").forEach { (d, label) -> FilterChip(days == d, { days = d }, { Text(label) }) }
        FilterChip(!map, { map = false }, { Text("List") }); FilterChip(map, { map = true }, { Text("Map") })
    }
    focus?.let { f -> Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Related to ${title(f)}", style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f)); TextButton({ focus = null }) { Text("Show all") } } }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        TextButton({ scope.launch { allItems = runCatching { vm.hub.graphItems() }.getOrDefault(emptyList()); linking = true } }) { Text("Link two items…") }
        TextButton({ scope.launch { if (allItems.isEmpty()) allItems = runCatching { vm.hub.graphItems() }.getOrDefault(emptyList()); showHidden = !showHidden } }) {
            Text(if (showHidden) "Close hidden links" else "Hidden links (${((r?.get("corrections") as? Map<String, Any?>)?.get("hidden") as? List<*>)?.size ?: 0})") }
    }
    if (showHidden) {
        val hidden = ((r?.get("corrections") as? Map<String, Any?>)?.get("hidden") as? List<String>).orEmpty()
        if (hidden.isEmpty()) Muted("Nothing hidden.")
        hidden.forEach { k -> val a = k.substringBefore('|'); val b = k.substringAfter('|')
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("${title(a)} ↔ ${title(b)}", style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
                TextButton({ correct("unhide", a, b, done = "Shown again.") }) { Text("Show again") } } }
    }
    when {
        // 10.4 (P1/P5): link-shaped placeholders while it looks; a failure is an error with "Try again", not muted text
        r == null && busy -> SkeletonList(3)
        r == null -> ErrorBanner("Couldn't find connections${error?.let { ": $it" } ?: ""}.", onRetry = { rev++ })
        else -> {
            val links = (r["links"] as? List<Map<String, Any?>>).orEmpty()
            if (links.isEmpty()) Muted(if (q.isNotEmpty() || kinds.isNotEmpty() || days != null || focus != null) "No links match this search or filter."
                else "No links yet (${r["scanned"]} items checked). Suggestions appear when two items share at least two distinctive words.")
            else if (map) GraphMap(links, focus, ::title) { focus = it }
            else links.forEach { l ->
                val a = l["a"] as String; val b = l["b"] as String; val kind = l["kind"] as String
                FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalArrangement = Arrangement.spacedBy(0.dp)) {
                    for (id in listOf(a, b)) {
                        TextButton({ vm.hub.openConnection(kindOf(id), items[id]?.get("ref")) }) { Text("${GKIND[kindOf(id)] ?: kindOf(id)}: ${title(id)}") }
                        TextButton({ focus = id }, modifier = Modifier.semantics { contentDescription = "Show what is related to ${title(id)}" }) { Text("◎") }
                    }
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(0.dp)) {
                    Pill(LINK_KIND[kind] ?: kind, if (kind == "suggested") MaterialTheme.colorScheme.outline else LocalExtra.current.ok)
                    when (kind) {
                        "yours" -> TextButton({ correct("remove", a, b, done = "Your link was removed.") }) { Text("Remove") }
                        else -> {
                            if (kind == "suggested") TextButton({ correct("confirm", a, b, done = "Confirmed.") }) { Text("Confirm") }
                            if (kind == "confirmed") TextButton({ correct("unconfirm", a, b, done = "Back to a suggestion.") }) { Text("Undo confirm") }
                            TextButton({ correct("hide", a, b, done = "Hidden. It won't be shown again.") }) { Text("Hide") }
                        }
                    }
                }
                Muted("${l["reason"]}")
            }
            val total = r["total"] as? Int ?: links.size; val pruned = r["pruned"] as? Int ?: 0
            Muted("${links.size}${if (total > links.size) " of $total" else ""} link(s) from ${r["scanned"]} items" +
                (if (pruned > 0) " · $pruned correction(s) removed because the item was deleted" else "") + ". " + GraphText.FOOT)
        }
    }
    if (linking) LinkTwoDialog(allItems.map { it["id"] as String to "${GKIND[it["kind"]] ?: it["kind"]}: ${("${it["title"]}").replace(PREFIX, "").take(50)}" },
        onDismiss = { linking = false }) { a, b, note -> linking = false; correct("add", a, b, note, done = "Linked.") }
}

object GraphText {
    const val INTRO = "Your knowledge graph: how your chats, memories, documents, projects, to-dos, goals, lessons and research connect. Links the app records " +
        "(a chat in a project) are shown apart from suggestions (shared words), and you can confirm, hide or add links."
    const val FOOT = "Built on this phone; suggestions are guesses from shared words. Nothing is sent anywhere."
}

@Composable private fun Muted(t: String) = Text(t, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)

/** A simple map: the focused item in the middle (else the best-connected items on a circle). Tap a point to focus it. */
@Composable
private fun GraphMap(links: List<Map<String, Any?>>, focus: String?, title: (String) -> String, onFocus: (String) -> Unit) {
    val deg = HashMap<String, Int>(); links.forEach { for (k in listOf("a", "b")) deg[it[k] as String] = (deg[it[k] as String] ?: 0) + 1 }
    val ids = deg.keys.sortedWith(compareBy<String> { -(deg[it] ?: 0) }.thenBy { it }).take(24)
    val ring = if (focus != null && focus in ids) ids - focus else ids
    val line = MaterialTheme.colorScheme.primary; val guess = MaterialTheme.colorScheme.outline
    val node = MaterialTheme.colorScheme.tertiary; val center = MaterialTheme.colorScheme.primary
    androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth().aspectRatio(1f)
        .semantics { contentDescription = "Map of ${links.size} links. The list view shows the same links as text." }) {
        val w = constraints.maxWidth.toFloat(); val h = constraints.maxHeight.toFloat()   // known before drawing, so labels line up
        fun pos(id: String): Offset {
            val c = Offset(w / 2, h / 2); if (id == focus && focus in ids) return c
            val k = ring.indexOf(id); val t = 2 * Math.PI * k / maxOf(1, ring.size) - Math.PI / 2
            val rad = minOf(w, h) * 0.36f
            return Offset(c.x + (rad * kotlin.math.cos(t)).toFloat(), c.y + (rad * kotlin.math.sin(t)).toFloat())
        }
        Canvas(Modifier.fillMaxWidth().aspectRatio(1f).pointerInput(ids, focus) {
            detectTapGestures { p -> ids.minByOrNull { (pos(it) - p).getDistance() }?.takeIf { (pos(it) - p).getDistance() < 60f }?.let(onFocus) }
        }) {
            links.forEach { l -> val a = l["a"] as String; val b = l["b"] as String
                if (a in ids && b in ids) drawLine(if (l["kind"] == "suggested") guess else line, pos(a), pos(b), strokeWidth = if (l["kind"] == "suggested") 3f else 5f,
                    pathEffect = if (l["kind"] == "suggested") PathEffect.dashPathEffect(floatArrayOf(18f, 14f)) else null) }
            ids.forEach { drawCircle(if (it == focus) center else node, radius = if (it == focus) 22f else 15f, center = pos(it)) }
        }
        // labels as text under each point (readable, and part of the page's text)
        val labelW = 110.dp
        val half = with(androidx.compose.ui.platform.LocalDensity.current) { (labelW / 2).toPx() }
        ids.forEach { id -> val p = pos(id)
            Text(title(id).take(22), style = MaterialTheme.typography.labelSmall, textAlign = androidx.compose.ui.text.style.TextAlign.Center, maxLines = 2,
                modifier = Modifier.align(Alignment.TopStart).width(labelW).offsetPx((p.x - half).coerceIn(0f, w - 2 * half), p.y + 26f)) }
    }
    Muted("Solid lines: recorded, added or confirmed by you. Dashed: suggestions from shared words. Tap a point to see what is related to it.")
}

private fun Modifier.offsetPx(x: Float, y: Float) = this.offset { androidx.compose.ui.unit.IntOffset(x.toInt(), y.toInt()) }

@Composable
private fun LinkTwoDialog(options: List<Pair<String, String>>, onDismiss: () -> Unit, onLink: (String, String, String) -> Unit) {
    var a by remember { mutableStateOf<String?>(null) }; var b by remember { mutableStateOf<String?>(null) }; var note by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(if (a == null) "Link two items: choose the first" else if (b == null) "Now choose the second" else "Link them?") },
        text = {
            Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) {
                if (a != null && b != null) {
                    Text("${options.first { it.first == a }.second}\n↔\n${options.first { it.first == b }.second}", style = MaterialTheme.typography.bodyMedium)
                    OutlinedTextField(note, { note = it.take(200) }, Modifier.fillMaxWidth(), label = { Text("Why (optional)") })
                } else {
                    if (options.size < 2) Muted("You need at least two items (chats, notes, documents…) to link.")
                    options.filter { it.first != a }.forEach { (id, label) -> TextButton({ if (a == null) a = id else b = id }) { Text(label) } }
                }
            }
        },
        confirmButton = { if (a != null && b != null) TextButton({ onLink(a!!, b!!, note.trim()) }) { Text("Link them") } },
        dismissButton = { TextButton(onDismiss) { Text("Cancel") } })
}
