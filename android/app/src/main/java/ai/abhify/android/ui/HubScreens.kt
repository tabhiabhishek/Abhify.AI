package ai.abhify.android.ui

import ai.abhify.android.chat.memoryItems
import ai.abhify.android.chat.tasks
import ai.abhify.android.chat.workspaces
import ai.abhify.android.hub.HubCore
import ai.abhify.android.intel.Briefing
import ai.abhify.android.learn.StudyAndroid
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.height
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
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
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/* 7.5 on this phone: "Today with Abhi" on Home (today's agenda, focus minutes, nearest goals, today's habits), Goals & habits
   (goals with milestones and read-only links, habits with check-ins and streaks) and the extra briefing sections. Files on
   this phone only; nothing is synced or sent. Rules in hub/HubCore.kt (shared with Windows and the Web app). */

private val WEEKDAYS = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
private val GOAL_MEMORY_CATEGORIES = setOf("Learning goals", "Career goals")
@Composable private fun HubMuted(t: String) = Text(t, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)

/** 8.12 (owner): Today as tiles: an icon in its accent colour, the label, the value, an optional progress bar and one action.
 *  The whole tile is one button (the action), at least 96 dp tall, two tiles per row. */
@Composable private fun HubTile(glyph: String, label: String, value: String, accent: Accent, action: String?, modifier: Modifier = Modifier,
                                progress: Float? = null, onClick: () -> Unit) {
    val x = LocalExtra.current
    val c = accent.text
    androidx.compose.foundation.layout.Box(modifier.pressable(onClickLabel = action ?: label, onClick = onClick).heightIn(min = 96.dp)
        .clip(androidx.compose.foundation.shape.RoundedCornerShape(18.dp))
        .background(Brush.linearGradient(listOf(c.copy(alpha = if (x.dark) 0.16f else 0.10f), c.copy(alpha = 0.03f))))
        .border(1.dp, c.copy(alpha = 0.28f), androidx.compose.foundation.shape.RoundedCornerShape(18.dp))
        .padding(12.dp)
        .semantics(mergeDescendants = true) { }) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                androidx.compose.foundation.layout.Box(Modifier.size(30.dp).clip(androidx.compose.foundation.shape.CircleShape).background(c.copy(alpha = 0.22f)),
                    contentAlignment = Alignment.Center) { Text(glyph, style = MaterialTheme.typography.bodyMedium) }
                Text(label, style = MaterialTheme.typography.labelLarge, color = c, modifier = Modifier.padding(start = 8.dp).weight(1f), maxLines = 1)
            }
            Text(value, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
            progress?.let { LinearProgressIndicator(progress = { it.coerceIn(0f, 1f) }, color = c, trackColor = c.copy(alpha = 0.15f),
                modifier = Modifier.fillMaxWidth().height(5.dp).clip(androidx.compose.foundation.shape.RoundedCornerShape(3.dp))) }
            action?.let { Text("$it ›", style = MaterialTheme.typography.labelMedium, color = c) }
        }
    }
}

/** 8.1.1: one compact Today line: the section label, an optional status and an optional action (44 dp tall). */
@Composable private fun HubLine(label: String, status: String?, action: Pair<String, () -> Unit>?) =
    Row(Modifier.fillMaxWidth().heightIn(min = 40.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = MaterialTheme.typography.labelLarge, modifier = Modifier.widthIn(min = 64.dp))
        Text(status ?: "", style = MaterialTheme.typography.bodyMedium, color = LocalExtra.current.muted, maxLines = 1,
            overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis, modifier = Modifier.weight(1f).padding(start = 8.dp))
        action?.let { (t, f) -> TextButton(f, contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 8.dp)) { Text(t) } }
    }

private fun offsetMin() = java.util.TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60_000

/** The Hub's inputs from the stores on this phone (read on a background thread). Memories only with their permission. */
suspend fun hubInputs(vm: AppViewModel): Map<String, Any?> = withContext(Dispatchers.IO) {
    val now = System.currentTimeMillis(); val off = offsetMin()
    val f = runCatching { vm.productivity.focus() }.getOrNull()
    val st = f?.let { ai.abhify.android.productivity.FocusCore.stats(it.history, now, off) }
    val study = runCatching { StudyAndroid.service(vm.getApplication(), StudyAndroid.NO_AI).hubCourses() }.getOrDefault(emptyList())
    val memories = if (vm.g.consent.allows("assistant.memories.local"))
        runCatching { vm.g.db.memoryItems().filter { !it.expired() && it.category in GOAL_MEMORY_CATEGORIES }.map { mapOf("text" to it.content) } }.getOrDefault(emptyList()) else null
    mapOf("now" to now, "offset_min" to off, "events" to runCatching { vm.productivity.events() }.getOrDefault(emptyList()),
        "focus" to st?.let { mapOf("today_minutes" to it.todayMinutes, "today_sessions" to it.todaySessions, "week_minutes" to it.weekMinutes, "week_sessions" to it.weekSessions, "week" to it.week) },
        "goals" to runCatching { vm.personalHub.goals() }.getOrDefault(emptyList()), "habits" to runCatching { vm.personalHub.habits() }.getOrDefault(emptyList()),
        "study" to study.map { mapOf("title" to it.title, "done" to it.done, "total" to it.total, "streak" to it.streak) }, "memories" to memories)
}

/** Appends the 7.5 sections to an existing briefing (its own sections are kept, in order); skipped items stay hidden. */
fun withHubSections(b: Briefing.Brief, inputs: Map<String, Any?>, skipped: Set<String>): Briefing.Brief =
    b.copy(sections = b.sections + HubCore.sections(inputs).map { s ->
        Briefing.Section(s.title, s.items.map { Briefing.Item("hub:${s.id}:${it.text.hashCode()}", it.text, it.source) }.filter { it.key !in skipped }) })

@OptIn(ExperimentalLayoutApi::class)
private val CHECKIN = listOf("😊 Good" to "I'm feeling good today 😊", "😐 Okay" to "I'm feeling okay today.", "😔 A bit low" to "I'm feeling a bit low today.")   // 8.9

@Composable
fun TodayWithAbhiCard(vm: AppViewModel) {
    var version by remember { mutableIntStateOf(0) }
    var inputs by remember { mutableStateOf<Map<String, Any?>?>(null) }
    LaunchedEffect(version) { inputs = runCatching { hubInputs(vm) }.getOrNull() }
    val inp = inputs ?: run { SkeletonCard(4); return }                    // 8.12: a placeholder while it loads
    val now = inp["now"] as Long; val off = inp["offset_min"] as Int; val t = HubCore.today(now, off); val tIso = HubCore.isoOf(t)
    @Suppress("UNCHECKED_CAST") val events = inp["events"] as List<Map<String, Any?>>
    @Suppress("UNCHECKED_CAST") val goals = (inp["goals"] as List<Map<String, Any?>>).filter { (it["status"] ?: "active") == "active" }
        .sortedWith(compareBy({ (it["target_date"] as? String)?.takeIf { d -> d.isNotEmpty() } ?: "9999-12-31" }, { (it["title"] as String).lowercase() }))
    @Suppress("UNCHECKED_CAST") val habits = (inp["habits"] as List<Map<String, Any?>>).filter { it["archived"] != true }.map { it to HubCore.habitStats(it, t) }
    @Suppress("UNCHECKED_CAST") val focus = inp["focus"] as Map<String, Any?>?
    val agenda = remember(inp) { HubCore.agenda(events, now, off) }
    // 8.3: today's top 3 priorities (this phone only; a new day starts empty)
    var prio by remember(version) { mutableStateOf(loadPriorities(vm, tIso)) }
    var editingPrio by remember { mutableStateOf(false) }
    if (editingPrio) PrioritiesDialog(prio, onDismiss = { editingPrio = false }) { items -> savePriorities(vm, tIso, items); prio = loadPriorities(vm, tIso); editingPrio = false }
    // 8.1.1 (owner-approved): the same four sections in a compact layout: one line each (label, what's there, one action)
    // 8.9 companion check-in: once a day, "how are you feeling?"; a tap starts a chat (Abhi answers as your companion)
    var checkinDay by remember { mutableStateOf(vm.g.prefs.getString("checkin_day", "") ?: "") }
    BentoCard("✨", "Today with Abhi", action = "Goals & habits", accent = Accent.STUDY, onClick = { vm.go(AppViewModel.Route.GOALS) }) {
        if (checkinDay != tIso) {
            val hr = java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY)
            val hello = if (hr < 12) "Good morning" else if (hr < 17) "Good afternoon" else "Good evening"
            Text("$hello${vm.g.userName.takeIf { it.isNotBlank() }?.let { ", $it" } ?: ""}. How are you feeling today?", style = MaterialTheme.typography.bodyMedium)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                fun answer(said: String?) { vm.g.prefs.edit().putString("checkin_day", tIso).apply(); checkinDay = tIso
                    said?.let { vm.tab.value = AppViewModel.Tab.CHAT; vm.send(it) } }
                CHECKIN.forEach { (label, said) -> androidx.compose.material3.AssistChip({ answer(said) }, { Text(label) }) }
                androidx.compose.material3.TextButton({ answer(null) }) { Text("Not now") }
            }
        }
        // 8.12 (owner): tiles instead of lines; the details (your top 3, the next events, goals, habits to tick) stay below
        val wk = (focus?.get("week_minutes") as? Int) ?: 0
        val due = habits.filter { it.second.dueToday || it.second.doneToday }
        val doneP = prio.count { it["done"] == true }
        val avgGoal = if (goals.isEmpty()) null else goals.map { HubCore.goalProgress(it) }.average().toFloat() / 100f
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                HubTile("🎯", "Top 3", if (prio.isEmpty()) "What matters most today?" else "$doneP of ${prio.size} done", Accent.CHAT,
                    if (prio.isEmpty()) "Set" else "Edit", Modifier.weight(1f), progress = if (prio.isEmpty()) null else doneP / prio.size.toFloat()) { editingPrio = true }
                HubTile("📅", "Agenda", if (agenda.isEmpty()) "No events today" else agenda.first().let { (if (it.allDay) "All day" else it.start) + " · " + it.title },
                    Accent.DOCS, if (agenda.isEmpty()) "Import" else "Calendar", Modifier.weight(1f)) { vm.go(AppViewModel.Route.CALENDAR) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                HubTile("⏱", "Focus", if (wk == 0) "None this week" else "${focus?.get("today_minutes")} min today", Accent.STUDY,
                    if (wk == 0) "Start" else "Focus", Modifier.weight(1f), progress = if (wk == 0) null else (wk / 300f)) { vm.go(AppViewModel.Route.FOCUS) }
                HubTile("🏁", "Goals", if (goals.isEmpty()) "None yet" else "${goals.size} active", Accent.CAREER,
                    if (goals.isEmpty()) "Add" else "Open", Modifier.weight(1f), progress = avgGoal) { vm.go(AppViewModel.Route.GOALS) }
            }
            HubTile("🔁", "Habits", if (habits.isEmpty()) "None yet" else if (due.isEmpty()) "Nothing due today" else "${due.count { it.second.doneToday }} of ${due.size} done today",
                Accent.MEMORY, if (habits.isEmpty()) "Add" else "Habits", Modifier.fillMaxWidth(),
                progress = if (due.isEmpty()) null else due.count { it.second.doneToday } / due.size.toFloat()) { vm.go(AppViewModel.Route.GOALS) }
        }
        if (prio.isNotEmpty()) FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            prio.forEachIndexed { i, p -> FilterChip(p["done"] == true, {
                savePriorities(vm, tIso, prio.mapIndexed { j, q -> if (j == i) q + ("done" to (q["done"] != true)) else q }); prio = loadPriorities(vm, tIso) },
                { Text((if (p["done"] == true) "✓ " else "") + p["text"]) }, modifier = Modifier.semantics { stateDescription = if (p["done"] == true) "done" else "not done" }) }
        }
        agenda.drop(1).take(2).forEach { a -> Text((if (a.allDay) "All day" else a.start + (a.end?.let { "–$it" } ?: "")) + " · " + a.title, style = MaterialTheme.typography.bodyMedium,
            maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis) }
        if (agenda.size > 3) HubMuted("+${agenda.size - 3} more")
        goals.take(3).forEach { g -> val p = HubCore.goalProgress(g); val td = (g["target_date"] as? String)?.takeIf { it.isNotEmpty() }
            Text("${g["title"]} · $p%" + (td?.let { if (it < tIso) " · overdue since $it" else " · due $it" } ?: ""), style = MaterialTheme.typography.bodyMedium)
            LinearProgressIndicator(progress = { p / 100f }, modifier = Modifier.fillMaxWidth().semantics { contentDescription = "${g["title"]} progress"; stateDescription = "$p percent" }) }
        if (goals.size > 3) HubMuted("+${goals.size - 3} more active")
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            due.forEach { (h, s) -> FilterChip(s.doneToday, { runCatching { vm.personalHub.check(h["id"] as String) }; version++ }, { Text((if (s.doneToday) "✓ " else "") + h["title"]) },
                modifier = Modifier.semantics { stateDescription = if (s.doneToday) "done today" else "not done today" }) }
        }
    }
}

// 8.3 priorities storage: one small JSON value in the app's own preferences ({"day": "YYYY-MM-DD", "items": [...]})
private fun loadPriorities(vm: AppViewModel, today: String): List<Map<String, Any?>> = runCatching {
    val o = org.json.JSONObject(vm.g.prefs.getString("priorities_v1", null) ?: return emptyList())
    if (o.optString("day") != today) return emptyList()
    val a = o.getJSONArray("items")
    ai.abhify.android.agent.OsCore.cleanPriorities((0 until a.length()).map { i -> a.getJSONObject(i).let { mapOf("text" to it.optString("text"), "done" to it.optBoolean("done")) } })
}.getOrDefault(emptyList())

private fun savePriorities(vm: AppViewModel, today: String, items: List<Map<String, Any?>>): String? = runCatching {
    val clean = ai.abhify.android.agent.OsCore.cleanPriorities(items)
    val a = org.json.JSONArray(); clean.forEach { a.put(org.json.JSONObject().put("text", it["text"]).put("done", it["done"] == true)) }
    vm.g.prefs.edit().putString("priorities_v1", org.json.JSONObject().put("day", today).put("items", a).toString()).apply(); null
}.exceptionOrNull()?.message

@Composable
private fun PrioritiesDialog(current: List<Map<String, Any?>>, onDismiss: () -> Unit, onSave: (List<Map<String, Any?>>) -> Unit) {
    val fields = remember { List(3) { i -> mutableStateOf((current.getOrNull(i)?.get("text") as? String).orEmpty()) } }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Top 3 today") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            fields.forEachIndexed { i, f -> OutlinedTextField(f.value, { f.value = it.take(120) }, Modifier.fillMaxWidth(), label = { Text("Priority ${i + 1}") }, singleLine = true) }
        } },
        confirmButton = { TextButton({ onSave(fields.map { f -> mapOf("text" to f.value, "done" to (current.firstOrNull { it["text"] == f.value.trim() }?.get("done") == true)) }) }) { Text("Save") } },
        dismissButton = { TextButton(onDismiss) { Text("Cancel") } })
}

private fun scheduleText(s: Map<*, *>?): String = when (s?.get("type")) {
    "weekly" -> { val n = (s["times"] as? Number)?.toInt() ?: 1; "$n time${if (n == 1) "" else "s"} a week" }
    "weekdays" -> (s["days"] as? List<*>).orEmpty().mapNotNull { (it as? Number)?.toInt() }.joinToString(", ") { WEEKDAYS[it] }
    else -> "Every day"
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun GoalsScreen(vm: AppViewModel) {
    val store = vm.personalHub
    var version by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf<String?>(null) }
    var editing by remember { mutableStateOf<Map<String, Any?>?>(null) }          // a goal (empty map = new)
    var addingHabit by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf<Pair<String, Map<String, Any?>>?>(null) }
    var fromMemory by remember { mutableStateOf(false) }
    var reminding by remember { mutableStateOf<Map<String, Any?>?>(null) }      // 8.0: the habit whose reminder time is being set
    fun run(f: () -> Unit) { error = null; runCatching(f).onFailure { error = it.message }; version++ }
    fun reschedule() = runCatching { ai.abhify.android.hub.HabitReminders.schedule(vm.getApplication()) }
    val goals = remember(version) { runCatching { store.goals() }.getOrDefault(emptyList()) }
    val habits = remember(version) { runCatching { store.habits() }.getOrDefault(emptyList()) }
    val t = store.todayDay()
    val todos = remember { runCatching { vm.g.db.workspaces().flatMap { w -> vm.g.db.tasks(w.id).filter { !it.done }.take(5).map { mapOf("kind" to "project_todo", "ref" to it.id.toString(), "label" to "${w.name}: ${it.title}".take(160)) } }.take(15) }.getOrDefault(emptyList()) }
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle("Goals & habits", { vm.back() })
        PageBody {
            HubMuted("Progress comes from your milestones and check-ins only. Goals and habits stay on this phone; nothing is synced.")
            error?.let { InfoNote(it) }
            SettingsGroup("Goals") {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) { Button({ editing = emptyMap() }) { Text("Add a goal") }; OutlinedButton({ fromMemory = true }) { Text("From a memory…") } }
                val active = goals.filter { it["status"] == "active" }
                if (active.isEmpty()) HubMuted("No active goals. Add one, with milestones if you like; progress is counted from them.")
                (active + goals.filter { it["status"] != "active" }).forEach { g -> Glass {
                    val p = HubCore.goalProgress(g); val ms = (g["milestones"] as? List<*>).orEmpty().filterIsInstance<Map<String, Any?>>()
                    Text(g["title"] as String, style = MaterialTheme.typography.titleSmall)
                    (g["why"] as? String)?.takeIf { it.isNotBlank() }?.let { HubMuted(it) }
                    HubMuted("$p% · " + (if (ms.isEmpty()) "set by hand" else "${ms.count { it["done"] == true }} of ${ms.size} milestones") +
                        ((g["target_date"] as? String)?.takeIf { it.isNotEmpty() }?.let { " · target $it" } ?: "") + " · ${g["status"]}")
                    LinearProgressIndicator(progress = { p / 100f }, modifier = Modifier.fillMaxWidth().semantics { contentDescription = "${g["title"]} progress"; stateDescription = "$p percent" })
                    ms.forEach { m -> Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(m["done"] == true, { on -> run { store.saveGoal(mapOf("milestones" to ms.map { if (it["id"] == m["id"]) it + ("done" to on) else it }), g["id"] as String) } })
                        Text(m["title"] as String, style = MaterialTheme.typography.bodyMedium) } }
                    (g["links"] as? List<*>).orEmpty().filterIsInstance<Map<*, *>>().takeIf { it.isNotEmpty() }?.let { ls -> HubMuted("Linked (read-only): " + ls.joinToString(" · ") { (it["label"] as? String).orEmpty() }) }
                    FlowRow {
                        TextButton({ editing = g }) { Text("Edit") }
                        if (g["status"] == "active") { TextButton({ run { store.saveGoal(mapOf("status" to "done"), g["id"] as String) } }) { Text("Mark done") }
                            TextButton({ run { store.saveGoal(mapOf("status" to "archived"), g["id"] as String) } }) { Text("Archive") } }
                        else TextButton({ run { store.saveGoal(mapOf("status" to "active"), g["id"] as String) } }) { Text("Reactivate") }
                        TextButton({ deleting = "goal" to g }) { Text("Delete", color = LocalExtra.current.bad) }
                    }
                } }
            }
            SettingsGroup("Habits") {
                Button({ addingHabit = true }) { Text("Add a habit") }
                if (habits.isEmpty()) HubMuted("Check in once a day. You can fix the last 7 days. A missed day is just a missed day.")
                (habits.filter { it["archived"] != true } + habits.filter { it["archived"] == true }).forEach { h -> Glass {
                    val s = HubCore.habitStats(h, t); val ins = (h["checkins"] as? List<*>).orEmpty().toSet()
                    Text(h["title"] as String + (if (h["archived"] == true) " · archived" else ""), style = MaterialTheme.typography.titleSmall)
                    HubMuted(scheduleText(h["schedule"] as? Map<*, *>) + " · " + (if (s.current > 0) "${s.current}-${s.unit.dropLast(1)} streak" else "No streak yet") +
                        (if (s.best > s.current) " · best ${s.best}" else "") + (if (s.unit == "weeks") " · this week ${s.weekDone} of ${s.weekTarget}" else "") +
                        (s.rate30?.let { " · last 30 days $it%" } ?: ""))
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        (HubCore.EDIT_WINDOW_DAYS downTo 0).forEach { i -> val d = t - i; val iso = HubCore.isoOf(d); val on = iso in ins
                            FilterChip(on, { run { store.check(h["id"] as String, iso) } }, { Text(WEEKDAYS[HubCore.weekday(d)].take(2) + if (on) " ✓" else "") },
                                modifier = Modifier.semantics { contentDescription = "${h["title"]}, ${WEEKDAYS[HubCore.weekday(d)]} $iso"; stateDescription = if (on) "done" else "not done" }) }
                    }
                    if (h["archived"] != true) Row(verticalAlignment = Alignment.CenterVertically) {                              // 8.0 reminder time
                        HubMuted("Reminder: " + ((h["remind"] as? String)?.let { "$it (notification)" } ?: "none"))
                        TextButton({ reminding = h }, modifier = Modifier.semantics { contentDescription = "${h["title"]}: set the reminder time" }) { Text(if (h["remind"] == null) "Set" else "Change") }
                    }
                    Row { TextButton({ run { store.saveHabit(mapOf("archived" to (h["archived"] != true)), h["id"] as String) } }) { Text(if (h["archived"] == true) "Restore" else "Archive") }
                        TextButton({ deleting = "habit" to h }) { Text("Delete", color = LocalExtra.current.bad) } }
                } }
            }
        }
    }
    editing?.let { g ->
        var title by remember(g) { mutableStateOf(g["title"] as? String ?: "") }
        var why by remember(g) { mutableStateOf(g["why"] as? String ?: "") }
        var date by remember(g) { mutableStateOf(g["target_date"] as? String ?: "") }
        val oldMs = (g["milestones"] as? List<*>).orEmpty().filterIsInstance<Map<String, Any?>>()
        var ms by remember(g) { mutableStateOf(oldMs.joinToString("\n") { it["title"] as String }) }
        var link by remember(g) { mutableStateOf((g["links"] as? List<*>).orEmpty().filterIsInstance<Map<String, Any?>>().firstOrNull { it["kind"] != "text" }) }
        AlertDialog(onDismissRequest = { editing = null }, title = { Text(if (g.isEmpty()) "New goal" else "Edit goal") }, text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            OutlinedTextField(title, { title = it.take(120) }, label = { Text("Goal") }, singleLine = true)
            OutlinedTextField(why, { why = it.take(500) }, label = { Text("Why it matters (optional)") }, singleLine = true)
            OutlinedTextField(date, { date = it.filter { c -> c.isDigit() || c == '-' }.take(10) }, label = { Text("Target date YYYY-MM-DD (optional)") }, singleLine = true)
            OutlinedTextField(ms, { ms = it.take(3000) }, label = { Text("Milestones, one per line (optional)") }, minLines = 2)
            if (todos.isNotEmpty()) { Text("Link a to-do (optional, nothing in it changes)", style = MaterialTheme.typography.labelLarge)
                todos.forEach { l -> Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(link?.get("ref") == l["ref"], { link = if (it) l else null }); Text(l["label"] as String, style = MaterialTheme.typography.bodySmall) } } }
        } }, confirmButton = { TextButton({
            val titles = ms.lines().map { it.trim() }.filter { it.isNotEmpty() }
            val keep = (g["links"] as? List<*>).orEmpty().filterIsInstance<Map<String, Any?>>().filter { it["kind"] == "text" }
            run { store.saveGoal(mapOf("title" to title, "why" to why, "target_date" to date,
                "milestones" to titles.map { tt -> oldMs.firstOrNull { it["title"] == tt } ?: mapOf("title" to tt, "done" to false) },
                "links" to keep + listOfNotNull(link)), g["id"] as String?) }
            if (error == null) editing = null }) { Text("Save") } }, dismissButton = { TextButton({ editing = null }) { Text("Cancel") } })
    }
    if (addingHabit) {
        var title by remember { mutableStateOf("") }
        var type by remember { mutableStateOf("daily") }
        var days by remember { mutableStateOf(setOf<Int>()) }
        var times by remember { mutableStateOf("3") }
        var remind by remember { mutableStateOf("") }
        AlertDialog(onDismissRequest = { addingHabit = false }, title = { Text("New habit") }, text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            OutlinedTextField(title, { title = it.take(80) }, label = { Text("Habit") }, singleLine = true)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) { listOf("daily" to "Every day", "weekdays" to "Chosen days", "weekly" to "Times a week").forEach { (k, l) -> FilterChip(type == k, { type = k }, { Text(l) }) } }
            if (type == "weekdays") FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) { WEEKDAYS.forEachIndexed { i, d -> FilterChip(i in days, { days = if (i in days) days - i else days + i }, { Text(d) }) } }
            if (type == "weekly") OutlinedTextField(times, { times = it.filter(Char::isDigit).take(1) }, label = { Text("Times a week (1–7)") }, singleLine = true)
            OutlinedTextField(remind, { remind = it.filter { c -> c.isDigit() || c == ':' }.take(5) }, label = { Text("Reminder time HH:MM (optional)") }, singleLine = true)
        } }, confirmButton = { TextButton({
            val schedule: Map<String, Any?> = when (type) { "weekdays" -> mapOf("type" to type, "days" to days.sorted()); "weekly" -> mapOf("type" to type, "times" to (times.toIntOrNull() ?: 0)); else -> mapOf("type" to "daily") }
            run { store.saveHabit(mapOf("title" to title, "schedule" to schedule) + (if (remind.isNotBlank()) mapOf("remind" to remind) else emptyMap())) }
            if (error == null) { addingHabit = false; reschedule() } }) { Text("Save") } }, dismissButton = { TextButton({ addingHabit = false }) { Text("Cancel") } })
    }
    reminding?.let { h ->                                                                            // 8.0 habit reminder time
        var time by remember(h) { mutableStateOf(h["remind"] as? String ?: "") }
        val ctx = vm.getApplication<android.app.Application>()
        val notificationsOff = android.os.Build.VERSION.SDK_INT >= 33 && androidx.core.content.ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED
        AlertDialog(onDismissRequest = { reminding = null }, title = { Text("Reminder for \"${h["title"]}\"") }, text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            OutlinedTextField(time, { time = it.filter { c -> c.isDigit() || c == ':' }.take(5) }, label = { Text("Time HH:MM (24-hour)") }, singleLine = true)
            HubMuted("One notification on days the habit is due and not checked off yet. Android may deliver it up to about 15 minutes late to save battery.")
            if (notificationsOff) TextButton({ runCatching { ctx.startActivity(android.content.Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, ctx.packageName).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) } }) { Text("Notifications are off — allow them for Abhify") }
        } }, confirmButton = { TextButton({ run { store.saveHabit(mapOf("remind" to time.ifBlank { null }), h["id"] as String) }
            if (error == null) { reminding = null; reschedule() } }) { Text("Save") } },
            dismissButton = { FlowRow {
                if (h["remind"] != null) TextButton({ run { store.saveHabit(mapOf("remind" to null), h["id"] as String) }; reminding = null; reschedule() }) { Text("Remove") }
                TextButton({ reminding = null }) { Text("Cancel") } } })
    }
    if (fromMemory) {
        val mems = remember { runCatching { vm.g.db.memoryItems().filter { !it.expired() && it.category in GOAL_MEMORY_CATEGORIES } }.getOrDefault(emptyList()) }
        AlertDialog(onDismissRequest = { fromMemory = false }, title = { Text("Make a goal from a memory") }, text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            HubMuted("The memory itself is not changed.")
            if (mems.isEmpty()) HubMuted("No memories in \"Learning goals\" or \"Career goals\".")
            mems.take(20).forEach { m -> Row(verticalAlignment = Alignment.CenterVertically) { Text(m.content, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                TextButton({ run { store.goalFromMemory(m.id, m.content) }; fromMemory = false }) { Text("Make a goal") } } }
        } }, confirmButton = { TextButton({ fromMemory = false }) { Text("Close") } })
    }
    deleting?.let { (kind, x) -> AlertDialog(onDismissRequest = { deleting = null }, title = { Text(if (kind == "goal") "Delete this goal?" else "Delete this habit and its check-ins?") },
        text = { DialogText(x["title"] as String) },
        confirmButton = { TextButton({ run { if (kind == "goal") store.deleteGoal(x["id"] as String) else store.deleteHabit(x["id"] as String) }; deleting = null }) { Text("Delete", color = LocalExtra.current.bad) } },
        dismissButton = { TextButton({ deleting = null }) { Text("Cancel") } }) }
}
