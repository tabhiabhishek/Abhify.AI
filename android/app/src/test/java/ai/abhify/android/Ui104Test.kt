package ai.abhify.android

import ai.abhify.android.ui.LoadState
import ai.abhify.android.ui.Optimistic
import ai.abhify.android.ui.SeenPages
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceUntilIdle
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.4.0-dev.1 (UI/UX & Accessibility): the page-state rules, the safe optimistic toggle and the motion wiring. */
@OptIn(ExperimentalCoroutinesApi::class)
class Ui104Test {

    // ------------------------------------------------------------------ P5 LoadState
    @Test fun loadingUntilTheFirstLoadThenEmptyOrEmptySearch() {
        assertEquals(LoadState.Loading, LoadState.of(loaded = false, count = 0))
        assertEquals(LoadState.Empty, LoadState.of(loaded = true, count = 0))
        assertEquals(LoadState.EmptySearch, LoadState.of(loaded = true, count = 0, query = "kafka"))
        assertEquals(LoadState.Ready, LoadState.of(loaded = true, count = 3))
    }

    @Test fun cachedContentIsShownWhileLoadingOrAfterAFailedRefresh() {
        assertEquals(LoadState.Ready, LoadState.of(loaded = false, count = 2))
        assertEquals(LoadState.Ready, LoadState.of(loaded = true, count = 2, error = "disk full"))
        assertEquals(LoadState.Ready, LoadState.of(loaded = true, count = 2, offline = true))
    }

    @Test fun anErrorIsNeverShownAsEmpty() {
        assertEquals(LoadState.Error("disk full"), LoadState.of(loaded = true, count = 0, error = "disk full"))
        assertEquals(LoadState.Error("disk full"), LoadState.of(loaded = false, count = 0, error = "disk full"))
        assertEquals(LoadState.Error("disk full"), LoadState.of(loaded = true, count = 0, query = "x", error = "disk full"))
        assertEquals(LoadState.Error("Something went wrong."), LoadState.of(loaded = true, count = 0, error = " "))
    }

    @Test fun offlineAndUnavailableAreTheirOwnStates() {
        assertEquals(LoadState.Offline, LoadState.of(loaded = true, count = 0, offline = true))
        assertEquals(LoadState.Offline, LoadState.of(loaded = false, count = 0, offline = true))
        assertEquals(LoadState.Unavailable, LoadState.of(loaded = true, count = 5, unavailable = true))
        assertEquals(LoadState.Error("x"), LoadState.of(loaded = true, count = 0, error = "x", offline = true))
    }

    // ------------------------------------------------------------------ P2 Optimistic
    private class Model { var on = false; val errors = mutableListOf<String>(); var saved = 0; var succeeded = 0 }

    @Test fun successKeepsTheChange() {
        val d = StandardTestDispatcher(); val scope = TestScope(d); val o = Optimistic(scope, d); val m = Model()
        assertTrue(o.run("k", apply = { m.on = true }, rollback = { m.on = false }, persist = { m.saved++ },
            onError = { m.errors += it.message.orEmpty() }, onSuccess = { m.succeeded++ }))
        assertTrue("applied before saving", m.on); assertTrue(o.busy("k"))
        scope.advanceUntilIdle()
        assertTrue(m.on); assertEquals(1, m.saved); assertEquals(1, m.succeeded); assertTrue(m.errors.isEmpty()); assertFalse(o.busy("k"))
    }

    @Test fun failureRollsBackAndReports() {
        val d = StandardTestDispatcher(); val scope = TestScope(d); val o = Optimistic(scope, d); val m = Model()
        o.run("k", apply = { m.on = true }, rollback = { m.on = false }, persist = { error("database is locked") },
            onError = { m.errors += it.message.orEmpty() }, onSuccess = { m.succeeded++ })
        assertTrue(m.on)
        scope.advanceUntilIdle()
        assertFalse("rolled back", m.on); assertEquals(listOf("database is locked"), m.errors); assertEquals(0, m.succeeded); assertFalse(o.busy("k"))
    }

    @Test fun aRepeatTapWhileSavingIsIgnoredOtherItemsAreNot() {
        val d = StandardTestDispatcher(); val scope = TestScope(d); val o = Optimistic(scope, d); val m = Model()
        val gate = CompletableDeferred<Unit>()
        var applies = 0
        assertTrue(o.run("pin:1", apply = { applies++; m.on = !m.on }, rollback = { m.on = !m.on }, persist = { gate.await(); m.saved++ }))
        scope.advanceUntilIdle()
        assertFalse("second tap ignored while in flight", o.run("pin:1", apply = { applies++; m.on = !m.on }, rollback = {}, persist = { m.saved++ }))
        assertTrue("another item is independent", o.run("pin:2", apply = {}, rollback = {}, persist = {}))
        assertEquals(1, applies); assertTrue(m.on)
        gate.complete(Unit); scope.advanceUntilIdle()
        assertEquals(1, m.saved); assertFalse(o.busy("pin:1"))
        assertTrue("allowed again after it finished", o.run("pin:1", apply = { applies++ }, rollback = {}, persist = {}))
        scope.advanceUntilIdle(); assertEquals(2, applies)
    }

    // ------------------------------------------------------------------ P6: a page body rises in once per run
    @Test fun aPageRisesInOnlyTheFirstTime() {
        val key = "TEST/" + System.nanoTime()
        assertTrue(SeenPages.firstTime(key)); assertFalse(SeenPages.firstTime(key)); assertTrue(SeenPages.firstTime("$key/other"))
    }

    // ------------------------------------------------------------------ wiring (source checks)
    private val ui: File by lazy {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "app/src/main/java/ai/abhify/android/ui/StateKit104.kt").isFile) d = d.parentFile
        File(d!!, "app/src/main/java/ai/abhify/android/ui")
    }
    private fun src(n: String) = File(ui, n).readText()

    @Test fun optimisticOnlyForSmallTogglesNeverForDestructiveActions() {
        val users = ui.listFiles()!!.filter { it.extension == "kt" }.flatMap { f ->
            Regex("""optimistic\.run\("([a-zA-Z]+):""").findAll(f.readText()).map { it.groupValues[1] }.toList() }.toSet()
        assertEquals(setOf("archive", "pin", "study", "favorite", "planItem", "task"), users)
        val vm = src("AppViewModel.kt")
        for (f in listOf("fun deleteConversation(", "fun deleteMemory(", "fun deleteAllChats(", "fun exportJson("))
            assertFalse(f, vm.substringAfter(f).substringBefore("\n    fun ").contains("optimistic"))
        // News bookmark: shown at once (as before) and now taken back if the save fails
        val news = src("NewsState.kt").substringAfter("fun bookmark(").substringBefore("\n    }")
        assertTrue(news.contains("bookmarked += a.id") && news.contains("bookmarked.remove(a.id)") && news.contains("vm.undone(e)"))
    }

    @Test fun firstLoadFlagsStopEmptyFlashes() {
        val vm = src("AppViewModel.kt")
        assertTrue(vm.contains("historyLoaded.value = true") && vm.contains("memoriesLoaded.value = true"))
        assertTrue(src("V34State.kt").contains("loaded.value = true"))
        assertTrue(src("ManageScreens.kt").contains("StateView(LoadState.of(vm.historyLoaded.value"))
        assertTrue(src("V34Screens.kt").contains("StateView(LoadState.of(m.loaded.value"))
        val study = src("StudyScreens.kt")
        assertTrue(study.contains("SkeletonCourseCard(3)") && study.contains("SkeletonLesson()"))
        val graph = src("Graph92.kt")
        assertTrue(graph.contains("ErrorBanner(\"Couldn't find connections") && graph.contains("onRetry = { rev++ }") && graph.contains("SkeletonList(3)"))
        assertTrue(src("V40Screens.kt").contains("Box(Modifier.fillMaxWidth().height(4.dp)) { if (h.searching.value) LinearProgressIndicator"))
    }

    @Test fun motionRespectsReducedMotionAndIsReadAgainOnResume() {
        val main = src("MainActivity.kt")
        assertTrue(main.contains("resumes.intValue++") && main.contains("remember(resumes.intValue) { systemAnimationsOff(this) }")
            && main.contains("LocalSystemReduceMotion provides sysReduced"))
        assertTrue(main.contains("AnimatedContent(vm.route") && main.contains("if (reduced) androidx.compose.animation.ContentTransform(androidx.compose.animation.EnterTransition.None"))
        assertTrue(Regex("ROUTE_FADE_MS = (\\d+)").find(main)!!.groupValues[1].toInt() <= 150)
        assertTrue(src("Theme.kt").contains("LocalSystemReduceMotion.current?.let { return it }"))
        val notice = src("PageKit.kt").substringAfter("fun NoticeHost(").substringBefore("\n}\n")
        assertTrue(notice.contains("if (reduced) androidx.compose.animation.EnterTransition.None"))
        assertTrue(src("Components.kt").contains("Stagger(animate = SeenPages.firstTime(seenKey))"))
        assertTrue(src("Aurora.kt").contains("val reduced = reducedMotion() || !st.animate"))
    }

    @Test fun skeletonsSayLoadingAndStayStillWithReducedMotion() {
        val kit = src("StateKit104.kt")
        assertTrue(kit.contains("contentDescription = \"Loading\"") && kit.contains("SKELETON_DELAY_MS = 150L"))
        val brush = src("PageKit.kt").substringAfter("fun skeletonBrush()").substringBefore("\n}\n")
        assertTrue(brush.contains("if (reduced) 0f"))
    }
}
