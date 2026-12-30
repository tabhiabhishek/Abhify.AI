package ai.abhify.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/*
 * 10.4.0-dev.1 (UI/UX & Accessibility, P1, P2, P5, P6): one state model for a page area, the shaped skeletons, the safe
 * optimistic toggle and the "already shown" record that stops the card rise replaying. Built on the existing EmptyState,
 * ErrorBanner and SkeletonCard; no screen loses anything it showed before.
 */

/**
 * P5: what a page area shows instead of (or before) its content. An error is never shown as "empty": with no content,
 * [of] picks Error before Empty, and Loading only until the first load has finished.
 */
sealed interface LoadState {
    data object Loading : LoadState
    data object Ready : LoadState
    data object Empty : LoadState
    data object EmptySearch : LoadState
    data object Offline : LoadState
    data object Unavailable : LoadState
    data class Error(val message: String) : LoadState

    companion object {
        /**
         * The state for an area with [count] items. [loaded] = the first load finished; [query] = a search or filter in use;
         * [error] = the last load failed; [offline] = the area needs the network and there is none; [unavailable] = the
         * feature can't work here (no permission, not on this platform). Content that exists is always shown (Ready), even
         * while a refresh runs or after a refresh failed (the caller shows the error as a banner above it).
         */
        fun of(loaded: Boolean, count: Int, query: String = "", error: String? = null, offline: Boolean = false, unavailable: Boolean = false): LoadState = when {
            unavailable -> Unavailable
            count > 0 -> Ready
            error != null -> Error(error.ifBlank { "Something went wrong." })
            offline -> Offline
            !loaded -> Loading
            query.isNotBlank() -> EmptySearch
            else -> Empty
        }
    }
}

/**
 * P2: a safe optimistic update. [run] applies the change at once, persists it off the main thread, keeps it on success or
 * rolls it back and reports the error on failure. A repeat tap on the same item while its change is in flight is ignored
 * (returns false). Only for small reversible toggles: never for delete, restore, export, backup, downloads or anything
 * that asks for confirmation.
 */
class Optimistic(private val scope: CoroutineScope, private val io: CoroutineDispatcher = Dispatchers.IO) {
    private val inFlight = java.util.Collections.synchronizedSet(HashSet<Any>())

    fun busy(key: Any): Boolean = key in inFlight

    fun run(key: Any, apply: () -> Unit, rollback: () -> Unit, persist: suspend () -> Unit,
            onError: (Throwable) -> Unit = {}, onSuccess: suspend () -> Unit = {}): Boolean {
        if (!inFlight.add(key)) return false
        try { apply() } catch (e: Throwable) { inFlight.remove(key); throw e }
        scope.launch {
            val r = try { withContext(io) { persist() }; null } catch (e: CancellationException) { inFlight.remove(key); throw e } catch (e: Throwable) { e }
            inFlight.remove(key)
            if (r == null) runCatching { onSuccess() }
            else { runCatching { rollback() }; onError(r) }
        }
        return true
    }
}

/** P6: page bodies that have already risen in once this run of the app (so returning to a page doesn't replay the rise). */
object SeenPages {
    private val seen = java.util.Collections.synchronizedSet(LinkedHashSet<String>())
    /** True the first time [key] is seen; false afterwards. Keeps at most 400 keys. */
    fun firstTime(key: String): Boolean {
        val added = seen.add(key)
        if (added && seen.size > 400) synchronized(seen) { seen.iterator().let { it.next(); it.remove() } }
        return added
    }
    internal fun clear() = seen.clear()
}

/** The page a body belongs to (set by the Router), so [SeenPages] can tell pages apart. */
val LocalPageKey = androidx.compose.runtime.staticCompositionLocalOf { "" }

/**
 * P1: a skeleton only appears when loading takes longer than [SKELETON_DELAY_MS], so fast loads show no flash. Until then
 * the same space is kept (drawn invisible), so nothing jumps when it appears. TalkBack hears "Loading" either way.
 */
const val SKELETON_DELAY_MS = 150L

@Composable
private fun SkeletonFrame(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {                                                  // counted in frames (the display's clock), ~9 frames
        val start = androidx.compose.runtime.withFrameMillis { it }
        while (androidx.compose.runtime.withFrameMillis { it } - start < SKELETON_DELAY_MS) Unit
        shown = true
    }
    Box(modifier.fillMaxWidth().graphicsLayer { alpha = if (shown) 1f else 0f }
        .clearAndSetSemantics { contentDescription = "Loading"; liveRegion = LiveRegionMode.Polite }) { content() }
}

@Composable
private fun Bar(fraction: Float, height: Dp, brush: androidx.compose.ui.graphics.Brush, modifier: Modifier = Modifier) =
    Box(modifier.fillMaxWidth(fraction).height(height).clip(RoundedCornerShape(6.dp)).background(brush))

/** A list of [rows] rows (round icon, title line, shorter second line), in one card: chat history, memories, links. */
@Composable
fun SkeletonList(rows: Int = 4, modifier: Modifier = Modifier) = SkeletonFrame(modifier) {
    val brush = skeletonBrush()
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(LocalExtra.current.glass).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)) {
        repeat(rows) { i ->
            Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                Box(Modifier.size(36.dp).clip(CircleShape).background(brush))
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Bar(if (i % 2 == 0) 0.7f else 0.55f, 14.dp, brush)
                    Bar(if (i % 2 == 0) 0.4f else 0.5f, 12.dp, brush)
                }
            }
        }
    }
}

/** [count] course cards (title, two summary lines, a "modules · lessons" line). */
@Composable
fun SkeletonCourseCard(count: Int = 3, modifier: Modifier = Modifier) = SkeletonFrame(modifier) {
    val brush = skeletonBrush()
    Column(verticalArrangement = Arrangement.spacedBy(Dimens.gap)) {
        repeat(count) {
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(LocalExtra.current.glass).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                    Box(Modifier.size(24.dp).clip(RoundedCornerShape(6.dp)).background(brush)); Spacer(Modifier.width(10.dp))
                    Bar(0.6f, 18.dp, brush)
                }
                Bar(1f, 13.dp, brush); Bar(0.8f, 13.dp, brush); Bar(0.35f, 12.dp, brush)
            }
        }
    }
}

/** A lesson being opened or written: the lesson's place, its title, paragraphs and a code block. */
@Composable
fun SkeletonLesson(modifier: Modifier = Modifier) = SkeletonFrame(modifier) {
    val brush = skeletonBrush()
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(LocalExtra.current.glass).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Bar(0.4f, 12.dp, brush); Bar(0.75f, 24.dp, brush)
        Spacer(Modifier.height(4.dp))
        repeat(2) { p -> repeat(3) { i -> Bar(if (i == 2) 0.65f else 1f, 13.dp, brush) }; if (p == 0) Spacer(Modifier.height(4.dp)) }
        Box(Modifier.fillMaxWidth().height(72.dp).clip(RoundedCornerShape(10.dp)).background(brush))
        repeat(3) { i -> Bar(if (i == 2) 0.5f else 1f, 13.dp, brush) }
    }
}

/** Rows of [perRow] stat tiles (Career dashboard). */
@Composable
fun SkeletonStats(rows: Int = 2, perRow: Int = 3, modifier: Modifier = Modifier) = SkeletonFrame(modifier) {
    val brush = skeletonBrush()
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        repeat(rows) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                repeat(perRow) {
                    Column(Modifier.weight(1f).clip(RoundedCornerShape(Brand.Radius)).background(LocalExtra.current.glass).padding(horizontal = 14.dp, vertical = 12.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)) { Bar(0.4f, 22.dp, brush); Bar(0.8f, 12.dp, brush) }
                }
            }
        }
    }
}

/**
 * P5: one view for every non-content state of an area: a shaped skeleton while loading, the friendly empty state (no data
 * or nothing matches), offline, not available here, or an error with "Try again". Draws nothing for Ready.
 */
@Composable
fun StateView(state: LoadState, emptyIcon: String, emptyTitle: String, emptyHint: String? = null,
              searchHint: String = "Try other words or filters.", unavailableText: String = "Not available on this phone.",
              onRetry: (() -> Unit)? = null, skeleton: @Composable () -> Unit = { SkeletonList(3) }) {
    when (state) {
        LoadState.Ready -> Unit
        LoadState.Loading -> skeleton()
        LoadState.Empty -> EmptyState(emptyIcon, emptyTitle, emptyHint)
        LoadState.EmptySearch -> EmptyState("🔍", "Nothing matches", searchHint)
        LoadState.Offline -> Column(verticalArrangement = Arrangement.spacedBy(Dimens.tiny)) {
            EmptyState("📡", "You're offline", "This needs the internet. Everything on this phone still works.")
            onRetry?.let { androidx.compose.material3.TextButton(it, Modifier.fillMaxWidth()) { androidx.compose.material3.Text("Try again") } }
        }
        LoadState.Unavailable -> EmptyState("🚫", "Not available", unavailableText)
        is LoadState.Error -> ErrorBanner(state.message, onRetry)
    }
}
