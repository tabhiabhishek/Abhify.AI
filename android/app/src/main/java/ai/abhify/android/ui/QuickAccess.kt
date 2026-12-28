package ai.abhify.android.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics

/**
 * 8.8 Quick access on More: the pages you open most (at least twice), up to 4, one tap away. Additive: every page is
 * still in its group below. Counts are kept in this phone's preferences only; nothing is sent.
 */
object QuickAccess {
    const val KEY = "route_uses_v1"
    const val MIN_USES = 2
    const val MAX = 4
    /** The pages Quick access may show: icon and short name (the same names as their rows in More). */
    val PAGES: Map<AppViewModel.Route, Pair<String, String>> = linkedMapOf(
        AppViewModel.Route.OVERVIEW to ("📊" to "Abhi overview"), AppViewModel.Route.TASKS to ("✅" to "AI tasks"),
        AppViewModel.Route.GOALS to ("🚩" to "Goals & habits"), AppViewModel.Route.SKILLS to ("📈" to "My skills"),
        AppViewModel.Route.RESEARCH to ("🔎" to "Research"), AppViewModel.Route.CALENDAR to ("🗓" to "Calendar"),
        AppViewModel.Route.FOCUS to ("⏱" to "Focus"), AppViewModel.Route.MEMORIES to ("🧠" to "Memory"),
        AppViewModel.Route.MODELS to ("📦" to "Model Hub"), AppViewModel.Route.SETTINGS to ("⚙" to "Settings"),
        AppViewModel.Route.SEMANTIC to ("🧩" to "Knowledge Center"), AppViewModel.Route.ACTIONS to ("✨" to "Abhi actions"), AppViewModel.Route.AGENTS to ("🤖" to "Agents"),
        AppViewModel.Route.IMAGE_TEXT to ("🖼" to "Text from an image"), AppViewModel.Route.TRANSCRIPTS to ("📝" to "Transcripts"), AppViewModel.Route.CHART to ("📊" to "Chart this"), AppViewModel.Route.RUNNING to ("⏳" to "Running now"), AppViewModel.Route.HISTORY to ("🕘" to "History"),
        AppViewModel.Route.BACKUP to ("♻" to "Backup"), AppViewModel.Route.PRIVACY to ("🔒" to "Privacy"))

    fun parse(s: String): Map<String, Int> = s.split(',').mapNotNull { p ->
        val k = p.substringBefore('=', ""); val v = p.substringAfter('=', "").toIntOrNull()
        if (k.isNotEmpty() && v != null && v > 0) k to v else null }.toMap()
    fun format(m: Map<String, Int>): String = m.entries.joinToString(",") { "${it.key}=${it.value}" }

    /** The routes to show: used at least [MIN_USES] times, most used first (ties: the order of [PAGES]). Pure (tested). */
    fun top(uses: Map<String, Int>): List<AppViewModel.Route> = PAGES.keys
        .filter { (uses[it.name] ?: 0) >= MIN_USES }
        .sortedByDescending { uses[it.name] ?: 0 }.take(MAX)
}

@Composable
fun MoreQuickAccess(vm: AppViewModel) {
    val top = QuickAccess.top(vm.routeUses.value)
    if (top.isEmpty()) return
    Column(Modifier.enterRise(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("QUICK ACCESS", style = MaterialTheme.typography.labelMedium, color = LocalExtra.current.muted, modifier = Modifier.semantics { heading() })
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            top.forEach { r -> val (icon, name) = QuickAccess.PAGES.getValue(r)
                val src = androidx.compose.runtime.remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
                Row(Modifier.heightIn(min = 44.dp).pressScale(src).clip(RoundedCornerShape(50)).background(LocalExtra.current.glass)
                    .border(1.dp, LocalExtra.current.line, RoundedCornerShape(50))
                    .clickable(src, indication = androidx.compose.material3.ripple(), onClickLabel = "Open $name") { vm.go(r) }
                    .padding(horizontal = 14.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    GlyphIcon(icon, 18, MaterialTheme.colorScheme.tertiary); androidx.compose.foundation.layout.Spacer(Modifier.width(6.dp))
                    Text(name, style = MaterialTheme.typography.labelLarge, maxLines = 1)
                }
            }
        }
    }
}
