package ai.abhify.android.ui

import androidx.core.content.edit
import ai.abhify.android.AppGraph
import ai.abhify.android.DownloadService
import ai.abhify.android.ai.AiMode
import ai.abhify.android.ai.OnlineTarget
import ai.abhify.android.ai.RouteInputs
import ai.abhify.android.providers.ModelInfo
import ai.abhify.android.providers.Provider
import ai.abhify.android.providers.ProviderConfig
import ai.abhify.android.ai.ChatEvent
import ai.abhify.android.ai.Source
import ai.abhify.android.chat.allDocs
import ai.abhify.android.chat.ChatDb
import ai.abhify.android.chat.PromptBuilder
import ai.abhify.android.chat.deleteStudioData
import ai.abhify.android.chat.deleteLifeData
import ai.abhify.android.chat.addMemoryItem
import ai.abhify.android.chat.memoryItems
import ai.abhify.android.chat.conversationPage
import ai.abhify.android.chat.markMemoriesUsed
import ai.abhify.android.chat.workspaceDocIds
import ai.abhify.android.chat.notes
import ai.abhify.android.chat.tasks
import ai.abhify.android.chat.workspaces
import ai.abhify.android.chat.saveNote
import ai.abhify.android.chat.savedPrompts
import ai.abhify.android.chat.savePrompt
import ai.abhify.android.chat.deletePrompt
import ai.abhify.android.chat.promptUsed
import ai.abhify.android.chat.conversationTitle
import ai.abhify.android.chat.earlierChatHits
import ai.abhify.android.chat.conversationSummary
import ai.abhify.android.cloud.Account
import ai.abhify.android.cloud.ApiException
import ai.abhify.android.cloud.NetworkException
import ai.abhify.android.device.DeviceProbe
import ai.abhify.android.graph
import ai.abhify.android.learn.InterviewQuestion
import ai.abhify.android.learn.Learning
import ai.abhify.android.learn.Mcq
import ai.abhify.android.llm.LlmEngine
import ai.abhify.android.model.CatalogModel
import ai.abhify.android.model.Compatibility
import ai.abhify.android.model.ModelSelector
import ai.abhify.android.news.NewsItem
import ai.abhify.android.news.NewsRepository
import ai.abhify.android.sync.SyncStatus
import ai.abhify.android.sync.SyncWorker
import ai.abhify.android.voice.Voice
import android.app.Application
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

class AppViewModel(app: Application) : AndroidViewModel(app) {
    val g: AppGraph = app.graph

    // ------------------------------------------------------------------ navigation
    enum class Route { WELCOME, PROFILE, LOGIN, REGISTER, FORGOT, LINK, HOME, HISTORY, MEMORIES, MODELS, PROVIDERS, SETTINGS, ACCOUNT, SYNC, PRIVACY, ABOUT, SETUP, RESUME,
        DRIVE, STORAGE, BACKUP, SEMANTIC, SEARCH, CONNECTION, TASKS, PROJECTS, CALENDAR, FOCUS, GOALS, SKILLS, RESEARCH, ACTIONS, OVERVIEW, IMAGE_TEXT, AGENTS, TRANSCRIPTS, CHART, RUNNING, INTEGRATIONS }   // AGENTS: 9.7; CALENDAR, FOCUS: 7.4; GOALS: 7.5; SKILLS, RESEARCH, ACTIONS: 7.6-7.8; OVERVIEW, IMAGE_TEXT: 8.0/7.9 (appended)
    /** The five main areas (v3). News moved into Learn. */
    /** v3.2 main areas; Settings opens from the header ⚙ (not in the bottom bar). Work tools live in My Knowledge. */
    /** 4.6.2 navigation: Home · Chat · Study · News · More in the bar; Documents (moved from the bar), Career, Knowledge and Settings open from More/Home. */
    enum class Tab(val label: String, val icon: String, val inBar: Boolean = true) {
        HOME("Home", "🏠"), CHAT("Chat", "💬"), STUDY("Study", "🎓"), NEWS("News", "📰"), MORE("More", "⋯"),
        DOCS("Documents", "📚", false), CAREER("Career", "💼", false), KNOWLEDGE("Knowledge", "🗂", false), SETTINGS("Settings", "⚙", false);
        /** The bar item that is highlighted while this tab is open (Career, Knowledge and Settings live under More). */
        val barParent get() = if (inBar) this else MORE
    }

    val stack = mutableStateListOf(if (g.prefs.getBoolean("onboarded", false)) Route.HOME else Route.WELCOME)
    val route get() = stack.last()
    val tab = mutableStateOf(Tab.HOME)
    /** Documents, Learn (tutor, plans, cards) and Work state; kept across tab switches. */
    val studio = StudioState(this)
    val transcripts = TranscriptsState(this)          // 9.9 dev.3
    /** 9.9 dev.5: text handed to Chart this (name, text), e.g. from Text from an image. */
    val chartInput = mutableStateOf<Pair<String, String>?>(null)
    val resume = ResumeState(this)
    val life = LifeState(this)
    val career = CareerState(this)
    val memory = MemoryState(this)
    val drive = DriveState(this)
    val tasks by lazy { TaskState(this) }
    val projects by lazy { ProjectState(this) }
    /** 7.4: imported calendar events and Focus Mode (JSON files in the app folder; nothing synced). */
    val productivity by lazy { ai.abhify.android.productivity.ProductivityStore(getApplication<Application>().filesDir) }
    val personalHub by lazy { ai.abhify.android.hub.HubStore(getApplication<Application>().filesDir) }      // 7.5 goals and habits
    val research by lazy { ai.abhify.android.workspace.ResearchStore(getApplication<Application>().filesDir) }   // 7.7 research notebooks
    /** 7.8 Abhi actions: nothing is proposed without the permission actions.propose.local and the action type's switch (all off). */
    val actions by lazy { ai.abhify.android.agent.ActionsStore(getApplication<Application>().filesDir, AndroidActionOps(this), { g.consent.allows("actions.propose.local") },
        suggestPermission = { g.consent.allows("actions.suggest.local") }) }                         // 8.0: AI suggestions need their own permission
    val actionProposal = mutableStateOf<Map<String, Any?>?>(null)
    /** 8.0: a multi-step plan shown for approval (each step its own proposal) and the result lines after "Do the selected steps". */
    val actionPlan = mutableStateOf<Map<String, Any?>?>(null)
    val planResult = mutableStateOf<List<String>?>(null)
    /** 8.0: true while the phone's model checks whether a request is an action (only with actions.suggest.local). */
    val actionChecking = mutableStateOf(false)
    private var suggestJob: kotlinx.coroutines.Job? = null
    private var suggestText: String? = null
    val actionResult = mutableStateOf<String?>(null)
    val actionUndo = mutableStateOf<String?>(null)
    val mcq by lazy { McqState(this) }
    val newsCenter by lazy { NewsState(this) }
    private val knowledgeLazy = lazy { KnowledgeCenterState(this) }
    val knowledge by knowledgeLazy
    /**
     * 9.6 dev.1 (B6): after memories are deleted (anywhere), their text also leaves the correction log: the open
     * Knowledge Center's list when it is loaded (its next save would write the old text back), else the stored file.
     */
    fun forgetDeletedMemoryText() = viewModelScope.launch {
        val live = withContext(Dispatchers.IO) { runCatching { g.db.memoryItems().map { it.id }.toSet() }.getOrNull() } ?: return@launch
        if (knowledgeLazy.isInitialized()) knowledge.forgetDeleted(live)
        else withContext(Dispatchers.IO) { runCatching { ai.abhify.android.memory.KnowledgeUpdateStore(java.io.File(g.context.filesDir, "knowledge_updates.json")).forgetDeleted(live) } }
    }
    init { forgetDeletedMemoryText() }                                  // 9.6 (B6): also memories deleted before this version
    val companion by lazy { CompanionState(this) }
    val discover by lazy { DiscoverState(this) }
    // next build: Personal AI Brain data side, Agent 2.0, briefing
    val brain by lazy { BrainState(this) }
    val agent by lazy { AgentState(this) }
    /** 9.7: Agent Workspace (workflows run by the agents in agents.json); created on first use. */
    val workspace by lazy { WorkspaceState(this) }
    /** 7.2 Study: courses, interview plan, STAR stories (filesDir/study.json; AI on this phone). */
    val study by lazy { StudyState(this) }
    val briefingOpen = mutableStateOf(false)
    fun openBriefing() { briefingOpen.value = true }
    val backup = BackupState(this)
    val storage = StorageState(this)
    fun go(r: Route) { if (route != r) { stack += r; countUse(r) } }
    /** 8.8 Quick access (More): how often each page was opened on this phone (counts only, in preferences; never sent). */
    val routeUses = mutableStateOf(QuickAccess.parse(g.prefs.getString(QuickAccess.KEY, "") ?: ""))
    private fun countUse(r: Route) {
        if (r !in QuickAccess.PAGES) return
        routeUses.value = routeUses.value + (r.name to (routeUses.value[r.name] ?: 0) + 1)
        g.prefs.edit().putString(QuickAccess.KEY, QuickAccess.format(routeUses.value)).apply()
    }
    fun back(): Boolean = if (stack.size > 1) { stack.removeAt(stack.lastIndex); true } else false
    fun home() { stack.clear(); stack += Route.HOME }
    /** Leaves the welcome flow: into the app, or to model download first if this phone has none. */
    /** After the profile or sign-in: the setup steps (model, providers, OCR, privacy). Each install chooses its own. */
    fun finishOnboarding() { setupStep.intValue = 0; stack.clear(); stack += Route.SETUP }
    val setupStep = mutableIntStateOf(0)
    /** Setup finished (or skipped): the app opens normally from now on, also after updates. Nothing is reset. */
    fun completeSetup() {
        g.prefs.edit().putBoolean("onboarded", true).apply(); home()
    }
    /** Settings → "Run setup again": the same steps over the current configuration (nothing is cleared). */
    fun rerunSetup() { setupStep.intValue = 0; go(Route.SETUP) }

    // ------------------------------------------------------------------ memory profile and OCR settings
    val memoryChoice = mutableStateOf(g.memoryChoice)
    fun setMemoryChoice(p: ai.abhify.android.device.MemoryProfile?) { g.memoryChoice = p; memoryChoice.value = p }
    val ocrAllowed = mutableStateOf(g.ocrAllowed)
    fun setOcrAllowed(v: Boolean?) { g.ocrAllowed = v; ocrAllowed.value = v }
    val ocrHindi = mutableStateOf(g.ocrHindi)                                       // 9.9 (D4): Hindi text in images
    fun setOcrHindi(v: Boolean) { g.ocrHindi = v; ocrHindi.value = v }
    val ocrTest = mutableStateOf<String?>(null)
    /** Draws known text into an image, recognizes it with the OCR engine and reports accuracy and time (on this phone). */
    fun ocrSelfTest() = viewModelScope.launch {
        ocrTest.value = "Running…"
        ocrTest.value = try {
            withContext(Dispatchers.Default) { ai.abhify.android.ocr.OcrSelfTest.run(g) }
        } catch (e: ai.abhify.android.docs.DocumentException) { "Not run: ${e.message}" }
        catch (e: Exception) { "Failed: ${e.message}" }
    }


    // ------------------------------------------------------------------ state shared by screens
    val device = mutableStateOf(DeviceProbe.read(app))
    val theme = mutableStateOf(g.themeMode)
    val aiMode = mutableStateOf(g.aiMode)
    /** 9.0 Ask before sending online (default on): Auto and the online backup ask first; Online mode is the user's own choice. */
    val askBeforeOnline = mutableStateOf(g.prefs.getBoolean("ask_before_online", true))
    fun setAskBeforeOnline(on: Boolean) { g.prefs.edit().putBoolean("ask_before_online", on).apply(); askBeforeOnline.value = on }
    val dailyLimit = mutableStateOf(ai.abhify.android.privacy.PrivacyFirewall.dailyLimit)
    fun setDailyLimit(n: Int) {
        ai.abhify.android.privacy.PrivacyFirewall.dailyLimit = n; dailyLimit.value = n
        g.context.getSharedPreferences("privacy_activity", android.content.Context.MODE_PRIVATE).edit().putInt("daily_limit", n).apply()
    }
    /** [sent] (9.2 dev.9): the exact message that would go, shown in the dialog. */
    data class OnlineAsk(val provider: String, val reply: kotlinx.coroutines.CompletableDeferred<Boolean>, val reason: String? = null, val sent: String? = null)
    val onlineAsk = mutableStateOf<OnlineAsk?>(null)
    /** Shows the "Send this question online?" dialog and waits for the answer (false if dismissed). */
    suspend fun askOnline(provider: String, reason: String? = null, sent: String? = null): Boolean {
        val d = kotlinx.coroutines.CompletableDeferred<Boolean>()
        onlineAsk.value = OnlineAsk(provider, d, reason, sent)
        return try { d.await() } finally { onlineAsk.value = null }
    }
    private fun onlineTargetLabel(): String = when (val r = ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).firstOrNull { it !is ai.abhify.android.ai.Route.Device }) {
        is ai.abhify.android.ai.Route.Personal -> r.provider.title; ai.abhify.android.ai.Route.Server -> "your Abhify server"; else -> "the online AI" }
    val engine = mutableStateOf<Engine>(Engine.NotLoaded)
    val online = mutableStateOf(g.network.online.value)
    val account = mutableStateOf(g.cloud.account.value)
    val sync = mutableStateOf(g.syncStatus.value)
    val pending = mutableIntStateOf(0)
    val toolResult = mutableStateOf<String?>(null)
    val toolBusy = mutableStateOf(false)

    sealed class Engine {
        data object NotLoaded : Engine()
        data object Loading : Engine()
        data class Ready(val backend: String) : Engine()
        data class Error(val message: String) : Engine()
    }

    init {
        viewModelScope.launch { g.network.online.collectLatest { online.value = it; refreshPending() } }
        viewModelScope.launch { g.cloud.account.collectLatest { account.value = it } }
        viewModelScope.launch { g.syncStatus.collectLatest { sync.value = it; refreshPending(); if (it is SyncStatus.Done) reloadAfterSync() } }
        refreshPending()
        viewModelScope.launch {                                        // 8.6 routines: checked once a minute while the app is open in front
            while (true) {
                delay(60_000)
                if (foreground && java.io.File(getApplication<android.app.Application>().filesDir, "routines.json").isFile) runCatching { tasks.checkRoutines() }
            }
        }
    }

    fun refreshDevice() { device.value = DeviceProbe.read(getApplication()) }
    fun refreshPending() = viewModelScope.launch { pending.intValue = withContext(Dispatchers.IO) { g.db.pendingCount() } }

    /** One honest line for the header: internet first; account/sync only matter when an Abhify account is used. */
    data class Status(val text: String, val level: Int)            // 0 ok, 1 info/warn, 2 problem
    fun status(): Status {
        val acct = account.value
        val s = sync.value
        return when {
            !online.value -> Status(if (acct is Account.SignedIn && pending.intValue > 0) "Offline · ${pending.intValue} changes waiting to sync" else "Offline · on-device AI available", 1)
            acct is Account.Expired -> Status("Internet connected · Abhify sign-in expired (your own providers still work)", 1)
            acct !is Account.SignedIn -> Status("Internet connected", 0)
            s is SyncStatus.Running -> Status("Online · syncing…", 0)
            s is SyncStatus.Failed -> Status(if (s.authExpired) "Sign-in expired" else "Online · sync failed (will retry)", 2)
            !g.syncEnabled -> Status("Online · sync off", 0)
            pending.intValue > 0 -> Status("Online · sync pending (${pending.intValue})", 1)
            else -> Status("Online · synced", 0)
        }
    }

    fun setTheme(mode: String) { g.themeMode = mode; theme.value = mode }
    /** 8.12: a short notice at the bottom of the screen (success, error, info). */
    val notice = mutableStateOf<Notice?>(null)
    fun notify(text: String, kind: Notice.Kind = Notice.Kind.OK) { notice.value = Notice(text, kind) }
    /** 10.4 (P2): small reversible toggles change at once and are undone (with a notice) if saving fails. */
    val optimistic = Optimistic(viewModelScope)
    fun undone(e: Throwable) = notify("Couldn't save that change, so it was undone" + (e.message?.let { ": ${it.take(120)}" } ?: "."), Notice.Kind.ERROR)
    /** 8.12: which Home cards show (Settings → Appearance → Home). */
    val homeShow = mutableStateOf(g.prefs.getStringSet("home_hidden_v1", emptySet()).orEmpty().toSet())
    fun setHomeCard(id: String, show: Boolean) { val h = if (show) homeShow.value - id else homeShow.value + id
        g.prefs.edit().putStringSet("home_hidden_v1", h).apply(); homeShow.value = h }
    /** 9.6 dev.3: the order of the Home cards (Settings → Appearance → Home); new cards appear at their default place. */
    val homeOrder = mutableStateOf(ai.abhify.android.hub.HomeLayout.order(g.prefs.getString(ai.abhify.android.hub.HomeLayout.PREF_ORDER, null)))
    fun moveHomeCard(id: String, delta: Int) { val o = ai.abhify.android.hub.HomeLayout.move(homeOrder.value, id, delta)
        g.prefs.edit().putString(ai.abhify.android.hub.HomeLayout.PREF_ORDER, ai.abhify.android.hub.HomeLayout.encode(o)).apply(); homeOrder.value = o }
    /** 8.12: the accent colour (Settings → Appearance); "blue" = the Abhify default. */
    val accent = mutableStateOf(g.prefs.getString("accent", "blue") ?: "blue")
    fun setAccent(a: String) { g.prefs.edit().putString("accent", a).apply(); accent.value = a; notify("Accent colour updated") }
    /** 8.13: Comfortable (default) or Compact layout (Settings → Appearance), like the desktop's density. */
    val compact = mutableStateOf(g.prefs.getBoolean("compact_layout", false))
    fun setCompact(on: Boolean) { g.prefs.edit().putBoolean("compact_layout", on).apply(); compact.value = on; notify(if (on) "Compact layout on" else "Comfortable layout on") }
    /** 8.13: "What's new" on Home, once after an update; a new install marks it seen at once. */
    val whatsNew = mutableStateOf(WhatsNew.due(g.prefs.getString(WhatsNew.PREF, null), g.prefs.getBoolean("onboarded", false)).also { due ->
        if (!due && g.prefs.getString(WhatsNew.PREF, null) == null) g.prefs.edit().putString(WhatsNew.PREF, WhatsNew.REV).apply() })
    fun dismissWhatsNew() { g.prefs.edit().putString(WhatsNew.PREF, WhatsNew.REV).apply(); whatsNew.value = false }
    fun setAiMode(m: AiMode) { g.aiMode = m; aiMode.value = m; refreshPending() }

    // ------------------------------------------------------------------ accounts
    val authBusy = mutableStateOf(false)
    val authError = mutableStateOf<String?>(null)
    val authInfo = mutableStateOf<String?>(null)
    val server = mutableStateOf(g.serverUrl)
    private val deviceName = "${Build.MANUFACTURER} ${Build.MODEL}".trim()

    private fun authTask(block: suspend () -> Unit) = viewModelScope.launch {
        if (authBusy.value) return@launch
        authBusy.value = true; authError.value = null; authInfo.value = null
        try { block() }
        catch (e: ApiException) { authError.value = e.message }
        catch (e: NetworkException) { authError.value = "Can't reach the server. Check the address and your internet connection." }
        catch (e: IllegalArgumentException) { authError.value = e.message }
        catch (e: Exception) { authError.value = "Something went wrong: ${e.message}" }
        finally { authBusy.value = false }
    }

    private fun requireServer(): String {
        val s = server.value.trim()
        require(s.isNotEmpty()) { "Enter your Abhify server address (ask whoever runs your server)." }
        require(s.startsWith("https://") || ai.abhify.android.cloud.UrlHttp.isLocalDev(s)) { "The server address must start with https://" }
        g.serverUrl = s; setServerEnabled(true)
        return s
    }

    // ------------------------------------------------------------------ v4.2 local-first: the Abhify server is optional
    /** Result of the last "Verify server" (null = not checked in this session; nothing is checked automatically). */
    val serverCheck = mutableStateOf<ai.abhify.android.cloud.ServerConnection.Health?>(null)
    val serverChecking = mutableStateOf(false)
    val serverEnabled = mutableStateOf(g.prefs.getBoolean("server_enabled", true))
    private fun setServerEnabled(on: Boolean) { serverEnabled.value = on; g.prefs.edit().putBoolean("server_enabled", on).apply() }
    fun serverMode() = ai.abhify.android.cloud.ServerConnection.mode(g.serverUrl, serverEnabled.value, serverCheck.value?.ok, account.value is Account.SignedIn)
    /** Checks an address (format, then the server's /api/v1/health). [save] keeps it and turns the server connection on when it works. */
    fun verifyServer(input: String, save: Boolean) {
        if (serverChecking.value) return
        when (val c = ai.abhify.android.cloud.ServerConnection.validate(input, ai.abhify.android.BuildConfig.DEBUG)) {
            is ai.abhify.android.cloud.ServerConnection.Check.Invalid -> serverCheck.value = ai.abhify.android.cloud.ServerConnection.Health(false, c.reason)
            is ai.abhify.android.cloud.ServerConnection.Check.Ok -> viewModelScope.launch {
                serverChecking.value = true
                val h = withContext(Dispatchers.IO) {
                    try { ai.abhify.android.cloud.ServerConnection.interpret(200, g.cloud.health(c.url).toString()) }
                    catch (e: ApiException) { ai.abhify.android.cloud.ServerConnection.interpret(e.code, null) }
                    catch (e: Exception) { ai.abhify.android.cloud.ServerConnection.interpret(null, null) }
                }
                serverCheck.value = h.copy(message = h.message + (c.note?.let { " Note: $it" } ?: ""))
                if (save && h.ok) { g.serverUrl = c.url; server.value = c.url; setServerEnabled(true) }
                serverChecking.value = false
            }
        }
    }
    /** Stops using the server (signs out there if signed in). The address is kept; local data and Google Drive are untouched. */
    fun disconnectServer() { if (account.value is Account.SignedIn) logout(); setServerEnabled(false); serverCheck.value = null }
    /** Forgets the address too. Local data and Google Drive are untouched. */
    fun removeServerAddress() { disconnectServer(); g.prefs.edit().remove("server_url").apply(); server.value = g.serverUrl }

    fun login(email: String, password: String) = authTask {
        val srv = requireServer()
        withContext(Dispatchers.IO) { g.cloud.login(srv, email, password, deviceName) }
        afterSignIn()
    }

    fun register(name: String, email: String, password: String, confirm: String) = authTask {
        require(password == confirm) { "The two passwords don't match." }
        val srv = requireServer()
        withContext(Dispatchers.IO) { g.cloud.register(srv, email, password, name, deviceName) }
        if (g.userName.isBlank()) g.userName = name
        afterSignIn()
    }

    /** Same account as the linked one: continue. Otherwise the user sees what's on this phone and confirms linking. */
    private fun afterSignIn() {
        val linked = g.db.linkedAccount()
        if (linked != null && linked.userId == g.cloud.session?.userId) { g.linkProfile(); finishOnboarding() }
        else { preview.value = g.db.syncPreview(); go(Route.LINK) }
    }

    val preview = mutableStateOf<ChatDb.SyncPreview?>(null)
    /** Links the local profile; nothing is uploaded (sync stays off until enabled in Sync settings). */
    fun confirmLink() { g.linkProfile(); finishOnboarding() }
    /** Declines linking: signs out of the account; the local profile and all its data stay as they were. */
    fun declineLink() = authTask { withContext(Dispatchers.IO) { g.cloud.logout() }; g.onSignedOut(); back() }
    fun unlink() = authTask { withContext(Dispatchers.IO) { g.cloud.logout() }; g.unlinkProfile(); home(); authInfo.value = "Unlinked. Everything stays on this phone." }
    fun linked() = g.db.linkedAccount()

    /** Onboarding without an account: a local profile (just a name) and straight into the app. */
    fun createLocalProfile(name: String) { g.userName = name; finishOnboarding() }

    // ------------------------------------------------------------------ privacy and sync settings
    val onlineAllowed = mutableStateOf(g.onlineAllowed)
    val shareMemories = mutableStateOf(g.shareMemoriesOnline)
    fun setOnlineAllowed(on: Boolean) { g.onlineAllowed = on; onlineAllowed.value = on; if (!on) { g.shareMemoriesOnline = false; shareMemories.value = false } }
    fun setShareMemories(on: Boolean) { g.shareMemoriesOnline = on; shareMemories.value = g.shareMemoriesOnline; consentVersion.value++ }

    // 7.3 M1 Privacy Center: one consent policy; the screens read it through consentVersion so they redraw after a change
    val consentVersion = mutableStateOf(0)
    /** 9.2 dev.8 (owner): a new install hasn't chosen whether answers may use the saved memories; asked in setup and when the
     *  first memory is saved. Until chosen they aren't used (the consent rule is unchanged). */
    fun memoriesUndecided(): Boolean = runCatching { g.consent.undecided().contains("assistant.memories.local") }.getOrDefault(false)
    val memoryConsentAsk = mutableStateOf(false)
    fun askMemoryConsentIfUndecided() { if (memoriesUndecided()) memoryConsentAsk.value = true }
    private var memoryNoteShown = false
    val privacyMessage = mutableStateOf<String?>(null)
    fun setConsent(cell: String, on: Boolean) {
        val r = runCatching { g.consent.set(cell, on) }
        shareMemories.value = g.shareMemoriesOnline
        knowledgeOnline.value = g.consent.allows("assistant.documents.online")
        onlineHistory.value = g.consent.allows("assistant.chat_history.online")
        consentVersion.value++
        privacyMessage.value = r.exceptionOrNull()?.let { it.message ?: "Couldn't change that permission." }
            ?: if (on) "Allowed. It applies to the next answer." else "Not allowed any more. It applies to the next answer."
    }
    fun resetConsent() { g.consent.reset(); consentVersion.value++; privacyMessage.value = "Privacy choices reset to safe defaults." }
    val syncOn = mutableStateOf(g.syncEnabled)
    val wifiOnly = mutableStateOf(g.wifiOnly)
    val conflicts = mutableStateListOf<ChatDb.Conflict>()
    fun loadSyncScreen() = viewModelScope.launch {
        preview.value = withContext(Dispatchers.IO) { g.db.syncPreview() }
        val c = withContext(Dispatchers.IO) { g.db.conflicts() }; conflicts.clear(); conflicts.addAll(c)
        refreshPending()
    }
    fun setWifiOnly(on: Boolean) { g.wifiOnly = on; wifiOnly.value = on }
    fun setSyncKind(kind: String, on: Boolean) { g.setSyncKind(kind, on) }
    fun resolveConflict(id: Long, keepLocal: Boolean) = viewModelScope.launch {
        withContext(Dispatchers.IO) { g.db.resolveConflict(id, keepLocal) }; loadSyncScreen(); g.localChanged()
    }

    fun forgot(email: String) = authTask {
        val srv = requireServer()
        authInfo.value = withContext(Dispatchers.IO) { g.cloud.forgotPassword(srv, email) }
    }

    fun reset(email: String, code: String, newPassword: String) = authTask {
        val srv = requireServer()
        authInfo.value = withContext(Dispatchers.IO) { g.cloud.resetPassword(srv, email, code, newPassword) } + " Sign in now."
    }

    /** Signs out of the account here (the session is revoked on the server). The profile stays linked and all data stays. */
    fun logout() = authTask {
        withContext(Dispatchers.IO) { g.cloud.logout() }
        g.onSignedOut(); home()
    }

    val sessions = mutableStateListOf<JSONObject>()
    fun loadSessions() = authTask {
        val a: JSONArray = withContext(Dispatchers.IO) { g.cloud.sessions() }
        sessions.clear(); sessions.addAll((0 until a.length()).map(a::getJSONObject))
    }
    fun endSession(id: String) = authTask { withContext(Dispatchers.IO) { g.cloud.endSession(id) }; sessions.removeAll { it.getString("id") == id } }
    fun rename(name: String) = authTask { withContext(Dispatchers.IO) { g.cloud.updateName(name) }; authInfo.value = "Saved." }
    fun changePassword(current: String, new: String) = authTask { authInfo.value = withContext(Dispatchers.IO) { g.cloud.changePassword(current, new) } }
    fun deleteCloudData() = authTask {
        val r = withContext(Dispatchers.IO) { g.cloud.deleteCloudData() }
        withContext(Dispatchers.IO) { g.db.resetSync() }
        g.syncEnabled = false; syncOn.value = false
        authInfo.value = "${r.optInt("deleted")} cloud records deleted. Sync is now off; data on this phone is untouched."
    }
    fun deleteAccount(password: String) = authTask {
        withContext(Dispatchers.IO) { g.cloud.deleteAccount(password) }
        g.onSignedOut(); home(); authInfo.value = "Account deleted. Everything on this phone is still here."
    }

    fun setSync(on: Boolean) { g.syncEnabled = on; syncOn.value = on; sync.value = g.syncStatus.value }
    fun syncNow() = SyncWorker.syncSoon(getApplication(), 0)

    // ------------------------------------------------------------------ setup / models
    fun compat(): List<Compatibility> = g.catalog.models.map { ModelSelector.check(it, device.value, installed = g.store.modelFile(it.id).exists()) }
    fun recommended(): CatalogModel? = (ModelSelector.recommend(g.catalog, device.value) as? Compatibility.Ok)?.model
    /** 8.2.1: the largest model that suits this phone by its total memory (not the memory free this second). */
    /** 8.8: this phone's measured speed per on-device model (numbers only). */
    fun modelSpeed(): Map<String, Map<String, Any?>> = ai.abhify.android.ai.SpeedStats.all(g.prefs)
    fun bestForPhone(): CatalogModel? = ModelSelector.best(g.catalog, device.value)
    /** 10.3 P8: "Best for…": per task, the best installed model with its reason (a not-installed one only as text). Never switches. */
    fun taskAdvice(): List<ai.abhify.android.model.TaskAdvice.Advice> {
        val d = device.value
        val speeds = ai.abhify.android.ai.SpeedStats.all(g.prefs)
        val inst = g.store.installed().filter { g.store.modelFile(it.id).exists() }.map { it.id }.toSet()
        val models = g.catalog.models.map { m -> val sp = speeds[m.name] ?: speeds[m.id]
            ai.abhify.android.model.TaskAdvice.Model(m.id, m.name, m.sizeMb, m.estimatedRuntimeMb, m.strengths, m.id in inst,
                ModelSelector.check(m, d, installed = m.id in inst) is Compatibility.Ok, (sp?.get("tps") as? Number)?.toDouble(), m.phoneValidated) }
        return ai.abhify.android.model.TaskAdvice.adviseAll(models, d.totalRamMb)
    }
    fun activeModel(): CatalogModel? = g.store.active()?.let { g.catalog.byId(it.id) }
    fun appUnsupported(): String? = ModelSelector.appUnsupportedReason(device.value)
    fun startDownload(m: CatalogModel) { g.setup.reset(); DownloadService.start(getApplication(), m.id) }
    fun pauseDownload() = g.setup.pause()
    fun cancelDownload(id: String) = g.setup.cancel(id)
    fun finishSetup() { g.setup.reset(); engine.value = Engine.NotLoaded; modelRev.intValue++; viewModelScope.launch(Dispatchers.IO) { g.mirrorModels() }; home() }

    /** 4.6.2: tries to start the active phone model again after a failure (the error shows in the picker, never hidden). */
    fun retryModel() = viewModelScope.launch {
        if (generating.value || modelSwitching.value != null) return@launch
        modelPickError.value = null
        g.engine.unload(); engine.value = Engine.NotLoaded
        modelSwitching.value = activeModel()?.name ?: "the phone model"
        if (!readyDevice()) modelPickError.value = "${modelSwitching.value} could not start: ${(engine.value as? Engine.Error)?.message ?: "unknown error"}"
        modelSwitching.value = null; modelRev.intValue++
    }

    /** 4.6: the speed of the last answer, as measured by the engine/provider stream (null until one finished). */
    data class LastSpeed(val source: String, val tokensPerSecond: Double, val cloud: Boolean)
    val lastSpeed = mutableStateOf<LastSpeed?>(null)

    // ------------------------------------------------------------------ 4.5 chat model picker
    /** Bumped whenever the active model or the chat's model choice changes, so the chip and the picker recompose. */
    val modelRev = mutableIntStateOf(0)
    /** Name of the phone model being loaded after a switch (null = not switching). */
    val modelSwitching = mutableStateOf<String?>(null)
    val modelPickError = mutableStateOf<String?>(null)

    /** What the picker needs, read from the real stores (catalog, installed models, provider keys, privacy, account). */
    fun modelInputs(): ai.abhify.android.ai.ModelChoices.Inputs {
        modelRev.intValue                                                           // recompose on changes
        return ai.abhify.android.ai.ModelChoices.Inputs(aiMode.value, g.catalog.models, g.store.installed().filter { g.store.modelFile(it.id).exists() }.map { it.id }.toSet(),
            g.store.activeId(), onlineAllowed.value,
            Provider.entries.map { p -> val c = g.providerStore.config(p); ai.abhify.android.ai.ModelChoices.ProviderInfo(p, c.model, c.configured, g.providerStore.problem(p)) },
            onlineTargetSetting.value, g.cloud.session != null)
    }

    /**
     * Uses the picked model for the next messages. A phone model becomes the active model (persisted: it is also the
     * default for new chats), the previous one is unloaded first so only one model is ever in memory, and the new one is
     * loaded right away so a failure shows here instead of on the next send. Nothing is downloaded and nothing switches
     * to online AI by itself. Earlier answers keep the model label they were written with.
     */
    fun pickModel(key: String) = viewModelScope.launch {
        modelPickError.value = null
        if (generating.value) { modelPickError.value = "Wait for the current answer to finish (or stop it), then switch models."; return@launch }
        modelSwitching.value?.let { n -> modelPickError.value = "$n is still starting. Switch again when it's ready."; return@launch }   // 9.2 dev.8
        val choice = ai.abhify.android.ai.ModelChoices.build(modelInputs()).firstOrNull { it.key == key }
        if (choice == null || !choice.selectable) { modelPickError.value = choice?.reason ?: "That model is not available on this phone."; return@launch }
        when (choice.kind) {
            ai.abhify.android.ai.ModelChoices.Kind.AUTO -> setAiMode(AiMode.AUTO)
            ai.abhify.android.ai.ModelChoices.Kind.ONLINE -> { setOnlineTarget(key.removePrefix("online:")); setAiMode(AiMode.ONLINE) }
            ai.abhify.android.ai.ModelChoices.Kind.DEVICE -> {
                val id = key.removePrefix("device:")
                val previous = g.store.activeId()
                val changed = previous != id
                if (changed) {
                    val err = withContext(Dispatchers.IO) { runCatching { g.store.setActive(id) }.exceptionOrNull() }
                    if (err != null) { modelPickError.value = "${choice.title} is no longer installed. Open Model Hub to download it."; modelRev.intValue++; return@launch }
                    withContext(Dispatchers.IO) { g.mirrorModels() }
                    g.engine.unload(); engine.value = Engine.NotLoaded
                }
                setAiMode(AiMode.DEVICE)
                modelRev.intValue++
                if (changed) {
                    modelSwitching.value = choice.title
                    if (!readyDevice()) {
                        val why = (engine.value as? Engine.Error)?.message ?: "unknown error"
                        // 9.1: a failed switch keeps the previous working model (it was the default before the tap)
                        val back = previous?.takeIf { g.store.modelFile(it).exists() }
                        if (back != null) {
                            withContext(Dispatchers.IO) { runCatching { g.store.setActive(back) }; g.mirrorModels() }
                            g.engine.unload(); engine.value = Engine.NotLoaded
                            val backName = g.catalog.byId(back)?.name ?: back
                            modelSwitching.value = backName
                            readyDevice()
                            modelPickError.value = "${choice.title} could not start: $why Kept $backName."
                        } else modelPickError.value = "${choice.title} could not start: $why"
                        modelRev.intValue++
                    }
                    modelSwitching.value = null
                }
            }
        }
        modelRev.intValue++
    }

    /** 9.6 dev.4: optional idle unload while the app is open (0 = never, the default). Checked once a minute; never while
     *  an answer, an AI task or a model switch is running. The next question loads the model again. */
    val idleUnloadMin = mutableIntStateOf(g.prefs.getInt("idle_unload_min", 0))
    fun setIdleUnload(m: Int) { g.prefs.edit().putInt("idle_unload_min", m).apply(); idleUnloadMin.intValue = m }
    @Volatile private var lastModelUse = System.currentTimeMillis()
    private fun startIdleWatch() = viewModelScope.launch {
        while (true) {
            kotlinx.coroutines.delay(60_000)
            val m = idleUnloadMin.intValue
            if (generating.value || taskBusy.value != null || tasks.running) lastModelUse = System.currentTimeMillis()   // busy = in use
            if (m > 0 && g.engine.loaded != null && !generating.value && taskBusy.value == null && !tasks.running && modelSwitching.value == null &&
                System.currentTimeMillis() - lastModelUse > m * 60_000L) {
                g.engine.unload(); engine.value = Engine.NotLoaded
                android.util.Log.i("AbhifyModel", "Unloaded after $m idle minutes")
            }
        }
    }

    internal suspend fun readyDevice(): Boolean {
        lastModelUse = System.currentTimeMillis()
        if (g.engine.loaded == null) engine.value = Engine.Loading
        val err = g.ensureModel()
        engine.value = if (err == null) Engine.Ready(g.backendLabel()) else Engine.Error(err)
        return err == null
    }

    // ------------------------------------------------------------------ chat
    /**
     * One chat bubble. [text] is always the complete text received (the UI may show a preview, never less in storage).
     * [status]: null = complete; Continuation.Status.* when the answer is partial. [continues]: Continue taps so far.
     */
    data class UiMsg(val dbId: Long?, val role: String, val text: String, val source: Source? = null, val note: String? = null, val streaming: Boolean = false,
                     val status: String? = null, val feedback: Int? = null, val continues: Int = 0,
                     /** Personal memories given to the model for this answer (shown on request). */
                     val memoriesUsed: List<String> = emptyList(),
                     /** "[S1] file.pdf, page 3" for answers grounded in selected documents. */
                     val sources: List<String> = emptyList(),
                     /** 6.2 live information: source chips ([W#]/[L#] label, url or null, detail) and the live state line. */
                     val links: List<LiveLink> = emptyList(), val live: String? = null)
    data class LiveLink(val label: String, val url: String?, val detail: String)

    val messages = mutableStateListOf<UiMsg>()
    val generating = mutableStateOf(false)
    val conversationId = mutableStateOf<Long?>(g.prefs.getLong("conversation", -1).takeIf { it > 0 })
    private var genJob: Job? = null

    init { conversationId.value?.let { loadConversation(it) } }
    init { startIdleWatch() }                                           // 9.6 dev.4 (does nothing unless turned on)

    /** Private chat: nothing of it is written to the database (no history, no sync, no new memories). Ends with the chat. */
    val privateChat = mutableStateOf(false)
    fun setPrivate(on: Boolean) { newChat(); privateChat.value = on }

    fun newChat() { stop(); removeAttachment(); privateChat.value = false; conversationId.value = null; g.prefs.edit().remove("conversation").apply(); messages.clear(); tab.value = Tab.CHAT; home() }

    fun loadConversation(id: Long) = viewModelScope.launch {
        val msgs = withContext(Dispatchers.IO) { g.db.messages(id) }
        conversationId.value = id; g.prefs.edit().putLong("conversation", id).apply()
        messages.clear(); messages.addAll(msgs.map { UiMsg(it.id, it.role, it.content, Source.decode(it.model), it.stats, status = it.status, feedback = it.feedback) })
    }

    private fun reloadAfterSync() { if (!generating.value) conversationId.value?.let { loadConversation(it) } }

    // ------------------------------------------------------------------ documents (extracted on the phone)
    /** The attached document stays attached for follow-up questions until removed or the chat changes. It isn't saved. */
    val attachment = mutableStateOf<ai.abhify.android.docs.DocText?>(null)
    val docBusy = mutableStateOf(false)
    val docError = mutableStateOf<String?>(null)
    /** Documents the user agreed to send to an online provider (by name+size, this session only). */
    private val docConsent = mutableSetOf<String>()
    /** A question waiting for the "send document online?" answer. */
    val consentAsk = mutableStateOf<String?>(null)
    private var docJob: kotlinx.coroutines.Job? = null
    private fun docKey(d: ai.abhify.android.docs.DocText) = d.name + ":" + d.chars

    /** Asks before text recognition reads scanned pages or an image (answer: true = read them, false = skip them). */
    data class OcrAsk(val name: String, val pages: Int, val retry: (Boolean) -> Unit)
    val ocrAsk = mutableStateOf<OcrAsk?>(null)
    fun answerOcr(allow: Boolean?, remember: Boolean) {
        val a = ocrAsk.value ?: return; ocrAsk.value = null
        if (remember && allow != null) g.ocrAllowed = allow
        if (allow != null) a.retry(allow)
    }
    val docProgress = mutableStateOf<String?>(null)

    fun attach(uri: android.net.Uri, ocr: Boolean? = null) {
        docJob?.cancel(); docError.value = null; docBusy.value = true
        docJob = viewModelScope.launch {
            try {
                attachment.value = withContext(Dispatchers.IO) { ai.abhify.android.docs.DocumentReader.read(g, uri, ocr) { docProgress.value = it }.doc }
                lastUris = listOf(uri); summarizeAttachment()                     // 8.11: automatic summary
            } catch (e: ai.abhify.android.docs.OcrNeeded) { ocrAsk.value = OcrAsk(e.name, e.pages) { allow -> attach(uri, allow) } }
            catch (e: ai.abhify.android.docs.DocumentException) { docError.value = e.message }
            catch (e: kotlinx.coroutines.CancellationException) { throw e }
            catch (e: Exception) { docError.value = "Couldn't read the document: ${e.message}" }
            finally { docBusy.value = false; docProgress.value = null }
        }
    }
    fun cancelAttach() { docJob?.cancel(); docBusy.value = false }

    // ------------------------------------------------------------------ 8.11 several files, Retry, automatic summary
    /** The files of the last attach, kept so a failed read can be retried. */
    private var lastUris: List<android.net.Uri> = emptyList()
    val canRetryAttach get() = lastUris.isNotEmpty()

    /** Reads up to [Documents.MAX_FILES] files on the phone one after another (progress "2 of 3"), joins them into one attachment
     *  and asks for a summary. A file that can't be read is named; the others still attach. Cancel stops the remaining files. */
    fun attachAll(uris: List<android.net.Uri>, ocr: Boolean? = null) {
        if (uris.isEmpty()) return
        if (uris.size == 1 && ocr == null) { lastUris = uris; attach(uris[0]); return }
        val list = uris.take(ai.abhify.android.docs.Documents.MAX_FILES); lastUris = list
        docJob?.cancel(); docError.value = null; docBusy.value = true
        docJob = viewModelScope.launch {
            val read = mutableListOf<ai.abhify.android.docs.DocText>(); val failed = mutableListOf<String>()
            try {
                list.forEachIndexed { i, uri ->
                    docProgress.value = "Reading file ${i + 1} of ${list.size} on this phone…"
                    try { read += withContext(Dispatchers.IO) { ai.abhify.android.docs.DocumentReader.read(g, uri, ocr ?: false) { p -> docProgress.value = "File ${i + 1} of ${list.size}: $p" }.doc } }
                    catch (e: kotlinx.coroutines.CancellationException) { throw e }
                    catch (e: Exception) { failed += (e.message ?: "a file couldn't be read") }
                }
                if (read.isNotEmpty()) attachment.value = ai.abhify.android.docs.Documents.combine(read)
                if (failed.isNotEmpty()) docError.value = (if (read.isEmpty()) "" else "Attached ${read.size}; not read: ") + failed.joinToString(" · ") +
                    if (uris.size > list.size) " (only ${list.size} files at a time)" else ""
                if (read.isNotEmpty()) summarizeAttachment()
            } finally { docBusy.value = false; docProgress.value = null }
        }
    }
    fun retryAttach() { val u = lastUris; if (u.isNotEmpty()) { docError.value = null; if (u.size == 1) attach(u[0]) else attachAll(u) } }

    /** Automatic summary right after a file is read (the normal chat path: local unless you allowed this file to go online). */
    private fun summarizeAttachment() {
        if (attachment.value != null && !generating.value) send(ai.abhify.android.docs.Documents.SUMMARY_REQUEST, skipActions = true)
    }
    fun removeAttachment() { attachment.value = null; docError.value = null; lastUris = emptyList() }

    /** Would the next answer leave the phone? (decides whether the document needs consent) */
    private fun nextIsOnline() = when (ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).first()) {
        is ai.abhify.android.ai.Route.Personal, ai.abhify.android.ai.Route.Server -> true
        else -> false
    }
    fun confirmDocConsent(ok: Boolean) {
        val q = consentAsk.value ?: return
        consentAsk.value = null
        if (ok) { attachment.value?.let { docConsent += docKey(it) }; send(q) }
    }

    /** 8.1.1: set when a typed "change the model" asks for the model picker; the main screen opens it and clears this. */
    val openModelPicker = mutableStateOf(false)
    fun send(textIn: String) { if (!g.prefs.getBoolean("has_chatted", false)) g.prefs.edit().putBoolean("has_chatted", true).apply(); send(textIn, skipActions = false) }   // 8.10: compact Home after the first chat
    /** [skipActions]: 8.0, after an AI-suggestion check found nothing (or was skipped), the chat answers as usual. */
    fun send(textIn: String, skipActions: Boolean) {
        val text = textIn.trim()
        if (text.isEmpty() || generating.value) return
        if (attachment.value == null && handleMusicText(text)) return                // 9.1: music control, on the phone only
        if (attachment.value == null && !skipActions && voiceState.handleTyped(text)) return   // 10.1.0-dev.3: typed = spoken: the same app actions
        if (attachment.value == null && !skipActions && assist.route(text)) return     // 10.3 P5/P6: ask when unsure, find-to-delete, apps, honest limits
        if (attachment.value == null && !skipActions && commandCenter(text)) return    // 10.0 dev.3: open a page, search, or a proposal
        guideOpen.value = if (attachment.value == null) guidePage(text) else null      // 10.0: "how do I ..." also gets an Open button
        if (attachment.value == null && !skipActions && proposeAction(text)) return   // 7.8: Abhi actions (off unless you turned them on)
        if (attachment.value == null && !skipActions && offerWorkflow(text)) return   // 9.7: "ask the research agent to …" offers a workflow
        if (attachment.value == null) ai.abhify.android.chat.Identity.answer(text, g.assistantName)?.let { answerByApp(text, it); return }   // 7.1.0-dev.2
        if (attachment.value == null) ai.abhify.android.chat.ModelSwitchIntent.parseRoute(text)?.let { if (routeCommand(text, it)) return }   // 8.11
        if (attachment.value == null) ai.abhify.android.chat.PhoneModelSwitch.parse(text)?.let { switchToNamedModel(text, it); return }   // 9.2 dev.8
        if (attachment.value == null && ai.abhify.android.chat.ModelSwitchIntent.matches(text)) {     // 8.1.1: "change the model" opens the picker
            answerByApp(text, ai.abhify.android.chat.ModelSwitchIntent.reply(ai.abhify.android.ai.ModelChoices.chipLabel(modelInputs())))
            openModelPicker.value = true; return
        }
        if (attachment.value == null && assist.holdFollowup(text)) return          // 10.3 P7: an online follow-up is shown rewritten first (never sent by itself)
        runCatching { suggestModelFor(text) }                                     // 9.1: a better installed phone model? (a tap, never automatic)
        attachment.value?.let { d -> if (nextIsOnline() && docKey(d) !in docConsent) { consentAsk.value = text; return } }
        if ((chatDocs.isNotEmpty() || chatWorkspace.value != null) && nextIsOnline() && contextKey() !in docConsent) {
            val what = listOfNotNull(if (chatDocs.isNotEmpty()) "the best-matching sections of ${chatDocs.size} selected document(s)" else null,
                chatWorkspace.value?.let { "the project's name and instructions and the relevant notes, open tasks and linked documents of the workspace \"${it.name}\" (bounded)" }).joinToString(" and ")
            consent.value = Consent(if (chatWorkspace.value != null) "Send workspace context online?" else "Send document passages online?",
                "To answer, $what (up to about 24,000 characters) will be sent with your question to " +
                    "${onlineDestination() ?: "the online AI"}. \"This phone\" answers with the local model instead; Cancel sends nothing.", onlineDestination() ?: "online AI") { dec ->
                when (dec) {
                    Decision.ONLINE -> { docConsent += contextKey(); send(text) }
                    Decision.DEVICE -> { messages += UiMsg(null, "user", text); answer(text, regenerate = false, force = ai.abhify.android.ai.Route.Device) }
                    Decision.CANCEL -> {}
                }
            }
            return
        }
        // Knowledge Chat online: only when allowed in the Knowledge Center, and then after this question (once per chat)
        if (knowledgeOnline.value && nextIsOnline() && knowledgeWanted(text, attachment.value != null) && contextKey(true) !in docConsent) {
            consent.value = Consent("Send knowledge passages online?",
                "To answer, the best-matching passages of your documents and saved knowledge (up to about 20,000 characters) will be sent with your question to " +
                    "${onlineDestination() ?: "the online AI"}. \"This phone\" answers with the local model instead; Cancel sends nothing.", onlineDestination() ?: "online AI") { dec ->
                when (dec) {
                    Decision.ONLINE -> { docConsent += contextKey(true); send(text) }
                    Decision.DEVICE -> { messages += UiMsg(null, "user", text); answer(text, regenerate = false, force = ai.abhify.android.ai.Route.Device) }
                    Decision.CANCEL -> {}
                }
            }
            return
        }
        tab.value = Tab.CHAT
        voice.stopSpeaking()
        val shownText = attachment.value?.let { "📎 ${it.name}\n\n$text" } ?: text
        messages += UiMsg(null, "user", shownText)
        answer(shownText, regenerate = false, question = text)
    }

    /** 10.3 P5-P7: the assistant's understanding (shared AssistCore rules) for typed and spoken text. */
    val assist by lazy { AssistState(this) }
    /** 10.3 P7: would the next answer come from an online model? */
    internal fun answersOnline() = nextIsOnline()
    /** 10.3 P5 "Search the web": this one question in Research mode (the existing web evidence path, with its online and privacy
     *  checks); the previous mode comes back after the answer. */
    internal fun researchOnce(text: String) {
        val prev = focus.value
        if (prev != ai.abhify.android.intel.Intelligence.Focus.RESEARCH) { setFocus(ai.abhify.android.intel.Intelligence.Focus.RESEARCH); restoreAfterAnswer = { setFocus(prev) } }
        send(text, skipActions = true)
    }

    /** 9.7 dev.4: the message asks for an agent in so many words: offer to plan it as a workflow (never started by itself). */
    val agentOffer = mutableStateOf<Pair<String, ai.abhify.android.agent.WorkflowCore.Offer>?>(null)
    /**
     * 10.0 dev.3: the command center (approved plan 2.2, D4/D5). The shared intent rules decide on the phone; nothing is
     * sent anywhere to decide. Opening a page and searching only read, so they run at once and say so; starting an AI task,
     * a project or a study plan are proposals: Projects opens with the name filled in (you tap Create), and tasks and
     * study plans are offered as an agent plan (nothing runs until Plan it, then Start).
     */
    val pages by lazy { ai.abhify.android.intel.Pages.load(g.context) }
    private fun commandCenter(text: String): Boolean {
        val it = ai.abhify.android.intel.IntentCore.classify(text, pages.list) ?: return false
        when (it["intent"]) {
            "open" -> {
                val id = it["target"] as String
                val key = pages.key(id) ?: run {                                        // 10.1.0-dev.3: say so instead of an AI guess
                    answerByApp(text, "${pages.label(id)} is in Abhify on Windows and the Web; this phone app doesn't have that page.")
                    return true
                }
                val (kind, name) = key.split(":")
                answerByApp(text, "Opened ${pages.label(id)}.")
                if (kind == "tab") { home(); tab.value = Tab.valueOf(name) } else go(Route.valueOf(name))
                return true
            }
            "search" -> {
                val q = it["query"] as String
                // 10.1.0-dev.3 (owner: wrong actions): "look up the capital of France" is a question, not a search of this phone.
                // Only clearly personal searches ("find my notes about…", "search my chats for…", "where did I save…") search here.
                if (it["scope"] == "all" && !ai.abhify.android.voice.AppActions.personalSearch(text)) return false
                answerByApp(text, "Searching for \u201c$q\u201d on this phone.")
                hub.query.value = q; go(Route.SEARCH); hub.search()
                return true
            }
            "project" -> {
                val name = it["name"] as String
                answerByApp(text, "Opened Projects with the name \u201c$name\u201d. Tap Create to make it.")
                projects.nameDraft.value = name; projects.openList()
                return true
            }
            "task", "study_plan" -> {
                val ask = if (it["intent"] == "study_plan") "ask the learning agent to create a learning plan for ${it["topic"]} over ${it["days"]} days"
                          else "ask the productivity agent to ${it["request"]}"
                return offerWorkflow(ask)                                                   // the offer card: nothing runs until Plan it, then Start
            }
        }
        return false
    }

    /** 10.0: the page a "how do I ..." question is about (shown as an Open button under the answer), when the phone has it. */
    val guideOpen = mutableStateOf<String?>(null)
    private fun guidePage(text: String): String? =
        runCatching { ai.abhify.android.intel.IntentCore.guideTarget(text, pages.list) }.getOrNull()?.takeIf { pages.key(it) != null }
    fun guideOpenLabel(): String? = guideOpen.value?.let { pages.label(it) }
    fun openGuidePage() {
        val id = guideOpen.value ?: return; guideOpen.value = null
        val (kind, name) = (pages.key(id) ?: return).split(":")
        if (kind == "tab") { home(); tab.value = Tab.valueOf(name) } else go(Route.valueOf(name))
    }

    private fun offerWorkflow(text: String): Boolean {
        val o = runCatching { ai.abhify.android.agent.WorkflowCore.workflowOffer(workspace.catalog, text, ai.abhify.android.agent.WorkflowEngine.PLATFORM) }.getOrNull() ?: return false
        agentOffer.value = text to o; return true
    }
    /** "Plan it": the plan is made and shown in Agents; nothing runs until Start. */
    fun acceptAgentOffer() { val (_, o) = agentOffer.value ?: return; agentOffer.value = null; workspace.plan(o.request, o.agent, "", "", true); go(Route.AGENTS) }
    /** "Just answer": the chat answers as usual. */
    fun declineAgentOffer() { val (t, _) = agentOffer.value ?: return; agentOffer.value = null; send(t, skipActions = true) }

    /** 7.8: a preview of one action from your own words, only when allowed (permission + that action's switch). Nothing is done yet. */
    private fun proposeAction(text: String): Boolean {
        if (!g.consent.allows("actions.propose.local")) return false                    // cheap check first: nothing to do when off
        val p = runCatching { actions.propose(text) }.getOrNull()
        if (p != null) { actionResult.value = null; actionUndo.value = null; actionProposal.value = p; return true }
        // 8.0: a multi-step plan ("plan my week", …): each allowed step is an ordinary proposal
        runCatching { actions.plan(text) }.getOrNull()?.let { pl -> planResult.value = null; actionPlan.value = pl; return true }
        // 8.0: one action suggested by the phone's own model (extra permission; request-like messages only). The chat continues
        // as usual when there is no suggestion, the model is busy or missing, or the user taps Skip.
        if (!runCatching { actions.wantsSuggestion(text) }.getOrDefault(false)) return false
        actionChecking.value = true; suggestText = text
        suggestJob = viewModelScope.launch {
            val s = withContext(Dispatchers.IO) {
                runCatching { actions.suggest(text) { prompt -> ai.abhify.android.learn.StudyAndroid.backgroundAi(g).complete(prompt, true, 160) } }.getOrNull()
            }
            if (!actionChecking.value) return@launch                                           // skipped meanwhile: the chat already answers
            actionChecking.value = false
            if (s != null) { actionResult.value = null; actionUndo.value = null; actionProposal.value = s } else send(text, skipActions = true)
        }
        return true
    }
    /** 8.0: stop waiting for a suggestion and let the chat answer as usual. */
    fun skipSuggestion() {
        if (!actionChecking.value) return
        actionChecking.value = false; suggestJob?.cancel(); suggestJob = null
        suggestText?.let { send(it, skipActions = true) }
    }
    /** 8.0: does the selected plan steps one by one (each logged and undoable on its own); unselected steps are declined. */
    @Suppress("UNCHECKED_CAST")
    fun applyPlan(selected: Set<Int>) {
        val pl = actionPlan.value ?: return
        val steps = pl["steps"] as List<Map<String, Any?>>
        viewModelScope.launch {
            val lines = withContext(Dispatchers.IO) {
                steps.mapIndexedNotNull { i, st ->
                    val id = st["id"] as? String ?: return@mapIndexedNotNull null
                    if (i !in selected) { runCatching { actions.decline(id) }; return@mapIndexedNotNull null }
                    runCatching { actions.apply(id, approved = true) }.fold({ "✓ ${st["preview"]}" }, { "✗ ${st["preview"]}: ${it.message ?: "failed"}" })
                }
            }
            planResult.value = lines.ifEmpty { listOf("No steps were selected. Nothing was changed.") }
        }
    }
    @Suppress("UNCHECKED_CAST")
    fun declinePlan() {
        val pl = actionPlan.value ?: return
        if (planResult.value == null) (pl["steps"] as List<Map<String, Any?>>).forEach { st -> (st["id"] as? String)?.let { runCatching { actions.decline(it) } } }
        actionPlan.value = null; planResult.value = null
    }
    fun applyAction() {
        val id = actionProposal.value?.get("id") as? String ?: return
        viewModelScope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { actions.apply(id, approved = true) } }
            r.onSuccess { @Suppress("UNCHECKED_CAST") val e = it["entry"] as Map<String, Any?>; actionResult.value = "✓ Done."; actionUndo.value = e["id"] as String }
                .onFailure { actionResult.value = "Not done: ${it.message ?: "unknown error"}" }
        }
    }
    fun declineAction() {
        val p = actionProposal.value ?: return
        if (actionResult.value == null) (p["id"] as? String)?.let { id -> runCatching { actions.decline(id) } }
        closeAction()
    }
    fun closeAction() { actionProposal.value = null; actionResult.value = null; actionUndo.value = null }
    fun undoLastAction() {
        val id = actionUndo.value ?: return
        viewModelScope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { actions.undo(id) } }
            actionUndo.value = null; actionResult.value = r.fold({ "Undone." }, { "Couldn't undo: ${it.message}" })
        }
    }

    /** 7.1.0-dev.2: "what is your name?" answered by the app with the current name (no model), shown, saved and spoken like an answer. */
    // ------------------------------------------------------------------ 8.11 switching by text or voice
    /** Set by a one-question switch; run once the next real answer has finished (restores the previous mode and provider). */
    private var restoreAfterAnswer: (() -> Unit)? = null

    /** "switch to Groq", "back to my phone model", "use Gemini for this question: …". Checks the provider is really ready
     *  (key, enabled, allowed model), online AI is allowed in Privacy and the phone is online; never claims a switch that
     *  didn't happen. The Privacy rules for what goes online are unchanged. Returns true when it handled the message. */
    private fun routeCommand(text: String, r: ai.abhify.android.chat.ModelSwitchIntent.Route): Boolean {
        val prevMode = aiMode.value; val prevTarget = onlineTargetSetting.value
        val current = ai.abhify.android.ai.ModelChoices.chipLabel(modelInputs())
        val label: String; val apply: () -> Unit
        if (r.target == "provider" || r.target == "family") {
            val p = if (r.target == "provider") Provider.entries.firstOrNull { it.id == r.value }
                else Provider.entries.firstOrNull { g.providerStore.usable(it) && g.providerStore.config(it).model.lowercase().contains(r.value) }
            val why = when {
                r.target == "family" && p == null -> "${if (r.value == "claude") "Claude" else "OpenAI / GPT"} isn't set up: none of your ready providers has such a model selected (Abhify connects Gemini, Groq and OpenRouter)"
                p == null -> "that provider isn't available in the Android app (Gemini, Groq and OpenRouter are)"
                !g.providerStore.usable(p) -> "${p.title} isn't ready: ${g.providerStore.problem(p) ?: "check it in AI providers"}"
                !g.onlineAllowed -> "online AI is turned off in Privacy"
                !online.value -> "the phone is offline"
                else -> null
            }
            if (why != null) { answerByApp(text, "I couldn't switch: $why. Still using **$current**."); return true }
            label = "${p!!.title} (${g.providerStore.config(p).model})"
            apply = { setOnlineTarget(p.id); setAiMode(AiMode.ONLINE) }
        } else {
            val m = activeModel() ?: run { answerByApp(text, "I couldn't switch: there is no AI model on this phone yet. Download one in Model Hub. Still using **$current**."); return true }
            // 9.2 dev.8: "fastest" = the smallest installed model, "best" = the largest (usually the most capable); one model runs at a time
            val inst = g.store.installed()
            val pick = if (r.target == "fastest" || r.target == "best") {
                (if (r.target == "fastest") inst.minByOrNull { it.sizeBytes } else inst.maxByOrNull { it.sizeBytes })?.takeIf { it.id != m.id }
            } else null
            if (pick != null && r.scope == "conversation") {
                val name = g.catalog.byId(pick.id)?.name ?: pick.id
                answerByApp(text, "Switching to **$name** on this phone (${if (r.target == "fastest") "the smallest, so the fastest" else "the largest, usually the most capable"} installed model). " +
                    "It loads now; if it can't start, ${m.name} stays.")
                viewModelScope.launch { pickModel(ai.abhify.android.ai.ModelChoices.deviceKey(pick.id)).join(); confirmSwitch(name, pick.id, m.name)
                    if (r.rest.isNotEmpty()) send(r.rest, skipActions = true) }
                return true
            }
            // 9.2 dev.9 (R5): already on the fastest/best installed model and already answering on the phone: nothing changes,
            // nothing reloads, and it says so (it said "Switched to …"). A better model that isn't installed is named, not fetched.
            // (emulator, dev.9: Auto with no usable online AI also answers on the phone; it stays Auto, it isn't moved to phone-only)
            val phoneAnswers = aiMode.value == AiMode.DEVICE || (aiMode.value == AiMode.AUTO &&
                runCatching { ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).first() is ai.abhify.android.ai.Route.Device }.getOrDefault(false))
            if (pick == null && (r.target == "fastest" || r.target == "best") && phoneAnswers && r.scope != "once") {
                val which = if (r.target == "fastest") "fastest" else "best"
                val rec = recommended()?.takeIf { r.target == "best" && it.id != m.id && inst.none { i -> i.id == it.id } &&
                    it.sizeMb.toLong() * 1048576L > (inst.firstOrNull { i -> i.id == m.id }?.sizeBytes ?: Long.MAX_VALUE) }
                answerByApp(text, "Already using the $which installed model (${m.name})." +
                    (if (inst.size <= 1) " It's the only model on this phone." else "") +
                    (rec?.let { " For this phone, Model Hub also offers **${it.name}** (${it.sizeMb} MB); it isn't downloaded." } ?: ""))
                if (r.rest.isNotEmpty()) send(r.rest, skipActions = true)
                return true
            }
            label = "this phone's model (${m.name})" + if (r.target == "fastest" || r.target == "best") ", the one model in use on this phone" else ""
            apply = { setAiMode(AiMode.DEVICE) }
        }
        apply()
        val restore = { setAiMode(prevMode); setOnlineTarget(prevTarget) }
        when (r.scope) {
            "once" -> { restoreAfterAnswer = restore; studio.message.value = "$label answers this question only."; send(r.rest, skipActions = true) }
            "next" -> { restoreAfterAnswer = restore; answerByApp(text, "Switched to **$label** for your next question.") }
            else -> {
                answerByApp(text, "Switched to **$label** for this conversation." + if (aiMode.value == AiMode.ONLINE) " What goes online still follows your Privacy settings." else "")
                if (r.rest.isNotEmpty()) send(r.rest, skipActions = true)
            }
        }
        return true
    }

    /** 9.2 dev.8 (owner): "switch to qwen 1.5b" by text or voice: the installed model with that name, answered by the app. */
    private fun switchToNamedModel(text: String, ask: ai.abhify.android.chat.PhoneModelSwitch.Ask) {
        val current = activeModel()?.name ?: "no phone model"
        val inst = g.store.installed().map { it.id to (g.catalog.byId(it.id)?.name ?: it.id) }
        val hits = ai.abhify.android.chat.PhoneModelSwitch.match(ask.name, inst)
        when {
            hits.size == 1 && hits[0] == g.store.activeId() && aiMode.value == AiMode.DEVICE ->
                answerByApp(text, "**$current** is already answering on this phone.").also { if (ask.rest.isNotEmpty()) send(ask.rest, skipActions = true) }
            hits.size == 1 -> {
                val name = inst.first { it.first == hits[0] }.second
                answerByApp(text, "Switching to **$name** on this phone. It loads now (a larger model takes longer); if it can't start, $current stays.")
                viewModelScope.launch { pickModel(ai.abhify.android.ai.ModelChoices.deviceKey(hits[0])).join(); confirmSwitch(name, hits[0], current)
                    if (ask.rest.isNotEmpty()) send(ask.rest, skipActions = true) }
            }
            hits.size > 1 -> answerByApp(text, "\"${ask.name}\" matches ${hits.size} models on this phone: " +
                hits.joinToString { h -> "**${inst.first { it.first == h }.second}**" } + ". Say which one (for example with its size). Still using **$current**.")
            else -> {
                val known = g.catalog.models.filter { c -> ai.abhify.android.chat.PhoneModelSwitch.match(ask.name, listOf(c.id to c.name)).isNotEmpty() }
                val have = if (inst.isEmpty()) "none yet" else inst.joinToString { "**${it.second}**" }
                answerByApp(text, (if (known.size == 1) "**${known[0].name}** isn't on this phone yet. Download it in Model Hub (${known[0].sizeMb} MB, once)."
                    else "I don't know a phone model called \"${ask.name}\".") + " Models on this phone: $have. Still using **$current**.")
            }
        }
    }

    /**
     * 9.2 dev.9 (R2): a larger model already installed on this phone (name, what to say to switch), for a suggestion only:
     * nothing is switched or downloaded by itself. Null when the model in use is the largest installed one.
     */
    private fun betterInstalledModel(): Pair<String, String>? {
        val active = g.store.activeId() ?: return null
        val inst = g.store.installed()
        val cur = inst.firstOrNull { it.id == active } ?: return null
        val big = inst.filter { it.sizeBytes > cur.sizeBytes }.maxByOrNull { it.sizeBytes } ?: return null
        val name = g.catalog.byId(big.id)?.name ?: big.id
        return name to ai.abhify.android.chat.PhoneModelSwitch.phrase(name)
    }

    /** 9.2 dev.9 (R5): an app message without a question (a switch that the runtime didn't confirm). */
    private fun appNote(reply: String) {
        messages += UiMsg(null, "assistant", reply, note = "Answered by the app")
        val c = conversationId.value
        if (!privateChat.value && c != null) viewModelScope.launch(Dispatchers.IO) { g.db.addMessage(c, "assistant", reply) }
    }

    /** 9.2 dev.9 (R5): after a by-name / fastest / best switch: only a switch the runtime confirmed is left unsaid; a failed one is said. */
    private fun confirmSwitch(name: String, id: String, before: String) {
        if (g.store.activeId() == id && engine.value is Engine.Ready) return
        appNote(modelPickError.value ?: "**$name** couldn't start. Still using **${activeModel()?.name ?: before}**.")
    }

    /** 10.1.0-dev.3: an app action's result as a chat reply. [question] null = a follow-up line for the same command; [toChat] false
     *  keeps the page the action opened (navigation). Saved like every answered-by-the-app turn (not in a private chat). */
    internal fun appReply(question: String?, reply: String, toChat: Boolean) {
        if (question == null) {
            messages += UiMsg(null, "assistant", reply, note = "Answered by the app")
            conversationId.value?.let { c -> if (!privateChat.value) viewModelScope.launch(Dispatchers.IO) { g.db.addMessage(c, "assistant", reply) } }
            if (toChat) tab.value = Tab.CHAT
            if (g.readAloud) voice.speak(reply)
            return
        }
        val keep = tab.value
        answerByApp(question, reply)
        if (!toChat) tab.value = keep
    }

    private fun answerByApp(question: String, reply: String) {
        tab.value = Tab.CHAT
        voice.stopSpeaking()
        messages += UiMsg(null, "user", question)
        messages += UiMsg(null, "assistant", reply, note = "Answered by the app")
        val voiceTurn = voiceState.active.value && voiceState.awaitingAnswer
        if (!privateChat.value) viewModelScope.launch {
            val c = withContext(Dispatchers.IO) {
                val c = conversationId.value ?: g.db.newConversation(question.take(60))
                g.db.addMessage(c, "user", question); g.db.addMessage(c, "assistant", reply); c
            }
            conversationId.value = c; g.prefs.edit().putLong("conversation", c).apply()
        }
        if (voiceTurn) voiceState.onAnswerDone(reply, true) else if (g.readAloud) voice.speak(reply)
    }

    /** 6.2: re-asks the last question with fresh live information (the cache is bypassed once). */
    fun refreshLive() { if (generating.value) return; refreshLiveNext = true; regenerate() }
    private var refreshLiveNext = false

    /** 6.2 live-information settings (Settings → Live information). News uses the existing news search; weather is on when
     *  asked (only the city name goes to Open-Meteo); exchange rates stay off until the user turns them on. */
    fun realtimeSettings() = ai.abhify.android.intel.RealtimeEngine.Settings(g.prefs.getBoolean("rt_enabled", true) && g.consent.allows("live.info.online"),   // 10.0 dev.4 (D10)
        g.prefs.getBoolean("rt_weather", true), g.prefs.getBoolean("rt_fx", false), g.prefs.getString("rt_place", "").orEmpty(),
        g.prefs.getString("rt_home", "INR").orEmpty().ifBlank { "INR" })
    fun setRealtime(key: String, value: Any) { if (key == "rt_enabled" && value is Boolean) runCatching { g.consent.set("live.info.online", value) }   // 10.0 dev.4 (D10): one switch
        g.prefs.edit { when (value) { is Boolean -> putBoolean(key, value); else -> putString(key, value.toString().take(80)) } }
        realtimeVersion.intValue++ }
    val realtimeVersion = androidx.compose.runtime.mutableIntStateOf(0)
    val realtime by lazy { ai.abhify.android.intel.RealtimeEngine(http = ::realtimeHttp, news = { q ->
        g.newsCenter.search(q, newsCenter.prefs.value).articles.map { a -> ai.abhify.android.intel.RealtimeEngine.NewsItem(a.title, a.publisher, a.url, a.publishedAt, a.summary) } },
        local = realtimeLocal).also { e -> e.onPlaceLearned = { p -> setRealtime("rt_place", p) } } }
    private val realtimeHosts = setOf("geocoding-api.open-meteo.com", "api.open-meteo.com", "api.frankfurter.dev")
    /** Only the fixed provider hosts, https, short timeouts, at most 256 KB (never a URL taken from retrieved content). */
    private suspend fun realtimeHttp(url: String): String = withContext(Dispatchers.IO) {
        val u = java.net.URL(url)
        require(u.protocol == "https" && u.host in realtimeHosts) { "host not allowed" }
        val c = u.openConnection() as java.net.HttpURLConnection
        try {
            c.connectTimeout = 6_000; c.readTimeout = 8_000; c.instanceFollowRedirects = false; c.useCaches = false
            c.setRequestProperty("User-Agent", "Abhify-Android (live information)")
            if (c.responseCode !in 200..299) error("HTTP ${c.responseCode}")
            c.inputStream.use { s -> val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(8192); var n = 0
                while (out.size() < 256 * 1024 && s.read(buf).also { n = it } > 0) out.write(buf, 0, n); out.toString("UTF-8") }
        } finally { c.disconnect() }
    }
    /** The user's own records and this phone's status, read from the app's stores (never model guesses). */
    private val realtimeLocal = object : ai.abhify.android.intel.RealtimeEngine.Local {
        override fun projects() = runCatching { g.db.workspaces().filter { !projects.isArchived(it.id) }.take(6).map { w ->
            val st = projects.meta(w.id).status; val open = g.db.tasks(w.id).count { !it.done }
            w.name to listOfNotNull(st.current.ifBlank { null }?.let { "Current: $it" }, st.next.firstOrNull()?.let { "Next: $it" },
                st.issues.firstOrNull()?.let { "Issue: $it" }, "$open open to-do(s)",
                st.updatedAt.takeIf { it > 0 }?.let { "status updated ${ai.abhify.android.intel.ProjectBrief.age(System.currentTimeMillis() - it)} ago" } ?: "no status recorded")
                .joinToString(" · ") } }.getOrDefault(emptyList())
        override fun tasks() = runCatching { val now = System.currentTimeMillis()
            g.db.workspaces().flatMap { w -> g.db.tasks(w.id).filter { !it.done }.map { t -> t to w.name } }
                .sortedBy { it.first.dueAt ?: Long.MAX_VALUE }.take(10).map { (t, ws) -> t.title to ("in $ws" + (t.dueAt?.let { d ->
                    if (d < now) " · overdue" else " · due " + java.text.SimpleDateFormat("d MMM", java.util.Locale.getDefault()).format(java.util.Date(d)) } ?: "")) } }
            .getOrDefault(emptyList())
        override fun system(): List<Pair<String, String>> {
            val am = g.context.getSystemService(android.content.Context.ACTIVITY_SERVICE) as android.app.ActivityManager
            val mi = android.app.ActivityManager.MemoryInfo().also { am.getMemoryInfo(it) }
            val free = g.context.filesDir.usableSpace
            return listOf("Memory (RAM)" to "%.1f GB free of %.1f GB%s".format(mi.availMem / 1e9, mi.totalMem / 1e9, if (mi.lowMemory) " (low)" else ""),
                "Storage" to "%.1f GB free".format(free / 1e9),
                "On-phone AI" to (activeModel()?.name?.let { "$it installed · ${g.backendLabel()}" } ?: "no local model installed"),
                "GPU / Ollama" to "GPU use isn't measured on the phone; Ollama runs in the desktop app on your PC, not on this phone")
        }
    }

    /** Re-asks the last question; the old answer is removed (and the removal syncs). */
    fun regenerate() {
        if (generating.value) return
        val lastUser = messages.lastOrNull { it.role == "user" } ?: return
        val lastAnswer = messages.lastOrNull()?.takeIf { it.role == "assistant" }
        if (lastAnswer != null) {
            messages.removeAt(messages.lastIndex)
            lastAnswer.dbId?.let { id -> viewModelScope.launch(Dispatchers.IO) { g.db.deleteMessage(id) } }
        }
        answer(lastUser.text, regenerate = true)
    }

    /** [force]: one explicit route (e.g. "Ask Groq instead" after a local failure); null = the user's routing. */
    private fun answer(text: String, regenerate: Boolean, question: String = if (text.startsWith("📎 ")) text.substringAfter("\n\n") else text,
                       force: ai.abhify.android.ai.Route? = null) {
        generating.value = true
        genJob = viewModelScope.launch {
            val idx = messages.size
            messages += UiMsg(null, "assistant", "", streaming = true)
            var conv: Long = -1
            val sb = StringBuilder()
            var source: Source? = null; var stats: String? = null; var failure: String? = null; var notice: String? = null
            var fact: String? = null; var attempt: Source? = null; var finish: String? = null; var finished = false
            var memUsed: List<String> = emptyList(); var srcs: List<String> = emptyList()
            var links: List<LiveLink> = emptyList(); var liveLine: String? = null; var webLinks: List<LiveLink> = emptyList()
            var citeSources: List<ai.abhify.android.intel.Citations.Src> = emptyList()      // 7.0.1: this answer's source registry
            var cloudHelpRoute: ai.abhify.android.ai.Route.Personal? = null                  // 9.2 dev.8: this one question goes to a provider
            var stoppedByUser = false; var noAnswer = false                                  // 9.2 dev.9 (R4, R2)
            val refreshLive = refreshLiveNext.also { refreshLiveNext = false }
            val voiceTurn = voiceState.active.value && voiceState.awaitingAnswer
            val end = AnswerEnd(idx, voiceTurn).also { currentEnd = it }            // 9.2 dev.9.1: finished exactly once (Stop watchdog)
            // 9.3.0 (emulator, debug APK: a crash after an early Stop): the answer's work is its own suspend lambda, so the
            // catch/finally below stay small. Inside one method they were copied onto every suspension point (~49k of the
            // method's 76k code units, 394 registers), and ART's interpreter aborted delivering the Stop there.
            val body: suspend () -> Unit = body@{
                val (c, history, memories, f) = if (privateChat.value) withContext(Dispatchers.IO) {
                    // private: the history is what is on screen; nothing is stored
                    Quad(-1L, ai.abhify.android.chat.Continuation.modelContext(messages.take(if (regenerate) idx - 1 else idx - 1).filter { it.text.isNotBlank() && !isMusicNote(it) }   // 9.1: music answers never reach a model
                        .map { ai.abhify.android.chat.Continuation.Turn(it.role, it.text, it.status) }, keepTrailingQuestion = false)      // 9.2 dev.9 (R3): no stopped/failed answers
                        .map { PromptBuilder.Msg(it.role, it.content) }, if (g.consent.allows("assistant.memories.local")) relevantMemories(question, recentContext(), mark = false) else emptyList(), null as String?)
                } else withContext(Dispatchers.IO) {
                    val c = conversationId.value ?: g.db.newConversation(text.take(60))
                    end.conv = c                     // 9.3.0: known at once, so the Stop watchdog can store a stopped reply (it had -1: nothing stored)
                    val cmd = if (regenerate || !g.memoriesEnabled) null else PromptBuilder.memoryCommand(question)
                    // "remember that …" is explicit, but anything sensitive, already saved or contradicting is not stored silently (9.6 B4)
                    val block = cmd?.let { ai.abhify.android.memory.MemoryReview.chatRememberBlock(it, g.db.memoryItems()) }
                    val f = cmd?.takeIf { block == null }
                    if (f != null) g.db.addMemoryItem(f, "General", 2, "remember:$c")              // provenance: the chat it was said in
                    if (block != null) notice = block
                    val all = g.db.messages(c)
                    // 9.2 dev.9 (R3): stopped, failed, empty and echo-only answers stay in the chat but aren't given back to the model
                    val history = ai.abhify.android.chat.Continuation.modelContext((if (regenerate) all.dropLast(1) else all)
                        .map { ai.abhify.android.chat.Continuation.Turn(it.role, it.content, it.status) }, keepTrailingQuestion = false).map { PromptBuilder.Msg(it.role, it.content) }
                    if (!regenerate) g.db.addMessage(c, "user", text)
                    Quad(c, history, if (g.consent.allows("assistant.memories.local")) relevantMemories(question, history.takeLast(4).joinToString("\n") { it.content.take(400) }) else emptyList(), f)
                }
                conv = c; fact = f
                if (c > 0) {
                    conversationId.value = c; g.prefs.edit().putLong("conversation", c).apply()
                    if (messages.getOrNull(idx - 1)?.role == "user" && !regenerate) refreshUserIds(c)
                }
                // an attached document: the whole text when it fits, else the most relevant sections (small budget on the phone's model)
                val d = attachment.value
                val consented = d != null && docKey(d) in docConsent
                fun doc(budget: Int) = d?.let { val e = ai.abhify.android.docs.Documents.excerpt(it.text, question, budget); PromptBuilder.Doc(it.name, e.text, e.whole, untrusted = true) }
                // selected library documents (RAG): only the best-matching sections, numbered for citations
                // v4.0: a workspace chosen as context adds its documents (imported or linked) to retrieval and its relevant notes/open tasks (bounded)
                val ws = chatWorkspace.value
                // Knowledge Chat: all documents + saved Knowledge items, when nothing more specific was chosen and the mode asks for it
                // 7.3 M1: consent for this answer (read now: a revoke applies at once)
                val allowDocs = g.consent.allows("assistant.documents.local"); val allowRecords = g.consent.allows("assistant.records.local")
                val knowledge = knowledgeWanted(question, d != null) && allowDocs
                // 5.6 My Friendly AI: a follow-up ("why?", "and the second one?") retrieves for the active topic, not just its own words
                val rq = ai.abhify.android.chat.Companion.retrievalQuery(question, history)
                val docIds = (chatDocs.toList() + (ws?.takeIf { allowDocs }?.let { w -> withContext(Dispatchers.IO) { g.db.workspaceDocIds(w.id) } } ?: emptyList()) +
                    (if (knowledge) withContext(Dispatchers.IO) { g.db.allDocs().map { it.id } } else emptyList())).distinct()
                // 5.1 Personal Intelligence: the project's recorded status (never inferred); 6.0: focus comes from the Brain plan below
                val wsParts = ws?.let { w -> withContext(Dispatchers.IO) {
                    val tasks = g.db.tasks(w.id)
                    listOfNotNull(projectBriefPart(w, tasks)) + ai.abhify.android.workspace.ContextOrchestrator.workspaceParts(w.name, g.db.notes(w.id), tasks, question) } } ?: emptyList()
                // Auto Intelligence: a question naming one of your projects gets that project's recorded status, on this phone only
                val mentioned = if (ws != null || !allowRecords || knowledgeMode.value == ai.abhify.android.docs.KnowledgeChat.Mode.NORMAL) null else withContext(Dispatchers.IO) {
                    ai.abhify.android.intel.ProjectBrief.mentioned(question, g.db.workspaces().filter { !projects.isArchived(it.id) }.map { it to it.name })
                        ?.let { w -> projectBriefPart(w, g.db.tasks(w.id)) } }
                // 5.5 Personal AI context finder in chat: for questions about your own material (Knowledge Auto rules) or a named
                // project, the relevant records (projects, to-dos, notes, saved knowledge/news, AI tasks) with freshness labels.
                // Memories and documents keep their own paths (MemoryKit, RAG). Local prompt only; listed under the answer.
                // 5.6: also plain chat questions about your own records ("my notes on …"); a relevance floor keeps loose matches out.
                // A workspace chat already carries its project's context, so it isn't repeated there.
                // 6.0 Personal AI Brain: one plan for this turn — the mode's real behaviour, intent, which personal context is
                // retrieved, whether recent web evidence is gathered (Research, online allowed), and honest notices
                // (app actions are matched only from the user's spoken words in VoiceState — never here)
                val brainPlan = ai.abhify.android.intel.Brain.plan(question, history, focus.value, knowledge, mentioned != null, ws != null,
                    g.onlineAllowed && online.value)
                val detection = brainPlan.detection
                val personal = if (!brainPlan.contextFinder || !allowRecords) emptyList() else withContext(Dispatchers.IO) { runCatching {
                    brain.resolve(rq, ai.abhify.android.intel.ContextResolver.chatMinShared(question)).items.filter { it.record.source in CHAT_CONTEXT_SOURCES }.take(5) }.getOrDefault(emptyList()) }
                val personalPart = personal.takeIf { it.isNotEmpty() }?.let { ai.abhify.android.workspace.ContextOrchestrator.Part(
                    "your records (context finder: sources with dates; use only if relevant)", ai.abhify.android.intel.ContextResolver.block(it, 900)) }
                val wsLocal = ai.abhify.android.workspace.ContextOrchestrator.build(listOfNotNull(mentioned, personalPart) + wsParts, if (personalPart != null) 1800 else 1200)
                val wsOnline = ai.abhify.android.workspace.ContextOrchestrator.build(wsParts, 4000)
                // 6.0 Research: recent public sources from the existing news search (the question goes to Google News only in Research
                // mode with online access on); dated, cited as [W#], the same evidence for the phone's and the online model
                // 9.0 AI Privacy Firewall: online search and live lookups run only for a question with nothing personal or unclear in it
                val pfQuestion = ai.abhify.android.privacy.PrivacyFirewall.classify(question, g.privateTerms())
                val searchAllowed = pfQuestion.classification == ai.abhify.android.privacy.PrivacyFirewall.PUBLIC
                if (!searchAllowed && (brainPlan.web || ai.abhify.android.intel.Realtime.resolve(question).any { it.external })) {
                    val d = ai.abhify.android.privacy.PrivacyFirewall.Decision(false, pfQuestion.classification, pfQuestion.reasons)
                    ai.abhify.android.privacy.PrivacyFirewall.record("search", d)
                    notice = listOfNotNull(notice, "🔒 " + ai.abhify.android.privacy.PrivacyFirewall.blockMessage(d, search = true)).joinToString(" · ")
                }
                val webItems = if (!brainPlan.web || !searchAllowed) emptyList() else withContext(Dispatchers.IO) { runCatching {
                    g.newsCenter.search(rq.take(120), newsCenter.prefs.value).articles.take(6) }.getOrDefault(emptyList()) }
                val webNow = System.currentTimeMillis()
                fun webCtx(max: Int) = webItems.takeIf { it.isNotEmpty() }?.let { ai.abhify.android.intel.Brain.EVIDENCE_RULES + "\n" +
                    ai.abhify.android.intel.Brain.evidenceBlock(it.map { a -> ai.abhify.android.intel.Brain.Evidence(a.title, a.publisher, a.url, a.publishedAt, a.summary) }, webNow).take(max) }
                if (brainPlan.web && webItems.isEmpty()) notice = listOfNotNull(notice, "🌐 No recent sources found for this; the answer may be out of date.").joinToString(" · ")
                // 6.2 Real-Time Intelligence: the live categories this question needs (same for typed and spoken questions), retrieved
                // through approved connectors whatever model answers; Research's own news evidence is kept and numbered first
                val liveNeeds = ai.abhify.android.intel.Realtime.resolve(question, brainPlan.detection.focus == ai.abhify.android.intel.Intelligence.Focus.RESEARCH)
                    .filter { allowRecords || it.external || it == ai.abhify.android.intel.Realtime.Category.SYSTEM }
                    .filter { searchAllowed || !it.external }.toSet()   // 7.3 M1; 9.0: no external lookup with a personal question
                val live = if (liveNeeds.isEmpty()) null else {
                    messages[idx] = UiMsg(null, "assistant", "", streaming = true, live = if (liveNeeds.any { it.external }) "🌐 Checking current information…" else "🗂 Reading your records…")
                    searching.value = true
                    try { realtime.gather(question, liveNeeds, realtimeSettings(), online.value, refreshLive, skipNews = brainPlan.web, webOffset = webItems.size) }
                    finally { searching.value = false }
                }
                val liveExternal = live?.external.orEmpty()
                // 7.1.0: current information was needed but none could be retrieved: the app answers honestly and the
                // model is not asked (an offline model would invent today's weather or news from old knowledge)
                val externalNeeded = liveNeeds.filter { it.external }
                val liveMissing = externalNeeded.isNotEmpty() && liveExternal.isEmpty() && webItems.isEmpty()
                // 9.2 dev.8 cloud help (owner: ask each time): the question is public here (external lookups run only for those)
                if (liveMissing) cloudHelpProvider()?.let { p ->
                    if (askOnline(p.title, ai.abhify.android.chat.CloudHelp.REASON_LIVE, sent = question)) {
                        cloudHelpRoute = ai.abhify.android.ai.Route.Personal(p); liveLine = "☁ Current information: asked ${p.title}"
                    }
                }
                if (liveMissing && cloudHelpRoute == null) {
                    sb.append(ai.abhify.android.intel.Realtime.unavailableReply(externalNeeded, live?.notes.orEmpty(), online.value))
                    source = Source(Source.Kind.DEVICE, "Abhify (live information unavailable)"); finished = true
                    liveLine = "⚠ Current information unavailable"
                    ai.abhify.android.device.VoiceLog.add("live", "unavailable: ${externalNeeded.joinToString { it.name }}")
                    return@body
                }
                // 8.11: a weather-only question is answered by the app from the Open-Meteo reading (WeatherCore), never by the
                // model, so it can't send the user to a website or misquote the numbers
                if (externalNeeded == listOf(ai.abhify.android.intel.Realtime.Category.WEATHER) && liveNeeds.size == 1) {
                    val wx = liveExternal.firstNotNullOfOrNull { it.weather }?.let { ai.abhify.android.intel.WeatherCore.reply(question, it) }.orEmpty()
                    if (wx.isNotEmpty()) {
                        sb.append(wx); source = Source(Source.Kind.DEVICE, "Abhify (live weather)"); finished = true
                        liveLine = "🌤 Live weather · Open-Meteo"
                        return@body
                    }
                }
                citeSources = webItems.mapIndexed { i, a -> ai.abhify.android.intel.Citations.Src("W${i + 1}", a.title, a.publisher, ai.abhify.android.intel.Realtime.validUrl(a.url), a.summary,
                        a.publishedAt.takeIf { it > 0 }, webNow) } +
                    live?.items.orEmpty().map { e -> ai.abhify.android.intel.Citations.Src(e.id, e.title, e.publisher, e.url, e.snippet, e.publishedAt, e.retrievedAt) }
                webLinks = webItems.mapIndexed { i, a -> LiveLink("[W${i + 1}] ${a.publisher}", ai.abhify.android.intel.Realtime.validUrl(a.url), a.title + " · " +
                    (if (a.publishedAt > 0) "published ${ai.abhify.android.intel.Realtime.age(System.currentTimeMillis() - a.publishedAt)} ago" else "date not given") + " · Research") }
                brainPlan.notices.filter { n -> !(liveExternal.isNotEmpty() && n.startsWith("🌐 This may need current information")) }
                    .forEach { n -> notice = listOfNotNull(notice, n).joinToString(" · ") }
                if (live != null) {
                    liveLine = when (live.state) { "verified" -> "✓ Sources checked"; "cached" -> "🕘 Using cached information"; "partial" -> "◐ Some live information found"
                        else -> "⚠ Live information unavailable" } + live.missing.takeIf { it.isNotEmpty() }?.let { m -> " · couldn't check: " + m.joinToString { it.label } }.orEmpty() +
                        (if (live.items.any { it.sourceId == "google-news" }) " · topic searched on Google News" else "")   // disclosed: what left the phone
                    links = live.items.map { e -> LiveLink("[${e.id}] ${e.publisher}", e.url, e.title + " · " + (e.publishedAt?.let { "published ${ai.abhify.android.intel.Realtime.age(System.currentTimeMillis() - it)} ago" }
                        ?: "date not given") + " · " + if (e.freshness == ai.abhify.android.intel.Realtime.Freshness.CACHED) "cached" else "retrieved just now") }
                }
                ai.abhify.android.intel.Brain.routeAdvice(brainPlan.detection.focus, !nextIsOnline(), g.providerStore.priority.any(g.providerStore::usable), g.onlineAllowed)
                    ?.let { a -> notice = listOfNotNull(notice, a).joinToString(" · ") }
                val t0 = System.currentTimeMillis()
                searching.value = docIds.isNotEmpty() || knowledge                            // 5.3 neural core: SEARCHING while retrieval runs
                val docHits = try { if (docIds.isEmpty()) emptyList() else withContext(Dispatchers.IO) {
                    ai.abhify.android.docs.RagIndex.retrieve(g.db, docIds, rq, 8, g.embedder(), ai.abhify.android.docs.EmbeddingManager.MIN_COSINE) } }
                    finally { searching.value = false }
                val itemHits = if (!knowledge) emptyList() else ai.abhify.android.docs.Library.search(
                    ai.abhify.android.docs.KnowledgeChat.itemChunks(life.vault.map { Triple(it.id, it.title, it.body) }), rq, 2)
                val hits = ai.abhify.android.docs.KnowledgeChat.merge(docHits, itemHits, 8)
                android.util.Log.i("AbhifyRag", "retrieval ${System.currentTimeMillis() - t0} ms: ${hits.size} passages from ${docIds.size} documents (semantic=${g.embeddings.let { it.installed() && g.semanticEnabled }})")
                if (knowledge && hits.isEmpty()) notice = ai.abhify.android.docs.KnowledgeChat.NOTHING_FOUND
                val useRag = docIds.isNotEmpty() || knowledge
                val localCtx = ai.abhify.android.docs.Library.context(hits, maxOf(600, g.memoryProfile().first.localDocChars - wsLocal.text.length))
                val onlineCtx = ai.abhify.android.docs.Library.context(hits, 20_000)
                // 9.6 dev.2: personal context gets what the documents left (not with an attached file, not in a project chat,
                // which is scoped to its project); local prompt only
                val pc = if (d != null || ws != null) ai.abhify.android.chat.PersonalContext.Result.NONE else personalContext(question, rq, c, history.size,
                    brainPlan.profile.historyMessages, g.memoryProfile().first.localDocChars - wsLocal.text.length - localCtx.text.length)
                // knowledge goes online only when allowed in the Knowledge Center, and then after consent (as documents always did)
                val docsConsented = contextKey(knowledge) in docConsent && (!knowledge || g.consent.allows("assistant.documents.online"))
                // a project (workspace) chat: its instructions are added; personal memories only if the project allows them
                val project = ws?.let { projects.meta(it.id) }
                ai.abhify.android.intel.Intelligence.trace(detection)?.let { t -> notice = listOfNotNull(t, notice).joinToString(" · ") }
                // 7.3 M1: a new install hasn't decided about memories yet: say so once per answer, with where to choose
                if (g.consent.undecided().contains("assistant.memories.local") && !memoryNoteShown) {   // 9.2 dev.8: once, not under every answer
                    memoryNoteShown = true
                    notice = listOfNotNull(notice, "🧠 Your saved memories weren't used: choose in Settings → Privacy").joinToString(" · ")
                }
                if (!g.consent.ok()) notice = listOfNotNull(notice, "⚠️ Privacy settings couldn't be read: none of your personal data was used (Settings → Privacy)").joinToString(" · ")
                correctionOffer(question, history, project?.useMemory == false)?.let { n -> notice = listOfNotNull(notice, "🧠 $n").joinToString(" · ") }   // 9.6 dev.3
                // 5.6 companion layer: personality, earlier-turn summary, follow-up context (online: only with chat history allowed)
                val win = brainPlan.profile.historyMessages
                val stale = if (brainPlan.intent == ai.abhify.android.intel.Brain.Intent.FRESH_INFO && webItems.isEmpty() && liveExternal.isEmpty()) ai.abhify.android.intel.Brain.STALE_WARNING else ""
                val liveNow = System.currentTimeMillis()
                fun evidenceCtx(max: Int, online: Boolean): String? = listOfNotNull(webCtx(max),
                    live?.let { r -> if (online) ai.abhify.android.intel.Realtime.assemble(r.copy(items = r.external), liveNow, max) +
                        (if (r.local.isNotEmpty()) "(The user's own records and phone status were used on the phone only and are not shown here.)" else "")
                        else ai.abhify.android.intel.Realtime.assemble(r, liveNow, max) }?.ifBlank { null }).joinToString("\n\n").ifBlank { null }
                // 7.3.2: the prompts come from ChatPromptAssembler (pure, unit-tested, byte-identical to the 7.3.1 composition)
                val promptInputs = ai.abhify.android.chat.ChatPromptAssembler.Inputs(
                    assistantName = g.assistantName, question = question, history = history, memories = memories, userName = g.userName,
                    grants = ai.abhify.android.chat.ChatPromptAssembler.Grants(
                        nameLocal = g.consent.allows("assistant.preferences.local"), nameOnline = g.consent.allows("assistant.preferences.online"),
                        historyOnline = g.consent.allows("assistant.chat_history.online"), memoriesOnline = g.shareMemoriesOnline,
                        docsConsented = docsConsented, attachmentConsented = consented),
                    effectiveInstructions = g.effectiveInstructions(),
                    intelligenceInstructions = ai.abhify.android.intel.Intelligence.instructions(detection, responsePrefs.value) +
                        ai.abhify.android.intel.AppGuide.block(question, guideSections),          // 8.9: questions about the app get the guide
                    voiceInstruction = if (voiceTurn) voiceSettings.value.conversationInstruction() else null,
                    project = ws?.let { w -> ai.abhify.android.chat.ChatPromptAssembler.Project(w.name, project!!.instructions, project.useMemory) },
                    historyWindow = win, staleWarning = stale,
                    docs = ai.abhify.android.chat.ChatPromptAssembler.Docs(useRag = useRag, knowledge = knowledge, workspaceName = ws?.name,
                        workspacePartsPresent = wsParts.isNotEmpty(), localRagText = localCtx.text, onlineRagText = onlineCtx.text,
                        workspaceLocalText = listOf(wsLocal.text, pc.text).filter { it.isNotBlank() }.joinToString("\n\n"), workspaceOnlineText = wsOnline.text,
                        attachedLocal = doc(g.memoryProfile().first.localDocChars), attachedOnline = doc(24_000)),
                    evidenceLocal = evidenceCtx(900, online = false), evidenceOnline = evidenceCtx(2400, online = true))
                val assembled = ai.abhify.android.chat.ChatPromptAssembler.assemble(promptInputs)
                val mems = assembled.memoriesUsed
                memUsed = mems.map { ai.abhify.android.chat.PersonalContext.withWhy(it, question) }     // 9.6 dev.2: and why
                val local = assembled.local
                // 9.0 AI Privacy Firewall (owner: strict): what may go online is built here from provenance-tagged parts only: Abhi's
                // generic instructions, public live results and the current question. Name, history, memories, documents, projects
                // and attachments are never added (whatever the older online-sharing switches say). The firewall decides; only an
                // allowed list of messages is approved for the provider gateway.
                val generic = PromptBuilder.buildNamed(g.assistantName, question, emptyList(), emptyList(), "", onDevice = false).first().content +
                    listOf(ai.abhify.android.intel.Intelligence.instructions(detection, responsePrefs.value), if (voiceTurn) voiceSettings.value.conversationInstruction() else null,
                        if (cloudHelpRoute != null) ai.abhify.android.chat.CloudHelp.LIVE_NOTE else null)
                        .filterNotNull().joinToString("") { if (it.isBlank()) "" else "\n\n" + it.trim() }
                val publicLive = evidenceCtx(2400, online = true)
                val pfItems = listOfNotNull(ai.abhify.android.privacy.PrivacyFirewall.Item("system_generic", generic),
                    publicLive?.let { ai.abhify.android.privacy.PrivacyFirewall.Item("public_live", it) },
                    ai.abhify.android.privacy.PrivacyFirewall.Item("user_message", question))
                val pfDecision = ai.abhify.android.privacy.PrivacyFirewall.decide(pfItems, g.privateTerms())
                val onlinePrompt = listOf(PromptBuilder.Msg("system", generic + (publicLive?.let { "\n\n" + it } ?: "")), PromptBuilder.Msg("user", question))
                if (pfDecision.allowed) ai.abhify.android.privacy.PrivacyFirewall.approve(onlinePrompt.map { it.content })
                val wantsOnline = cloudHelpRoute != null || (force?.let { it !is ai.abhify.android.ai.Route.Device } ?: nextIsOnline())
                if (wantsOnline) ai.abhify.android.privacy.PrivacyFirewall.record(if (pfDecision.allowed) "online AI" else "(not sent)", pfDecision, consent = pfDecision.allowed)
                if (wantsOnline && !pfDecision.allowed)
                    notice = listOfNotNull(notice, "🔒 " + ai.abhify.android.privacy.PrivacyFirewall.blockMessage(pfDecision)).joinToString(" · ")
                // final check before anything can leave the phone: a problem here is a bug upstream, so nothing is sent online
                val onlineProblems = ai.abhify.android.chat.ChatPromptAssembler.validateOnline(promptInputs, onlinePrompt)
                if (onlineProblems.isNotEmpty()) android.util.Log.w("AbhifyPrivacy", "online prompt refused: ${onlineProblems.joinToString()}")
                if (knowledge && nextIsOnline() && !docsConsented && force != ai.abhify.android.ai.Route.Device)
                    notice = listOfNotNull(notice, "🔒 Your knowledge stayed on this phone (online answers can't use it: Knowledge Center)").joinToString(" · ")
                // 6.0: the mode's settings for the phone's model (length, creativity); which AI answers is unchanged
                g.hybrid.tuneNext(ai.abhify.android.ai.HybridAi.Tuning(brainPlan.profile.deviceMaxTokens, brainPlan.profile.temperature))
                ai.abhify.android.device.VoiceLog.add("model", "generate (route ${if (force != null) force.javaClass.simpleName else "auto"})")
                // 9.0 Ask before sending online: Auto and the online backup ask first (Online mode is the user's own choice)
                val askNeeded = wantsOnline && pfDecision.allowed && askBeforeOnline.value && force == null && aiMode.value != ai.abhify.android.ai.AiMode.ONLINE &&
                    cloudHelpRoute == null                                                       // cloud help has just asked
                // 9.2 dev.8: cloud help that the firewall stops: the honest "unavailable" reply, never the phone's model guessing today
                if (cloudHelpRoute != null && (!pfDecision.allowed || onlineProblems.isNotEmpty())) {
                    sb.append(ai.abhify.android.intel.Realtime.unavailableReply(externalNeeded, live?.notes.orEmpty(), online.value))
                    source = Source(Source.Kind.DEVICE, "Abhify (live information unavailable)"); finished = true
                    liveLine = "⚠ Current information unavailable"
                    return@body
                }
                cloudHelpRoute?.let { r -> notice = listOfNotNull(notice, ai.abhify.android.chat.CloudHelp.note(r.provider.title, live = true)).joinToString(" · ") }
                val approvedOnline = !askNeeded || askOnline(onlineTargetLabel())
                if (askNeeded && !approvedOnline) notice = listOfNotNull(notice, "📱 Answered on this phone (you chose not to send it online)").joinToString(" · ")
                val flow = if (cloudHelpRoute != null) g.hybrid.generateOn(cloudHelpRoute!!, local, onlinePrompt)    // 9.2 dev.8: this question only
                    else if (onlineProblems.isNotEmpty() || (wantsOnline && (!pfDecision.allowed || !approvedOnline))) g.hybrid.generateOn(ai.abhify.android.ai.Route.Device, local, local)   // 7.3.2; 9.0: blocked or declined -> this phone
                    else if (force != null) g.hybrid.generateOn(force, local, onlinePrompt) else g.hybrid.generate(local, onlinePrompt, routeInputs())
                var lastPaint = 0L                                              // 8.9: the streaming text is redrawn at most every 60 ms
                val onEvent: suspend (ChatEvent) -> Unit = { e ->
                    when (e) {
                        is ChatEvent.Attempt -> { attempt = e.source; messages[idx] = UiMsg(null, "assistant", sb.toString(), e.source, notice, streaming = true, live = liveLine) }
                        is ChatEvent.Token -> { sb.append(e.text)
                            val now = android.os.SystemClock.uptimeMillis()
                            if (now - lastPaint >= STREAM_PAINT_MS) {                       // (the final answer is always written after the stream)
                                lastPaint = now; val so = sb.toString()
                                messages[idx] = UiMsg(null, "assistant", so, attempt, notice, streaming = true, live = liveLine)
                                if (voiceTurn) voiceState.onPartialAnswer(sb.toString())   // 5.6: speak finished sentences while generating
                            } }
                        is ChatEvent.Notice -> { notice = e.text; messages[idx] = UiMsg(null, "assistant", sb.toString(), null, notice, streaming = true) }
                        is ChatEvent.Done -> { source = e.source; finish = e.finish; finished = true
                            if (!e.source.cloud) runCatching { ai.abhify.android.ai.SpeedStats.record(g.prefs, e.source.model, e.tokensPerSecond, e.firstTokenMs?.let { it / 1000.0 }) }   // 8.8
                            if (!e.source.cloud) e.tokensPerSecond?.let { tps -> runCatching { ai.abhify.android.device.PerfCenter.record(g.prefs, "model", tps,   // 10.2 (P5)
                                "${e.source.model} · first words after ${e.firstTokenMs?.let { "%.1f s".format(it / 1000.0) } ?: "–"}") } }
                            if (useRag && (!e.source.cloud || docsConsented)) srcs = (if (e.source.cloud) onlineCtx else localCtx).sources.mapIndexed { i, c -> "[S${i + 1}] ${c.where}" }
                            srcs = srcs + (if (e.source.cloud) wsOnline else wsLocal).parts.filter { !it.first.startsWith("your records") }.map { "📝 ${it.first}" } +
                                (if (e.source.cloud) emptyList() else personal.map { "🧭 ${it.record.source.label}: ${it.record.title.take(50)} (${it.freshness.label})" } + pc.labels) +
                                webItems.mapIndexed { i, a -> "🌐 [W${i + 1}] ${a.publisher}: ${a.title.take(60)}" + (if (a.publishedAt > 0) " (${ai.abhify.android.intel.ProjectBrief.age(webNow - a.publishedAt)} ago)" else "") }
                            if (e.source.cloud) links = links.filter { it.label.startsWith("[W") }       // own records weren't sent online
                            if (e.source.cloud && !g.shareMemoriesOnline) memUsed = emptyList()
                            stats = e.tokensPerSecond?.let { "%.1f tokens/s".format(it) }; if (!e.source.cloud) engine.value = Engine.Ready(g.backendLabel())
                            e.tokensPerSecond?.let { tps -> lastSpeed.value = LastSpeed(e.source.label, tps, e.source.cloud) } }
                        is ChatEvent.Failed -> { failure = e.message; source = e.source }
                    }
                }
                flow.collect { onEvent(it) }
                // 9.2 dev.8 cloud help (owner: ask each time): the phone's model failed, gave nothing or only declined. A public
                // question (firewall) may then go to the provider, this once; the AI mode doesn't change, so the next message is local.
                val phoneAnswered = (source ?: attempt)?.cloud != true
                val declined = phoneAnswered && ai.abhify.android.chat.CloudHelp.refusal(sb.toString())
                // 9.2 dev.9 (R2): an answer that only repeats the question is no answer (0.5B on Hinglish); said as such, not as a refusal
                val echoed = phoneAnswered && !declined && sb.isNotBlank() && ai.abhify.android.chat.CloudHelp.echo(question, sb.toString())
                var helped = false
                if (cloudHelpRoute == null && phoneAnswered && (declined || echoed || sb.isBlank()) && pfDecision.allowed && onlineProblems.isEmpty()) {
                    cloudHelpProvider()?.let { p ->
                        val why = when { declined -> ai.abhify.android.chat.CloudHelp.REASON_REFUSED; echoed -> ai.abhify.android.chat.CloudHelp.REASON_ECHO
                            else -> ai.abhify.android.chat.CloudHelp.REASON_FAILED }
                        if (askOnline(p.title, why, sent = question)) {
                            // 9.2 dev.9: the firewall again on the exact payload, right before it goes (nothing changed = same verdict)
                            val recheck = ai.abhify.android.privacy.PrivacyFirewall.decide(pfItems, g.privateTerms())
                            if (recheck.allowed && ai.abhify.android.chat.ChatPromptAssembler.validateOnline(promptInputs, onlinePrompt).isEmpty()) {
                                ai.abhify.android.privacy.PrivacyFirewall.record("online AI", recheck, consent = true)
                                sb.clear(); failure = null; finished = false; source = null; finish = null; stats = null; helped = true
                                notice = listOfNotNull(notice, ai.abhify.android.chat.CloudHelp.note(p.title, live = false)).joinToString(" · ")
                                g.hybrid.generateOn(ai.abhify.android.ai.Route.Personal(p), local, onlinePrompt).collect { onEvent(it) }
                            } else notice = listOfNotNull(notice, "🔒 " + ai.abhify.android.privacy.PrivacyFirewall.blockMessage(recheck)).joinToString(" · ")
                        }
                    }
                }
                if (echoed && !helped) {
                    noAnswer = true                                                     // kept visible; never used as context (R3)
                    notice = listOfNotNull(notice, "⚠ The model only repeated your question" + (betterInstalledModel()?.let { (name, say) ->
                        ". $name is on this phone and usually answers this better: say \"$say\" and ask again" } ?: "")).joinToString(" · ")
                } else if (declined && !helped) betterInstalledModel()?.let { (name, say) ->
                    notice = listOfNotNull(notice, "💡 $name is on this phone and may answer this: say \"$say\" and ask again").joinToString(" · ") }
            }
            try {
                body()
            } catch (e: kotlinx.coroutines.CancellationException) { stoppedByUser = true; throw e        // 9.2 dev.9 (R4): Stop
            } catch (e: Throwable) {
                ai.abhify.android.device.VoiceLog.add("answer", "failed: ${e.javaClass.simpleName}")
                // 7.1.1: any unexpected failure while preparing or receiving the answer is shown as a message, never a crash
                android.util.Log.w("AbhifyChat", "answer failed: ${e.javaClass.simpleName}")
                failure = "The answer couldn't be completed (${e.javaClass.simpleName}${e.message?.let { ": " + it.take(120) } ?: ""}). Try again."
            } finally {
                // 9.2 dev.9.1: the end of the answer is a separate, non-suspending function (emulator: after Stop this block
                // never completed inside the very large interpreted answer method, so the app stayed "Thinking" for good)
                finishAnswer(end.also { it.conv = conv }, sb.toString(), failure, finished, finish, stoppedByUser, noAnswer, notice, fact, stats,
                    source ?: attempt, source != null, citeSources, memUsed, srcs, links + webLinks, liveLine)
            }
        }
    }

    /** 9.2 dev.9.1: one answer's place in the chat; [done] makes sure it is finished (shown, stored) exactly once. */
    private class AnswerEnd(val idx: Int, val voiceTurn: Boolean) { @Volatile var conv: Long = -1; val done = java.util.concurrent.atomic.AtomicBoolean(false) }
    @Volatile private var currentEnd: AnswerEnd? = null

    /**
     * The end of an answer, whatever happened (complete, failed, stopped): shows it, stores it once and frees the chat.
     * Never suspends and never throws, so `generating` always goes back to false; the database write runs separately.
     * Called from answer()'s finally, or by the Stop watchdog if that never comes ([AnswerEnd.done] keeps it to one).
     */
    private fun finishAnswer(end: AnswerEnd, rawText: String, failure: String?, finished: Boolean, finish: String?, stoppedByUser: Boolean, noAnswer: Boolean,
                             notice0: String?, fact: String?, stats: String?, by: Source?, sourced: Boolean,
                             citeSources: List<ai.abhify.android.intel.Citations.Src>, memUsed: List<String>, srcs: List<String>, links: List<LiveLink>, liveLine: String?) {
        if (!end.done.compareAndSet(false, true)) return
        var notice = notice0
        var answer = ""; var status: String? = null; var kept = ""
        runCatching {
            // the complete text received, whatever happened: nothing is dropped or shortened before storing, except that
            // 7.0.1 citation integrity keeps only citations backed by this answer's sources (and removes invented links)
            val raw = rawText.trim()
            val (checked, cite) = runCatching { if (citeSources.isNotEmpty() || ai.abhify.android.intel.Citations.MARK.containsMatchIn(raw))
                ai.abhify.android.intel.Citations.check(raw, citeSources) else raw to null }.getOrElse { raw to null }
            cite?.summary()?.let { s -> notice = listOfNotNull(notice, s).joinToString(" · ") }
            val (answer0, unverified) = runCatching { if (citeSources.isEmpty()) ai.abhify.android.intel.Citations.labelUnverified(checked) else checked to emptyList() }
                .getOrElse { checked to emptyList() }
            // 8.0: an answer that claims "Task created" / "I've scheduled …" (no tool runs in chat) gets an honest note
            answer = runCatching { ai.abhify.android.agent.OsCore.honestAnswer(answer0, emptyList()).first }.getOrElse { answer0 }
            if (unverified.isNotEmpty()) notice = listOfNotNull(notice, "🔎 ${unverified.size} source link${if (unverified.size > 1) "s" else ""} from the model's memory marked unverified").joinToString(" · ")
            // 9.2 dev.9 (R4): a Stop before any text keeps a visible, stored "Stopped before answering." (it used to vanish
            // when the chat reloaded, since nothing was stored); a stopped partial answer keeps its text, marked Stopped.
            val stoppedEmpty = stoppedByUser && answer.isEmpty() && failure == null
            kept = if (stoppedEmpty) ai.abhify.android.chat.Continuation.STOPPED_EMPTY else answer
            status = when {
                stoppedEmpty -> ai.abhify.android.chat.Continuation.Status.STOPPED
                noAnswer -> ai.abhify.android.chat.Continuation.Status.NO_ANSWER
                stoppedByUser && !finished -> ai.abhify.android.chat.Continuation.Status.STOPPED
                else -> ai.abhify.android.chat.Continuation.statusOf(answer.isEmpty(), failure != null, finished, finish)
            }
            val shown = kept.ifEmpty { failure?.let { "⚠️ $it" } ?: "…" }
            val note = listOfNotNull(notice, "🧠 Saved to memory".takeIf { fact != null }, stats,
                failure?.takeIf { answer.isNotEmpty() }?.let { "⚠️ $it" }).joinToString(" · ").ifEmpty { null }
            val msg = UiMsg(null, "assistant", shown, by, note, status = status, memoriesUsed = if (answer.isEmpty()) emptyList() else memUsed, sources = srcs,
                links = links, live = liveLine)
            // only this answer's own bubble, still streaming (a New chat may have cleared it, or a newer answer be there)
            if (end.idx in messages.indices && messages[end.idx].role == "assistant" && messages[end.idx].streaming) messages[end.idx] = msg
            // stored once, here only; the id is filled in when the write is done; the chat may reload only after it
            val conv = end.conv; val st = status; val text = kept
            if (conv > 0 && text.isNotEmpty()) viewModelScope.launch {
                val id = withContext(Dispatchers.IO + NonCancellable) { runCatching { g.db.addMessage(conv, "assistant", text, note, by?.encode(), st) }.getOrNull() }
                if (id != null && end.idx in messages.indices && messages[end.idx] === msg) messages[end.idx] = msg.copy(dbId = id)
                g.localChanged(); refreshPending()
            } else { g.localChanged(); refreshPending() }
        }.onFailure { android.util.Log.w("AbhifyChat", "finishing the answer failed: ${it.javaClass.simpleName}") }
        if (currentEnd === end) generating.value = false                         // always, even if the above failed (unless a newer answer runs)
        runCatching {
            restoreAfterAnswer?.let { r -> restoreAfterAnswer = null; r() }       // 8.11: a one-question switch ends here
            if (fact != null) askMemoryConsentIfUndecided()                       // 9.2 dev.8: the first saved memory asks
            val complete = status == null && failure == null && sourced
            if (end.voiceTurn) voiceState.onAnswerDone(answer, complete)         // conversation: speak, then listen
            else if (complete && g.readAloud) voice.speak(answer)
            if (!voiceState.active.value && !speaking.value) resumeWakeSoon()
        }
    }

    fun routeInputs() = RouteInputs(aiMode.value, online.value, g.onlineAllowed, g.cloud.session != null, g.store.active() != null,
        g.providerStore.priority.filter(g.providerStore::usable), g.onlineTarget(), g.fallbackToDevice, g.fallbackProviders,
        Provider.entries.mapNotNull { p -> g.providerStore.problem(p)?.let { p to it } }.toMap(), g.onlineBackup)

    /** The separate states the home screen shows (mode, provider, account, local model). */
    data class States(val mode: String, val provider: String, val providerLevel: Int, val account: String, val local: String, val localOk: Boolean)
    fun states(): States {
        val sel = g.onlineTarget()
        val (prov, lvl) = when (sel) {
            null -> (if (g.providerStore.anyConfigured()) "No provider selected" else "No provider configured") to 2
            OnlineTarget.Shared -> "Shared access" to if (g.cloud.session != null) 0 else 2
            is OnlineTarget.Personal -> {
                val c = g.providerStore.config(sel.provider)
                val problem = g.providerStore.problem(sel.provider)
                when {
                    problem != null -> "${sel.provider.title}: $problem" to 2
                    c.lastError != null && (c.lastOkAt == null) -> "${sel.provider.title} · last test failed" to 1
                    else -> "${sel.provider.title} · ${c.model}" to 0
                }
            }
        }
        val acct = when (val a = account.value) { is Account.SignedIn -> "Abhify account: ${a.session.email}"; is Account.Expired -> "Abhify account: sign-in expired"; else -> "No Abhify account (optional)" }
        val model = activeModel()
        return States(aiMode.value.label, prov, lvl, acct, model?.name ?: "No local model", model != null)
    }

    /** Edit the last question and ask again: the old question and its answer are removed (removals sync). */
    // ------------------------------------------------------------------ v4.4 personalization
    val creativity = mutableStateOf(ai.abhify.android.settings.Personalization.Creativity.of(g.prefs.getString("creativity", null)))
    fun setCreativity(c: ai.abhify.android.settings.Personalization.Creativity) { g.prefs.edit().putString("creativity", c.name).apply(); creativity.value = c }
    val textSize = mutableStateOf(ai.abhify.android.settings.Personalization.TextSize.of(g.prefs.getString("text_size", null)))
    fun setTextSize(t: ai.abhify.android.settings.Personalization.TextSize) { g.prefs.edit().putString("text_size", t.name).apply(); textSize.value = t }
    /** 10.0 dev.5 (approved plan 2.6): accessibility in the app itself (both also follow the phone's own settings). */
    val reduceMotion = mutableStateOf(g.prefs.getBoolean("reduce_motion", false))
    fun setReduceMotion(on: Boolean) { g.prefs.edit().putBoolean("reduce_motion", on).apply(); reduceMotion.value = on }
    val highContrast = mutableStateOf(g.prefs.getBoolean("high_contrast", false))
    fun setHighContrast(on: Boolean) { g.prefs.edit().putBoolean("high_contrast", on).apply(); highContrast.value = on }

    // ------------------------------------------------------------------ v4.4 prompt library
    val prompts = mutableStateListOf<ai.abhify.android.chat.SavedPrompt>()
    /** The chat's current draft (mirrored by the composer) and text to put into it (from a saved prompt). */
    val draft = mutableStateOf("")
    val pendingInput = mutableStateOf<String?>(null)
    /** 9.9 "Share to Abhify": shared images and PDFs become a chat attachment (read on this phone, with the usual text
     *  recognition question), shared text goes into the chat box (not sent). Returns a message when it can't be taken now. */
    fun receiveShare(uris: List<android.net.Uri>, text: String?): String? {
        if (route in ShareIn.ONBOARDING) return ShareIn.NOT_READY
        if (uris.isEmpty() && ShareIn.text(text) == null) return null
        home(); tab.value = Tab.CHAT
        if (uris.isNotEmpty()) attachAll(uris.take(ai.abhify.android.docs.Documents.MAX_FILES)) else pendingInput.value = ShareIn.text(text)
        return null
    }
    fun loadPrompts() = viewModelScope.launch { val l = withContext(Dispatchers.IO) { g.db.savedPrompts() }; prompts.clear(); prompts.addAll(l) }
    fun savePrompt(id: Long?, title: String, body: String) = viewModelScope.launch {
        if (title.isBlank() || body.isBlank()) return@launch
        withContext(Dispatchers.IO) { g.db.savePrompt(id, title, body) }; loadPrompts()
    }
    fun deletePrompt(p: ai.abhify.android.chat.SavedPrompt) = viewModelScope.launch { withContext(Dispatchers.IO) { g.db.deletePrompt(p.id) }; loadPrompts() }
    fun usePrompt(p: ai.abhify.android.chat.SavedPrompt) { pendingInput.value = p.body; viewModelScope.launch(Dispatchers.IO) { g.db.promptUsed(p.id) } }

    /**
     * v4.4: edit an EARLIER question without touching the original chat: the messages before it are copied into a
     * new conversation ("… (edited)") and the edited question is sent there. (The last question keeps the in-place edit.)
     */
    fun editAsBranch(index: Int, newText: String) {
        if (generating.value || newText.isBlank() || privateChat.value || index !in messages.indices) return
        val before = messages.take(index).filter { it.text.isNotBlank() && !it.streaming }
        val from = conversationId.value
        viewModelScope.launch {
            val id = withContext(Dispatchers.IO) {
                val title = (from?.let { g.db.conversationTitle(it) } ?: newText.take(50)).take(70)
                val c = g.db.newConversation("$title (edited)")
                before.forEach { m -> g.db.addMessage(c, m.role, m.text, m.note, m.source?.encode(), m.status) }
                c
            }
            loadConversation(id).join()
            send(newText)
            studio.message.value = "Sent in a new chat (\"… (edited)\"). The original chat is unchanged."
        }
    }

    fun editAndResend(newText: String) {
        if (generating.value || newText.isBlank()) return
        val i = messages.indexOfLast { it.role == "user" }
        if (i < 0) return
        val removed = messages.subList(i, messages.size).toList()
        repeat(messages.size - i) { messages.removeAt(messages.lastIndex) }
        viewModelScope.launch(Dispatchers.IO) { removed.mapNotNull { it.dbId }.forEach(g.db::deleteMessage) }
        send(newText)
    }

    private suspend fun refreshUserIds(conv: Long) {
        val rows = withContext(Dispatchers.IO) { g.db.messages(conv) }
        val lastUser = rows.lastOrNull { it.role == "user" } ?: return
        val i = messages.indexOfLast { it.role == "user" && it.dbId == null }
        if (i >= 0) messages[i] = messages[i].copy(dbId = lastUser.id)
    }

    fun stop() {
        val job = genJob; val end = currentEnd
        job?.cancel(); g.engine.cancel()
        // 9.2 dev.9.1 (emulator: every Stop left the app "Thinking" for good): if the answer hasn't finished shortly after
        // Stop, it is finished here with what is on screen, marked Stopped; [AnswerEnd.done] keeps it shown and stored once.
        if (job != null && end != null && !end.done.get()) viewModelScope.launch {
            kotlinx.coroutines.delay(STOP_WATCHDOG_MS)
            if (!end.done.get()) {
                android.util.Log.w("AbhifyChat", "Stop: the answer didn't finish in ${STOP_WATCHDOG_MS} ms; finishing it here")
                val m = messages.getOrNull(end.idx)?.takeIf { it.role == "assistant" && it.streaming && currentEnd === end }
                finishAnswer(end, m?.text.orEmpty(), null, false, null, stoppedByUser = true, noAnswer = false, notice0 = m?.note, fact = null, stats = null,
                    by = m?.source, sourced = false, citeSources = emptyList(), memUsed = emptyList(), srcs = emptyList(), links = emptyList(), liveLine = m?.live)
            }
        }
    }

    // ------------------------------------------------------------------ v3.4: memory retrieval, documents in chat, explicit cloud alternative
    /**
     * Only memories relevant to this question (never the whole memory), ranked with the last turns of this chat as
     * weaker context; see MemoryKit.relevant. [mark] records the use (not in private chats: nothing is stored there).
     */
    private fun relevantMemories(question: String, context: String = "", mark: Boolean = true): List<String> {
        val picked = ai.abhify.android.memory.MemoryKit.relevant(question, g.db.memoryItems(), context = context)
        if (mark) runCatching { g.db.markMemoriesUsed(picked.map { it.item.id }) }
        return picked.map { it.item.content }
    }
    // ------------------------------------------------------------------ 9.6 dev.2 unified personal context (local prompt only)
    val earlierChats = mutableStateOf(g.earlierChatsContext)
    fun setEarlierChats(on: Boolean) { g.earlierChatsContext = on; earlierChats.value = on }
    /** 9.6 dev.3: the optional "never used" memory review (0 = off). */
    val memoryUnusedDays = mutableIntStateOf(g.memoryUnusedReviewDays)
    fun setMemoryUnusedDays(days: Int) { g.memoryUnusedReviewDays = days; memoryUnusedDays.intValue = days }
    /**
     * 9.6 dev.3: "no, I meant …" when a saved memory may still hold the old detail: a note under the answer that OFFERS to
     * update it. The memory is never changed here. Not in a private chat, with memories off or not allowed, or in a project
     * chat that doesn't use memories. A failure adds nothing.
     */
    private suspend fun correctionOffer(question: String, history: List<PromptBuilder.Msg>, projectWithoutMemory: Boolean): String? {
        if (privateChat.value || projectWithoutMemory || !g.memoriesEnabled || !g.consent.allows("assistant.memories.local")) return null
        if (ai.abhify.android.memory.MemoryCorrections.correction(question) == null) return null
        return withContext(Dispatchers.IO) { runCatching {
            val prev = history.lastOrNull { it.role == "user" }?.content.orEmpty()
            val items = g.db.memoryItems().filter { it.confirmed && !it.expired() }
            ai.abhify.android.memory.MemoryCorrections.offer(question, prev, items)?.let { ai.abhify.android.memory.MemoryCorrections.offerNote(it.content) }
        }.getOrNull() }
    }

    /**
     * This chat's saved summary, the asked-about Home sections and the best earlier-chat Q&As, in [budget] characters
     * ([ai.abhify.android.chat.PersonalContext]). Not in a private chat. Capped at TIME_CAP_MS: a slow read is abandoned
     * (logged), never waited for; a failure adds nothing.
     */
    private suspend fun personalContext(question: String, rq: String, conv: Long, historySize: Int, window: Int, budget: Int): ai.abhify.android.chat.PersonalContext.Result {
        val none = ai.abhify.android.chat.PersonalContext.Result.NONE
        if (privateChat.value || budget < 120) return none
        val t0 = System.currentTimeMillis()
        val job = viewModelScope.async(Dispatchers.IO) { runCatching {
            val pc = ai.abhify.android.chat.PersonalContext
            val summary = if (conv > 0) pc.summaryPart(g.db.conversationSummary(conv), historySize, window) else null
            val topics = if (g.consent.allows("assistant.records.local")) pc.topics(question) else emptySet()
            val hub = if (topics.isEmpty()) emptyList() else pc.hubParts(ai.abhify.android.hub.HubCore.sections(hubInputs(this@AppViewModel)), topics)
            val now = System.currentTimeMillis()
            val chats = if (!g.earlierChatsContext) emptyList() else pc.rankChats(rq, g.db.earlierChatHits(pc.terms(rq), conv), now).map { pc.chatPart(it, now) }
            pc.assemble(summary, hub, chats, budget)
        }.getOrElse { android.util.Log.w("AbhifyContext", "personal context skipped: ${it.javaClass.simpleName}"); none } }
        val r = kotlinx.coroutines.withTimeoutOrNull(ai.abhify.android.chat.PersonalContext.TIME_CAP_MS) { job.await() }
        if (r == null) { job.cancel(); android.util.Log.w("AbhifyContext", "personal context skipped: over ${ai.abhify.android.chat.PersonalContext.TIME_CAP_MS} ms") }
        else android.util.Log.i("AbhifyContext", "personal context ${System.currentTimeMillis() - t0} ms: ${r.labels.size} parts")
        return r ?: none
    }
    private fun recentContext(): String = messages.filter { !isMusicNote(it) }.takeLast(5).dropLast(1).joinToString("\n") { it.text.take(400) }
    /** 9.1: a music command or its answer (shown on screen, never saved, never given to a model or the memory search). */
    private fun isMusicNote(m: UiMsg): Boolean = m.note == MUSIC_NOTE

    /** Library documents chosen as context for this chat (empty = none; never the whole library implicitly). */
    val chatDocs = mutableStateListOf<Long>()
    private fun docsKey(ids: Collection<Long>) = "docs:" + ids.sorted().joinToString(",")
    /** v4.0: a workspace chosen as chat context (its notes, open tasks and documents; bounded). Null = none. */
    val chatWorkspace = mutableStateOf<ai.abhify.android.chat.Workspace?>(null)
    /** What an online consent covers: these documents and this workspace (changing either asks again). */
    private fun contextKey(knowledge: Boolean = false) = docsKey(chatDocs) + (chatWorkspace.value?.let { "|ws:${it.id}" } ?: "") + (if (knowledge) "|knowledge" else "")

    // ------------------------------------------------------------------ Knowledge Chat (local RAG over all your knowledge)
    val knowledgeMode = mutableStateOf(runCatching { ai.abhify.android.docs.KnowledgeChat.Mode.valueOf(g.prefs.getString("knowledge_mode", "AUTO")!!) }
        .getOrDefault(ai.abhify.android.docs.KnowledgeChat.Mode.AUTO))
    fun setKnowledgeMode(m: ai.abhify.android.docs.KnowledgeChat.Mode) { knowledgeMode.value = m; g.prefs.edit().putString("knowledge_mode", m.name).apply() }
    val knowledgeOnline = mutableStateOf(g.consent.allows("assistant.documents.online"))
    fun setKnowledgeOnline(on: Boolean) { runCatching { g.consent.set("assistant.documents.online", on) }; knowledgeOnline.value = g.consent.allows("assistant.documents.online"); if (!on) docConsent.removeAll { it.endsWith("|knowledge") } }
    /** Should this question search all your knowledge? Only when nothing more specific (ticked documents, a project, a file) is in use. */
    private fun knowledgeWanted(question: String, hasAttachment: Boolean) = chatWorkspace.value == null && chatDocs.isEmpty() && !hasAttachment &&
        (ai.abhify.android.docs.KnowledgeChat.wants(knowledgeMode.value, question, studio.docs.map { it.name }) ||
            // 5.1 Research focus looks in your own knowledge too (unless Knowledge Chat is Normal)
            (knowledgeMode.value != ai.abhify.android.docs.KnowledgeChat.Mode.NORMAL && studio.docs.isNotEmpty() &&
                ai.abhify.android.intel.Intelligence.detect(question, focus.value).focus == ai.abhify.android.intel.Intelligence.Focus.RESEARCH))

    // ------------------------------------------------------------------ 5.1 Personal Intelligence: focus, response preferences, routing transparency
    /** 5.5: what the context finder may add to chat (memories and documents have their own tested paths). */
    /** 6.0: public web evidence (Research) in front of whatever document context the prompt already has. */
    private fun withWeb(d: PromptBuilder.Doc?, web: String?): PromptBuilder.Doc? = when {
        web == null -> d
        d == null -> PromptBuilder.Doc("recent web evidence", web, false)
        else -> d.copy(text = web + "\n\n" + d.text)
    }
    private val CHAT_CONTEXT_SOURCES = setOf(ai.abhify.android.intel.ContextResolver.Source.PROJECT, ai.abhify.android.intel.ContextResolver.Source.TASK,
        ai.abhify.android.intel.ContextResolver.Source.NOTE, ai.abhify.android.intel.ContextResolver.Source.KNOWLEDGE,
        ai.abhify.android.intel.ContextResolver.Source.NEWS, ai.abhify.android.intel.ContextResolver.Source.AI_TASK)
    /** True only while retrieval over your documents/knowledge runs (drives the neural core's SEARCHING state). */
    val searching = mutableStateOf(false)
    val focus = mutableStateOf(runCatching { ai.abhify.android.intel.Intelligence.Focus.valueOf(g.prefs.getString("chat_focus", "AUTO")!!) }
        .getOrDefault(ai.abhify.android.intel.Intelligence.Focus.AUTO))
    fun setFocus(f: ai.abhify.android.intel.Intelligence.Focus) { focus.value = f; g.prefs.edit().putString("chat_focus", f.name).apply() }
    /** 8.9 app guide (assets/app-guide.md, the same file as the Windows/Web guide), read once. */
    val guideSections: List<ai.abhify.android.intel.AppGuide.Section> by lazy {
        runCatching { ai.abhify.android.intel.AppGuide.parse(getApplication<android.app.Application>().assets.open("app-guide.md").bufferedReader().use { it.readText() }) }
            .getOrDefault(emptyList()) }
    /** 8.9: the streaming answer is repainted at most this often (formatting re-reads the whole answer on each paint). */
    private val STREAM_PAINT_MS = 60L
    private val STOP_WATCHDOG_MS = 3000L                                         // 9.2 dev.9.1: Stop always frees the chat within 3 s
    val responsePrefs = mutableStateOf(ai.abhify.android.intel.Intelligence.Prefs(
        runCatching { ai.abhify.android.intel.Intelligence.Detail.valueOf(g.prefs.getString("resp_detail", "AUTO")!!) }.getOrDefault(ai.abhify.android.intel.Intelligence.Detail.AUTO),
        runCatching { ai.abhify.android.intel.Intelligence.Depth.valueOf(g.prefs.getString("resp_depth", "AUTO")!!) }.getOrDefault(ai.abhify.android.intel.Intelligence.Depth.AUTO),
        runCatching { ai.abhify.android.intel.Intelligence.Style.valueOf(g.prefs.getString("resp_style", "AUTO")!!) }.getOrDefault(ai.abhify.android.intel.Intelligence.Style.AUTO),
        g.prefs.getString("resp_language", "").orEmpty()))
    fun setResponsePrefs(p: ai.abhify.android.intel.Intelligence.Prefs) {
        val clean = p.copy(language = ai.abhify.android.intel.Intelligence.cleanLanguage(p.language).orEmpty())
        responsePrefs.value = clean
        g.prefs.edit().putString("resp_detail", clean.detail.name).putString("resp_depth", clean.depth.name).putString("resp_style", clean.style.name)
            .putString("resp_language", clean.language).apply()
    }
    /** Where the next answer goes and what goes with it (shown in chat; reads the unchanged routing rules). */
    fun routeExplanation() = ai.abhify.android.intel.RouteExplain.explain(routeInputs(), focus.value, g.shareMemoriesOnline && g.memoriesEnabled,
        knowledgeOnline.value, g.consent.allows("assistant.chat_history.online"))
    /** A project's recorded status as a context part (null when nothing was recorded). */
    private fun projectBriefPart(w: ai.abhify.android.chat.Workspace, tasks: List<ai.abhify.android.chat.Task>): ai.abhify.android.workspace.ContextOrchestrator.Part? {
        val now = System.currentTimeMillis(); val open = tasks.filter { !it.done }
        return ai.abhify.android.intel.ProjectBrief.summary(ai.abhify.android.intel.ProjectBrief.Facts(w.name, projects.meta(w.id).status, open.map { it.title },
            open.count { it.dueAt != null && it.dueAt < now }, 0), now, 900)?.let { ai.abhify.android.workspace.ContextOrchestrator.Part("status of project \"${w.name}\"",
                ai.abhify.android.intel.ProjectBrief.forPrompt(it)) }
    }
    val hub by lazy { WorkspaceHub(this) }
    /** v4.0: saves an answer as a note in the chat's workspace (or the first one), on this phone only. */
    fun saveAnswerAsNote(i: Int) {
        val m = messages.getOrNull(i) ?: return
        val q = messages.getOrNull(i - 1)?.text?.take(80) ?: "AI answer"
        viewModelScope.launch {
            val ws = chatWorkspace.value ?: withContext(Dispatchers.IO) { g.db.workspaces().firstOrNull() } ?: return@launch
            withContext(Dispatchers.IO) { g.db.saveNote(null, ws.id, q, m.text) }
            studio.message.value = "Saved as a note in \"${ws.name}\" (Knowledge → Workspaces → Notes)."
        }
    }
    val onlineHistory = mutableStateOf(g.consent.allows("assistant.chat_history.online"))
    fun setOnlineHistory(on: Boolean) { runCatching { g.consent.set("assistant.chat_history.online", on) }; onlineHistory.value = g.consent.allows("assistant.chat_history.online") }

    /** The provider a failed local answer could be retried with (only when online AI is allowed and a key is ready). */
    fun onlineAlternative(): Provider? = if (!g.onlineAllowed || !online.value) null else
        (g.onlineTarget() as? OnlineTarget.Personal)?.provider?.takeIf { g.providerStore.usable(it) } ?: g.providerStore.priority.firstOrNull { g.providerStore.usable(it) }

    /** After the phone's model failed: ask before sending anything, then retry this question once with the provider. */
    fun askOnlineInstead() {
        val p = onlineAlternative() ?: return
        val lastUser = messages.lastOrNull { it.role == "user" } ?: return
        // 10.4.0-dev.2 (H5): what really goes online (the AI Privacy Firewall): the current question, and public live results it needs
        consent.value = Consent("Ask ${p.title} instead?", "The phone's AI couldn't answer. This sends your question (and any public live results it needs) to ${p.title} " +
            "(model ${g.providerStore.config(p).model}) with this phone's own key. Earlier messages, memories, documents and your name stay on this phone.", p.title) { d ->
            if (d != Decision.ONLINE) return@Consent
            messages.lastOrNull()?.takeIf { it.role == "assistant" && it.dbId == null }?.let { messages.removeAt(messages.lastIndex) }
            answer(lastUser.text, regenerate = true, force = ai.abhify.android.ai.Route.Personal(p))
        }
    }

    // ------------------------------------------------------------------ continue generation, feedback
    fun canContinue(m: UiMsg) = m.role == "assistant" && m.dbId != null && m.status in ai.abhify.android.chat.Continuation.PARTIAL &&
        m.text.trim() != ai.abhify.android.chat.Continuation.STOPPED_EMPTY &&                 // 9.2 dev.9: nothing to continue (Retry instead)
        m.continues < ai.abhify.android.chat.Continuation.MAX && m.source != null && !generating.value

    /** The route that wrote [s], if it can be used now (Continue never switches to another provider). */
    private fun routeFor(s: Source): ai.abhify.android.ai.Route? = when (s.kind) {
        Source.Kind.DEVICE -> ai.abhify.android.ai.Route.Device.takeIf { g.store.active() != null }
        Source.Kind.SERVER -> ai.abhify.android.ai.Route.Server.takeIf { g.cloud.session != null && online.value && g.onlineAllowed }
        else -> Provider.valueOf(s.kind.name).let { p -> ai.abhify.android.ai.Route.Personal(p).takeIf { g.providerStore.usable(p) && online.value && g.onlineAllowed } }
    }

    /** Extends the last partial answer with the same source; the text is appended to the same message and stored complete. */
    fun continueAnswer() {
        val idx = messages.indexOfLast { it.role == "assistant" }
        val m = messages.getOrNull(idx) ?: return
        if (idx != messages.lastIndex || !canContinue(m)) return
        val src = m.source!!
        val route = routeFor(src) ?: run {
            messages[idx] = m.copy(note = listOfNotNull(m.note, "Continue needs ${src.kind.label}, which isn't available now (offline, no key or no model). Use Retry instead.").joinToString(" · "))
            return
        }
        val conv = conversationId.value ?: return
        generating.value = true
        voice.stopSpeaking()
        genJob = viewModelScope.launch {
            val add = StringBuilder(); var finish: String? = null; var finished = false; var failure: String? = null; var stats: String? = null
            try {
                val rows = withContext(Dispatchers.IO) { g.db.messages(conv) }
                val history = ai.abhify.android.chat.Continuation.modelContext(rows.takeWhile { it.id != m.dbId }      // 9.2 dev.9 (R3)
                    .map { ai.abhify.android.chat.Continuation.Turn(it.role, it.content, it.status) }).map { PromptBuilder.Msg(it.role, it.content) }
                val memories = if (g.consent.allows("assistant.memories.local")) withContext(Dispatchers.IO) { relevantMemories(history.lastOrNull { it.role == "user" }?.content.orEmpty()) } else emptyList()
                val instr = ai.abhify.android.chat.Continuation.INSTRUCTION
                val local = PromptBuilder.buildNamed(g.assistantName, instr, history + PromptBuilder.Msg("assistant", ai.abhify.android.chat.Continuation.tail(m.text, 1500)),
                    memories, if (g.consent.allows("assistant.preferences.local")) g.userName else "", custom = g.effectiveInstructions())
                val onlinePrompt = PromptBuilder.buildNamed(g.assistantName, instr, history + PromptBuilder.Msg("assistant", m.text),
                    if (g.shareMemoriesOnline) memories else emptyList(), if (g.consent.allows("assistant.preferences.online")) g.userName else "", onDevice = false, custom = g.effectiveInstructions())
                messages[idx] = m.copy(streaming = true)
                val onPhone = route !is ai.abhify.android.ai.Route.Device                   // 9.0: continuing online would send history
                if (onPhone) ai.abhify.android.privacy.PrivacyFirewall.record("(not sent)", ai.abhify.android.privacy.PrivacyFirewall.Decision(false,
                    ai.abhify.android.privacy.PrivacyFirewall.PRIVATE, listOf("PRIVATE_SOURCE:history")))
                g.hybrid.generateOn(if (onPhone) ai.abhify.android.ai.Route.Device else route, local, if (onPhone) local else onlinePrompt).collect { e ->
                    when (e) {
                        is ChatEvent.Token -> { add.append(e.text); messages[idx] = m.copy(text = ai.abhify.android.chat.Continuation.join(m.text, add.toString()), streaming = true) }
                        is ChatEvent.Done -> { finish = e.finish; finished = true; stats = e.tokensPerSecond?.let { "%.1f tokens/s".format(it) } }
                        is ChatEvent.Failed -> failure = e.message
                        is ChatEvent.Notice, is ChatEvent.Attempt -> {}
                    }
                }
            } finally {
                val full = ai.abhify.android.chat.Continuation.join(m.text, add.toString().trimEnd())
                val status = if (add.isBlank()) m.status
                    else ai.abhify.android.chat.Continuation.statusOf(false, failure != null, finished, finish)
                val note = listOfNotNull(stats ?: m.note?.takeIf { !it.startsWith("⚠️") }, failure?.let { "⚠️ $it" }).joinToString(" · ").ifEmpty { null }
                if (add.isNotBlank()) withContext(Dispatchers.IO + NonCancellable) { g.db.updateAnswer(m.dbId!!, full, status, note, src.encode()) }
                messages[idx] = m.copy(text = full, status = status, note = note, streaming = false, continues = m.continues + 1)
                generating.value = false
                g.localChanged(); refreshPending()
            }
        }
    }

    /** 5.0: a correction to answer [i] becomes a pending knowledge update (Knowledge Center → approve / reject). */
    fun correctAnswer(i: Int, fix: String) {
        val question = messages.take(i).lastOrNull { it.role == "user" }?.text.orEmpty()
        knowledge.propose(fix, question, "Correction to an answer in chat ${conversationId.value ?: "(unsaved)"}")
        messages.getOrNull(i)?.let { m -> messages[i] = m.copy(note = listOfNotNull(m.note, "✎ Correction saved for review (More → Knowledge Center)").joinToString(" · ")) }
    }

    fun setFeedback(i: Int, value: Int?) {
        val m = messages.getOrNull(i) ?: return
        val id = m.dbId ?: return
        val v = if (m.feedback == value) null else value
        messages[i] = m.copy(feedback = v)
        viewModelScope.launch(Dispatchers.IO) { g.db.setFeedback(id, v) }
    }

    // ------------------------------------------------------------------ one-shot AI tasks (documents, learning, work)
    /** A question to the user before content leaves the phone: send to [destination], use this phone's AI, or cancel. */
    data class Consent(val title: String, val detail: String, val destination: String, val onDecision: (Decision) -> Unit)
    enum class Decision { ONLINE, DEVICE, CANCEL }
    val consent = mutableStateOf<Consent?>(null)
    fun decide(d: Decision) { val c = consent.value ?: return; consent.value = null; c.onDecision(d) }

    data class TaskResult(val text: String, val source: Source?, val status: String?, val error: String?)
    val taskBusy = mutableStateOf<String?>(null)                     // the running task's label
    private var taskJob: Job? = null
    fun cancelTask() { taskJob?.cancel(); g.engine.cancel(); taskBusy.value = null }

    /**
     * Runs one AI task through the user's routing. When the answer would go online and [sensitive] content (a
     * document, notes) is included, the user is asked first; "use this phone" runs it on the local model instead.
     */
    fun aiTask(label: String, system: String, user: String, sensitive: String?, maxDeviceChars: Int = 3500, userOnline: String = user,
               /** A multi-step task's earlier answer to the consent question (asked once per run, not once per step). */
               decided: Decision? = null, onDecided: (Decision) -> Unit = {}, onDone: (TaskResult) -> Unit) {
        if (taskBusy.value != null || generating.value) { onDone(TaskResult("", null, null, "The AI is busy with another answer.")); return }
        val first = ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).first()
        fun start(forceDevice: Boolean) {
            taskBusy.value = label
            taskJob = viewModelScope.launch {
                val sb = StringBuilder(); var src: Source? = null; var finish: String? = null; var finished = false; var err: String? = null
                try {
                    val local = listOf(PromptBuilder.Msg("system", system), PromptBuilder.Msg("user", user.take(maxDeviceChars)))
                    val remote = listOf(PromptBuilder.Msg("system", system), PromptBuilder.Msg("user", userOnline))
                    // 9.0 AI Privacy Firewall: a task's input is the user's own material, so it is never approved for online use
                    val taskDecision = ai.abhify.android.privacy.PrivacyFirewall.decide(listOf(ai.abhify.android.privacy.PrivacyFirewall.Item("system_generic", system),
                        ai.abhify.android.privacy.PrivacyFirewall.Item("document", userOnline)), g.privateTerms())
                    if (!forceDevice && first !is ai.abhify.android.ai.Route.Device) ai.abhify.android.privacy.PrivacyFirewall.record("(not sent)", taskDecision)
                    val flow = if (forceDevice || !taskDecision.allowed) g.hybrid.generateOn(ai.abhify.android.ai.Route.Device, local, local) else g.hybrid.generate(local, remote, routeInputs())
                    flow.collect { e ->
                        when (e) {
                            is ChatEvent.Attempt -> src = e.source
                            is ChatEvent.Token -> sb.append(e.text)
                            is ChatEvent.Done -> { src = e.source; finish = e.finish; finished = true }
                            is ChatEvent.Failed -> err = e.message
                            is ChatEvent.Notice -> {}
                        }
                    }
                } finally {
                    val text = sb.toString().trim()
                    taskBusy.value = null
                    withContext(NonCancellable + Dispatchers.Main) {
                        onDone(TaskResult(text, src, ai.abhify.android.chat.Continuation.statusOf(text.isEmpty(), err != null, finished, finish),
                            err ?: if (text.isEmpty() && !finished) "Cancelled." else null))
                    }
                }
            }
        }
        val goesOnline = first is ai.abhify.android.ai.Route.Personal || first is ai.abhify.android.ai.Route.Server
        // 9.7 (C2): when the firewall keeps this input on the phone anyway, don't ask a question whose "Online" answer can't happen
        val keptLocal = if (!goesOnline) null else ai.abhify.android.privacy.PrivacyFirewall.decide(listOf(ai.abhify.android.privacy.PrivacyFirewall.Item("system_generic", system),
            ai.abhify.android.privacy.PrivacyFirewall.Item("document", userOnline)), g.privateTerms()).takeIf { !it.allowed }
        if (keptLocal != null) { ai.abhify.android.privacy.PrivacyFirewall.record("(not sent)", keptLocal); start(true) }   // still in the privacy activity log
        else if (sensitive != null && goesOnline && decided != null && decided != Decision.CANCEL) start(decided == Decision.DEVICE)
        else if (sensitive != null && goesOnline) {
            consent.value = Consent("Send $sensitive online?",
                "To $label, the text of $sensitive (up to about ${"%,d".format(userOnline.length)} characters) will be sent to ${onlineDestination() ?: "the online AI"}. " +
                    "Nothing is sent if you choose \"This phone\" or Cancel.", onlineDestination() ?: "online AI") { d ->
                if (d != Decision.CANCEL) onDecided(d)
                when (d) { Decision.ONLINE -> start(false); Decision.DEVICE -> start(true)
                    Decision.CANCEL -> onDone(TaskResult("", null, null, "Cancelled: nothing was sent.")) }   // callers always hear back
            }
        } else start(false)
    }

    private data class Quad<A, B, C, D>(val a: A, val b: B, val c: C, val d: D)

    // ------------------------------------------------------------------ history and memories
    val conversations = mutableStateListOf<ChatDb.Conversation>()
    val memories = mutableStateListOf<ChatDb.Memory>()
    val historyQuery = mutableStateOf("")
    /** v3.4: active or archived chats, optional date range (yyyy-mm-dd), paged 50 at a time; search covers both (full-text when available). */
    val historyArchived = mutableStateOf(false)
    val historyFrom = mutableStateOf("")
    val historyTo = mutableStateOf("")
    val historyPages = mutableIntStateOf(1)
    val historyMore = mutableStateOf(false)
    /** 10.4 (P1): the first history / memories load has finished (before it, a skeleton; never "No conversations yet"). */
    val historyLoaded = mutableStateOf(false)
    val memoriesLoaded = mutableStateOf(false)
    private fun day(s: String, end: Boolean): Long? = runCatching { java.time.LocalDate.parse(s.trim()) }.getOrNull()?.let { d ->
        (if (end) d.plusDays(1) else d).atStartOfDay(java.time.ZoneId.systemDefault()).toInstant().toEpochMilli() - (if (end) 1 else 0) }
    fun loadHistory() = viewModelScope.launch {
        val q = historyQuery.value; val f = historyFolder.value
        val from = day(historyFrom.value, false); val to = day(historyTo.value, true); val limit = 50 * historyPages.intValue
        val c = withContext(Dispatchers.IO) {
            if (q.isBlank()) g.db.conversationPage(historyArchived.value, from, to, limit + 1, 0)
            else g.db.search(q).filter { (from == null || it.updatedAt >= from) && (to == null || it.updatedAt <= to) }
        }.filter { f == null || (it.folder ?: "Personal") == f }
        historyMore.value = q.isBlank() && c.size > limit
        conversations.clear(); conversations.addAll(c.take(limit)); historyLoaded.value = true
    }
    /** 10.4 (P2): the chat leaves the list at once (archived ↔ active); put back if saving fails. */
    fun archive(id: Long, on: Boolean) {
        val i = conversations.indexOfFirst { it.id == id }; val old = conversations.getOrNull(i)
        optimistic.run("archive:$id", apply = { if (old != null) conversations.removeAt(i) },
            rollback = { if (old != null && conversations.none { it.id == id }) conversations.add(i.coerceAtMost(conversations.size), old) },
            persist = { g.db.setArchived(id, on) }, onError = ::undone, onSuccess = { loadHistory() })
    }
    /** 10.4 (P2): the pin shows at once; undone if saving fails. */
    fun pin(id: Long, on: Boolean) {
        val set = { v: Boolean -> conversations.indexOfFirst { it.id == id }.takeIf { it >= 0 }?.let { conversations[it] = conversations[it].copy(pinned = v) } }
        optimistic.run("pin:$id", apply = { set(on) }, rollback = { set(!on) },
            persist = { g.db.setPinned(id, on) }, onError = ::undone, onSuccess = { loadHistory(); g.localChanged() })
    }
    fun rename(id: Long, title: String) = viewModelScope.launch { if (title.isNotBlank()) { withContext(Dispatchers.IO) { g.db.renameConversation(id, title.trim()) }; loadHistory(); g.localChanged() } }
    suspend fun exportJson(): String = withContext(Dispatchers.IO) { g.db.exportJson() }
    suspend fun conversationMarkdown(id: Long): String = withContext(Dispatchers.IO) {
        val c = g.db.conversations().firstOrNull { it.id == id }
        "# " + (c?.title ?: "Chat") + "\n\n" + g.db.messages(id).joinToString("\n\n") { m ->
            (if (m.role == "user") "**You:** " else "**Abhify** (" + (Source.decode(m.model)?.label ?: "AI") + "):\n") + m.content }
    }
    /** v4.4: the conversation as a PDF (made on this phone). */
    suspend fun conversationPdf(id: Long): ByteArray = withContext(Dispatchers.IO) {
        val c = g.db.conversations().firstOrNull { it.id == id }
        ai.abhify.android.career.ChatPdf.render(c?.title ?: "Chat", g.db.messages(id).filter { it.content.isNotBlank() }.map { m ->
            (if (m.role == "user") "You" else "Abhify.AI (" + (Source.decode(m.model)?.label ?: "AI") + ")") to m.content })
    }
    fun deleteConversation(id: Long) = viewModelScope.launch {
        withContext(Dispatchers.IO) { g.db.deleteConversation(id) }; conversations.removeAll { it.id == id }
        if (conversationId.value == id) newChat()
        g.localChanged(); refreshPending()
    }
    fun loadMemories() = viewModelScope.launch { val m = withContext(Dispatchers.IO) { g.db.memories() }; memories.clear(); memories.addAll(m); memoriesLoaded.value = true }
    fun addMemory(text: String) = viewModelScope.launch { if (text.isNotBlank()) { withContext(Dispatchers.IO) { g.db.addMemory(text.trim()) }; loadMemories(); g.localChanged(); askMemoryConsentIfUndecided() } }
    fun editMemory(id: Long, text: String) = viewModelScope.launch { withContext(Dispatchers.IO) { g.db.updateMemory(id, text.trim()) }; loadMemories(); g.localChanged() }
    fun deleteMemory(id: Long) = viewModelScope.launch { withContext(Dispatchers.IO) { g.db.deleteMemory(id) }; loadMemories(); g.localChanged() }
    /** 5.4 spoken notifications: off by default; only while Abhify is in the foreground, outside quiet hours, never over other speech. */
    fun spokenNotice(text: String) {
        val s = voiceSettings.value
        if (!s.spokenNotifications || !s.enabled || speaking.value || listening.value || voiceState.active.value) return
        if (s.isQuiet(java.time.LocalTime.now().hour)) return
        val st = android.app.ActivityManager.RunningAppProcessInfo().also { android.app.ActivityManager.getMyMemoryState(it) }
        if (st.importance != android.app.ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND) return
        speak(text)
    }

    /** 5.4 Privacy → Conversation data: user-confirmed clearing; [extras] = corrections history, dismissed suggestions, voice settings. */
    fun clearConversationData(chats: Boolean, memories: Boolean, extras: Boolean) = viewModelScope.launch {
        if (voiceState.active.value) voiceState.stop()
        withContext(Dispatchers.IO) {
            if (chats) ai.abhify.android.chat.ConversationData.clearConversations(g.db)
            if (memories) ai.abhify.android.chat.ConversationData.clearMemories(g.db)
        }
        if (memories) forgetDeletedMemoryText()                         // 9.6 (B6)
        if (extras) {
            knowledge.clearHistory()
            g.prefs.edit().remove("suggestions_dismissed").remove("voice_settings").apply()
            voiceSettings.value = ai.abhify.android.voice.VoiceSettings(); applyVoiceSettings()
        }
        if (chats) newChat()
        loadHistory(); loadMemories(); g.localChanged()
        studio.message.value = "Deleted. Documents, projects, study and career data, models and keys were not touched."
    }

    fun deleteAllChats() = viewModelScope.launch { withContext(Dispatchers.IO) { g.db.deleteAll() }; newChat(); loadHistory(); loadMemories(); g.localChanged() }

    // ------------------------------------------------------------------ AI providers (personal keys on this device)
    val providerConfigs = mutableStateListOf<ProviderConfig>()
    val providerModels = mutableStateOf<Map<Provider, List<ModelInfo>>>(emptyMap())
    val providerBusy = mutableStateOf<Provider?>(null)
    val providerResult = mutableStateOf<Pair<Provider, String>?>(null)
    val priority = mutableStateListOf<Provider>()
    val onlineTargetSetting = mutableStateOf(g.onlineTargetSetting)
    val fallbackToDevice = mutableStateOf(g.fallbackToDevice)
    val memoriesEnabled = mutableStateOf(g.memoriesEnabled)
    val customPrompt = mutableStateOf(g.customSystemPrompt)
    val shared = mutableStateOf<JSONObject?>(null)

    fun loadProviders() {
        providerConfigs.clear(); providerConfigs.addAll(Provider.entries.map(g.providerStore::config))
        providerModels.value = Provider.entries.associateWith(g.providerStore::cachedModels)
        priority.clear(); priority.addAll(g.providerStore.priority)
        if (g.cloud.session != null) viewModelScope.launch { shared.value = runCatching { withContext(Dispatchers.IO) { g.cloud.authed("GET", "/api/v1/providers") } }.getOrNull() }
    }
    fun usable(p: Provider) = g.providerStore.usable(p)

    /** Checks a key with a free request (model list / key info) before it is saved. Nothing is generated. */
    fun validateAndSave(p: Provider, key: String) = viewModelScope.launch {
        providerBusy.value = p; providerResult.value = null
        val check = withContext(Dispatchers.IO) { g.providerClient.validate(p, key.trim()) }
        if (check.ok) {
            runCatching { g.providerStore.saveKey(p, key) }.onFailure { providerResult.value = p to (it.message ?: "Invalid key"); providerBusy.value = null; return@launch }
            g.providerStore.adoptModels(p, check.models); g.providerStore.recordOk(p, check.usage)
            if (g.onlineTargetSetting == null) setOnlineTarget(p.id)                 // the first saved key becomes the selected provider
        }
        providerResult.value = p to (if (check.ok) "✅ ${check.message}. Saved on this phone only." else "❌ ${check.message}. Not saved.")
        providerBusy.value = null; loadProviders()
    }
    fun refreshProvider(p: Provider) = viewModelScope.launch {
        providerBusy.value = p
        val r = withContext(Dispatchers.IO) { g.providerClient.refresh(p) }
        providerResult.value = p to (if (r.ok) "✅ ${r.message}" else "❌ ${r.message}")
        providerBusy.value = null; loadProviders()
    }
    fun removeKey(p: Provider) { g.providerStore.removeKey(p); if (g.onlineTargetSetting == p.id) setOnlineTarget(null); providerResult.value = p to "Key removed from this phone."; loadProviders() }
    fun setProviderEnabled(p: Provider, on: Boolean) { g.providerStore.setEnabled(p, on); loadProviders() }
    fun setProviderModel(p: Provider, model: String) { g.providerStore.setModel(p, model); loadProviders(); modelRev.intValue++ }   // 8.0: the chip shows the new model at once
    fun setAllowCharged(p: Provider, on: Boolean) { g.providerStore.setAllowCharged(p, on); loadProviders() }
    fun setMaxTokens(p: Provider, n: Int) { g.providerStore.setMaxTokens(p, n); loadProviders() }
    /** Removes everything in Documents, Learn (plans, flashcards) and Work from this phone. */
    fun deleteStudioData() = viewModelScope.launch { withContext(Dispatchers.IO) { g.db.deleteStudioData(); g.db.deleteLifeData() }
        life.loadCareer(); life.loadSessions(); life.loadVault()
        studio.docs.clear(); studio.plans.clear(); studio.decks.clear(); studio.workspace.value = null; studio.loadWork() }
    fun setFreeTierConfirmed(p: Provider, on: Boolean) { g.providerStore.setFreeTierConfirmed(p, on); loadProviders() }
    fun move(p: Provider, up: Boolean) {
        val l = g.providerStore.priority.toMutableList(); val i = l.indexOf(p); val j = if (up) i - 1 else i + 1
        if (j in l.indices) { l[i] = l[j].also { l[j] = l[i] }; g.providerStore.priority = l }
        loadProviders()
    }
    fun setOnlineTarget(t: String?) { g.onlineTargetSetting = t; onlineTargetSetting.value = t; modelRev.intValue++ }
    fun setFallbackToDevice(on: Boolean) { g.fallbackToDevice = on; fallbackToDevice.value = on }
    val fallbackProviders = mutableStateOf(g.fallbackProviders)
    fun setFallbackProviders(on: Boolean) { g.fallbackProviders = on; fallbackProviders.value = on }
    val onlineBackup = mutableStateOf(g.onlineBackup)                      // 8.9
    fun setOnlineBackup(on: Boolean) { g.onlineBackup = on; onlineBackup.value = on }
    val cloudHelp = mutableStateOf(g.cloudHelp)                            // 9.2 dev.8
    fun setCloudHelp(on: Boolean) { g.cloudHelp = on; cloudHelp.value = on }
    /** 9.2 dev.8: the provider cloud help would ask (the selected one, else the first ready one), or null when it can't help
     *  (switch off, online AI not allowed in Privacy, offline, Online mode already answers online, no provider ready). */
    private fun cloudHelpProvider(): Provider? {
        if (!g.cloudHelp || !g.onlineAllowed || !online.value || aiMode.value == AiMode.ONLINE) return null
        return (g.onlineTarget() as? ai.abhify.android.ai.OnlineTarget.Personal)?.provider?.takeIf(g.providerStore::usable)
            ?: g.providerStore.priority.firstOrNull(g.providerStore::usable)
    }
    /** Security and privacy state for Settings → Diagnostics (counts and switches only, never secrets). */
    fun securityDiagnostics(): String = buildString {
        val keys = Provider.entries.count { g.providerStore.config(it).configured }
        append("Provider keys on this phone: $keys (Android Keystore AES-256-GCM, excluded from backups and exports) · ")
        append("online AI ${if (g.onlineAllowed) "allowed" else "off (local only)"} · memories online: never sent (AI Privacy Firewall) · ")
        append("sync ${if (g.cloud.session != null && g.syncEnabled) "on" else "off"} · database v${ai.abhify.android.chat.ChatDb.VERSION}")
    }

    // ------------------------------------------------------------------ chat folders and summaries
    val historyFolder = mutableStateOf<String?>(null)                  // null = all
    fun setFolder(id: Long, folder: String?) = viewModelScope.launch { withContext(Dispatchers.IO) { g.db.setFolder(id, folder) }; loadHistory() }
    fun summarizeChat(id: Long) = viewModelScope.launch {
        val md = conversationMarkdown(id)
        aiTask("summarize this chat", ai.abhify.android.learn.Studio.SYSTEM, ai.abhify.android.learn.Studio.summarizeChat() + "\n\n" + md.takeLast(3200),
            "this conversation", 3600, ai.abhify.android.learn.Studio.summarizeChat() + "\n\n" + md.takeLast(24_000)) { r ->
            if (r.text.isNotBlank() && r.status == null) viewModelScope.launch { withContext(Dispatchers.IO) { g.db.setSummary(id, r.text) }; loadHistory() }
            else studio.result.value = StudioState.Result("Chat summary", r.text, r.source, r.status, r.error ?: "The summary wasn't complete; it was not saved.")
        }
    }

    /** Sanitized provider diagnostics for support (never keys). */
    fun providerDiagnostics(): String = buildString {
        appendLine("Abhify ${ai.abhify.android.BuildConfig.VERSION_NAME} · mode ${aiMode.value} · online allowed ${g.onlineAllowed} · internet ${online.value}")
        appendLine("Selected: ${g.onlineTargetSetting ?: "none"} · fallback providers ${g.fallbackProviders} · fallback phone ${g.fallbackToDevice}")
        Provider.entries.forEach { p -> val c = g.providerStore.config(p)
            appendLine("${p.title}: configured=${c.configured} enabled=${c.enabled} model=${c.model} allowCharged=${c.allowCharged} " +
                "problem=${g.providerStore.problem(p) ?: "none"} lastOk=${c.lastOkAt ?: "never"} lastError=${c.lastError ?: "none"}") }
    }
    fun setMemoriesEnabled(on: Boolean) { g.memoriesEnabled = on; memoriesEnabled.value = on }
    fun setCustomPrompt(text: String) { g.customSystemPrompt = text; customPrompt.value = g.customSystemPrompt }
    val customPromptEnabled = mutableStateOf(g.customPromptEnabled)
    fun setCustomPromptEnabled(on: Boolean) { g.customPromptEnabled = on; customPromptEnabled.value = on }
    val personality = mutableStateOf(g.personality)
    fun setPersonality(p: PromptBuilder.Personality) { g.personality = p; personality.value = p }
    /** Exactly the instructions an online provider would receive (no memories, no chat), for the preview. */
    fun instructionsPreview(): String = PromptBuilder.buildNamed(g.assistantName, "(your question)", emptyList(), emptyList(), g.userName, onDevice = false, custom = g.effectiveInstructions())[0].content
    fun clearAllMemories() = viewModelScope.launch {
        withContext(Dispatchers.IO) { g.db.memories().forEach { g.db.deleteMemory(it.id) } }       // soft deletes, so the removal also syncs
        loadMemories(); g.localChanged(); forgetDeletedMemoryText()
    }
    fun resetProviders() { g.providerStore.resetAll(); setOnlineTarget(null); loadProviders() }
    /** Where Online / Auto would send the next question (for the chat header and the disclosure). */
    fun onlineDestination(): String? = onlineDestinations().takeIf { it.isNotEmpty() }?.let { ai.abhify.android.brain.Disclosure.onlineProviders(it) }

    /** 7.3.2 (X2): every online destination this answer may reach, in the order tried (fallback providers included). */
    fun onlineDestinations(): List<String> = ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).mapNotNull { r ->
        when (r) {
            is ai.abhify.android.ai.Route.Personal -> "${r.provider.title} (${g.providerStore.config(r.provider).model}) with this phone's own key"
            ai.abhify.android.ai.Route.Server -> "your Abhify server (shared access)"
            else -> null
        }
    }.ifEmpty { when (val t = g.onlineTarget()) {                         // a selected provider that isn't ready yet: still named
        is OnlineTarget.Personal -> listOf("${t.provider.title} (${g.providerStore.config(t.provider).model}) with this phone's own key")
        OnlineTarget.Shared -> listOf("your Abhify server (shared access)")
        null -> emptyList()
    } }

    // ------------------------------------------------------------------ voice
    /** 7.3.2 (A4): online speech recognition is the consent cell voice.recognition.online, read on every request. */
    val voice = Voice(app).also { v -> v.onlineGrant = { g.consent.load().let { gr -> (gr != null) to gr?.get("voice.recognition.online") } } }

    /** 7.3.2: privacy questions that are not about the online AI (speech, backups): their own dialog and wording. */
    data class PrivacyAsk(val title: String, val detail: String, val allow: String, val deny: String, val onAllow: () -> Unit, val onDeny: () -> Unit = {}, val onCancel: () -> Unit = {})
    val privacyAsk = mutableStateOf<PrivacyAsk?>(null)
    fun answerPrivacyAsk(choice: Boolean?) { val a = privacyAsk.value ?: return; privacyAsk.value = null; when (choice) { true -> a.onAllow(); false -> a.onDeny(); null -> a.onCancel() } }

    private fun askOnlineSpeech(retry: () -> Unit) {
        privacyAsk.value = PrivacyAsk("Use online speech recognition?",
            "This phone can't recognise speech by itself right now. Android's standard recognizer would handle it instead: ${voice.provider}. " +
                "Your audio may leave the phone and be processed by that provider. Abhify never stores the audio. " +
                "You can turn this off any time in Settings → Privacy (Online speech recognition). This is separate from online AI.",
            "Allow", "Don't allow",
            onAllow = { setConsent("voice.recognition.online", true); retry() },
            onDeny = { setConsent("voice.recognition.online", false); voiceError.value = ai.abhify.android.voice.VoiceErrors.ONLINE_SPEECH_OFF })
    }
    val listening = mutableStateOf(false)
    /** 10.3 P2: the Chat composer's hold-to-talk microphone (Listening → Processing → Done). */
    val composerMic = ComposerMic()
    val heard = mutableStateOf("")
    val voiceError = mutableStateOf<String?>(null)
    /** 10.3 P1: the Personal Vocabulary on this phone (never synced or sent; see VocabStore). */
    val vocab by lazy { ai.abhify.android.voice.VocabStore.of(g.prefs) }
    /** 10.3 P1: what the vocabulary changed after recognition, or left as heard (shown under the transcript; never silent). */
    val vocabNote = mutableStateOf<String?>(null)
    /** 10.3 P3: the last recognized text exactly as heard, before any correction (kept in memory for checking). */
    val lastHeardRaw = mutableStateOf<String?>(null)
    /** 10.3 P1/P3: the recognized text with the vocabulary applied; the heard text is kept and every change is explained. */
    fun heardText(raw: String, alternatives: List<String> = emptyList()): String {
        if (raw.isBlank()) return raw
        lastHeardRaw.value = raw
        val r = runCatching { vocab.correct(raw, alternatives) }.getOrNull() ?: return raw
        vocabNote.value = ai.abhify.android.voice.VocabCore.explain(r)
        return r.text
    }
    private fun prepareRecognizer() {
        voice.nameHint = g.assistantName
        voice.vocabHints = runCatching { ai.abhify.android.voice.VocabCore.hintTerms(vocab.all()) }.getOrDefault(emptyList())
        voice.bilingual = voiceSettings.value.language == ai.abhify.android.voice.VoiceSettings.Language.BOTH
    }
    /** 7.1.1: what the last voice attempt was for, so Retry can start it again without restarting the app. */
    private var lastVoiceRequest: Pair<String, (String) -> Unit>? = null

    /** Tap-to-talk. Independent of the AI: listening works (and shows its own errors) whether or not an AI is set up. Never throws. */
    fun startVoice(languageTag: String = java.util.Locale.getDefault().toLanguageTag(), onText: (String) -> Unit) {
        if (listening.value) return                                            // one microphone session at a time
        if (wakeListening.value) stopWake()                                    // tap-to-talk takes the microphone from name listening
        if (voice.isListening) return
        voiceError.value = null; heard.value = ""; listening.value = true; vocabNote.value = null
        lastVoiceRequest = languageTag to onText
        val t0 = System.currentTimeMillis()
        runCatching { warmForVoice() }
        prepareRecognizer()                                                     // 10.3: name + vocabulary hints, English + Hindi
        ai.abhify.android.device.VoiceLog.add("mic", "tap-to-talk start (recognizer ${voice.mode})")
        try {
            voice.listen(onPartial = { heard.value = it }, onResult = { raw -> val text = heardText(raw, voice.lastResults.drop(1)); listening.value = false; voiceState.level.floatValue = 0f
                    ai.abhify.android.device.VoiceLog.add("recognizer", if (text.isBlank()) "result: empty" else "result: ${text.length} chars")
                    android.util.Log.i("AbhifyVoice", "speech recognised in ${System.currentTimeMillis() - t0} ms after the mic started")   // timing only, no text
                    if (!voiceState.active.value) resumeWakeSoon()
                    if (text.isNotBlank()) runCatching { onText(text) }.onFailure { voiceError.value = "Something went wrong with what was heard. Your words: \"${text.take(200)}\""; pendingInput.value = text }
                    else { voiceError.value = ai.abhify.android.voice.VoiceErrors.NOT_HEARD; if (voiceState.active.value) voiceState.onSpeechFinished() } },
                onError = { listening.value = false; voiceState.level.floatValue = 0f; ai.abhify.android.device.VoiceLog.add("recognizer", "error")
                    if (it == ai.abhify.android.voice.VoiceErrors.NEEDS_ONLINE_CONSENT) askOnlineSpeech { startVoice(languageTag, onText) }   // 7.3.2: ask, nothing started
                    else voiceError.value = it
                    if (!voiceState.active.value) resumeWakeSoon() },
                languageTag = languageTag)
        } catch (e: Exception) {
            listening.value = false; voiceError.value = ai.abhify.android.voice.VoiceErrors.START_FAILED
        }
    }
    // ------------------------------------------------------------------ 7.1.1 wake word (foreground only, off by default)
    /** True while the microphone listens for the assistant's name (a pill on every screen shows it, with Stop). */
    val wakeListening = mutableStateOf(false)
    val wakeNote = mutableStateOf<String?>(null)
    private var foreground = false
    val isForeground get() = foreground
    private var wakeErrors = 0

    /** 7.1.0: the offline Vosk wake-word engine (installed only when the user taps Install). */
    val vosk get() = g.vosk                                                     // 9.2.0-dev.5: shared with the background service
    init { g.releaseHelpers = { if (!wakeListening.value) vosk.releaseIfIdle() } }        // 9.0: freed before a large model starts
    val voskInstalled = mutableStateOf(false)
    val voskProgress = mutableStateOf<Pair<Long, Long>?>(null)
    fun refreshVosk() { voskInstalled.value = runCatching { vosk.installed() }.getOrDefault(false) }
    fun installVosk() {
        if (voskProgress.value != null) return
        voskProgress.value = 0L to ai.abhify.android.voice.VoskWake.BYTES; wakeNote.value = null
        viewModelScope.launch {
            val err = withContext(Dispatchers.IO) { runCatching { vosk.install { got, total -> voskProgress.value = got to total } }.getOrElse { "Install failed: ${it.message}" } }
            voskProgress.value = null; refreshVosk()
            wakeNote.value = err ?: "✓ Offline wake word installed. Turn on \"Listen for…\" to use it."
        }
    }
    fun removeVosk() { stopWake(); stopBackgroundWake(); runCatching { vosk.remove() }; refreshVosk() }
    fun cancelVoskInstall() { vosk.cancel = true }
    /** 7.1.0: "Test wake word": listens up to 10 s for the name with the offline engine and says whether it heard it. */
    val wakeTest = mutableStateOf<String?>(null)
    fun testWake() {
        if (!voskInstalled.value || !micGranted()) { wakeTest.value = "Install the offline wake word and allow the microphone first."; return }
        stopWake(); wakeTest.value = "Say \"Hey ${g.assistantName}\" now…"
        viewModelScope.launch {
            val err = withContext(Dispatchers.IO) { vosk.prepare() }
            if (err != null) { wakeTest.value = err; return@launch }
            var done = false
            vosk.start(g.assistantName, onHit = { heard -> done = true; wakeTest.value = "✓ Heard \"$heard\". The wake word works." },
                onError = { msg -> done = true; wakeTest.value = msg })
            delay(10_000)
            if (!done) { vosk.stop(); wakeTest.value = "Didn't hear \"${g.assistantName}\" in 10 seconds. Speak clearly, closer to the phone; or choose a name that is a common English word or name." }
            resumeWakeSoon()
        }
    }
    /** 7.1.0: "Test microphone": 3 s of real input level (nothing is recorded or kept). */
    val micTest = mutableStateOf<String?>(null)
    fun testMic() {
        if (!micGranted()) { micTest.value = "Allow the microphone first (tap the microphone in the Assistant once)."; return }
        if (listening.value) { micTest.value = "Stop listening first."; return }
        stopWake(); micTest.value = "Listening for 3 seconds: say something…"
        viewModelScope.launch {
            micTest.value = withContext(Dispatchers.IO) { runCatching {
                val rate = 16000
                val size = maxOf(android.media.AudioRecord.getMinBufferSize(rate, android.media.AudioFormat.CHANNEL_IN_MONO, android.media.AudioFormat.ENCODING_PCM_16BIT), 4096)
                @Suppress("MissingPermission")
                val rec = android.media.AudioRecord(android.media.MediaRecorder.AudioSource.VOICE_RECOGNITION, rate, android.media.AudioFormat.CHANNEL_IN_MONO,
                    android.media.AudioFormat.ENCODING_PCM_16BIT, size)
                var peak = 0
                try {
                    rec.startRecording(); val buf = ShortArray(size / 2); val end = System.currentTimeMillis() + 3000
                    while (System.currentTimeMillis() < end) { val n = rec.read(buf, 0, buf.size); for (i in 0 until maxOf(n, 0)) peak = maxOf(peak, kotlin.math.abs(buf[i].toInt())) }
                } finally { runCatching { rec.stop() }; rec.release() }
                when { peak < 300 -> "No sound reached the app. Check that no other app uses the microphone and that it isn't blocked in Android's privacy settings."
                    peak < 2000 -> "The microphone works but is quiet. Speak closer to the phone."
                    else -> "✓ The microphone works and picks up your voice." }
            }.getOrElse { "The microphone couldn't be opened (${it.javaClass.simpleName})." } }
            resumeWakeSoon()
        }
    }

    /** Why name listening can't be used on this phone (null = it can). Audio never leaves the phone: Vosk, or the on-device recogniser. */
    fun wakeSupport(): String? = when {
        !voiceSettings.value.enabled -> "Turn on the voice assistant above first."
        voskInstalled.value -> null
        voice.mode == ai.abhify.android.voice.Voice.Mode.ON_DEVICE -> null
        else -> "Install the offline wake word below (about 41 MB). This phone has no on-device speech recognizer, and its own recognizer may send audio to Google, so Abhify doesn't use it for this."
    }
    private fun micGranted() = androidx.core.content.ContextCompat.checkSelfPermission(getApplication(), android.Manifest.permission.RECORD_AUDIO) ==
        android.content.pm.PackageManager.PERMISSION_GRANTED
    private fun wakeAllowed() = foreground && voiceSettings.value.wakeWord && wakeSupport() == null && micGranted() &&
        !listening.value && !voiceState.active.value && !speaking.value && !generating.value
    fun setWake(on: Boolean) {
        setVoiceSettings(voiceSettings.value.copy(wakeWord = on)); wakeNote.value = null
        if (on) resumeWake() else stopWake()
        syncBackgroundWake()
    }
    fun onAppForeground() {
        foreground = true; refreshVosk()
        ai.abhify.android.voice.BackgroundWakeService.setAppVisible(true)       // 9.2.0-dev.5: the service frees the microphone first
        syncBackgroundWake(); resumeWakeSoon()
    }

    // ------------------------------------------------------------------ 9.2.0-dev.5 "Hey Abhi" in other apps (owner-approved, off by default)
    val bgWakeRunning = mutableStateOf(false)
    val bgWakeNote = mutableStateOf<String?>(null)
    init { ai.abhify.android.voice.BackgroundWakeService.onChanged = { viewModelScope.launch(Dispatchers.Main) { refreshBackgroundWake() } } }
    private fun battery(): Pair<Int, Boolean> = ai.abhify.android.voice.BackgroundWakeService.batteryOf(
        runCatching { getApplication<android.app.Application>().registerReceiver(null, android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED)) }.getOrNull())
    /** Why background listening can't run now (null = it can; "off" = the switch is off). */
    fun backgroundWakeBlocker(): String? { val (pct, chg) = battery()
        return ai.abhify.android.voice.BackgroundWakePolicy.blocker(voiceSettings.value, voskInstalled.value, micGranted(), pct, chg) }
    fun refreshBackgroundWake() {
        bgWakeRunning.value = ai.abhify.android.voice.BackgroundWakeService.running
        bgWakeNote.value = ai.abhify.android.voice.BackgroundWakeService.lastStop
        val s = ai.abhify.android.voice.VoiceSettings.fromJson(g.prefs.getString("voice_settings", null))        // the notification's Stop may have turned it off
        if (s.backgroundWake != voiceSettings.value.backgroundWake) voiceSettings.value = voiceSettings.value.copy(backgroundWake = s.backgroundWake)
    }
    fun setBackgroundWake(on: Boolean) {
        setVoiceSettings(voiceSettings.value.copy(backgroundWake = on))
        if (!on) ai.abhify.android.voice.BackgroundWakeService.lastStop = null
        syncBackgroundWake()
    }
    /** Starts the service while the app is on screen (Android allows a microphone service to start only then), or stops it. */
    fun syncBackgroundWake() {
        val why = backgroundWakeBlocker()
        val app = getApplication<android.app.Application>()
        if (why == null) { if (foreground && !ai.abhify.android.voice.BackgroundWakeService.running) ai.abhify.android.voice.BackgroundWakeService.start(app) }
        else { stopBackgroundWake(); if (why != "off" && voiceSettings.value.backgroundWake) ai.abhify.android.voice.BackgroundWakeService.lastStop = why }
        refreshBackgroundWake()
    }
    private fun stopBackgroundWake() { ai.abhify.android.voice.BackgroundWakeService.stop(getApplication()) }
    /** Leaving the app: every microphone use stops (tap-to-talk, conversation, name listening). */
    fun releaseMicrophone() {
        foreground = false
        stopWake()
        if (listening.value) cancelVoice()
        if (voiceState.active.value) voiceState.stop()
        ai.abhify.android.voice.BackgroundWakeService.setAppVisible(false)      // 9.2.0-dev.5: only if the owner's switch started it
    }
    fun resumeWakeSoon() { viewModelScope.launch { delay(600); resumeWake() } }
    fun resumeWake() { if (!wakeAllowed() || wakeListening.value) return; wakeErrors = 0; wakeLoop() }
    fun stopWake() { if (wakeListening.value) { wakeListening.value = false; runCatching { vosk.stop() }; voice.cancelListening() } }
    private fun wakeLoop() {
        if (!wakeAllowed()) { wakeListening.value = false; return }
        wakeListening.value = true
        if (voskInstalled.value) {                                            // 7.1.0: offline Vosk engine (any phone)
            viewModelScope.launch {
                val err = withContext(Dispatchers.IO) { vosk.prepare() }
                if (!wakeListening.value) return@launch
                if (err != null) { wakeListening.value = false; wakeNote.value = err; return@launch }
                vosk.start(g.assistantName, onHit = { wakeListening.value = false; voiceState.startFromWake("") },
                    onError = { msg -> if (wakeListening.value) { if (++wakeErrors >= 5) { wakeListening.value = false; wakeNote.value = "Stopped listening for the name: $msg" } else wakeAgain(3000) } })
            }
            return
        }
        prepareRecognizer()
        runCatching {
            voice.listen(onPartial = {}, onResult = { text ->
                val hit = ai.abhify.android.voice.WakeMatcher.match(text, g.assistantName)
                // 10.3 P1: the command after the name gets the vocabulary correction too (explained, never silent)
                if (hit != null) { wakeListening.value = false; voiceState.startFromWake(heardText(hit.command)) } else wakeAgain(250)
            }, onError = { msg ->
                if (msg == ai.abhify.android.voice.VoiceErrors.NOT_HEARD) wakeAgain(250)
                else if (++wakeErrors >= 5) { wakeListening.value = false; wakeNote.value = "Stopped listening for the name: $msg" }
                else wakeAgain(3000)
            }, languageTag = voiceSettings.value.recognitionTag(java.util.Locale.getDefault().toLanguageTag()))
        }.onFailure { wakeListening.value = false; wakeNote.value = "Couldn't listen for the name on this phone." }
    }
    private fun wakeAgain(ms: Long) { viewModelScope.launch { delay(ms); if (wakeListening.value) wakeLoop() } }

    /** 7.1.1: the Retry button after a voice error: the same request again. */
    fun retryVoice() { val (tag, cb) = lastVoiceRequest ?: return; voiceError.value = null; startVoice(tag, cb) }

    /** 7.1.1: why a question can't be answered right now (no AI model, no provider, offline…), or null when it can. */
    fun assistantProblem(): String? = runCatching {
        (ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).singleOrNull() as? ai.abhify.android.ai.Route.Unavailable)?.reason
    }.getOrElse { "The AI isn't ready (${it.message ?: "unknown problem"})." }

    // ------------------------------------------------------------------ 5.4 Personal Voice Companion
    val voiceState by lazy { VoiceState(this) }
    val voiceSettings = mutableStateOf(ai.abhify.android.voice.VoiceSettings.fromJson(g.prefs.getString("voice_settings", null),
        g.prefs.getFloat("speech_rate", 1.0f)))
    fun setVoiceSettings(s: ai.abhify.android.voice.VoiceSettings) {
        voiceSettings.value = s; g.prefs.edit().putString("voice_settings", s.toJson()).apply(); applyVoiceSettings()
        if (!s.enabled && voiceState.active.value) voiceState.stop()
    }
    private fun applyVoiceSettings() {
        val s = voiceSettings.value; voice.preferredVoice = null; voice.preferredStyle = ai.abhify.android.voice.VoiceSettings.Style.ASSISTANT   // 7.1.0: one voice
        voice.picked = ai.abhify.android.voice.VoiceSettings.Style.entries.associateWith { s.picked(it) }
        voice.setRate(s.rate); voice.setPitch(s.pitch); speechRate.value = s.rate
    }
    /** 7.1.0-dev.2: the assistant's name on this phone (Settings → AI personalization). */
    val assistantName = mutableStateOf(g.assistantName)
    fun setAssistantName(name: String): String? = runCatching { g.assistantName = name; assistantName.value = g.assistantName; notify("Name saved: ${g.assistantName}"); null }
        .getOrElse { it.message ?: "That name can't be used." }

    /**
     * Voice warm-up: when the next answer comes from the phone's model and it isn't loaded yet, it is loaded while the
     * user speaks (the same model the chat would load; nothing is generated and no setting changes). A send during the
     * load waits for it (ensureModel holds a lock) instead of loading twice.
     */
    private fun warmForVoice() {
        if (g.engine.loaded != null || g.store.active() == null || generating.value || taskBusy.value != null) return
        // 7.1.1: on a low-memory phone, loading the model (~1 GB) while the speech recogniser runs can get the app killed;
        // there the model loads when the question is sent instead
        if (g.memoryProfile().first == ai.abhify.android.device.MemoryProfile.LOW) return
        if (ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).first() !is ai.abhify.android.ai.Route.Device) return
        viewModelScope.launch {
            val t0 = System.currentTimeMillis()
            val ok = readyDevice()
            android.util.Log.i("AbhifyVoice", "phone model warm-up ${if (ok) "done" else "failed"} in ${System.currentTimeMillis() - t0} ms")
        }
    }
    /** 8.13 (owner): while the opening shows, the phone's model is loaded, so Home opens ready to answer. Only when the next
     *  answer comes from the phone's model and the phone isn't low on memory (the voice warm-up's rules); never blocks: the
     *  opening ends after at most 4.5 s and the load continues behind Home. */
    val BG_RELEASE_MS = 3 * 60 * 1000L
    /** 8.13: the first launch ever gets the complete opening; later launches a shorter one. */
    val firstOpening: Boolean = !g.prefs.getBoolean("intro_full_seen", false).also { if (!it) g.prefs.edit().putBoolean("intro_full_seen", true).apply() }
    val startReady = mutableStateOf(false)
    val startStatus = mutableStateOf("Starting Abhi…")
    private var startWarmed = false
    fun warmAtStart() {
        if (startWarmed) return
        startWarmed = true
        viewModelScope.launch {
            val warm = runCatching {
                g.engine.loaded == null && g.store.active() != null && g.memoryProfile().first != ai.abhify.android.device.MemoryProfile.LOW &&
                    ai.abhify.android.ai.RoutePolicy.plan(routeInputs()).first() is ai.abhify.android.ai.Route.Device
            }.getOrDefault(false)
            if (warm) { startStatus.value = "Loading your AI model…"; runCatching { readyDevice() } }
            startStatus.value = runCatching { orbStatusOf(this@AppViewModel, OrbState.IDLE) }.getOrDefault("Ready"); startReady.value = true   // 9.2 dev.9.1 (R1): "No AI model yet" with none
        }
    }
    /** 8.13 (owner: "otherwise free up the memory"): 3 minutes after the app goes to the background the phone's model is unloaded
     *  (never during an answer, an AI task or voice); when the app comes back it is loaded again with the same rules as above. */
    private var bgRelease: kotlinx.coroutines.Job? = null
    private var unloadedInBackground = false
    fun appBackgrounded() {
        bgRelease?.cancel()
        bgRelease = viewModelScope.launch {
            kotlinx.coroutines.delay(BG_RELEASE_MS)
            if (generating.value || taskBusy.value != null || listening.value || voiceState.active.value) return@launch
            runCatching { g.engine.unload() }
            unloadedInBackground = true
            android.util.Log.i("AbhifyMemory", "phone model unloaded after ${BG_RELEASE_MS / 1000} s in the background")
        }
    }
    fun appForegrounded() {
        bgRelease?.cancel(); bgRelease = null
        if (unloadedInBackground) { unloadedInBackground = false; startWarmed = false; warmAtStart() }
    }
    fun stopVoice() { voice.stopListening(); listening.value = false }
    fun cancelVoice() { voice.cancelListening(); listening.value = false; heard.value = "" }
    val speaking = mutableStateOf(false)
    init {
        voice.onSpeaking = { on -> viewModelScope.launch(Dispatchers.Main) { speaking.value = on; if (voiceState.active.value) voiceState.onSpeakingChanged(on); if (!on && voiceState.active.value) voiceState.onSpeechFinished()
            if (!on && !voiceState.active.value) resumeWakeSoon() } }
        voice.onLevel = { l -> viewModelScope.launch(Dispatchers.Main) { voiceState.level.floatValue = l } }
        voice.onSpeakError = { m -> viewModelScope.launch(Dispatchers.Main) { speaking.value = false; voiceError.value = m } }
        voice.onProgress = { i, n -> viewModelScope.launch(Dispatchers.Main) { speechProgress.value = i to n } }
    }
    fun speak(text: String) { speechPaused.value = false; voice.speak(text); speechOwner.value = voice.owner }
    fun stopSpeaking() { speechPaused.value = false; voice.stopSpeaking(); speechOwner.value = null }
    /** 5.6: queue more of the same answer after what is being spoken (Talk to Me streaming). */
    fun speakAppend(parts: List<String>) { speechPaused.value = false; voice.appendParts(parts, "chat"); speechOwner.value = voice.owner }
    /** Who the current reading belongs to ("chat", "news") and where it is: (part, parts). */
    val speechOwner = mutableStateOf<String?>(null)
    val speechProgress = mutableStateOf(0 to 0)
    val speechRate = mutableStateOf(1.0f)
    init { applyVoiceSettings() }                                  // 5.4: saved voice and speed (after speechRate exists)
    /** News: read the briefing/summary already on screen (no new AI request). One part per item. */
    fun listenNews(title: String, text: String) {
        val parts = Voice.newsParts(title, text)
        if (parts.isEmpty()) { voiceError.value = "There is nothing to read yet."; return }
        speechPaused.value = false; speechProgress.value = 0 to parts.size
        voice.speakParts(parts, "news"); speechOwner.value = "news"
    }
    fun skipSpeech(delta: Int) { speechPaused.value = false; voice.skip(delta) }
    fun setSpeechRate(r: Float) { speechRate.value = r; voice.setRate(r)
        setVoiceSettings(voiceSettings.value.copy(speed = ai.abhify.android.voice.VoiceSettings.Speed.CUSTOM, customRate = r)) }   // 5.4: persisted
    val speechPaused = mutableStateOf(false)
    fun pauseSpeaking() { if (voice.pauseSpeaking()) speechPaused.value = true }
    fun resumeSpeaking() { speechPaused.value = false; voice.resumeSpeaking() }
    fun setReadAloud(on: Boolean) { g.readAloud = on; if (!on) voice.stopSpeaking() }

    // ------------------------------------------------------------------ learn (interview + quiz), offline on the phone
    val learnMode = mutableStateOf(8)                              // index into LEARN_SECTIONS (7.2: opens on Prepare)
    val knowledgeSection = mutableIntStateOf(0)                    // Knowledge tab: 0 My Knowledge, 1 Workspaces (v4.0: search can open either)
    val category = mutableStateOf("all")
    val interview = mutableStateListOf<InterviewQuestion>().apply { addAll(g.bank.questions.shuffled()) }
    val revealed = mutableStateListOf<String>()
    val learnBusy = mutableStateOf(false)
    val learnMessage = mutableStateOf<String?>(null)
    val progress = mutableStateOf(ChatDb.Progress(0, 0, 0, 0))
    fun refreshProgress() = viewModelScope.launch { progress.value = withContext(Dispatchers.IO) { g.db.progress() } }
    fun setCategory(c: String) { category.value = c; interview.clear(); interview.addAll(g.bank.questions(c).shuffled()); newQuiz() }
    /**
     * Question Bank refresh: the curated questions of the current category in a new order, with the AI-written ones kept
     * at the top. Nothing is deleted and the category filter stays. One refresh at a time.
     */
    val bankRefreshing = mutableStateOf(false)
    fun refreshBank() {
        if (bankRefreshing.value) return
        bankRefreshing.value = true
        viewModelScope.launch {
            val ai = interview.filter { it.generated }
            val curated = withContext(Dispatchers.Default) { g.bank.questions(category.value).shuffled() }
            interview.clear(); interview.addAll(ai + curated.filter { c -> ai.none { it.question == c.question } })
            revealed.clear()
            kotlinx.coroutines.delay(350)                                        // the indicator is visible: the refresh happened
            bankRefreshing.value = false
        }
    }
    fun reveal(q: InterviewQuestion) {
        if (q.question in revealed) { revealed.remove(q.question); return }
        revealed += q.question
        viewModelScope.launch(Dispatchers.IO) { g.db.recordInterviewView(q.category, q.question); progress.value = g.db.progress() }
    }
    private fun label(c: String) = g.bank.categories.firstOrNull { it.first == c }?.second ?: "AI and machine learning"
    private fun pickCategory() = category.value.takeIf { it != "all" } ?: g.bank.categories.random().first
    fun generateInterview() = learnTask {
        val c = pickCategory()
        Learning.parseInterview(complete(Learning.interviewPrompt(label(c), interview.map { it.question }), 320), c)
            ?.let { interview.add(0, it); null } ?: "The AI's answer wasn't usable this time. Try again, or use the built-in questions."
    }
    val quiz = mutableStateListOf<Mcq>()
    val quizIndex = mutableIntStateOf(0)
    val picked = mutableStateOf<Int?>(null)
    val roundScore = mutableIntStateOf(0)
    fun newQuiz() { quiz.clear(); quiz.addAll(g.bank.mcqs(category.value).shuffled().take(5)); quizIndex.intValue = 0; picked.value = null; roundScore.intValue = 0 }
    fun answerQuiz(i: Int) {
        val m = quiz.getOrNull(quizIndex.intValue) ?: return
        if (picked.value != null) return
        picked.value = i; if (i == m.correct) roundScore.intValue++
        viewModelScope.launch(Dispatchers.IO) { g.db.recordAnswer(m.category, m.question, i == m.correct); progress.value = g.db.progress() }
    }
    fun nextQuestion() { quizIndex.intValue++; picked.value = null }
    fun generateMcq() = learnTask {
        val c = pickCategory()
        Learning.parseMcq(complete(Learning.mcqPrompt(label(c), quiz.map { it.question }), 260), c)
            ?.let { quiz.add(quizIndex.intValue + if (picked.value != null) 1 else 0, it); null }
            ?: "The AI's question didn't pass the checks (4 different options, one correct). Try again."
    }
    /** Learning content is written by the on-phone model (works offline). */
    private suspend fun complete(prompt: List<PromptBuilder.Msg>, maxTokens: Int): String {
        val sb = StringBuilder()
        g.engine.generate(prompt, maxTokens, 0.7f, seed = (System.nanoTime() % 100000).toInt()).collect { if (it is LlmEngine.Event.Token) sb.append(it.text) }
        return sb.toString()
    }
    private fun learnTask(block: suspend () -> String?) = viewModelScope.launch {
        if (learnBusy.value || generating.value) return@launch
        learnBusy.value = true; learnMessage.value = null
        try { learnMessage.value = if (!readyDevice()) (engine.value as? Engine.Error)?.message else block() }
        catch (e: Exception) { learnMessage.value = "Failed: ${e.message}" }
        finally { learnBusy.value = false }
    }

    // ------------------------------------------------------------------ news (online only)
    val news = mutableStateOf<NewsRepository.Result?>(g.news.cached())
    val newsLoading = mutableStateOf(false)
    fun refreshNews() = viewModelScope.launch {
        if (newsLoading.value) return@launch
        newsLoading.value = true
        news.value = runCatching { g.news.refresh() }.getOrElse { news.value }
        newsLoading.value = false
    }
    fun askAbout(item: NewsItem) = send("Explain this AI news for a learner, and why it matters: \"${item.title}\". ${item.summary}")

    // ------------------------------------------------------------------ model tools
    fun runBenchmark() = tool { benchmark().first }

    /** 9.7 dev.5: Benchmark's body, shared with the Speed check (the text and the saved record are unchanged). */
    private suspend fun benchmark(): Pair<String, ai.abhify.android.ai.SpeedCheck.Bench?> {
        // 9.1: load time is measured from a cold start (the model is unloaded first; nothing else is running: tool() is exclusive)
        if (generating.value) return "Wait for the current answer to finish, then run the benchmark." to null
        g.engine.unload(); engine.value = Engine.NotLoaded
        val loadStart = System.currentTimeMillis()
        if (!readyDevice()) return "Benchmark not possible: ${(engine.value as? Engine.Error)?.message}" to null
        val loadMs = System.currentTimeMillis() - loadStart
        val inst = g.store.active()!!
        val battery = getApplication<Application>().registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val tempBefore = battery?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1)?.div(10.0)
        val prompt = listOf(PromptBuilder.Msg("system", ai.abhify.android.ai.BenchStats.WORKLOAD_SYSTEM), PromptBuilder.Msg("user", ai.abhify.android.ai.BenchStats.WORKLOAD_USER))
        val runs = (1..3).mapNotNull { _ ->
            var s: LlmEngine.Stats? = null
            g.engine.generate(prompt, maxTokens = 128, temperature = 0f).collect { if (it is LlmEngine.Event.Finished) s = it.stats }
            s
        }
        // 9.1: a Hindi check (script only, not a quality score) and a long-context check (a code word from ~500 tokens back)
        suspend fun answer(user: String, max: Int): String = StringBuilder().also { sb ->
            g.engine.generate(listOf(PromptBuilder.Msg("system", "You are a helpful assistant."), PromptBuilder.Msg("user", user)), maxTokens = max, temperature = 0f)
                .collect { if (it is LlmEngine.Event.Token) sb.append(it.text) }
        }.toString()
        val hindi = runCatching { ai.abhify.android.ai.BenchStats.hindiOk(answer("हिंदी में एक वाक्य में बताइए: पानी क्यों ज़रूरी है?", 48)) }.getOrNull()
        val long = if (inst.context >= 1024) runCatching { ai.abhify.android.ai.BenchStats.longOk(answer(ai.abhify.android.ai.BenchStats.longPrompt(), 12)) }.getOrNull() else null
        val peak = g.engine.peakMemoryMb()
        val inUse = g.engine.currentMemoryMb()
        // memory given back: unload, let Android settle, compare the phone's free memory (the model loads again with the next question)
        val freeBefore = DeviceProbe.read(getApplication()).availRamMb
        g.engine.unload(); engine.value = Engine.NotLoaded; System.gc()
        kotlinx.coroutines.delay(800)
        val released = (DeviceProbe.read(getApplication()).availRamMb - freeBefore).coerceAtLeast(0)
        val stable = ai.abhify.android.ai.BenchStats.stable(runs.map { it.tokensPerSecond })
        val battery2 = getApplication<Application>().registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val tempAfter = battery2?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1)?.div(10.0)
        refreshDevice()
        val d = device.value
        val emulator = ai.abhify.android.ai.BenchStats.isEmulator()
        fun t(v: Double?) = v?.takeIf { it > 0 }                                      // -1 → unknown
        if (runs.isNotEmpty()) ai.abhify.android.ai.BenchStats.save(g.prefs, inst.id, ai.abhify.android.ai.BenchStats.Record(loadMs,
            runs.map { it.firstTokenMs }.average(), runs.map { it.tokensPerSecond }.average(), peak, released, long, hindi, stable, System.currentTimeMillis(),
            t(tempBefore), t(tempAfter), d.thermalStatus, emulator))
        modelRev.intValue++
        val bench = if (runs.isEmpty()) null else ai.abhify.android.ai.SpeedCheck.Bench(inst.id, inst.context, g.threads(), loadMs,
            runs.map { it.firstTokenMs }.average(), runs.map { it.tokensPerSecond }.average(), peak, inUse, emulator)
        return buildString {
            if (emulator) appendLine("⚠ Emulator: these numbers measure the computer running the emulator, not a phone.")
            appendLine("Abhify benchmark · ${d.manufacturer} ${d.model} · ${d.socModel} · Android ${d.release} (API ${d.sdkInt})")
            appendLine("Model ${inst.id} · context ${inst.context} · ${g.threads()} threads · ${g.backendLabel()} · ${g.runtimeLabel}")
            appendLine("Load (cold start): %.1f s".format(loadMs / 1000.0))
            runs.forEachIndexed { i, s -> appendLine("Run ${i + 1}: prompt ${s.promptTokens} tok, first token %.0f ms, %d tok at %.1f tok/s".format(s.firstTokenMs, s.generatedTokens, s.tokensPerSecond)) }
            appendLine("Repeated runs: ${if (stable) "stable" else "unstable (speeds differ by 25 % or more, or a run wrote nothing)"}")
            appendLine("Hindi check (answer in Devanagari): ${when (hindi) { true -> "passed"; false -> "failed"; null -> "not run" }} · long-context check: ${when (long) { true -> "passed"; false -> "failed"; null -> "not run" }}")
            appendLine("Peak app memory $peak MB · while loaded $inUse MB · given back after unloading about $released MB")
            appendLine("The model was unloaded after the test; it loads again with your next question.")
            appendLine("Battery temperature ${t(tempBefore) ?: "?"} → ${t(tempAfter) ?: "?"} °C · thermal status ${ai.abhify.android.ai.BenchStats.thermalLabel(d.thermalStatus)}")
            append("CPU: ${DeviceProbe.cpuSummary(d)}")
        } to bench
    }

    /**
     * 9.7 dev.5 Speed check: Benchmark (unchanged), then a 5-step agent run on the same model (timed, not saved as a workflow),
     * compared with the owner's 9.6.0 Benchmark when the setup is the same. The report is kept in the app folder
     * (speed_check.txt) to share by hand; nothing is sent anywhere.
     */
    fun runSpeedCheck() = tool {
        val (benchText, bench) = benchmark()
        val steps = ArrayList<Long>()
        if (bench != null && readyDevice()) {
            var previous: String? = null
            for (i in ai.abhify.android.ai.SpeedCheck.WORKFLOW_STEPS.indices) {
                val p = ai.abhify.android.ai.SpeedCheck.stepPrompt(workspace.catalog, i, previous)
                val sb = StringBuilder(); val t0 = System.currentTimeMillis()
                g.engine.generate(listOf(PromptBuilder.Msg("system", p.system), PromptBuilder.Msg("user", p.user)), maxTokens = ai.abhify.android.ai.SpeedCheck.STEP_TOKENS, temperature = 0f)
                    .collect { if (it is LlmEngine.Event.Token) sb.append(it.text) }
                steps += System.currentTimeMillis() - t0; previous = sb.toString()
            }
            g.engine.unload(); engine.value = Engine.NotLoaded
        }
        val at = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.US).format(java.util.Date())
        val ocr = runCatching { ai.abhify.android.ocr.OcrSelfTest.run(g, g.ocrHindi) }.getOrElse { "not run (${it.message})" }   // 9.9 dev.5: time per page
        val text = ai.abhify.android.ai.SpeedCheck.report(benchText, bench, steps, at) + "\nText in images, one page on this phone (9.9): $ocr\n"
        runCatching { java.io.File(getApplication<Application>().filesDir, "speed_check.txt").writeText(text) }
        text + "\n\nSaved on this phone as speed_check.txt (nothing was sent). Copy this text to share it."
    }

    fun checkGpu() = tool {
        val inst = g.store.active() ?: return@tool "No model installed."
        val model = g.catalog.byId(inst.id)!!
        val backend = g.engine.backend()
        if (!backend.hasGpu) return@tool "No usable GPU backend on this phone/build (devices: ${backend.devices.joinToString { it.name }}). The CPU is used."
        if (!model.vulkanSupported) return@tool "${model.name} has no GPU path. The CPU is used."
        // 9.1 Phase 2: the SAME workload as Benchmark on each side (2 runs each), with the settings chat uses (memory-saving mode
        // for large models), after the same free-memory check. The decision rule is unchanged (BenchStats.gpuWins).
        if (generating.value) return@tool "Wait for the current answer to finish, then test the GPU."
        val file = g.store.modelFile(inst.id)
        val lite = ai.abhify.android.model.ModelSelector.lite(model)
        g.engine.unload(); engine.value = Engine.NotLoaded; g.freeForLargeModel()
        ai.abhify.android.model.ModelSelector.loadBlocker(model, DeviceProbe.read(getApplication()).availRamMb)?.let { return@tool "GPU test not started: $it" }
        val prompt = listOf(PromptBuilder.Msg("system", ai.abhify.android.ai.BenchStats.WORKLOAD_SYSTEM), PromptBuilder.Msg("user", ai.abhify.android.ai.BenchStats.WORKLOAD_USER))
        suspend fun run(gpu: Int): Pair<String, ai.abhify.android.ai.BenchStats.Side>? {
            val t0 = System.currentTimeMillis()
            g.guardedLoad(inst.id, file, inst.context, gpu, lite = lite)?.let { return null }   // 9.1: a crash here turns the GPU off next start
            val loadMs = System.currentTimeMillis() - t0
            var text = ""
            val stats = (1..2).mapNotNull { i ->
                val sb = StringBuilder(); var s: LlmEngine.Stats? = null
                g.engine.generate(prompt, 64, 0f).collect { e -> if (e is LlmEngine.Event.Token) sb.append(e.text) else if (e is LlmEngine.Event.Finished) s = e.stats }
                if (i == 1) text = sb.toString()
                s
            }
            val mem = g.engine.currentMemoryMb()
            g.engine.unload()
            if (stats.isEmpty()) return null
            return text to ai.abhify.android.ai.BenchStats.Side(loadMs, stats.map { it.firstTokenMs }.average(), stats.map { it.tokensPerSecond }.average(), mem)
        }
        val cpu = run(0) ?: run { engine.value = Engine.NotLoaded; return@tool "The CPU run failed; GPU check skipped." }
        val gpu = run(99)
        engine.value = Engine.NotLoaded
        val same = gpu != null && gpu.first.take(40) == cpu.first.take(40)
        g.gpuEnabled = ai.abhify.android.ai.BenchStats.gpuWins(cpu.first, gpu?.first, cpu.second.tps, gpu?.second?.tps)
        ai.abhify.android.ai.BenchStats.saveGpu(g.prefs, inst.id, ai.abhify.android.ai.BenchStats.GpuCompare(cpu.second, gpu?.second, same, g.gpuEnabled, lite, System.currentTimeMillis()))
        modelRev.intValue++
        fun side(s: ai.abhify.android.ai.BenchStats.Side) = "load %.1f s · first words %.1f s · %.1f tok/s · %d MB".format(s.loadMs / 1000.0, s.firstTokenMs / 1000.0, s.tps, s.memMb)
        buildString {
            if (ai.abhify.android.ai.BenchStats.isEmulator()) appendLine("⚠ Emulator: these numbers measure the computer running the emulator, not a phone.")
            appendLine("Same workload as Benchmark, 2 runs each${if (lite) ", memory-saving mode" else ""}.")
            appendLine("CPU: ${side(cpu.second)}")
            appendLine("GPU: ${gpu?.second?.let { side(it) } ?: "failed to start"}")
            append("Same answer: ${if (same) "yes" else "NO"} · GPU ${if (g.gpuEnabled) "enabled for ${model.name} on this phone (other models stay on the CPU until they pass this test)" else "not enabled for ${model.name} (CPU stays in use)"}")
        }
    }

    fun verifyModel() = tool(Dispatchers.IO) {
        val inst = g.store.active() ?: return@tool "No model installed."
        if (g.store.verifyFully(inst)) "✅ The model file matches its SHA-256 (${inst.sha256.take(16)}…)."
        else "❌ The model file does NOT match its SHA-256. Remove it and download it again."
    }

    fun removeModel(id: String) = viewModelScope.launch {
        stop(); g.engine.unload(); engine.value = Engine.NotLoaded
        withContext(Dispatchers.IO) { g.store.remove(id); g.mirrorModels() }
        modelRev.intValue++
        refreshDevice()
    }

    /** 9.1 Phase 2: the model start that never finished the last time the app ran (shown in Model Hub → In use until dismissed). */
    val interruptedNotice = mutableStateOf(g.interruptedLoad?.let { i ->
        val name = g.catalog.byId(i.modelId)?.name ?: i.modelId
        "Last time, $name didn't finish starting: the app was closed or Android stopped it (usually not enough free memory)." +
            (if (i.gpu) " The GPU is switched off for it; the CPU is used." else "") +
            (if (i.count >= ai.abhify.android.model.LoadGuard.BLOCK_AFTER) " It has happened ${i.count} times in a row, so it won't start by itself." else "")
    })
    fun startBlocked(id: String) = ai.abhify.android.model.LoadGuard.blocked(g.prefs, id)
    /** "Try starting again": the user's choice; the next question starts the model as usual. */
    fun retryBlockedModel(id: String) {
        ai.abhify.android.model.LoadGuard.reset(g.prefs, id)
        interruptedNotice.value = null; engine.value = Engine.NotLoaded; modelRev.intValue++
    }

    /** 9.1 Adaptive AI: a better INSTALLED phone model for the last question (tap to use; never switched or downloaded by itself). */
    val modelSuggestion = mutableStateOf<ai.abhify.android.ai.TaskRouter.Suggestion?>(null)
    private val suggestionsDismissed = mutableSetOf<String>()

    fun taskCandidates(): List<ai.abhify.android.ai.TaskRouter.Candidate> {
        val speeds = ai.abhify.android.ai.SpeedStats.all(g.prefs)
        val free = device.value.availRamMb
        return g.store.installed().filter { g.store.modelFile(it.id).exists() }.mapNotNull { g.catalog.byId(it.id) }.map { m ->
            val sp = speeds[m.name] ?: speeds[m.id]
            ai.abhify.android.ai.TaskRouter.Candidate(m.id, m.name, m.strengths, m.estimatedRuntimeMb, (sp?.get("tps") as? Number)?.toDouble(),
                ai.abhify.android.model.ModelSelector.loadBlocker(m, free) == null)
        }
    }

    /** Called for each question the phone model will answer; shows a one-tap suggestion when another installed model suits it better. */
    internal fun suggestModelFor(text: String) {
        val deviceAnswers = aiMode.value == AiMode.DEVICE || (aiMode.value == AiMode.AUTO && !nextIsOnline())
        if (!deviceAnswers) { modelSuggestion.value = null; return }
        val task = ai.abhify.android.ai.TaskRouter.classify(text, focus.value.name, if (attachment.value != null) "document" else null)
        val s = ai.abhify.android.ai.TaskRouter.suggest(task, g.store.activeId(), taskCandidates())
        modelSuggestion.value = s?.takeIf { "${conversationId.value}:${it.id}" !in suggestionsDismissed }
    }

    fun useSuggestedModel() { modelSuggestion.value?.let { s -> modelSuggestion.value = null; pickModel(ai.abhify.android.ai.ModelChoices.deviceKey(s.id)) } }
    fun dismissSuggestion() { modelSuggestion.value?.let { suggestionsDismissed += "${conversationId.value}:${it.id}" }; modelSuggestion.value = null }

    /** 9.0 Model Hub: one row per model the app can use on this phone, with what it does and whether it is in memory. */
    data class ModelRow(val name: String, val role: String, val status: String, val running: Boolean, val detail: String)

    fun modelInventory(): List<ModelRow> {
        val rows = mutableListOf<ModelRow>()
        val loadedPath = g.engine.loaded?.path
        val installedIds = g.store.installed().filter { g.store.modelFile(it.id).exists() }.map { it.id }.toSet()
        val activeId = g.store.activeId()
        g.catalog.models.filter { it.id in installedIds }.forEach { m ->
            val running = loadedPath == g.store.modelFile(m.id).absolutePath
            rows += ModelRow(m.name, "Chat and answers" + if (m.id == activeId) " (default)" else "",
                if (running) "Running now · ${g.engine.currentMemoryMb()} MB" else "Installed · not in memory", running,
                "${m.sizeMb} MB on the phone · starts when you chat" + if (ai.abhify.android.model.ModelSelector.lite(m)) " · memory-saving mode" else "")
        }
        if (rows.isEmpty()) rows += ModelRow("Chat model", "Chat and answers", "Not downloaded", false, "Download one in the Chat models tab")
        val emb = g.embeddings
        val embRunning = g.engine.embedLoaded != null
        rows += ModelRow(emb.model.name.substringBefore(" ("), "Search by meaning (documents, memories)",
            when { embRunning -> "Running now"; emb.installed() -> "Installed · not in memory"; else -> "Not downloaded" }, embRunning,
            "${emb.model.sizeMb} MB · loads only during a search, freed before a large chat model starts")
        rows += ModelRow("Google ML Kit text recognition (Latin)", "Reading text in photos and scanned PDFs (OCR)",
            if (heavyOcr()) "Running now" else "Built into the app", heavyOcr(),
            "Runs only while a page is being read; nothing is downloaded and images stay on the phone")
        val voskOk = runCatching { vosk.installed() }.getOrDefault(false)
        rows += ModelRow("Vosk small English", "Offline wake word (\"Hey ${g.assistantName}\")",
            when { wakeListening.value -> "Listening now"; vosk.loaded -> "In memory"; voskOk -> "Installed · not in memory"; else -> "Not downloaded" },
            wakeListening.value || vosk.loaded, "About 40 MB · used only when the wake word is on")
        rows += ModelRow("Android speech recognition", "Voice typing and talking to ${g.assistantName}", "Part of Android",
            false, "Provided by the phone's system, not stored in the app")
        rows += ModelRow("Android text-to-speech", "Reading answers aloud", "Part of Android", false,
            "The phone's own voices (Settings → Assistant & voice)")
        return rows
    }

    private fun heavyOcr() = g.heavy.running == ai.abhify.android.device.HeavyGate.Kind.OCR

    /** 9.0 Model Hub "Free memory now": unloads every model the app holds (each one loads again by itself when needed). */
    val freeResult = mutableStateOf<String?>(null)
    fun freeModelMemory() = viewModelScope.launch {
        if (generating.value) { freeResult.value = "An answer is being written. Try again when it has finished."; return@launch }
        val before = withContext(Dispatchers.IO) { ai.abhify.android.device.DeviceProbe.read(getApplication()).availRamMb }
        withContext(Dispatchers.IO) { g.engine.unload(); g.freeForLargeModel() }
        engine.value = Engine.NotLoaded
        kotlinx.coroutines.delay(800)
        refreshDevice()
        val after = withContext(Dispatchers.IO) { ai.abhify.android.device.DeviceProbe.read(getApplication()).availRamMb }
        freeResult.value = "Done. Free memory: $before MB → $after MB. Models load again by themselves when you use them."
        modelRev.intValue++
    }

    fun setContext(ctx: Int) = viewModelScope.launch { g.store.active()?.let { g.store.setContext(it.id, ctx) }; g.engine.unload(); engine.value = Engine.NotLoaded }
    fun resetProgress() = viewModelScope.launch { withContext(Dispatchers.IO) { g.db.resetProgress() }; refreshProgress() }

    // ------------------------------------------------------------------ 9.1 music control (Android only; local; never sent to an AI)
    val musicPlatform by lazy { ai.abhify.android.music.AndroidMusicPlatform(getApplication()) }
    val musicRegistry by lazy { ai.abhify.android.music.ApprovedMusicAppRegistry(ai.abhify.android.music.PrefsKeyValue(getApplication())) }
    val musicRouter by lazy { ai.abhify.android.music.MusicCommandRouter(musicPlatform, musicRegistry) }
    val volumeControl by lazy { ai.abhify.android.music.VolumeController(ai.abhify.android.music.AndroidVolume(getApplication())) }

    data class MusicAppRow(val pkg: String, val label: String, val access: ai.abhify.android.music.ApprovedMusicAppRegistry.Access,
                           val live: ai.abhify.android.music.SessionSnapshot?, val preferred: Boolean, val verifiable: Boolean = true)
    val musicAccess = mutableStateOf(false)
    val musicApps = mutableStateOf<List<MusicAppRow>>(emptyList())
    val musicResult = mutableStateOf<String?>(null)
    /** 9.2: a Settings group to scroll to when Settings opens (see SETTINGS_SECTIONS), e.g. "music". */
    val settingsJump = mutableStateOf<String?>(null)
    fun openSettingsAt(section: String) { settingsJump.value = section; go(Route.SETTINGS) }

    /** Reads the live sessions and decisions for Settings → Music (nothing is saved). */
    fun refreshMusic() = viewModelScope.launch(Dispatchers.IO) {
        val access = musicPlatform.accessEnabled()
        val live = runCatching { musicRouter.live() }.getOrDefault(emptyList())
        val entries = musicRegistry.all()
        val known = ai.abhify.android.music.KnownMusicApps.APPS.keys.filter { musicPlatform.identity(it) != null } +   // installed (named in <queries>)
            musicPlatform.mediaApps()                                                     // 9.1: other players with a media browser service
        val pkgs = LinkedHashSet<String>().apply { addAll(live.map { it.pkg }); addAll(entries.map { it.pkg }); addAll(known) }
        val rows = pkgs.map { p ->
            val l = live.firstOrNull { it.pkg == p }
            MusicAppRow(p, l?.snap?.label ?: entries.firstOrNull { it.pkg == p }?.label ?: musicPlatform.label(p),
                l?.access ?: musicRegistry.check(p, musicPlatform.identity(p)), l?.snap, musicRegistry.preferred == p,
                musicPlatform.identity(p)?.certSha256 != null)
        }
        withContext(Dispatchers.Main) { musicAccess.value = access; musicApps.value = rows }
    }

    /** 9.1: only apps whose signing certificate Android lets Abhify check can be approved (the approval is bound to it). */
    fun allowMusicApp(pkg: String, label: String) = viewModelScope.launch(Dispatchers.IO) {
        val id = musicPlatform.identity(pkg)?.takeIf { it.certSha256 != null }
        if (id == null) { withContext(Dispatchers.Main) { musicResult.value = "$label can't be approved: Android doesn't let Abhify check its signature." }; return@launch }
        musicRegistry.allow(id, System.currentTimeMillis()); refreshMusic()
    }
    fun denyMusicApp(pkg: String, label: String) = viewModelScope.launch(Dispatchers.IO) { musicRegistry.deny(pkg, label, System.currentTimeMillis()); refreshMusic() }
    fun revokeMusicApp(pkg: String) = viewModelScope.launch(Dispatchers.IO) { musicRegistry.revoke(pkg); refreshMusic() }
    fun setPreferredMusic(pkg: String?) = viewModelScope.launch(Dispatchers.IO) { musicRegistry.preferred = pkg; refreshMusic() }

    /** A control button in Settings → Music (only shown for approved apps and supported controls). */
    fun musicControl(label: String, cmd: ai.abhify.android.music.MusicCmd) = viewModelScope.launch {
        musicResult.value = withContext(Dispatchers.IO) { musicRouter.handle(ai.abhify.android.music.MusicIntent.Request(cmd, label)) }.text
        refreshMusic()
    }

    /** A typed music command: answered by the app, shown in the chat but NOT saved (no listening history). true = handled. */
    internal fun handleMusicText(text: String): Boolean {
        ai.abhify.android.music.VolumeIntent.parse(text, g.assistantName)?.let { v ->      // 9.2.0-dev.5: "volume up/down" (no permission)
            val reply = volumeControl.handle(v)
            tab.value = Tab.CHAT
            messages += UiMsg(null, "user", text, note = MUSIC_NOTE)
            messages += UiMsg(null, "assistant", reply, note = MUSIC_NOTE)
            return true
        }
        val req = ai.abhify.android.music.MusicIntent.parse(text, g.assistantName) { musicRouter.knows(it) } ?: return false
        viewModelScope.launch {
            val r = withContext(Dispatchers.IO) { musicRouter.handle(req) }
            tab.value = Tab.CHAT
            messages += UiMsg(null, "user", text, note = MUSIC_NOTE)
            messages += UiMsg(null, "assistant", r.text, note = MUSIC_NOTE)
            musicResult.value = r.text                                                      // 9.2: shown in Settings → Music too
            refreshMusic()
        }
        return true
    }

    private fun tool(dispatcher: kotlinx.coroutines.CoroutineDispatcher = Dispatchers.Main, block: suspend () -> String) =
        viewModelScope.launch(dispatcher) {
            if (toolBusy.value) return@launch
            toolBusy.value = true; toolResult.value = "Running…"
            toolResult.value = runCatching { block() }.getOrElse { "Failed: ${it.message}" }
            toolBusy.value = false
        }

    override fun onCleared() { stop(); voice.release() }
}

/** 9.1: the note on music-control messages (shown, never saved, never given to a model). */
const val MUSIC_NOTE = "Music control · answered on this phone · not saved"
