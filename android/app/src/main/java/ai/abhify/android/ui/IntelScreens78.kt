package ai.abhify.android.ui

import ai.abhify.android.agent.ActionOps
import ai.abhify.android.agent.ActionsCore
import ai.abhify.android.agent.ActionsStore
import ai.abhify.android.career.McqStore
import ai.abhify.android.chat.Workspace
import ai.abhify.android.chat.addMemoryItem
import ai.abhify.android.chat.addTasks
import ai.abhify.android.chat.addWorkspace
import ai.abhify.android.chat.candidateChunks
import ai.abhify.android.chat.deleteTask
import ai.abhify.android.chat.docs
import ai.abhify.android.chat.memoryItems
import ai.abhify.android.chat.notes
import ai.abhify.android.chat.tasks
import ai.abhify.android.chat.workspaces
import ai.abhify.android.hub.HubCore
import ai.abhify.android.learn.SkillsCore
import ai.abhify.android.learn.StudyAndroid
import ai.abhify.android.learn.StudyCore
import ai.abhify.android.workspace.ResearchCore
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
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
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.time.LocalDate
import java.time.ZoneId

/* 7.6 My skills (derived from Study and career practice already recorded) and the weekly learning report; 7.7 research
   notebooks (sources pinned from your own material, a brief by the on-device model, every claim cited); 7.8 Abhi actions
   (switches, activity log without content, undo) and the preview dialog in chat. Files on this phone only; nothing is sent. */

@Composable private fun Muted78(t: String) = Text(t, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted)
private fun offsetNow() = java.util.TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60_000

// ---------------------------------------------------------------- 7.6 My skills
/** The shared inputs: Study (study.json) plus career practice answers (career_mcq.json), read-only. */
suspend fun skillsSummary(vm: AppViewModel): Pair<Map<String, Any?>, Map<String, Any?>> = withContext(Dispatchers.IO) {
    val app = vm.getApplication<android.app.Application>()
    val svc = StudyAndroid.service(app, StudyAndroid.NO_AI)
    val attempts = runCatching { McqStore(File(app.filesDir, "career_mcq.json")).load().attempts }.getOrDefault(emptyList())
    val career = LinkedHashMap<String, MutableMap<String, Int>>()
    attempts.filter { it.topic.isNotBlank() }.forEach { a -> val t = career.getOrPut(a.topic) { mutableMapOf("answered" to 0, "correct" to 0) }
        t["answered"] = t["answered"]!! + 1; if (a.correct) t["correct"] = t["correct"]!! + 1 }
    val tax = StudyCore.parseTaxonomy(app.assets.open("skills_taxonomy.json").use { it.readBytes().toString(Charsets.UTF_8) })
    val skills = SkillsCore.skills(svc.skillInputs() + ("career" to career), tax)
    val off = offsetNow()
    val events = svc.skillEvents(off) + attempts.filter { it.at > 0 }.map { mapOf("day" to HubCore.today(it.at, off), "kind" to "answer", "n" to 1, "ok" to if (it.correct) 1 else 0) }
    skills to SkillsCore.weekly(events, HubCore.today(System.currentTimeMillis(), off))
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SkillsScreen(vm: AppViewModel) {
    var data by remember { mutableStateOf<Pair<Map<String, Any?>, Map<String, Any?>>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var view by remember { mutableStateOf("skills") }
    LaunchedEffect(Unit) { runCatching { skillsSummary(vm) }.onSuccess { data = it }.onFailure { error = it.message ?: "Couldn't read your practice." } }
    Column(Modifier.fillMaxSize()) {
        ScreenTitle("My skills", { vm.back() })
        PageBody {
            Muted78("Scores come only from your recorded practice on this phone (Study answers, lessons, flashcards and career practice). Nothing is sent or synced. Saved jobs and job matching stay in Career.")
            error?.let { InfoNote(it) }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FilterChip(view == "skills", { view = "skills" }, { Text("My skills") }); FilterChip(view == "week", { view = "week" }, { Text("This week") })
            }
            val d = data ?: run { if (error == null) Muted78("Loading…"); return@PageBody }
            @Suppress("UNCHECKED_CAST") val s = d.first; val rows = s["skills"] as List<Map<String, Any?>>
            if (view == "skills") {
                if (rows.isEmpty()) InfoNote("No skills yet. Answer some Study or career practice questions, finish lessons or review flashcards; your skills appear here.")
                else {
                    @Suppress("UNCHECKED_CAST") val c = s["counts"] as Map<String, Any?>
                    Text("Overall ${s["overall"]} · ${c["strong"]} strong · ${c["developing"]} developing · ${c["needs_work"]} need work", style = MaterialTheme.typography.bodyMedium)
                    (s["focus"] as List<*>).takeIf { it.isNotEmpty() }?.let { Text("Focus next: ${it.joinToString(", ")}", style = MaterialTheme.typography.titleSmall) }
                    // 8.4: the learning path (what to practise next and why), same rule as Windows and Web
                    @Suppress("UNCHECKED_CAST") val path = ai.abhify.android.learn.SkillsCore.learningPath(rows, emptyList())["steps"] as List<Map<String, Any?>>
                    if (path.isNotEmpty()) SettingsGroup("Your learning path") {
                        path.forEachIndexed { i, st -> Text("${i + 1}. ${st["skill"]} · ${if (st["action"] == "learn") "Start learning" else "Practise"}", style = MaterialTheme.typography.bodyMedium)
                            Text(st["reason"] as String, style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted) }
                        TextButton({ vm.home(); vm.tab.value = AppViewModel.Tab.STUDY }) { Text("Open Study") }
                    }
                    rows.forEach { r -> Glass {
                        val score = (r["score"] as Number).toInt()
                        Text("${r["skill"]} · ${r["level"]}", style = MaterialTheme.typography.titleSmall)
                        Muted78("$score / 100 · evidence ${r["confidence"]}" + (if ((r["answered"] as Number).toLong() > 0) " · ${r["correct"]} of ${r["answered"]} right" else "") +
                            (if ((r["lessons_total"] as Number).toLong() > 0) " · lessons ${r["lessons_done"]} of ${r["lessons_total"]}" else "") +
                            (if ((r["cards"] as Number).toLong() > 0) " · flashcards ${r["cards_learned"]} of ${r["cards"]}" else "") +
                            (if ((r["to_review"] as Number).toLong() > 0) " · ${r["to_review"]} to review" else ""))
                        LinearProgressIndicator(progress = { score / 100f }, modifier = Modifier.fillMaxWidth().semantics { contentDescription = "${r["skill"]} score"; stateDescription = "$score out of 100" })
                    } }
                    Muted78("Scores: answers 60% (counted fully after 10), lessons 30%, flashcards 10%. Parts without practice are left out.")
                }
            } else {
                @Suppress("UNCHECKED_CAST") val w = d.second; val th = w["this"] as Map<String, Any?>; val la = w["last"] as Map<String, Any?>
                Glass {
                    Text("Week of ${w["week_start"]}", style = MaterialTheme.typography.titleSmall)
                    listOf("active_days" to "Active days", "lessons" to "Lessons finished", "minutes" to "Study minutes", "answered" to "Practice answers").forEach { (k, l) ->
                        Text("$l: ${th[k]} (last week ${la[k]})", style = MaterialTheme.typography.bodyMedium) }
                    Text("Accuracy: ${th["accuracy"]?.let { "$it%" } ?: "—"} (last week ${la["accuracy"]?.let { "$it%" } ?: "—"})", style = MaterialTheme.typography.bodyMedium)
                }
                (s["focus"] as List<*>).takeIf { it.isNotEmpty() }?.let { Text("Focus next: ${it.joinToString(", ")}", style = MaterialTheme.typography.titleSmall) }
                Muted78("From your recorded study only. Study quiz answers count as active days; career practice answers count with their dates.")
            }
        }
    }
}

// ---------------------------------------------------------------- 7.7 Research notebooks
/** Candidates to pin: your own material on this phone, each kind behind its own permission (keyword match, nothing indexed). */
fun researchCandidates(vm: AppViewModel, q: String): List<Map<String, Any?>> {
    val g = vm.g; val words = q.lowercase().split(Regex("[^\\p{L}\\p{M}\\p{N}]+")).filter { it.length >= 2 }
    if (words.isEmpty()) return emptyList()
    fun score(t: String) = t.lowercase().let { s -> words.count { s.contains(it) }.toDouble() / words.size }
    val off = offsetNow(); val out = ArrayList<Pair<Double, Map<String, Any?>>>()
    fun add(s: Double, kind: String, ref: String, title: String, text: String, at: Long?) { if (s > 0) out += s to mapOf("kind" to kind, "ref" to ref, "title" to title,
        "excerpt" to text.take(ResearchCore.MAX_EXCERPT), "day" to at?.takeIf { it > 0 }?.let { HubCore.today(it, off) }) }
    runCatching { g.db.conversations().take(40).forEach { c -> g.db.messages(c.id).takeLast(40).forEach { m ->
        add(score(m.content), "conversation", "chat:${m.id}", (if (m.role == "user") "You said" else "Abhi said") + " · " + c.title.ifBlank { "Chat" }, m.content, m.createdAt) } } }
    if (g.consent.allows("assistant.memories.local")) runCatching { g.db.memoryItems().filter { it.confirmed && !it.expired() }.forEach { m ->
        add(score(m.content), "memory", "memory:${m.id}", "Memory (${m.category})", m.content, m.createdAt) } }
    if (g.consent.allows("assistant.records.local")) runCatching { g.db.workspaces().forEach { w -> g.db.notes(w.id).forEach { n ->
        add(score(n.title + " " + n.body), "note", "note:${n.id}", n.title.ifBlank { "Note" } + " · ${w.name}", n.body, n.updatedAt) } } }
    if (g.consent.allows("assistant.documents.local")) runCatching {
        val docs = g.db.docs().associateBy { it.id }
        g.db.candidateChunks(docs.keys, words, 200).forEach { c -> val d = docs[c.docId] ?: return@forEach
            add(score(c.text), "document", "doc:${c.docId}#${c.idx}", d.name + (c.page?.let { ", page $it" } ?: ""), c.text, d.updatedAt) } }
    return out.sortedByDescending { it.first }.take(12).map { it.second }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ResearchScreen(vm: AppViewModel) {
    val store = vm.research
    val scope = rememberCoroutineScope()
    var version by remember { mutableIntStateOf(0) }
    var openId by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var newTitle by remember { mutableStateOf<String?>(null) }
    fun run(f: () -> Unit) { error = null; runCatching(f).onFailure { error = it.message }; version++ }
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle("Research", { if (openId != null) openId = null else vm.back() })
        PageBody {
            Muted78("Briefs use only the sources you pin, and every claim must cite one. Notebooks stay on this phone; briefs use the on-device model.")
            error?.let { InfoNote(it) }
            val id = openId
            if (id == null) {
                val list = remember(version) { runCatching { store.notebooks() }.getOrDefault(emptyList()) }
                Button({ newTitle = "" }) { Text("New notebook") }
                if (list.isEmpty()) InfoNote("No notebooks yet. A notebook collects sources from your own material for one question and drafts a cited brief with the on-device AI.")
                list.forEach { n -> Glass(onClick = { openId = n["id"] as String }) {
                    Text(n["title"] as String, style = MaterialTheme.typography.titleSmall)
                    Muted78(((n["question"] as? String)?.ifBlank { null } ?: "No question yet") + " · ${(n["pins"] as? List<*>).orEmpty().size} sources" + (if (n["brief"] != null) " · brief" else ""))
                } }
            } else {
                val nb = remember(version, id) { runCatching { store.get(id) }.getOrNull() }
                if (nb == null) { InfoNote("This notebook no longer exists."); return@PageBody }
                var title by remember(id, version) { mutableStateOf(nb["title"] as String) }
                var question by remember(id, version) { mutableStateOf(nb["question"] as? String ?: "") }
                var notes by remember(id, version) { mutableStateOf(nb["notes"] as? String ?: "") }
                var q by remember(id) { mutableStateOf("") }
                var found by remember(id) { mutableStateOf<List<Map<String, Any?>>?>(null) }
                fun saveFields() = store.save(mapOf("title" to title, "question" to question, "notes" to notes), id)
                OutlinedTextField(title, { title = it.take(120) }, label = { Text("Title") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(question, { question = it.take(500) }, label = { Text("Question") }, modifier = Modifier.fillMaxWidth())
                @Suppress("UNCHECKED_CAST") val pins = nb["pins"] as List<Map<String, Any?>>
                SettingsGroup("Sources (${pins.size} of ${ResearchCore.MAX_PINS})") {
                    if (pins.isEmpty()) Muted78("No sources yet. Search your material below and pin what answers the question.")
                    pins.forEachIndexed { i, p -> Glass {
                        Text("[S${p["n"]}] ${p["title"]}", style = MaterialTheme.typography.titleSmall)
                        Muted78("${ResearchCore.KIND_TEXT[p["kind"]] ?: p["kind"]} · ${p["freshness"]}")
                        Text((p["excerpt"] as? String).orEmpty().take(300), style = MaterialTheme.typography.bodySmall)
                        TextButton({ run { saveFields(); store.unpin(id, i) } }, modifier = Modifier.semantics { contentDescription = "Remove source S${p["n"]}" }) { Text("Remove") }
                    } }
                    OutlinedTextField(q, { q = it.take(200) }, label = { Text("Search your chats, memories, notes and documents") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedButton({ scope.launch { val r = withContext(Dispatchers.IO) { runCatching { researchCandidates(vm, q) }.getOrDefault(emptyList()) }; found = r } }) { Text("Search") }
                    found?.let { f -> if (f.isEmpty()) Muted78("Nothing found (each kind follows its own permission in Privacy).")
                        f.forEach { x -> Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("${x["title"]}: ${(x["excerpt"] as String).take(120)}", Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                            TextButton({ run { saveFields(); store.pin(id, x) } }, modifier = Modifier.semantics { contentDescription = "Pin ${x["title"]}" }) { Text("Pin") } } } }
                }
                OutlinedTextField(notes, { notes = it.take(ResearchCore.MAX_NOTES) }, label = { Text("Notes (yours, not a source)") }, minLines = 2, modifier = Modifier.fillMaxWidth())
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton({ run { saveFields() } }) { Text("Save") }
                    Button({
                        run { saveFields() }
                        if (pins.isEmpty()) { error = "Pin at least one source first."; return@Button }
                        if (question.isBlank()) { error = "Write the question first."; return@Button }
                        busy = true
                        scope.launch {
                            val r = withContext(Dispatchers.IO) { runCatching {
                                val text = StudyAndroid.backgroundAi(vm.g).complete(ResearchCore.prompt(question, pins, notes), false, 700).trim()
                                check(text.isNotEmpty()) { "The on-device model returned an empty brief. Try again." }
                                store.setBrief(id, text) } }
                            busy = false; r.onFailure { error = it.message ?: "Couldn't draft the brief." }; version++
                        }
                    }, enabled = !busy && pins.isNotEmpty()) { Text(if (busy) "Drafting…" else "Draft a brief") }
                }
                @Suppress("UNCHECKED_CAST") (nb["brief"] as? Map<String, Any?>)?.let { b -> Glass {
                    val c = b["check"] as Map<String, Any?>; val uncited = (c["uncited"] as List<*>).map { (it as Number).toInt() }.toSet()
                    Text(if (c["ok"] == true) "Brief · every claim cited" else "Brief · ${c["coverage"]}% of claims cited", style = MaterialTheme.typography.titleSmall)
                    if (b["stale"] == true) InfoNote("Sources changed since this brief was written; the numbers may no longer match. Draft it again.")
                    ResearchCore.sentences(b["text"] as String).forEachIndexed { i, s -> Text(if (i in uncited) "⚠ $s" else s, style = MaterialTheme.typography.bodyMedium) }
                    if (uncited.isNotEmpty()) Muted78("⚠ ${uncited.size} claim(s) without a citation: check them yourself.")
                    (c["invalid"] as List<*>).takeIf { it.isNotEmpty() }?.let { Muted78("⚠ Cites sources that don't exist: ${it.joinToString(", ") { n -> "S$n" }}.") }
                    Muted78("Drafted by the on-device model from the pinned sources only. AI can still be wrong.")
                } }
                TextButton({ run { if (store.delete(id)) openId = null } }) { Text("Delete notebook", color = LocalExtra.current.bad) }
            }
        }
    }
    newTitle?.let { t ->
        var title by remember { mutableStateOf(t) }
        AlertDialog(onDismissRequest = { newTitle = null }, title = { Text("New notebook") }, text = { OutlinedTextField(title, { title = it.take(120) }, label = { Text("Title") }, singleLine = true) },
            confirmButton = { TextButton({ run { openId = store.save(mapOf("title" to title))["id"] as String }; if (error == null) newTitle = null }) { Text("Create") } },
            dismissButton = { TextButton({ newTitle = null }) { Text("Cancel") } })
    }
}

// ---------------------------------------------------------------- 7.8 Abhi actions
/** Each action through the feature's own store on this phone. */
class AndroidActionOps(private val vm: AppViewModel) : ActionOps {
    private val g get() = vm.g
    override fun goalCreate(title: String, targetDate: String?) = vm.personalHub.saveGoal(mapOf("title" to title, "target_date" to targetDate))["id"] as String
    override fun goalDelete(id: String) = vm.personalHub.deleteGoal(id)
    override fun habits() = vm.personalHub.habits()
    override fun habitCreate(title: String) = vm.personalHub.saveHabit(mapOf("title" to title, "schedule" to mapOf("type" to "daily")))["id"] as String
    override fun habitDelete(id: String) = vm.personalHub.deleteHabit(id)
    override fun habitToggle(id: String, day: String) { vm.personalHub.check(id, day) }
    override fun focusStart(minutes: Int, label: String) = vm.productivity.start("focus", minutes, label, null).current!!.id
    override fun focusCurrentId() = vm.productivity.focus().current?.id
    override fun focusCancel() { vm.productivity.act("cancel") }
    override fun calendarImport(ics: String, key: String, uid: String): String? {
        val (added, _) = vm.productivity.import(ics, setOf(key), "Abhi actions")
        return if (added < 1) null else vm.productivity.events().firstOrNull { it["uid"] == uid }?.get("id") as String?
    }
    override fun calendarDelete(id: String) = vm.productivity.deleteEvent(id)
    override fun taskCreate(title: String, due: String?): String {
        val ws = vm.chatWorkspace.value ?: g.db.workspaces().firstOrNull() ?: Workspace(g.db.addWorkspace("Inbox", "project"), "Inbox", "project")
        val dueAt = due?.let { LocalDate.parse(it).atTime(9, 0).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli() }
        g.db.addTasks(ws.id, listOf(title), dueAt)
        return g.db.tasks(ws.id).filter { it.title == title.take(300) }.maxOf { it.id }.toString()
    }
    override fun taskDelete(id: String) = g.db.deleteTask(id.toLong()) > 0
    override fun memoryEnabled() = g.memoriesEnabled
    override fun memorySave(text: String) = g.db.addMemoryItem(text, "General", source = "action").toString()
    override fun memoryDelete(id: String): Boolean { val n = id.toLong(); val had = g.db.memoryItems().any { it.id == n }; if (had) { g.db.deleteMemory(n); vm.forgetDeletedMemoryText() }; return had }   // 9.6 (B6)
}

/** The preview card for a proposal from your own words: "Do it" or "Not now". Shown over the chat. */
@Composable
fun ActionProposalDialog(vm: AppViewModel) {
    val p = vm.actionProposal.value ?: return
    val result = vm.actionResult.value
    AlertDialog(onDismissRequest = { vm.declineAction() },
        title = { Text(if (result != null) "Abhi action" else "Abhi can do this for you") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            DialogText(p["preview"] as String)
            when {
                result != null -> Text(result, style = MaterialTheme.typography.bodyMedium)
                p["blocked"] != null -> Muted78(p["blocked"] as String)
                else -> Muted78("Nothing happens until you press Do it. You can undo it in Abhi actions." +
                    (if (p["action"] == "task.create") " It goes to ${vm.chatWorkspace.value?.name ?: vm.g.db.workspaces().firstOrNull()?.name ?: "a new project called Inbox"}." else ""))
            }
        } },
        confirmButton = { if (result == null && p["id"] != null) TextButton({ vm.applyAction() }) { Text("Do it") } else TextButton({ vm.closeAction() }) { Text("Close") } },
        dismissButton = { if (result == null && p["id"] != null) TextButton({ vm.declineAction() }) { Text("Not now") } else if (vm.actionUndo.value != null) TextButton({ vm.undoLastAction() }) { Text("Undo") } })
}

@Composable
fun ActionsScreen(vm: AppViewModel) {
    val store = vm.actions
    var version by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf<String?>(null) }
    fun run(f: () -> Unit) { error = null; runCatching(f).onFailure { error = it.message }; version++ }
    val s = remember(version) { store.settings() }
    val log = remember(version) { runCatching { store.log() }.getOrDefault(emptyList()) }
    val examples = mapOf("goal.create" to "add goal Learn Spanish by 2027-03-01", "habit.create" to "add habit read 20 minutes", "habit.check" to "check off habit read",
        "focus.start" to "start focus 25 min on the report", "calendar.add" to "add event Dentist tomorrow at 9:30am for 45 min",
        "task.create" to "add to-do buy milk due tomorrow", "memory.save" to "save memory: my locker is number 12")
    Column(Modifier.fillMaxSize()) {
        ScreenTitle("Abhi actions", { vm.back() })
        PageBody {
            Muted78("Abhi can do a few simple things for you: only when you ask in your own words, only after you see a preview and tap Do it, and every action can be undone. Everything stays on this phone.")
            error?.let { InfoNote(it) }
            SettingsGroup("Permission") {
                Text("Abhi may propose actions: ${if (s.permission) "On" else "Off"}", style = MaterialTheme.typography.titleSmall)
                Muted78(if (s.permission) "Abhi proposes only the action types switched on below." else "Off: nothing is ever proposed. Turn it on in Privacy (Privacy Center).")
                OutlinedButton({ vm.go(AppViewModel.Route.PRIVACY) }) { Text("Open Privacy") }
            }
            SettingsGroup("Action types (all start off)") {
                s.enabled.forEach { (a, on) -> Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) { Text(ActionsCore.ACTIONS[a]?.label ?: a, style = MaterialTheme.typography.bodyMedium); Muted78("Say: “${examples[a]}”") }
                    Switch(on, { v -> run { store.setEnabled(a, v) } }, modifier = Modifier.semantics { contentDescription = ActionsCore.ACTIONS[a]?.label ?: a })
                } }
                Muted78("\"Remember that …\" keeps working as before and is never an action.")
            }
            SettingsGroup("What Abhi did") {
                if (log.isEmpty()) Muted78("Nothing yet. Actions you confirm appear here (only the type, the result and the time, never what you wrote).")
                log.take(100).forEach { e -> Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${e.label} · ${mapOf("done" to "Done", "declined" to "Not done", "undone" to "Undone", "failed" to "Failed")[e.status] ?: e.status} · " +
                        java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT).format(java.util.Date(e.at)), Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                    if (e.canUndo) TextButton({ run { store.undo(e.id) } }, modifier = Modifier.semantics { contentDescription = "Undo: ${e.label}" }) { Text("Undo") }
                } }
                if (log.isNotEmpty()) TextButton({ run { store.clearLog() } }) { Text("Clear the list") }
            }
        }
    }
}
