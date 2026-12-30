package ai.abhify.android.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()
    /** 10.4 (P6): counts resumes, so the system's "Remove animations" is read again whenever the app comes back. */
    private val resumes = androidx.compose.runtime.mutableIntStateOf(0)
    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }
    private var micGranted: (() -> Unit)? = null
    private val mic = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) micGranted?.invoke() else vm.voiceError.value = "Microphone permission was not given."
        micGranted = null
    }

    /** "Export all": the user picks where the JSON goes (Storage Access Framework). Keys are never in it. */
    private val exporter = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri != null) lifecycleScope.launch {
            val json = vm.exportJson()
            runCatching { contentResolver.openOutputStream(uri)?.use { it.write(json.toByteArray(Charsets.UTF_8)) } }
                .onSuccess { android.widget.Toast.makeText(this@MainActivity, "Exported", android.widget.Toast.LENGTH_SHORT).show() }
                .onFailure { android.widget.Toast.makeText(this@MainActivity, "Export failed: ${it.message}", android.widget.Toast.LENGTH_LONG).show() }
        }
    }
    private fun exportAll() = exporter.launch("abhify-export.json")

    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()                 // the system splash with the Abhify mark (Theme.Abhify.Splash)
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        runCatching { ai.abhify.android.hub.HabitReminders.schedule(this) }   // 8.0: only while a habit has a reminder time
        val coldStart = savedInstanceState == null
        if (coldStart) vm.warmAtStart()        // 8.13: the phone's model loads during the opening (same guards as the voice warm-up)
        lifecycle.addObserver(object : androidx.lifecycle.DefaultLifecycleObserver {          // 8.13: in the background a while: free the model
            override fun onStop(owner: androidx.lifecycle.LifecycleOwner) { if (!isChangingConfigurations) vm.appBackgrounded() }
        })
        setContent {
            // v4.3: the branded launch screen, once per cold start (not after rotation or when returning to the app)
            var splash by androidx.compose.runtime.saveable.rememberSaveable { androidx.compose.runtime.mutableStateOf(coldStart) }
            val sysReduced = androidx.compose.runtime.remember(resumes.intValue) { systemAnimationsOff(this) }   // 10.4: re-read on resume
            AbhifyTheme(vm.theme.value, vm.accent.value, vm.highContrast.value) { androidx.compose.runtime.CompositionLocalProvider(LocalReduceMotion provides vm.reduceMotion.value,
                LocalSystemReduceMotion provides sysReduced) {   // 10.0 dev.5; 10.4: + the system setting, re-read on resume
              // v4.4 in-app text size, on top of the phone's own font size (sp text only; layouts in dp are unchanged)
              val dens = androidx.compose.ui.platform.LocalDensity.current
              androidx.compose.runtime.CompositionLocalProvider(androidx.compose.ui.platform.LocalDensity provides
                  androidx.compose.ui.unit.Density(Layout.density(dens.density, vm.compact.value),                       // 8.13 compact layout
                      Layout.fontScale(dens.fontScale * vm.textSize.value.scale, vm.compact.value))) {
                // 8.8 living aurora: the background glows while Abhi is thinking or listening
                androidx.compose.runtime.CompositionLocalProvider(LocalAuraBoost provides
                    (if (vm.generating.value || vm.listening.value || vm.taskBusy.value != null) 1f else 0f)) {
                BrandBackground {
                    Box(Modifier.safeDrawingPadding()) { Router(vm, ::askNotifications, ::withMic, ::exportAll); StudioOverlays(vm); VoiceOverlay(vm); TypedActionHost(vm); WakeIndicator(vm); AgentOverlay(vm); BriefingSheet(vm); NoticeHost(vm.notice); OnlineAskDialog(vm); MemoryConsentDialog(vm) }
                    androidx.compose.runtime.LaunchedEffect(Unit) { if (intent?.getBooleanExtra(BriefingWorker.EXTRA, false) == true) vm.openBriefing(); handleReminder(intent); handleShare(intent) }
                }
                }
                androidx.compose.animation.AnimatedVisibility(splash, enter = androidx.compose.animation.EnterTransition.None,
                    exit = androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(if (reducedMotion()) 0 else SplashTiming.FADE_OUT))) {   // 6.1: respects "Remove animations"
                    // 4.5: the app's own theme (light or dark), so the reveal hands over to the app without a colour flash
                    BrandSplash(ready = { vm.startReady.value }, status = { vm.startStatus.value }, first = vm.firstOpening) { splash = false } }   // 8.13: shown while Abhi gets ready
              }
            } }   // 10.0 dev.5: + the reduce-motion provider
        }
    }

    override fun onResume() { super.onResume(); resumes.intValue++; vm.refreshDevice(); vm.refreshPending() }
    /** 7.1.1: leaving the app releases the microphone (tap-to-talk, conversation and wake listening). Never in the background. */
    override fun onStop() { super.onStop(); vm.releaseMicrophone() }
    override fun onStart() { super.onStart(); vm.onAppForeground(); vm.appForegrounded() }   // 8.13: back: model ready again

    /** 5.6: a to-do reminder's Snooze (1 hour) or tap (opens Home → Today). */
    private fun handleReminder(i: android.content.Intent?) {
        // 9.2.0-dev.5: a command heard in the background that isn't music/volume: put it in the chat box (not sent)
        i?.getStringExtra(ai.abhify.android.voice.BackgroundWakeService.EXTRA_PROMPT)?.takeIf { it.isNotBlank() }?.let { p ->
            i.removeExtra(ai.abhify.android.voice.BackgroundWakeService.EXTRA_PROMPT)
            vm.home(); vm.tab.value = AppViewModel.Tab.CHAT; vm.pendingInput.value = p
            vm.vocabNote.value = i.getStringExtra(ai.abhify.android.voice.BackgroundWakeService.EXTRA_VOCAB_NOTE)   // 10.3 P1: what was corrected
            i.removeExtra(ai.abhify.android.voice.BackgroundWakeService.EXTRA_VOCAB_NOTE)
        }
        if (i?.getBooleanExtra(ai.abhify.android.hub.HabitReminders.EXTRA_OPEN_GOALS, false) == true) {   // 8.0: a habit reminder was tapped
            i.removeExtra(ai.abhify.android.hub.HabitReminders.EXTRA_OPEN_GOALS); vm.go(AppViewModel.Route.GOALS)
        }
        val snooze = i?.getLongExtra(TaskReminders.EXTRA_SNOOZE, -1L) ?: -1L
        val open = i?.getLongExtra(TaskReminders.EXTRA_OPEN, -1L) ?: -1L
        if (snooze >= 0) { val at = TaskReminders.snooze(this, snooze)
            runCatching { getSystemService(android.app.NotificationManager::class.java).cancel(TaskReminders.notificationId(snooze)) }
            vm.studio.message.value = "Reminder snoozed until %02d:%02d.".format(at.hour, at.minute); i?.removeExtra(TaskReminders.EXTRA_SNOOZE) }
        if (open >= 0 || snooze >= 0) { vm.tab.value = AppViewModel.Tab.HOME; i?.removeExtra(TaskReminders.EXTRA_OPEN) }
        // 7.2.0-dev.2: the study reminder or the Study widget opens Study → Prepare → Today
        if (i?.getBooleanExtra(ai.abhify.android.learn.StudyReminderWorker.EXTRA_OPEN_STUDY, false) == true) {
            i.removeExtra(ai.abhify.android.learn.StudyReminderWorker.EXTRA_OPEN_STUDY)
            vm.home(); vm.tab.value = AppViewModel.Tab.STUDY; vm.learnMode.value = 8; vm.study.open(StudyState.Section.TODAY)
        }
    }
    override fun onNewIntent(intent: android.content.Intent) { super.onNewIntent(intent); setIntent(intent); handleReminder(intent); handleShare(intent) }

    /** 9.9: "Share to Abhify" from the gallery, a screenshot or another app (handled once: rotation doesn't repeat it). */
    private fun handleShare(i: android.content.Intent?) {
        if (i == null || (i.action != android.content.Intent.ACTION_SEND && i.action != android.content.Intent.ACTION_SEND_MULTIPLE)) return
        val uris = if (i.action == android.content.Intent.ACTION_SEND_MULTIPLE)
            androidx.core.content.IntentCompat.getParcelableArrayListExtra(i, android.content.Intent.EXTRA_STREAM, android.net.Uri::class.java).orEmpty()
            else listOfNotNull(androidx.core.content.IntentCompat.getParcelableExtra(i, android.content.Intent.EXTRA_STREAM, android.net.Uri::class.java))
        val text = i.getStringExtra(android.content.Intent.EXTRA_TEXT)
        i.action = null
        vm.receiveShare(uris, text)?.let { android.widget.Toast.makeText(this, it, android.widget.Toast.LENGTH_LONG).show() }
    }

    private fun askNotifications() { if (Build.VERSION.SDK_INT >= 33) notifications.launch(Manifest.permission.POST_NOTIFICATIONS) }

    private fun withMic(action: () -> Unit) {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) action()
        else { micGranted = action; mic.launch(Manifest.permission.RECORD_AUDIO) }
    }
}

/** 10.2 (P5): start-up is recorded once per process (from the process start to the first drawn frame). */
private object PerfStart { @Volatile var recorded = false }

@Composable
internal fun Router(vm: AppViewModel, askNotifications: () -> Unit, withMic: (() -> Unit) -> Unit, exportAll: () -> Unit) {
    vm.appUnsupported()?.let { Unsupported(it); return }
    BackHandler(enabled = vm.stack.size > 1) { vm.back() }
    // 10.2 (P5): page drawing = from composing a newly chosen page (a route or a main tab) to its first frame on screen;
    // the first page of a process is the start-up instead. Numbers only, kept on this phone (device/PerfCenter).
    val pageKey = "${vm.route}/${vm.tab.value}"
    val composedAt = androidx.compose.runtime.remember(pageKey) { android.os.SystemClock.uptimeMillis() }
    androidx.compose.runtime.LaunchedEffect(pageKey) {
        androidx.compose.runtime.withFrameNanos { }
        val now = android.os.SystemClock.uptimeMillis()
        runCatching {
            if (!PerfStart.recorded) { PerfStart.recorded = true
                ai.abhify.android.device.PerfCenter.record(vm.g.prefs, "startup", (now - android.os.Process.getStartUptimeMillis()).toDouble()) }
            else ai.abhify.android.device.PerfCenter.record(vm.g.prefs, "switch", (now - composedAt).toDouble(), pageKey)
        }
    }
    // 10.4 (P6): a route page change is a short fade (no movement); none with reduced motion. Main tabs keep PageTransition.
    val reduced = reducedMotion()
    androidx.compose.animation.AnimatedContent(vm.route, transitionSpec = {
        if (reduced) androidx.compose.animation.ContentTransform(androidx.compose.animation.EnterTransition.None, androidx.compose.animation.ExitTransition.None, sizeTransform = null)
        else (androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(ROUTE_FADE_MS)) togetherWith
            androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(ROUTE_FADE_MS / 2))) using null
    }, label = "route") { route ->
    androidx.compose.runtime.CompositionLocalProvider(LocalPageKey provides route.name) { RouteScreen(vm, route, askNotifications, withMic, exportAll) }
    }
}

/** 10.4 (P6): the route fade, at most 150 ms. */
internal const val ROUTE_FADE_MS = 150

@Composable
private fun RouteScreen(vm: AppViewModel, route: AppViewModel.Route, askNotifications: () -> Unit, withMic: (() -> Unit) -> Unit, exportAll: () -> Unit) {
    when (route) {
        AppViewModel.Route.WELCOME -> WelcomeScreen(vm)
        AppViewModel.Route.PROFILE -> ProfileScreen(vm)
        AppViewModel.Route.LOGIN -> LoginScreen(vm)
        AppViewModel.Route.REGISTER -> RegisterScreen(vm)
        AppViewModel.Route.FORGOT -> ForgotScreen(vm)
        AppViewModel.Route.LINK -> LinkScreen(vm)
        AppViewModel.Route.HOME -> HomeScreen(vm, withMic)
        AppViewModel.Route.HISTORY -> HistoryScreen(vm, exportAll)
        AppViewModel.Route.PROVIDERS -> ProvidersScreen(vm)
        AppViewModel.Route.MEMORIES -> PersonalMemoryScreen(vm)
        AppViewModel.Route.MODELS -> ModelsScreen(vm, askNotifications)
        AppViewModel.Route.ACCOUNT -> AccountScreen(vm)
        AppViewModel.Route.SYNC -> SyncScreen(vm)
        AppViewModel.Route.PRIVACY -> PrivacyScreen(vm)
        AppViewModel.Route.SETTINGS -> SettingsScreen(vm, withMic)
        AppViewModel.Route.ABOUT -> AboutScreen(vm)
        AppViewModel.Route.SETUP -> SetupScreen(vm)
        AppViewModel.Route.RESUME -> ResumeScreen(vm)
        AppViewModel.Route.DRIVE -> DriveScreen(vm)
        AppViewModel.Route.STORAGE -> StorageScreen(vm)
        AppViewModel.Route.BACKUP -> BackupScreen(vm)
        AppViewModel.Route.SEMANTIC -> SemanticSearchScreen(vm)
        AppViewModel.Route.SEARCH -> UnifiedSearchScreen(vm)
        AppViewModel.Route.CONNECTION -> ConnectionScreen(vm)
        AppViewModel.Route.TASKS -> TasksScreen(vm)
        AppViewModel.Route.CALENDAR -> CalendarScreen(vm)
        AppViewModel.Route.FOCUS -> FocusScreen(vm)
        AppViewModel.Route.GOALS -> GoalsScreen(vm)
        AppViewModel.Route.SKILLS -> SkillsScreen(vm)                // 7.6
        AppViewModel.Route.RESEARCH -> ResearchScreen(vm)            // 7.7
        AppViewModel.Route.ACTIONS -> ActionsScreen(vm)              // 7.8
        AppViewModel.Route.OVERVIEW -> OverviewScreen(vm, withMic)   // 8.0
        AppViewModel.Route.IMAGE_TEXT -> ImageTextScreen(vm)         // 7.9
        AppViewModel.Route.TRANSCRIPTS -> TranscriptsScreen(vm)      // 9.9 dev.3
        AppViewModel.Route.CHART -> ChartScreen(vm)                  // 9.9 dev.5
        AppViewModel.Route.RUNNING -> RunningScreen(vm)              // 10.0 dev.2
        AppViewModel.Route.INTEGRATIONS -> IntegrationsScreen(vm)    // 10.0 dev.4
        AppViewModel.Route.RECOVERY_KIT -> RecoveryKitScreen(vm)     // 10.4.0-dev.3
        AppViewModel.Route.PROJECTS -> ProjectsScreen(vm)
        AppViewModel.Route.AGENTS -> AgentsScreen(vm)                // 9.7 Agent Workspace
    }
}

@Composable
private fun Unsupported(reason: String) {
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
        BrandLockup(96); Spacer(Modifier.height(16.dp))
        Text("This phone can't run Abhify's on-device AI", style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
        Spacer(Modifier.height(8.dp)); Text(reason, textAlign = TextAlign.Center)
        Spacer(Modifier.height(8.dp)); Text("Nothing was downloaded.", color = LocalExtra.current.muted)
    }
}
