package ai.abhify.android.ui

import ai.abhify.android.R
import ai.abhify.android.ai.ModelChoices
import ai.abhify.android.chat.ChatDb
import ai.abhify.android.chat.conversationPage
import ai.abhify.android.chat.allDocs
import ai.abhify.android.chat.memoryItems
import ai.abhify.android.hub.HomeLayout
import ai.abhify.android.chat.chunkCounts
import ai.abhify.android.chat.planStats
import ai.abhify.android.chat.vectorCounts
import ai.abhify.android.chat.workspaces
import androidx.compose.material3.LinearProgressIndicator
import ai.abhify.android.chat.deckStats
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

// ====================================================================== 4.5 chat model chip and picker

/**
 * The model that answers the next message, shown next to the chat composer (and on Home). Tapping opens the picker.
 * Shows a spinner while a phone model loads after a switch, and a warning colour when the phone model failed to start.
 */
@Composable
fun ModelChip(vm: AppViewModel, onDark: Boolean = false, onOpen: () -> Unit) {
    val inputs = vm.modelInputs()
    val label = ModelChoices.chipLabel(inputs)
    val engine = vm.engine.value
    val switching = vm.modelSwitching.value != null || (engine is AppViewModel.Engine.Loading && inputs.mode != ai.abhify.android.ai.AiMode.ONLINE)
    val failed = engine is AppViewModel.Engine.Error && inputs.mode == ai.abhify.android.ai.AiMode.DEVICE
    val fg = if (onDark) Color.White else MaterialTheme.colorScheme.onSurface
    val icon = when (inputs.mode) { ai.abhify.android.ai.AiMode.DEVICE -> R.drawable.ic_smartphone; ai.abhify.android.ai.AiMode.ONLINE -> R.drawable.ic_cloud_queue
        ai.abhify.android.ai.AiMode.AUTO -> R.drawable.ic_auto_awesome }
    Row(Modifier.heightIn(min = 36.dp).clip(RoundedCornerShape(50)).border(1.dp, if (onDark) Color.White.copy(alpha = 0.45f) else if (failed) LocalExtra.current.bad else LocalExtra.current.line, RoundedCornerShape(50))
        .clickable(onClickLabel = "Choose the AI model", onClick = onOpen)
        .semantics { contentDescription = "AI model: $label" + if (switching) ", loading" else if (failed) ", failed to start" else ""; role = Role.Button }
        .padding(horizontal = 12.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        if (switching) CircularProgressIndicator(Modifier.size(14.dp), strokeWidth = 2.dp, color = fg)
        else Icon(painterResource(icon), null, tint = if (failed) LocalExtra.current.bad else if (onDark) fg else MaterialTheme.colorScheme.tertiary, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(6.dp))
        Text(label, style = MaterialTheme.typography.labelMedium, color = fg, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 200.dp))
        Icon(painterResource(R.drawable.ic_expand_more), null, tint = fg.copy(alpha = 0.7f), modifier = Modifier.size(16.dp))
    }
}

/**
 * The model picker (bottom sheet): Auto, the phone models from the catalog (installed ones selectable, others marked
 * "not installed" with a link to AI models), and the online providers configured with the user's own key. Only real,
 * existing options; opening it never downloads anything or turns online AI on.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ModelSheet(vm: AppViewModel, onClose: () -> Unit) {
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val inputs = vm.modelInputs()
    val choices = remember(inputs) { ModelChoices.build(inputs) }
    ModalBottomSheet(onClose, sheetState = state, containerColor = LocalExtra.current.glassStrong, shape = RoundedCornerShape(topStart = Dimens.dialogRadius, topEnd = Dimens.dialogRadius)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = Dimens.gutter).navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(Dimens.small)) {
            Text("AI model", style = MaterialTheme.typography.titleLarge, modifier = Modifier.semantics { heading() })
            Text("Used for your next messages in every chat. Earlier answers keep the model they were written with.",
                style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            vm.modelSwitching.value?.let { name ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp); Spacer(Modifier.width(Dimens.small))
                    Text("Loading $name on this phone…", style = MaterialTheme.typography.bodyMedium)
                }
            }
            vm.modelPickError.value?.let { ErrorBanner(it, onRetry = if (inputs.mode == ai.abhify.android.ai.AiMode.DEVICE) ({ vm.retryModel(); Unit }) else null) }
            (vm.engine.value as? AppViewModel.Engine.Error)?.takeIf { inputs.mode == ai.abhify.android.ai.AiMode.DEVICE && vm.modelPickError.value == null }
                ?.let { ErrorBanner("The phone model could not start: ${it.message}", onRetry = { vm.retryModel(); Unit }) }
            // 9.6 dev.4 (D4): one tap back to the model that last worked on this phone
            if (inputs.mode == ai.abhify.android.ai.AiMode.DEVICE && (vm.engine.value is AppViewModel.Engine.Error || vm.modelPickError.value != null))
                remember(vm.engine.value, vm.modelPickError.value) { runCatching { vm.g.lastGoodModel(vm.g.store.active()?.id) }.getOrNull() }?.let { good ->
                    androidx.compose.material3.OutlinedButton({ vm.pickModel(ModelChoices.deviceKey(good.id)) }, enabled = vm.modelSwitching.value == null && !vm.generating.value) {
                        Text("Use ${good.name} (worked last time)") }
                }
            val busy = vm.modelSwitching.value != null || vm.generating.value
            // 9.2 dev.8: the rows are disabled while an answer is written; say why, with a way out (before: they just didn't respond)
            if (vm.generating.value && vm.modelSwitching.value == null) Row(verticalAlignment = Alignment.CenterVertically) {
                Text("An answer is being written. Wait for it, or stop it, then pick a model.", Modifier.weight(1f),
                    style = MaterialTheme.typography.bodyMedium, color = LocalExtra.current.muted)
                TextButton({ vm.stop() }) { Text("Stop answer") }
            }
            ModelGroup("Automatic", choices.filter { it.kind == ModelChoices.Kind.AUTO }, busy, vm)
            ModelGroup("On this phone · private, offline", choices.filter { it.kind == ModelChoices.Kind.DEVICE }, busy, vm, onGet = { onClose(); vm.go(AppViewModel.Route.MODELS) }) {
                if (choices.none { it.kind == ModelChoices.Kind.DEVICE && it.state != ModelChoices.State.NOT_INSTALLED })
                    Text("No model is installed on this phone yet.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            }
            val online = choices.filter { it.kind == ModelChoices.Kind.ONLINE }
            ModelGroup("Online · your own keys", online, busy, vm) {
                if (!inputs.onlineAllowed) Text("Online AI is off in Privacy, so only this phone's models can answer.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                else if (online.isEmpty()) Text("No provider is set up. Add a free key in AI providers to use online models.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            }
            FlowRow2 {
                TextButton({ onClose(); vm.go(AppViewModel.Route.MODELS) }) { Text("Manage models") }
                TextButton({ onClose(); vm.go(AppViewModel.Route.PROVIDERS) }) { Text("AI providers") }
                TextButton(onClose) { Text("Close") }
            }
            Spacer(Modifier.height(Dimens.small))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun FlowRow2(content: @Composable () -> Unit) = FlowRow(horizontalArrangement = Arrangement.spacedBy(Dimens.tiny)) { content() }

@Composable
private fun ModelGroup(title: String, items: List<ModelChoices.Choice>, busy: Boolean, vm: AppViewModel, onGet: (() -> Unit)? = null, footer: @Composable ColumnScope.() -> Unit = {}) {
    SectionTitle(title)
    Glass(padding = 4) {
        items.forEach { c -> ModelRow(c, enabled = !busy, onGet = onGet) { vm.pickModel(c.key) } }
        Column(Modifier.padding(horizontal = 12.dp)) { footer() }
    }
}

@Composable
private fun ModelRow(c: ModelChoices.Choice, enabled: Boolean, onGet: (() -> Unit)? = null, onPick: () -> Unit) {
    val selected = c.state == ModelChoices.State.ACTIVE
    val can = c.selectable && enabled
    Row(Modifier.fillMaxWidth().heightIn(min = Dimens.rowHeight).clip(RoundedCornerShape(Dimens.fieldRadius))
        .selectable(selected, enabled = can, role = Role.RadioButton, onClick = onPick)
        .semantics { stateDescription = when (c.state) { ModelChoices.State.ACTIVE -> "Selected"; ModelChoices.State.AVAILABLE -> "Available"
            ModelChoices.State.NOT_INSTALLED -> "Not installed"; ModelChoices.State.UNAVAILABLE -> "Unavailable" } }
        .padding(horizontal = 8.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        RadioButton(selected, null, enabled = c.selectable, modifier = Modifier.clearAndSetSemantics { })
        Spacer(Modifier.width(Dimens.small))
        Column(Modifier.weight(1f)) {
            Text(c.title, style = MaterialTheme.typography.titleSmall, fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                color = if (c.selectable) MaterialTheme.colorScheme.onSurface else LocalExtra.current.muted)
            Text(c.detail, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            c.reason?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = if (c.state == ModelChoices.State.NOT_INSTALLED) LocalExtra.current.muted else LocalExtra.current.warn) }
        }
        if (selected) Pill("In use", LocalExtra.current.ok)
        // 4.6.2: a catalog model that isn't on the phone yet: one tap to AI models (the download is confirmed there, never here)
        if (c.state == ModelChoices.State.NOT_INSTALLED && onGet != null) TextButton(onGet) { Text("Get it") }
    }
}

// ====================================================================== 4.5 Home (bento dashboard)

/** Everything Home shows, read from the existing stores (no invented numbers). */
private data class HomeData(val recent: List<ChatDb.Conversation> = emptyList(), val dueCards: Int = 0, val decks: Int = 0, val loaded: Boolean = false,
                            // 5.3 command center (all from records on this phone)
                            val projects: List<Pair<ai.abhify.android.chat.Workspace, String>> = emptyList(),
                            val plans: List<ai.abhify.android.learn.StudyInsights.PlanStat> = emptyList(),
                            val docs: Int = 0, val passages: Int = 0, val vectors: Int = 0,
                            val news: List<ai.abhify.android.news.NewsArticle> = emptyList(), val newsAt: Long = 0,
                            // 9.6 dev.3: the three new Home cards (records on this phone only)
                            val week: List<ai.abhify.android.hub.HomeLayout.Day> = emptyList(), val learning: String? = null,
                            val changes: List<ai.abhify.android.hub.HomeLayout.Change> = emptyList())

/**
 * 4.6 Home ("Aurora"): a hero with the living AI orb, greeting and the Ask box; "Your spaces", a colourful grid of the
 * six areas, each with one real fact; then continue/recent chats, study progress, the phone's AI, saved prompts and Drive.
 * Every number comes from the stores on this phone; empty areas say what to do next.
 */
/** 6.1: the last Home snapshot, so returning to Home shows real numbers at once instead of flashing empty placeholders. */
private var lastHomeData: HomeData? = null

@Composable
fun HomeTab(vm: AppViewModel, onModels: () -> Unit) {
    var data by remember { mutableStateOf(lastHomeData ?: HomeData()) }
    LaunchedEffect(Unit) {
        vm.loadPrompts(); vm.studio.loadDocs(); vm.refreshProgress(); vm.life.loadCareer(); vm.life.loadVault(); vm.loadMemories(); vm.companion.load(); vm.memory.load()
        data = withContext(Dispatchers.IO) {
            val recent = runCatching { vm.g.db.conversationPage(false, null, null, 3, 0) }.getOrDefault(emptyList())
            val decks = runCatching { vm.g.db.deckStats() }.getOrDefault(emptyList())
            val projects = runCatching { vm.g.db.workspaces().filter { !vm.projects.isArchived(it.id) }.map { w -> val st = vm.projects.meta(w.id).status
                w to (st.next.firstOrNull()?.let { "Next: $it" } ?: st.current.ifBlank { null } ?: "No status recorded yet") }
                .sortedByDescending { vm.projects.meta(it.first.id).status.updatedAt }.take(3) }.getOrDefault(emptyList())
            val plans = runCatching { vm.g.db.planStats().filter { it.total > 0 && it.done < it.total } }.getOrDefault(emptyList())
            val docs = runCatching { vm.g.db.allDocs().size }.getOrDefault(0)
            val passages = runCatching { vm.g.db.chunkCounts().values.sum() }.getOrDefault(0)
            val vectors = runCatching { vm.g.db.vectorCounts(ai.abhify.android.docs.EmbeddingManager.ID).values.sum() }.getOrDefault(0)
            // recent news = the last saved copy (never fetched here, never shown as breaking): its own retrieval time is shown
            val n = runCatching { vm.g.newsCenter.cached(ai.abhify.android.news.NewsQuery.cacheKey(vm.newsCenter.category.value, vm.newsCenter.prefs.value)) }.getOrNull()
            HomeData(recent, decks.sumOf { it.due }, decks.size, true, projects, plans, docs, passages, vectors, n?.articles.orEmpty().take(3), n?.retrievedAt ?: 0)
                .let { h -> homeExtras(vm, h, plans) }
        }
        lastHomeData = data
    }
    HomeTour(vm)                                                          // 8.2: three short cards, once
    PageBody(gap = Dimens.gap) {
        WhatsNewCard(vm)                                                  // 8.13: once after an update
        HeroCard(vm, onModels)
        ModelUpgradeCard(vm)                                              // 8.0: a better model for this phone (only when verified)
        WeeklyMemoryCard(vm) { vm.go(AppViewModel.Route.MEMORIES) }      // 7.3.3: at most once a week, only with something to show
        // 9.6 dev.3: every card below can be hidden or moved (Settings → Appearance → Home); the default is the 9.3.0 order
        for (id in ai.abhify.android.hub.HomeLayout.visible(vm.homeOrder.value, vm.homeShow.value)) when (id) {
            "today_abhi" -> TodayWithAbhiCard(vm)                         // 7.5: agenda, focus, goals, today's habits
            "today_plan" -> TodayCard(vm)                                 // today's plan from real to-dos + briefing
            "week_agenda" -> WeekAgendaCard(vm, data.week)
            "learning" -> data.learning?.let { LearningLineCard(vm, it) }
            "review" -> ReviewHomeCard(vm)                                // 10.0 (D3): the review on Home, as on Windows and the Web
            "recent" -> RecentChangesCard(vm, data.changes)
            "continue" -> ContinueCard(vm)
            "suggestions" -> SuggestionsCard(vm)
            "spaces" -> SpacesGrid(vm, data)
            "news" -> NewsHomeCard(vm, data)
            "phone_ai" -> PhoneAiCard(vm, onModels)
            "shortcuts" -> HomeShortcuts(vm)                              // 8.2 shortcuts: pin any page to Home (Edit)
        }
    }
}

/** 10.0 (D3): this month's review on Home, from the phone's own records (the same review as Abhi overview), built off the main thread. */
@Suppress("UNCHECKED_CAST")
@Composable
private fun ReviewHomeCard(vm: AppViewModel) {
    var m by remember { mutableStateOf<Map<String, Any?>?>(null) }
    LaunchedEffect(Unit) { m = runCatching { monthlyReview(vm) }.getOrNull() }
    val r = m ?: return
    val hi = (r["highlights"] as? List<String>).orEmpty().take(3)
    fun num(map: Any?, vararg path: String): Any = path.fold(map) { acc, k -> (acc as? Map<String, Any?>)?.get(k) } ?: 0
    BentoCard("📈", "Your review · ${r["from"]} – ${r["to"]}", action = "Open", accent = Accent.STUDY, onClick = { vm.go(AppViewModel.Route.OVERVIEW) }) {
        if (hi.isEmpty()) Text("Nothing to review yet this month.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        hi.forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
        Text("${num(r, "learning", "this", "active_days")} study days · ${num(r, "learning", "this", "lessons")} lessons · " +
            "${num(r, "focus", "this", "minutes")} focus minutes · ${num(r, "goals", "done_recent")} goals completed",
            style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
    }
}

/** 5.2 Continue working: where you left off (last chat, project, unfinished AI task, study plan), from records on this phone. */
@Composable
private fun ContinueCard(vm: AppViewModel) {
        if (vm.companion.continueEnabled.value && vm.companion.continueItems.isNotEmpty()) BentoCard("🕘", "Continue working", accent = Accent.STUDY) {
            vm.companion.continueItems.toList().forEach { c ->
                Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(RoundedCornerShape(Dimens.fieldRadius)).clickable(onClickLabel = "Continue ${c.title}") { vm.companion.openContinue(c) }
                    .padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(c.kind.glyph, Modifier.padding(end = 10.dp).clearAndSetSemantics { })
                    Column(Modifier.weight(1f)) {
                        Text(c.title, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(c.detail, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    }
                    Icon(painterResource(R.drawable.ic_chevron_right), null, tint = LocalExtra.current.muted, modifier = Modifier.size(18.dp))
                }
            }
        }
}

/** 5.1 Proactive Companion: from your own records only; dismiss each, or turn off in Settings. */
@Composable
private fun SuggestionsCard(vm: AppViewModel) {
        if (vm.companion.enabled.value && vm.companion.items.isNotEmpty()) BentoCard("💡", "Suggestions", accent = Accent.CHAT) {
            vm.companion.items.toList().forEach { s ->
                Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f).clip(RoundedCornerShape(Dimens.fieldRadius)).clickable { vm.companion.open(s) }.padding(vertical = 4.dp)) {
                        Text(s.title, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(s.reason, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    }
                    TextButton({ vm.companion.open(s) }) { Text(s.action) }
                    TextButton({ vm.companion.dismiss(s) }, Modifier.semantics { contentDescription = "Dismiss suggestion: ${s.title}" }) { Text("✕") }
                }
            }
        }
}

@Composable
private fun SpacesGrid(vm: AppViewModel, data: HomeData) {
        // 8.2 (owner-approved audit): one grid of spaces replaces the cards that repeated each other (Active projects, Learning,
        // Knowledge, AI Task Runner, Recent chats, Quiz score, Saved prompts, Drive). Each page is still one tap away here,
        // in More and in the launcher; Continue working keeps "where you left off".
        SectionTitle("Your spaces")
        val last = data.recent.firstOrNull()
        val p = vm.progress.value
        val pending = vm.knowledge.updates.count { it.status == ai.abhify.android.memory.KnowledgeUpdates.Status.PENDING }
        val tiles = listOf(
            Triple(Accent.CHAT, "💬", "Chat") to (last?.title ?: "Start a conversation") to { if (last != null) { vm.loadConversation(last.id) }; vm.tab.value = AppViewModel.Tab.CHAT },
            Triple(Accent.STUDY, "🎓", "Study") to (listOfNotNull(when { data.dueCards > 0 -> "${data.dueCards} cards due"; data.decks > 0 -> "All cards reviewed"; else -> null },
                if (p.answered > 0) "quiz ${p.correct}/${p.answered}" else null).joinToString(" · ").ifEmpty { "Tutor, plans, cards, quizzes" }) to { vm.tab.value = AppViewModel.Tab.STUDY },
            Triple(Accent.DOCS, "📚", "Documents") to (if (vm.studio.docs.isEmpty()) "Add a PDF, Word file or photo" else "${vm.studio.docs.size} in your library") to { vm.tab.value = AppViewModel.Tab.DOCS },
            Triple(Accent.KNOWLEDGE, "🔖", "Knowledge") to (if (pending > 0) "$pending correction(s) to review" else if (vm.life.vault.isEmpty()) "Save answers and notes here" else "${vm.life.vault.size} saved item" + (if (vm.life.vault.size == 1) "" else "s")) to { vm.tab.value = AppViewModel.Tab.KNOWLEDGE },
            Triple(Accent.MEMORY, "🧠", "Memory") to (if (!vm.memoriesEnabled.value) "Memory is off" else if (vm.memories.isEmpty()) "Nothing remembered yet" else "${vm.memories.size} memor" + (if (vm.memories.size == 1) "y" else "ies")) to { vm.go(AppViewModel.Route.MEMORIES) },
            Triple(Accent.KNOWLEDGE, "🗂", "Projects") to (data.projects.firstOrNull()?.let { (w, line) -> "${w.name}: $line" } ?: "Instructions, files and chats per project") to { vm.projects.openList() },
            Triple(Accent.CHAT, "✅", "AI tasks") to (vm.tasks.tasks.firstOrNull()?.let { "Last: ${it.title} · ${it.status.name.lowercase()}" } ?: "Summaries, study plans and quizzes in steps") to { vm.go(AppViewModel.Route.TASKS) },
            Triple(Accent.CAREER, "💼", "Career") to (if (vm.life.apps.isEmpty()) "Resumes, jobs, interview practice" else "${vm.life.apps.size} application" + (if (vm.life.apps.size == 1) "" else "s") + " tracked") to { vm.tab.value = AppViewModel.Tab.CAREER },
        )
        tiles.chunked(2).forEach { row ->
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(Dimens.gap)) {
                row.forEach { (head, go) -> val (meta, sub) = head; val (accent, glyph, title) = meta
                    FeatureTile(accent, glyph, title, if (data.loaded) sub else "Loading…", Modifier.weight(1f).fillMaxHeight(), onClick = go) }   // 6.1: no fake "empty" on first load
            }
        }
}

@Composable
private fun NewsHomeCard(vm: AppViewModel, data: HomeData) {
        // 5.3 command center: the last saved news (a real record with its own time; Home never fetches)
        if (data.news.isNotEmpty()) BentoCard("📰", "News · saved ${ago(data.newsAt)}", action = "Open", accent = Accent.DOCS, onClick = { vm.tab.value = AppViewModel.Tab.NEWS }) {
            data.news.forEach { a ->
                Text("• ${a.title}", style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(a.publisher + (if (a.publishedAt > 0) " · published ${ago(a.publishedAt)}" else ""), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            }
        }
}

@Composable
private fun PhoneAiCard(vm: AppViewModel, onModels: () -> Unit) {
        // AI Task Runner entry (8.2: the "AI tasks" tile above)
        // the phone's AI (the hero's model chip opens the same sheet; this card adds its state)
        val m = vm.activeModel()
        val e = vm.engine.value
        AccentCard(Accent.SYSTEM, Modifier.fillMaxWidth(), onClick = onModels) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                AiOrb(if (m == null) OrbState.ERROR else orbStateOf(vm), 36, label = if (m == null) "No AI model yet" else orbStatusOf(vm)); Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text("Phone AI · " + (m?.name ?: "Not installed"), style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(when { m == null -> "Download one in Model Hub"; e is AppViewModel.Engine.Ready -> "Ready · offline"; e is AppViewModel.Engine.Loading -> "Loading…"
                        e is AppViewModel.Engine.Error -> "Could not start"; else -> "Starts on first question" }, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
                }
            }
        }
}

/** 9.6 dev.3: data for the new Home cards (on the IO thread; each part fails on its own to "nothing to show"). */
private suspend fun homeExtras(vm: AppViewModel, h: HomeData, plans: List<ai.abhify.android.learn.StudyInsights.PlanStat>): HomeData {
    val now = System.currentTimeMillis()
    val week = runCatching { val inp = hubInputs(vm)
        @Suppress("UNCHECKED_CAST") HomeLayout.weekAgenda(inp["events"] as List<Map<String, Any?>>, inp["now"] as Long, inp["offset_min"] as Int) }.getOrDefault(emptyList())
    val p = vm.progress.value
    // 9.8 dev.1 fix: Study courses were missing from this card (courses and lessons were never passed); their reviews due
    // are now counted with the decks' (one Due today count, D3)
    val study = runCatching { ai.abhify.android.learn.StudyAndroid.service(vm.getApplication<android.app.Application>(), ai.abhify.android.learn.StudyAndroid.NO_AI).snapshot() }.getOrNull()
    val learning = runCatching { HomeLayout.learningLine(h.dueCards + (study?.let { it.cardsDue + it.questionsDue } ?: 0), h.decks,
        plans.map { HomeLayout.Plan(it.topic, it.done, it.total, it.lastActivity) }, p.correct, p.answered, study?.courses ?: 0, study?.lessonsDone ?: 0) }.getOrNull()
    val changes = runCatching {
        val c = mutableListOf<HomeLayout.Change>()
        vm.g.db.memoryItems().forEach { m -> c += HomeLayout.Change(HomeLayout.Kind.MEMORY, (if (m.updatedAt - m.createdAt > 60_000) "Updated: " else "Remembered: ") + m.content.take(60), m.updatedAt) }
        vm.g.db.allDocs().forEach { d -> c += HomeLayout.Change(HomeLayout.Kind.DOCUMENT, (if (d.updatedAt - d.createdAt > 60_000) "Updated: " else "Added: ") + d.name, d.updatedAt) }
        h.projects.forEach { (w, line) -> val at = vm.projects.meta(w.id).status.updatedAt; if (at > 0) c += HomeLayout.Change(HomeLayout.Kind.PROJECT, "${w.name}: $line", at) }
        plans.forEach { pl -> if (pl.lastActivity > 0) c += HomeLayout.Change(HomeLayout.Kind.STUDY, "Studied ${pl.topic} (${pl.done}/${pl.total})", pl.lastActivity) }
        HomeLayout.recent(c, now)
    }.getOrDefault(emptyList())
    return h.copy(week = week, learning = learning, changes = changes)
}

/** 9.6 dev.3: the coming week from the app's own events (never the phone's calendar). Hidden when the week is empty. */
@Composable
private fun WeekAgendaCard(vm: AppViewModel, week: List<ai.abhify.android.hub.HomeLayout.Day>) {
    if (week.isEmpty()) return
    BentoCard("🗓", "Next 7 days", action = "Calendar", accent = Accent.DOCS, onClick = { vm.go(AppViewModel.Route.CALENDAR) }) {
        week.take(5).forEach { d ->
            Text(d.label, style = MaterialTheme.typography.labelLarge)
            d.items.take(3).forEach { it2 ->
                Text("• " + (if (it2.allDay) "All day" else it2.start.orEmpty()) + " · " + it2.title, style = MaterialTheme.typography.bodySmall,
                    color = LocalExtra.current.muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (d.items.size > 3) Text("  +${d.items.size - 3} more", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
        }
    }
}

/** 9.6 dev.3: one line of learning progress from Study (plans, cards, quiz). */
@Composable
private fun LearningLineCard(vm: AppViewModel, line: String) {
    BentoCard("📈", "Learning progress", action = "Study", accent = Accent.STUDY, onClick = { vm.tab.value = AppViewModel.Tab.STUDY }) {
        Text(line, style = MaterialTheme.typography.bodyMedium)
    }
}

/** 9.6 dev.3: what changed on this phone in the last 7 days. Hidden when nothing did. */
@Composable
private fun RecentChangesCard(vm: AppViewModel, changes: List<ai.abhify.android.hub.HomeLayout.Change>) {
    if (changes.isEmpty()) return
    BentoCard("🕘", "Recently changed", accent = Accent.MEMORY) {
        changes.forEach { c ->
            Text(c.kind.glyph + " " + c.text, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(ago(c.at), style = MaterialTheme.typography.labelSmall, color = LocalExtra.current.muted)
        }
    }
}

/** The deep aurora behind the hero: violet → indigo → azure (white text >= 6:1 everywhere on it). */

/** Hero: the orb (real state), greeting, the Ask box (sends a new chat) and the model chip. */
@Composable
private fun HeroCard(vm: AppViewModel, onModels: () -> Unit) {
    var q by remember { mutableStateOf("") }
    fun go() { val t = q.trim(); if (t.isEmpty() || vm.generating.value) return; vm.newChat(); vm.send(t); q = ""; vm.tab.value = AppViewModel.Tab.CHAT }
    val hour = remember { java.time.LocalTime.now().hour }
    val hello = when (hour) { in 5..11 -> "Good morning"; in 12..16 -> "Good afternoon"; else -> "Good evening" }
    val state = orbStateOf(vm)
    val x = LocalExtra.current
    // 8.10: once you have chatted, Home uses a compact hero so Today and Top 3 are visible sooner (first-time users keep the big one)
    val compact = remember { vm.g.prefs.getBoolean("has_chatted", false) }
    // 8.1.1 (owner-approved, from the Synapse 2.0 preview): a calm, centred hero on glass instead of a solid blue card:
    // the halo orb, the greeting, one Ask box, quick chips and the model chip. Same actions as before, plus three shortcuts.
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(28.dp)).background(x.glass).border(1.dp, x.line, RoundedCornerShape(28.dp))
        .drawBehind {                                                            // two soft logo lights inside the hero (static)
            drawCircle(Brush.radialGradient(listOf(Brand.Synapse.copy(alpha = if (x.dark) 0.22f else 0.10f), Color.Transparent), center = androidx.compose.ui.geometry.Offset(size.width * 0.5f, 0f), radius = size.width * 0.6f))
            drawCircle(Brush.radialGradient(listOf(Brand.Cyan.copy(alpha = if (x.dark) 0.10f else 0.06f), Color.Transparent), center = androidx.compose.ui.geometry.Offset(size.width, size.height), radius = size.width * 0.5f))
        }.padding(horizontal = 16.dp, vertical = if (compact) 14.dp else 20.dp), verticalArrangement = Arrangement.spacedBy(if (compact) 12.dp else 14.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        val greeting = if (vm.g.userName.isNotBlank()) "$hello, ${vm.g.userName}" else hello
        // 9.2 dev.8: "Ready" only when something can answer; with no phone model (and nothing online to answer) it says so.
        // 9.2 dev.9 (R1): the same words are the orb's spoken label (TalkBack said "Ready" with no model), incl. downloading/starting/failed
        val setupState by vm.g.setup.state.collectAsStateWithLifecycle()
        val status = orbStatusOf(vm, state, downloading = setupState is ai.abhify.android.SetupController.State.Downloading ||
            setupState is ai.abhify.android.SetupController.State.Verifying || setupState is ai.abhify.android.SetupController.State.SelfTesting)
        val dateLine = remember { java.time.LocalDate.now().format(java.time.format.DateTimeFormatter.ofPattern("EEEE, d MMMM")) } + " · " + status
        if (compact) Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {   // 8.10: returning users: the orb beside the greeting
            AiOrb(state, 52, label = status); Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(greeting, style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onBackground, modifier = Modifier.semantics { heading() })
                Text(dateLine, style = MaterialTheme.typography.bodySmall, color = x.muted)
            }
        } else {
        AiOrb(state, 88, label = status)
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(greeting, style = MaterialTheme.typography.headlineSmall,
                color = MaterialTheme.colorScheme.onBackground, textAlign = androidx.compose.ui.text.style.TextAlign.Center, modifier = Modifier.semantics { heading() })
            Text(dateLine, style = MaterialTheme.typography.bodyMedium, color = x.muted, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
        }
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(Dimens.composerRadius)).background(MaterialTheme.colorScheme.surface)
            .border(1.dp, x.line, RoundedCornerShape(Dimens.composerRadius)).padding(start = 4.dp, end = 6.dp),
            verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(q, { q = it }, Modifier.weight(1f), placeholder = { Text("Ask ${vm.assistantName.value} anything…", color = x.muted) },
                maxLines = 4, textStyle = MaterialTheme.typography.bodyLarge.copy(color = MaterialTheme.colorScheme.onSurface),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send), keyboardActions = KeyboardActions(onSend = { go() }),
                colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Color.Transparent, unfocusedBorderColor = Color.Transparent, cursorColor = MaterialTheme.colorScheme.primary,
                    focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent))
            val can = q.isNotBlank() && !vm.generating.value
            Box(Modifier.size(44.dp).clip(CircleShape).background(if (can) Brand.Accent else androidx.compose.ui.graphics.SolidColor(x.line), CircleShape)
                .clickable(enabled = can, onClickLabel = "Send", onClick = ::go).semantics { contentDescription = "Send"; role = Role.Button }, contentAlignment = Alignment.Center) {
                Icon(painterResource(R.drawable.ic_send), null, tint = if (can) Color.White else x.muted, modifier = Modifier.size(20.dp))
            }
        }
        // quick chips: each opens what already exists (a new chat with the request, Focus, Study)
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally)) {
            HeroChip("Summarise my day") { vm.newChat(); vm.send("Summarise my day: my agenda, focus, goals and habits for today."); vm.tab.value = AppViewModel.Tab.CHAT }
            HeroChip("Start a focus") { vm.go(AppViewModel.Route.FOCUS) }
            HeroChip("Quiz me") { vm.tab.value = AppViewModel.Tab.STUDY }
        }
        ModelChip(vm, onOpen = onModels)
    }
}

/** A quiet pill on the Home hero (one line, 40 dp tall). */
@Composable
private fun HeroChip(label: String, onClick: () -> Unit) {
    val x = LocalExtra.current
    Box(Modifier.heightIn(min = 40.dp).clip(RoundedCornerShape(50)).border(1.dp, x.line, RoundedCornerShape(50)).clickable(onClickLabel = label, onClick = onClick)
        .semantics { role = Role.Button }.padding(horizontal = 14.dp), contentAlignment = Alignment.Center) {
        Text(label, style = MaterialTheme.typography.labelLarge, maxLines = 1, softWrap = false, color = MaterialTheme.colorScheme.onSurface)
    }
}

/** One bento tile: icon + label header, then content. */
@Composable
fun BentoCard(glyph: String, label: String, modifier: Modifier = Modifier, action: String? = null, accent: Accent = Accent.CHAT, onClick: (() -> Unit)? = null,
              content: @Composable ColumnScope.() -> Unit) {
    AccentCard(accent, modifier, onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            AccentIcon(accent, glyph, 32)
            Spacer(Modifier.width(Dimens.small))
            Text(label, style = MaterialTheme.typography.labelLarge, color = LocalExtra.current.muted, modifier = Modifier.weight(1f).semantics { heading() })
            action?.let { Text(it, style = MaterialTheme.typography.labelMedium, color = accent.text) }
        }
        content()
    }
}

/** 8.2: every page that can be pinned to Home as a shortcut (key, glyph, label, action). Default: Search, Discover, History, AI models. */
internal fun homeShortcutChoices(vm: AppViewModel): List<Triple<String, Pair<String, String>, () -> Unit>> = listOf(
    Triple("search", "🔎" to "Search", { vm.go(AppViewModel.Route.SEARCH) }),
    Triple("discover", "🔍" to "Discover", { vm.tab.value = AppViewModel.Tab.STUDY; vm.learnMode.value = 7 }),
    Triple("history", "🕘" to "History", { vm.go(AppViewModel.Route.HISTORY) }),
    Triple("models", "📦" to "Model Hub", { vm.go(AppViewModel.Route.MODELS) }),
    Triple("focus", "⏱" to "Focus", { vm.go(AppViewModel.Route.FOCUS) }),
    Triple("calendar", "🗓" to "Calendar", { vm.go(AppViewModel.Route.CALENDAR) }),
    Triple("goals", "✅" to "Goals & habits", { vm.go(AppViewModel.Route.GOALS) }),
    Triple("overview", "📊" to "Abhi overview", { vm.go(AppViewModel.Route.OVERVIEW) }),
    Triple("research", "🔎" to "Research", { vm.go(AppViewModel.Route.RESEARCH) }),
    Triple("skills", "📈" to "My skills", { vm.go(AppViewModel.Route.SKILLS) }),
    Triple("actions", "✨" to "Abhi actions", { vm.go(AppViewModel.Route.ACTIONS) }),
    Triple("prompts", "📋" to "Saved prompts", { vm.tab.value = AppViewModel.Tab.CHAT }),
    Triple("drive", "☁" to "Google Drive", { vm.go(AppViewModel.Route.DRIVE) }),
    Triple("privacy", "🔒" to "Privacy", { vm.go(AppViewModel.Route.PRIVACY) }),
)
internal const val DEFAULT_HOME_SHORTCUTS = "search,discover,history,models"

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun HomeShortcuts(vm: AppViewModel) {
    val choices = remember(vm) { homeShortcutChoices(vm) }
    var keys by remember { mutableStateOf(vm.g.prefs.getString("home_shortcuts", DEFAULT_HOME_SHORTCUTS)!!.split(',').filter { k -> choices.any { it.first == k } }) }
    var editing by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        SectionTitle("Shortcuts"); Spacer(Modifier.weight(1f))
        TextButton({ editing = true }) { Text("Edit") }
    }
    choices.filter { it.first in keys }.sortedBy { keys.indexOf(it.first) }.chunked(4).forEach { row ->
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Dimens.small)) {
            row.forEach { (_, gl, go) -> Shortcut(gl.first, gl.second, Modifier.weight(1f), go) }
            repeat(4 - row.size) { Spacer(Modifier.weight(1f)) }
        }
    }
    if (editing) androidx.compose.material3.AlertDialog(onDismissRequest = { editing = false },
        title = { Text("Shortcuts on Home") },
        text = { Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) {
            Text("Pin the pages you use most. Everything stays in More and the launcher.", style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
            choices.forEach { (k, gl, _) -> Row(Modifier.fillMaxWidth().heightIn(min = 44.dp).clickable { keys = if (k in keys) keys - k else keys + k }, verticalAlignment = Alignment.CenterVertically) {
                androidx.compose.material3.Checkbox(k in keys, { on -> keys = if (on) keys + k else keys - k }); Text("${gl.first} ${gl.second}") } }
        } },
        confirmButton = { TextButton({ if (keys.isEmpty()) keys = DEFAULT_HOME_SHORTCUTS.split(','); vm.g.prefs.edit().putString("home_shortcuts", keys.joinToString(",")).apply(); editing = false }) { Text("Done") } },
        dismissButton = { TextButton({ keys = DEFAULT_HOME_SHORTCUTS.split(','); vm.g.prefs.edit().putString("home_shortcuts", DEFAULT_HOME_SHORTCUTS).apply(); editing = false }) { Text("Reset") } })
}

/** 8.2 first-run tour: three short cards, shown once on Home (after setup), never again after Skip or Done. */
@Composable
internal fun HomeTour(vm: AppViewModel) {
    var step by remember { mutableIntStateOf(if (vm.g.prefs.getBoolean("tour_v1_done", false)) -1 else 0) }
    if (step < 0) return
    val cards = listOf(
        "The orb is Abhi" to "It shows what Abhi is doing: calm when ready, faster while thinking, green while listening. Tap 🗣 Talk in the chat to speak.",
        "Today with Abhi" to "Your agenda, focus time, goals and habits for today sit on Home. Tap Edit next to Shortcuts to pin the pages you use most.",
        "Choose your AI" to "The model chip shows which AI answers. Tap it, or just type \"change the model\", to pick another one.")
    fun done() { vm.g.prefs.edit().putBoolean("tour_v1_done", true).apply(); step = -1 }
    val (t, d) = cards[step]
    androidx.compose.material3.AlertDialog(onDismissRequest = ::done,
        title = { Column { Text("${step + 1} of ${cards.size}", style = MaterialTheme.typography.labelMedium, color = LocalExtra.current.muted); Text(t) } },
        text = { DialogText(d) },
        confirmButton = { TextButton({ if (step == cards.size - 1) done() else step++ }) { Text(if (step == cards.size - 1) "Done" else "Next") } },
        dismissButton = { TextButton(::done) { Text("Skip") } })
}

@Composable
private fun Shortcut(glyph: String, label: String, modifier: Modifier, onClick: () -> Unit) {
    Column(modifier.clip(RoundedCornerShape(Brand.Radius)).background(LocalExtra.current.glass).border(1.dp, LocalExtra.current.line, RoundedCornerShape(Brand.Radius))
        .clickable(onClickLabel = label, onClick = onClick).padding(vertical = 14.dp), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(6.dp)) {
        GlyphIcon(glyph, 24, MaterialTheme.colorScheme.tertiary)
        Text(label, style = MaterialTheme.typography.labelMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** "just now", "5 min ago", "3 h ago", "2 days ago", else the date. */
fun ago(t: Long, now: Long = System.currentTimeMillis()): String {
    val m = (now - t) / 60_000
    return when {
        m < 1 -> "just now"
        m < 60 -> "$m min ago"
        m < 24 * 60 -> "${m / 60} h ago"
        m < 7 * 24 * 60 -> "${m / (24 * 60)} days ago".replace("1 days", "1 day")
        else -> java.text.SimpleDateFormat("d MMM", java.util.Locale.getDefault()).format(java.util.Date(t))
    }
}
