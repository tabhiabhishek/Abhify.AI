package ai.abhify.android.ui

import ai.abhify.android.chat.unifiedSearch
import ai.abhify.android.chat.workspaces
import ai.abhify.android.intel.AssistCore
import ai.abhify.android.intel.AssistRouting
import ai.abhify.android.voice.AppActions
import ai.abhify.android.workspace.UnifiedSearch
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 10.3 P5-P7 on the phone: the assistant's understanding (shared [AssistCore] rules, typed = spoken) turned into what the app
 * shows. Only the cases the older rules don't handle: a clarifying question with choices, finding an item to delete (it is
 * opened; the assistant never deletes anything), opening an approved app, an honest "can't do that", a note or reminder
 * through the existing Confirm + Undo, and (P7) a follow-up to an online model shown rewritten for the user to send.
 * Never claims an action that didn't happen.
 */
class AssistState(private val vm: AppViewModel) {
    private val g = vm.g
    private val guard = kotlinx.coroutines.CoroutineExceptionHandler { _, e -> android.util.Log.w("AbhifyAssist", "assist task failed: ${e.javaClass.simpleName}") }

    data class Action(val label: String, val run: () -> Unit)
    /** A card in the chat: a question or a preview ("What I understood / What will happen / Item / Needs your confirmation"). */
    data class Card(val title: String, val rows: List<Pair<String, String>>, val actions: List<Action>, val asked: String? = null)
    val card = mutableStateOf<Card?>(null)

    /** P7: a follow-up for an online model, rewritten to stand on its own (null rewritten = "which one do you mean?"). */
    data class FollowAsk(val original: String, val rewritten: String?, val items: List<String>)
    val followAsk = mutableStateOf<FollowAsk?>(null)
    private var bypassFollowup = false

    fun ctx(): AssistCore.Ctx = AssistCore.Ctx(listOf(g.assistantName),
        ai.abhify.android.music.KnownMusicApps.APPS.map { (pkg, label) -> AssistCore.App(pkg, label, listOf(label.lowercase())) }, media = true)

    fun understand(text: String): Map<String, Any?>? = runCatching { AssistCore.understand(text, vm.pages.list, ctx()) }.getOrNull()

    /**
     * Routes [text] when the assistant rules handle it; false = the existing pipeline continues unchanged. [say]: the voice
     * conversation speaks the result (null = typed, shown in the chat).
     */
    fun route(text: String, say: ((String) -> Unit)? = null): Boolean {
        val r = understand(text) ?: return false
        return when (AssistRouting.decide(r, actionsOn = runCatching { g.consent.allows("actions.propose.local") }.getOrDefault(false))) {
            AssistRouting.Handler.PASS -> false
            AssistRouting.Handler.CLARIFY -> { clarify(text, r, say); true }
            AssistRouting.Handler.FIND_TO_DELETE -> { findToDelete(text, r, say); true }
            AssistRouting.Handler.OPEN_APP -> { openApp(text, r, say); true }
            AssistRouting.Handler.UNSUPPORTED -> { reply(text, r["reason"] as? String ?: "I can't do that from Abhify.AI.", say); true }
            AssistRouting.Handler.CONFIRM_CREATE -> confirmCreate(text, r, say)
        }
    }

    /** "Delete my chat about pizza" (which the older rule sends to Privacy): find that one item and open it instead. */
    fun deleteInstead(text: String, say: ((String) -> Unit)? = null): Boolean {
        val r = understand(text) ?: return false
        if (!AssistRouting.specificDelete(r)) return false
        findToDelete(text, r, say); return true
    }

    private fun reply(text: String, line: String, say: ((String) -> Unit)?) { if (say != null) say(line) else vm.appReply(text, line, toChat = true) }

    @Suppress("UNCHECKED_CAST")
    private fun clarify(text: String, r: Map<String, Any?>, say: ((String) -> Unit)?) {
        val c = r["clarify"] as? Map<String, Any?>
        val question = c?.get("question") as? String ?: "Do you want me to do something, or should I answer it?"
        val options = (c?.get("options") as? List<Map<String, Any?>>).orEmpty()
        val q = r["query"] as? String ?: text
        val actions = options.mapNotNull { o ->
            val label = o["label"] as? String ?: return@mapNotNull null
            when (o["id"]) {
                "personal_search" -> Action(label) { card.value = null; vm.hub.query.value = q; vm.go(AppViewModel.Route.SEARCH); vm.hub.search() }
                "knowledge" -> Action(label) { card.value = null; vm.send(text, skipActions = true) }
                "web_search" -> Action(label) { card.value = null; vm.researchOnce(text) }
                else -> null
            }
        }
        card.value = Card(question, emptyList(), actions, asked = text)
        say?.invoke(question + if (actions.isNotEmpty()) " Tap a choice on screen." else "")
        if (say == null && actions.isEmpty()) vm.pendingInput.value = text                // nothing to choose: the words stay to add to
    }

    private fun place(kind: String?): Pair<String, () -> Unit>? = when (kind) {
        "note", "task" -> "Open Knowledge" to { vm.home(); vm.knowledgeSection.intValue = 1; vm.tab.value = AppViewModel.Tab.KNOWLEDGE }
        "memory" -> "Open Personal memory" to { vm.go(AppViewModel.Route.MEMORIES) }
        "chat" -> "Open History" to { vm.go(AppViewModel.Route.HISTORY) }
        "document" -> "Open Documents" to { vm.home(); vm.tab.value = AppViewModel.Tab.DOCS }
        "project" -> "Open Projects" to { vm.projects.openList() }
        "goal", "habit" -> "Open Goals" to { vm.go(AppViewModel.Route.GOALS) }
        "event" -> "Open Calendar" to { vm.go(AppViewModel.Route.CALENDAR) }
        else -> null
    }

    @Suppress("UNCHECKED_CAST")
    private fun findToDelete(text: String, r: Map<String, Any?>, say: ((String) -> Unit)?) {
        val kind = r["kind"] as? String
        val target = (r["target"] as? String).orEmpty()
        val p = r["preview"] as? Map<String, Any?>
        val understood = p?.get("understood") as? String ?: "Delete something"
        val happens = p?.get("action") as? String ?: "I'll find it and open it so you can delete it yourself. I don't delete anything."
        val where = place(kind)
        fun show(item: String, line: String, actions: List<Action>) {
            card.value = Card("Find to delete", listOf("What I understood" to understood, "What will happen" to happens, "Item" to item,
                "Needs your confirmation" to "Yes: you delete it yourself with its own Delete button."), actions + listOfNotNull(where?.let { Action(it.first) { card.value = null; it.second() } }), asked = text)
            reply(text, line, say)
        }
        if (r["every"] == true) { show("All your ${kind ?: "items"}", "I don't delete things. I can open the place where you can delete them yourself.", emptyList()); return }
        if (target.isBlank()) { show("Not named yet", "Which ${kind ?: "item"}? Say a word from it, for example \"delete my ${kind ?: "note"} about groceries\".", emptyList()); return }
        val type = when (kind) { "note" -> UnifiedSearch.Type.NOTE; "task" -> UnifiedSearch.Type.TASK; "chat" -> UnifiedSearch.Type.CHAT
            "document" -> UnifiedSearch.Type.DOCUMENT; "memory" -> UnifiedSearch.Type.MEMORY.takeIf { g.memoriesEnabled }; else -> null }
        vm.viewModelScope.launch(guard) {
            if (kind == "project") {
                val ws = withContext(Dispatchers.IO) { g.db.workspaces() }.filter { it.name.contains(target, ignoreCase = true) }.take(5)
                when (ws.size) {
                    0 -> show("None found", "I couldn't find a project matching \"$target\".", emptyList())
                    1 -> show(ws[0].name, "I found the project \"${ws[0].name}\". Open it to delete it yourself; I don't delete anything.",
                        listOf(Action("Open \"${ws[0].name.take(40)}\"") { card.value = null; vm.projects.openList(); vm.projects.openProject(ws[0]) }))
                    else -> show("${ws.size} projects match", "${ws.size} projects match \"$target\". Choose the one to open.",
                        ws.map { w -> Action("Open \"${w.name.take(40)}\"") { card.value = null; vm.projects.openList(); vm.projects.openProject(w) } })
                }
                return@launch
            }
            if (type == null) {
                show("Not searchable here", if (kind == "memory") "Personal memory is off, so I can't search memories. I can open the page for you."
                    else "I can't search ${kind ?: "those"}s from the chat on this phone. I can open the page for you.", emptyList()); return@launch
            }
            val hits = withContext(Dispatchers.IO) { runCatching { g.db.unifiedSearch(target, setOf(type), perType = 5) }.getOrDefault(emptyList()) }.take(5)
            fun name(h: UnifiedSearch.Hit) = (h.title.ifBlank { h.snippet }).take(60)
            when (hits.size) {
                0 -> show("None found", "I couldn't find a $kind matching \"$target\" on this phone. Nothing was changed.", emptyList())
                1 -> show(name(hits[0]), "I found one $kind: \"${name(hits[0])}\". Open it to delete it yourself; I don't delete anything.",
                    listOf(Action("Open it") { card.value = null; vm.hub.open(hits[0]) }))
                else -> show("${hits.size} matches", "${hits.size} ${kind}s match \"$target\". Choose the one to open; I don't delete anything.",
                    hits.map { h -> Action("Open \"${name(h).take(40)}\"") { card.value = null; vm.hub.open(h) } })
            }
        }
    }

    private fun openApp(text: String, r: Map<String, Any?>, say: ((String) -> Unit)?) {
        val pkg = r["app"] as? String ?: return reply(text, "I can't open that app from Abhify.AI on this phone.", say)
        val label = ai.abhify.android.music.KnownMusicApps.APPS[pkg] ?: pkg
        val ok = runCatching { vm.musicPlatform.open(pkg) }.getOrDefault(false)                // success is said only after the launch call worked
        reply(text, if (ok) "Opening $label." else "I couldn't open $label: it isn't installed on this phone, or Android didn't allow it.", say)
    }

    private fun confirmCreate(text: String, r: Map<String, Any?>, say: ((String) -> Unit)?): Boolean {
        val m = when (r["category"]) {
            "create_note" -> AppActions.Match(AppActions.spec("create_note"), r["body"] as? String)
            else -> AppActions.Match(AppActions.spec("create_task"), (r["title"] as? String)?.let { t -> (r["when"] as? String)?.let { "$t ($it)" } ?: t })
        }
        AppActions.validate(m)?.let { reply(text, it, say); return true }
        if (say != null) vm.voiceState.offerConfirm(m) else vm.voiceState.typedPending.value = text to m
        return true
    }

    // ------------------------------------------------------------------ P7 follow-ups to an online model
    /** True when [text] was held back for the user to confirm a rewritten question (nothing is sent automatically). */
    fun holdFollowup(text: String): Boolean {
        if (bypassFollowup) { bypassFollowup = false; return false }
        val online = runCatching { vm.answersOnline() }.getOrDefault(false)
        if (!online) return false
        val prevQ = vm.messages.lastOrNull { it.role == "user" }?.text
        val prevA = vm.messages.lastOrNull { it.role == "assistant" }?.text
        val f = AssistCore.resolveFollowup(text, prevQ, prevA)
        return when (AssistRouting.followup(true, vm.onlineHistory.value, f)) {
            AssistRouting.Followup.NONE -> false
            AssistRouting.Followup.SEND_AS -> { followAsk.value = FollowAsk(text, f.rewritten, f.items); true }
            AssistRouting.Followup.ASK_WHICH -> { followAsk.value = FollowAsk(text, null, f.items); true }
        }
    }
    fun sendRewritten() { val a = followAsk.value ?: return; followAsk.value = null; bypassFollowup = true; vm.send(a.rewritten ?: a.original) }
    fun editRewritten() { val a = followAsk.value ?: return; followAsk.value = null; bypassFollowup = true; vm.pendingInput.value = a.rewritten ?: a.original }
    fun pick(item: String) { val a = followAsk.value ?: return; followAsk.value = a.copy(rewritten = "${a.original} (about: \"$item\")") }
    fun cancelFollowup() { val a = followAsk.value ?: return; followAsk.value = null; vm.pendingInput.value = a.original }
}
