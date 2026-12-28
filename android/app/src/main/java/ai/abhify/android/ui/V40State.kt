package ai.abhify.android.ui

import ai.abhify.android.chat.Workspace
import ai.abhify.android.chat.WorkspaceLink
import ai.abhify.android.chat.addWorkspace
import ai.abhify.android.chat.allDocs
import ai.abhify.android.chat.docText
import ai.abhify.android.chat.tasks
import ai.abhify.android.chat.linkToWorkspace
import ai.abhify.android.chat.memoryItems
import ai.abhify.android.chat.notes
import ai.abhify.android.chat.unifiedSearch
import ai.abhify.android.chat.unlink
import ai.abhify.android.chat.workspaceDocIds
import ai.abhify.android.chat.workspaceLinks
import ai.abhify.android.chat.workspaces
import ai.abhify.android.workspace.UnifiedSearch
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * v4.0 unified workspace: one local search across everything, workspace links (references, not copies) and the
 * cross-feature actions. Every action that changes data is a tap by the user; nothing here sends anything online.
 */
class WorkspaceHub(private val vm: AppViewModel) {
    private val g = vm.g
    private val scope get() = vm.viewModelScope
    private val msg get() = vm.studio.message

    // ------------------------------------------------------------------ unified search (local only)
    val query = mutableStateOf("")
    val types = mutableStateListOf<UnifiedSearch.Type>()                                 // empty = all types
    /** 5.6: date window, project and sort (Search 2.0). */
    val filters = mutableStateOf(UnifiedSearch.Filters())
    val results = mutableStateListOf<UnifiedSearch.Hit>()
    val searching = mutableStateOf(false)
    val lastMs = mutableStateOf<Long?>(null)
    /** Next build: projects (recorded status) and AI task history, which live in JSON stores beside the database. */
    data class Extra(val kind: String, val title: String, val snippet: String, val at: Long, val open: () -> Unit)
    val extras = mutableStateListOf<Extra>()
    // 7.3.4 local semantic search: an extra "By meaning" section (the keyword results above are unchanged)
    val semantic = mutableStateListOf<ai.abhify.android.workspace.PersonalSemantic.Hit>()
    val semanticNote = mutableStateOf<String?>(null)
    private val semanticIndex by lazy { ai.abhify.android.workspace.PersonalSemantic(java.io.File(g.context.filesDir, "semantic_index.json")) }

    /** What may be indexed now: each source behind its own permission (read on every search). */
    private fun semanticItems(): List<ai.abhify.android.workspace.PersonalSemantic.Item> {
        val out = ArrayList<ai.abhify.android.workspace.PersonalSemantic.Item>()
        g.db.conversations().take(40).forEach { c -> g.db.messages(c.id).takeLast(30).forEach { m ->
            out += ai.abhify.android.workspace.PersonalSemantic.Item("chat:${m.id}", "chat", c.id, c.title.ifBlank { "Chat" }, (if (m.role == "user") "You: " else "Abhi: ") + m.content) } }
        if (g.consent.allows("assistant.memories.local")) g.db.memoryItems().filter { it.confirmed && !it.expired() }.forEach { m ->
            out += ai.abhify.android.workspace.PersonalSemantic.Item("memory:${m.id}", "memory", m.id, "Memory (${m.category})", m.content) }
        if (g.consent.allows("assistant.records.local")) g.db.workspaces().forEach { w -> g.db.notes(w.id).forEach { n ->
            out += ai.abhify.android.workspace.PersonalSemantic.Item("note:${n.id}", "note", w.id, n.title.ifBlank { "Note" }, n.title + ". " + n.body) } }
        return out.filter { it.text.isNotBlank() }
    }

    // ------------------------------------------------------------------ 8.5 connections (read-only, local; same rule as Windows and Web)
    /** Your chats (one item each), memories (Privacy Center: memories), workspace notes (projects and to-dos) and research notebooks. */
    @Suppress("UNCHECKED_CAST")
    fun connectionItems(): List<Map<String, Any?>> {
        val out = ArrayList<Map<String, Any?>>()
        g.db.conversations().take(150).forEach { c ->
            val text = g.db.messages(c.id).filter { it.role == "user" }.takeLast(12).joinToString(" ") { it.content }.take(3000)
            if (text.isNotBlank()) out += mapOf("id" to "conversation:${c.id}", "kind" to "conversation", "ref" to c.id, "title" to c.title.ifBlank { "Chat" }, "text" to text)
        }
        if (g.consent.allows("assistant.memories.local")) g.db.memoryItems().filter { it.confirmed && !it.expired() }.forEach { m ->
            out += mapOf("id" to "memory:${m.id}", "kind" to "memory", "ref" to m.id, "title" to "Memory (${m.category})", "text" to m.content.take(3000)) }
        if (g.consent.allows("assistant.records.local")) g.db.workspaces().forEach { w -> g.db.notes(w.id).forEach { n ->
            out += mapOf("id" to "note:${n.id}", "kind" to "note", "ref" to w.id, "title" to n.title.ifBlank { "Note" }, "text" to (n.title + ". " + n.body).take(3000)) } }
        runCatching { vm.research.notebooks() }.getOrDefault(emptyList()).forEach { nb ->
            val pins = (nb["pins"] as? List<Map<String, Any?>>).orEmpty().joinToString(" ") { "${it["title"] ?: ""} ${it["excerpt"] ?: ""}" }
            out += mapOf("id" to "research:${nb["id"]}", "kind" to "research", "ref" to nb["id"], "title" to "Research: ${nb["title"] ?: "Notebook"}",
                "text" to "${nb["question"] ?: ""} ${nb["notes"] ?: ""} $pins".take(3000))
        }
        return out
    }
    /** {links, items: {id: {kind, title, ref}}, scanned}: recomputed on each request, nothing stored. */
    @Suppress("UNCHECKED_CAST")
    suspend fun connections(): Map<String, Any?> = withContext(Dispatchers.IO) {
        val items = connectionItems(); val res = ai.abhify.android.agent.OsCore.relate(items)
        val refs = items.associate { it["id"] as String to it["ref"] }
        val its = (res["items"] as Map<String, Map<String, Any?>>).mapValues { (k, v) -> v + ("ref" to refs[k]) }
        res + mapOf("items" to its, "scanned" to items.size)
    }
    fun openConnection(kind: String?, ref: Any?) {
        when (kind) {
            "conversation" -> { (ref as? Number)?.let { vm.loadConversation(it.toLong()) }; vm.tab.value = AppViewModel.Tab.CHAT }
            "memory" -> vm.go(AppViewModel.Route.MEMORIES)
            "note" -> openWorkspace((ref as? Number)?.toLong())
            "research" -> vm.go(AppViewModel.Route.RESEARCH)
            // 10.0 dev.4: every kind of Graph item opens where it lives (was 4 of 10)
            "document" -> { vm.studio.docQuery.value = ""; vm.tab.value = AppViewModel.Tab.DOCS; vm.home() }
            "project" -> (ref as? Number)?.toLong()?.let { id -> g.db.workspaces().firstOrNull { it.id == id }?.let { w -> vm.projects.openProject(w); vm.go(AppViewModel.Route.PROJECTS) } }
            "task" -> openWorkspace((ref as? Number)?.toLong())
            "goal" -> vm.go(AppViewModel.Route.GOALS)
            "lesson", "story" -> { vm.tab.value = AppViewModel.Tab.STUDY; vm.home() }
        }
    }

    // ------------------------------------------------------------------ 9.2 Phase 3: the knowledge graph (local; same rules as Windows and Web)
    /**
     * Everything Connections compares, plus documents (Privacy Center: documents), projects, to-dos (records), written
     * lessons, interview stories and goals, each with its date and the links the app already records: a chat, document or
     * memory linked to a project, a note or to-do in a project, a to-do linked to a goal. Read-only.
     */
    @Suppress("UNCHECKED_CAST")
    suspend fun graphItems(): List<Map<String, Any?>> = withContext(Dispatchers.IO) {
        val out = LinkedHashMap<String, MutableMap<String, Any?>>()
        fun add(id: String, kind: String, ref: Any?, title: String, text: String, at: Long?) {
            out[id] = mutableMapOf("id" to id, "kind" to kind, "ref" to ref, "title" to title, "text" to text.take(3000), "at" to at, "links" to ArrayList<Map<String, Any?>>())
        }
        fun link(from: String, to: String, rel: String) { (out[from]?.get("links") as? ArrayList<Map<String, Any?>>)?.add(mapOf("to" to to, "rel" to rel)) }
        g.db.conversations().take(150).forEach { c ->
            val text = g.db.messages(c.id).filter { it.role == "user" }.takeLast(12).joinToString(" ") { it.content }
            if (text.isNotBlank()) add("conversation:${c.id}", "conversation", c.id, c.title.ifBlank { "Chat" }, text, c.updatedAt)
        }
        if (g.consent.allows("assistant.memories.local")) g.db.memoryItems().filter { it.confirmed && !it.expired() }.forEach { m ->
            add("memory:${m.id}", "memory", m.id, "Memory (${m.category})", m.content, m.updatedAt) }
        if (g.consent.allows("assistant.documents.local")) runCatching { g.db.allDocs() }.getOrDefault(emptyList()).take(30).forEach { d ->
            add("document:${d.id}", "document", d.id, d.name, g.db.docText(d.id).orEmpty(), d.updatedAt) }
        val records = g.consent.allows("assistant.records.local")
        if (records) g.db.workspaces().forEach { w ->
            add("project:${w.id}", "project", w.id, "Project: ${w.name}", w.name, null)
            g.db.notes(w.id).forEach { n -> add("note:${n.id}", "note", w.id, n.title.ifBlank { "Note" }, n.title + ". " + n.body, n.updatedAt); link("note:${n.id}", "project:${w.id}", "in_workspace") }
            runCatching { g.db.tasks(w.id) }.getOrDefault(emptyList()).forEach { t ->
                add("task:${t.id}", "task", w.id, "To-do: ${t.title}", t.title, t.dueAt); link("task:${t.id}", "project:${w.id}", "in_project") }
        }
        runCatching { vm.research.notebooks() }.getOrDefault(emptyList()).forEach { nb ->
            val pins = (nb["pins"] as? List<Map<String, Any?>>).orEmpty().joinToString(" ") { "${it["title"] ?: ""} ${it["excerpt"] ?: ""}" }
            add("research:${nb["id"]}", "research", nb["id"], "Research: ${nb["title"] ?: "Notebook"}", "${nb["question"] ?: ""} ${nb["notes"] ?: ""} $pins", (nb["updated_at"] as? Number)?.toLong())
        }
        runCatching { vm.study.service.writtenLessons() }.getOrDefault(emptyList()).forEach { (k, e) -> add("lesson:$k", "lesson", k, e.title.ifBlank { "Lesson" }, e.markdown, e.at) }
        runCatching { vm.study.service.stories() }.getOrDefault(emptyList()).forEach { s ->
            add("story:${s.id}", "story", s.id, s.title.ifBlank { "Story" }, "${s.situation} ${s.task} ${s.action} ${s.result}", s.updated) }
        if (records) runCatching { vm.personalHub.goals() }.getOrDefault(emptyList()).filter { it["status"] != "archived" }.forEach { gl ->
            val id = "goal:${gl["id"]}"
            val ms = (gl["milestones"] as? List<Map<String, Any?>>).orEmpty().joinToString(" ") { "${it["title"] ?: ""}" }
            add(id, "goal", gl["id"], "Goal: ${gl["title"] ?: ""}", "${gl["title"] ?: ""} ${gl["why"] ?: ""} $ms",
                ((gl["updated_at"] ?: gl["created_at"]) as? Number)?.toLong())
            (gl["links"] as? List<Map<String, Any?>>).orEmpty().filter { it["kind"] == "project_todo" }.forEach { l -> link("task:${l["ref"]}", id, "for_goal") }
        }
        if (records) g.db.workspaces().forEach { w -> runCatching { g.db.workspaceLinks(w.id) }.getOrDefault(emptyList()).forEach { l ->
            val from = when (l.kind) { "chat" -> "conversation:${l.refId}"; "doc" -> "document:${l.refId}"; "memory" -> "memory:${l.refId}"; else -> null }
            if (from != null) link(from, "project:${w.id}", "in_project")
        } }
        if (records && g.consent.allows("assistant.documents.local")) runCatching { g.db.allDocs() }.getOrDefault(emptyList()).forEach { d ->
            d.workspaceId?.let { link("document:${d.id}", "project:$it", "in_project") } }
        out.values.filter { (it["text"] as String).isNotBlank() || (it["title"] as String).isNotBlank() }.map { it.toMap() }
    }

    private val graphPrefs get() = g.context.getSharedPreferences("abhify_graph", android.content.Context.MODE_PRIVATE)   // not in backups (allowBackup=false)
    /** Your corrections on this phone; the first time, the links hidden in 8.9 move in (either order, one key). */
    fun graphCorrections(): Map<String, List<Any>> {
        val s = graphPrefs.getString("corrections_v1", null)
        if (s == null) {
            val c = ai.abhify.android.agent.OsCore.cleanCorrections(mapOf("hidden" to g.prefs.getStringSet("connections_hidden_v1", emptySet()).orEmpty().toList()))
            saveCorrections(c); return c
        }
        return ai.abhify.android.agent.OsCore.cleanCorrections(runCatching { ai.abhify.android.hub.HubStore.fromJson(org.json.JSONObject(s)) }.getOrNull())
    }
    private fun saveCorrections(c: Map<String, Any?>) {
        graphPrefs.edit().putString("corrections_v1", ai.abhify.android.hub.HubStore.toJson(ai.abhify.android.agent.OsCore.cleanCorrections(c)).toString()).commit()
    }

    /** The graph view: {links, items, total, counts, corrections, pruned, scanned, sources}. Corrections of deleted items are removed. */
    @Suppress("UNCHECKED_CAST")
    suspend fun graph(q: String = "", kinds: List<String>? = null, since: Long? = null, until: Long? = null, focus: String? = null,
                      limit: Int = ai.abhify.android.agent.OsCore.GRAPH_MAX): Map<String, Any?> {
        val items = graphItems()
        return withContext(Dispatchers.IO) {
            val res = ai.abhify.android.agent.OsCore.graph(items, graphCorrections(), q, kinds, since, until, focus, limit)
            if ((res["pruned"] as Int) > 0) saveCorrections(res["corrections"] as Map<String, Any?>)
            val refs = items.associate { it["id"] as String to it["ref"] }
            val its = (res["items"] as Map<String, Map<String, Any?>>).mapValues { (k, v) -> v + ("ref" to refs[k]) }
            res + mapOf("items" to its, "scanned" to items.size, "sources" to items.groupingBy { it["kind"] as String }.eachCount())
        }
    }

    /** One correction: confirm / unconfirm / hide / unhide / add / remove. "add" needs two items that exist now. */
    @Suppress("UNCHECKED_CAST")
    suspend fun correct(op: String, a: String, b: String, note: String = ""): Map<String, List<Any>> {
        require(op in setOf("confirm", "unconfirm", "hide", "unhide", "add", "remove")) { "Unknown correction." }
        require(a.isNotEmpty() && b.isNotEmpty() && a != b) { "Choose two different items." }
        if (op == "add") { val ids = graphItems().map { it["id"] }.toSet(); require(a in ids && b in ids) { "One of these items no longer exists." } }
        val c = graphCorrections()
        val k = ai.abhify.android.agent.OsCore.pairKey(a, b)
        val other = { x: Map<String, Any?> -> ai.abhify.android.agent.OsCore.pairKey(x["a"] as String, x["b"] as String) != k }
        var added = c.getValue("added") as List<Map<String, Any?>>; var confirmed = c.getValue("confirmed") as List<String>; var hidden = c.getValue("hidden") as List<String>
        when (op) {
            "add" -> { added = added.filter(other) + mapOf("a" to a, "b" to b, "note" to note); hidden = hidden - k }
            "remove" -> added = added.filter(other)
            "confirm" -> { confirmed = confirmed + k; hidden = hidden - k }
            "unconfirm" -> confirmed = confirmed - k
            "hide" -> { hidden = hidden + k; confirmed = confirmed - k }
            "unhide" -> hidden = hidden - k
        }
        saveCorrections(mapOf("added" to added, "confirmed" to confirmed, "hidden" to hidden))
        return graphCorrections()
    }

    private fun searchByMeaning(q: String) = scope.launch {
        semantic.clear(); semanticNote.value = null
        if (!g.consent.allows("search.semantic.local")) return@launch
        val emb = g.embedder() ?: run { semanticNote.value = "Search by meaning needs the embedding model (Model Hub → Semantic search). Keyword results are shown above."; return@launch }
        val hits = withContext(Dispatchers.IO) { runCatching { val items = semanticItems(); semanticIndex.sync(items, emb); semanticIndex.search(q, items, emb) }.getOrNull() }
        if (q == query.value) { if (hits == null) semanticNote.value = "Search by meaning isn't available right now."; else semantic.addAll(hits) }
    }

    fun openSemantic(h: ai.abhify.android.workspace.PersonalSemantic.Hit) {
        when (h.kind) {
            "chat" -> { h.ref?.let { vm.loadConversation(it) }; vm.tab.value = AppViewModel.Tab.CHAT }
            "memory" -> vm.go(AppViewModel.Route.MEMORIES)
            "note" -> openWorkspace(h.ref)
        }
    }
    val recent = mutableStateListOf<String>().apply { addAll(g.prefs.getString("recent_searches", "").orEmpty().split('\n').filter { it.isNotBlank() }) }
    private fun remember(q: String) {
        val t = q.trim(); if (t.length < 2) return
        recent.remove(t); recent.add(0, t); while (recent.size > 8) recent.removeAt(recent.lastIndex)
        g.prefs.edit().putString("recent_searches", recent.joinToString("\n")).apply()
    }
    fun clearRecent() { recent.clear(); g.prefs.edit().remove("recent_searches").apply() }

    fun search() = scope.launch {
        val q = query.value
        if (UnifiedSearch.pattern(q) == null) { results.clear(); extras.clear(); return@launch }
        searching.value = true
        val t0 = System.currentTimeMillis()
        // permission: memories are searched only while personal memory is on
        val allowed = (if (types.isEmpty()) UnifiedSearch.Type.entries.toSet() else types.toSet()) - (if (g.memoriesEnabled) emptySet() else setOf(UnifiedSearch.Type.MEMORY))
        val f = filters.value
        val r = withContext(Dispatchers.IO) {
            val raw = g.db.unifiedSearch(q, allowed, perType = if (f.active) 30 else 8)
            if (!f.active) raw else {
                val pid = f.project
                val links = if (pid == null) emptyList() else g.db.workspaceLinks(pid)
                UnifiedSearch.filter(raw, q, f, System.currentTimeMillis(), links.filter { it.kind == "chat" }.map { it.refId }.toSet(),
                    if (pid == null) emptySet() else g.db.workspaceDocIds(pid).toSet()).let { l -> l.groupBy { it.type }.flatMap { it.value.take(8) } }
            }
        }
        val words = q.lowercase().split(Regex("\\s+")).filter { it.length >= 2 }
        fun hit(s: String) = words.all { s.lowercase().contains(it) }
        val since = if (f.days > 0) System.currentTimeMillis() - f.days * 86_400_000L else Long.MIN_VALUE
        val ex = if (types.isNotEmpty()) emptyList() else withContext(Dispatchers.IO) {
            g.db.workspaces().mapNotNull { w -> val st = vm.projects.meta(w.id).status
                val text = listOf(w.name, st.objective, st.current, st.next.joinToString(" "), st.issues.joinToString(" "), st.decisions.joinToString(" ")).joinToString(" ")
                if (hit(text)) Extra("🗂 Project", w.name, (st.next.firstOrNull()?.let { "Next: $it" } ?: st.current), st.updatedAt) { vm.projects.openList(); vm.projects.openProject(w) } else null } +
            vm.tasks.tasks.filter { hit(it.title + " " + it.request) }.take(5).map { t -> Extra("✅ AI task", t.title, t.status.name.lowercase(), t.completedAt ?: t.createdAt) { vm.tasks.open(t); vm.go(AppViewModel.Route.TASKS) } } +
            // 5.6: loaded news stories and today's briefing (both already on the phone; nothing is fetched for search)
            vm.newsCenter.result.value?.articles.orEmpty().filter { hit(it.title + " " + it.summary) }.take(5).map { a ->
                Extra("📰 News · ${a.publisher}", a.title, a.summary.take(160), a.publishedAt) { vm.tab.value = AppViewModel.Tab.NEWS; vm.newsCenter.openArticle(a) } } +
            vm.brain.brief.value?.sections.orEmpty().flatMap { s -> s.items.map { s.title to it } }.filter { hit(it.second.text) }.take(3).map { (t, i) ->
                Extra("☀ Briefing · $t", i.text, i.source, 0) { vm.tab.value = AppViewModel.Tab.HOME } } +
            // 9.9 dev.4 (D11): lines in your transcripts, with their times, only with "Search my transcripts" (and semantic search)
            (if (g.consent.allows("search.semantic.local") && g.consent.allows("search.transcripts.local")) runCatching { vm.transcripts.search(q) }.getOrDefault(emptyList()) else emptyList()).map { (d, h) ->
                Extra("📝 Transcript", if (h.time.isEmpty()) d.name else "${d.name}, ${h.time}", h.text.take(160), d.createdAt) {
                    vm.transcripts.open.value = null; vm.transcripts.show(d, if (h.time.isEmpty()) null else h.start); vm.go(AppViewModel.Route.TRANSCRIPTS) } }
        }.filter { f.project == null && (it.at == 0L || it.at >= since) }.let { l -> if (f.sort == UnifiedSearch.Sort.RECENT) l.sortedByDescending { it.at } else l }
        lastMs.value = System.currentTimeMillis() - t0
        if (q == query.value) { results.clear(); results.addAll(r); extras.clear(); extras.addAll(ex); if (r.isNotEmpty() || ex.isNotEmpty()) remember(q) }
        searching.value = false
        searchByMeaning(q)                                            // 7.3.4: only with the permission and the embedding model
    }

    /** Opens the item where it lives. */
    fun open(h: UnifiedSearch.Hit) {
        when (h.type) {
            UnifiedSearch.Type.CHAT -> { vm.loadConversation(h.id); vm.tab.value = AppViewModel.Tab.CHAT }
            UnifiedSearch.Type.MEMORY -> { vm.memory.query.value = h.snippet.take(40); vm.go(AppViewModel.Route.MEMORIES); return }
            UnifiedSearch.Type.DOCUMENT -> { vm.studio.docQuery.value = h.title.take(40); vm.tab.value = AppViewModel.Tab.DOCS }
            UnifiedSearch.Type.NOTE, UnifiedSearch.Type.TASK -> { openWorkspace(h.ref); vm.studio.noteQuery.value = if (h.type == UnifiedSearch.Type.NOTE) h.title.take(40) else "" }
            UnifiedSearch.Type.KNOWLEDGE -> { vm.life.vaultQuery.value = h.title.take(40); vm.knowledgeSection.intValue = 0; vm.tab.value = AppViewModel.Tab.KNOWLEDGE }
            UnifiedSearch.Type.STUDY -> { vm.learnMode.value = 0; vm.tab.value = AppViewModel.Tab.STUDY }
            UnifiedSearch.Type.CARD -> { vm.learnMode.value = 3; vm.studio.review(h.title); vm.tab.value = AppViewModel.Tab.STUDY }
            UnifiedSearch.Type.PLAN -> { vm.learnMode.value = 2; vm.studio.plans.firstOrNull { it.id == h.id }?.let { vm.studio.open(it) }; vm.tab.value = AppViewModel.Tab.STUDY }
            UnifiedSearch.Type.CAREER -> vm.tab.value = AppViewModel.Tab.CAREER
        }
        vm.home()
    }
    private fun openWorkspace(id: Long?) = scope.launch {
        val ws = withContext(Dispatchers.IO) { g.db.workspaces() }.firstOrNull { it.id == id } ?: return@launch
        vm.studio.loadWork(); vm.studio.select(ws); vm.knowledgeSection.intValue = 1; vm.tab.value = AppViewModel.Tab.KNOWLEDGE
    }

    // ------------------------------------------------------------------ workspace links (references, not copies)
    val links = mutableStateListOf<WorkspaceLink>()
    fun loadLinks(ws: Workspace?) = scope.launch { val l = if (ws == null) emptyList() else withContext(Dispatchers.IO) { g.db.workspaceLinks(ws.id) }; links.clear(); links.addAll(l) }
    fun kindOf(t: UnifiedSearch.Type) = when (t) { UnifiedSearch.Type.CHAT -> "chat"; UnifiedSearch.Type.DOCUMENT -> "doc"; UnifiedSearch.Type.MEMORY -> "memory"; else -> null }
    fun link(ws: Workspace, kind: String, refId: Long, label: String) = scope.launch {
        val added = withContext(Dispatchers.IO) { g.db.linkToWorkspace(ws.id, kind, refId) }
        msg.value = if (added) "Linked \"${label.take(50)}\" to \"${ws.name}\" (a reference; nothing was copied)." else "Already linked to \"${ws.name}\"."
        if (vm.studio.workspace.value?.id == ws.id) loadLinks(ws)
    }
    fun unlink(l: WorkspaceLink) = scope.launch { withContext(Dispatchers.IO) { g.db.unlink(l.id) }; loadLinks(vm.studio.workspace.value) }
    /** "Create a workspace from an existing project": a new workspace that links the chat / memory / document it came from. */
    fun newWorkspaceFrom(name: String, kind: String, refId: Long) = scope.launch {
        val ws = withContext(Dispatchers.IO) { val id = g.db.addWorkspace(name.trim().take(60).ifBlank { "Project" }, "work"); g.db.linkToWorkspace(id, kind, refId)
            g.db.workspaces().first { it.id == id } }
        vm.studio.loadWork(); msg.value = "Created the workspace \"${ws.name}\" and linked it."
    }
    /** Use a workspace as chat context (its notes, open tasks and documents; bounded; online only after consent). */
    fun useInChat(ws: Workspace?) { vm.chatWorkspace.value = ws; if (ws != null) { vm.tab.value = AppViewModel.Tab.CHAT; vm.home() } }

    // ------------------------------------------------------------------ cross-feature actions
    /** A document passage becomes a memory SUGGESTION: the usual checks (sensitive, duplicate, conflict) and the user's OK apply. */
    fun suggestMemory(h: UnifiedSearch.Hit, text: String) {
        vm.memory.add(text.trim().take(300), "General", 2, null, source = "doc:${h.id}")
        vm.memory.load(); vm.go(AppViewModel.Route.MEMORIES)
    }
    /** Pre-selects a document for a new study plan and opens Study → Plans. */
    fun studyPlanFrom(docId: Long) { vm.studio.planDocPreset.clear(); vm.studio.planDocPreset += docId; vm.studio.open(null); vm.learnMode.value = 2; vm.tab.value = AppViewModel.Tab.STUDY; vm.home() }
}
