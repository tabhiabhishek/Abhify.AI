package ai.abhify.android.ui

import ai.abhify.android.chat.PromptBuilder
import ai.abhify.android.chat.dueCards
import ai.abhify.android.chat.docText
import ai.abhify.android.learn.LessonPackWorker
import ai.abhify.android.learn.StudyAi
import ai.abhify.android.learn.StudyAndroid
import ai.abhify.android.learn.StudyExtras
import ai.abhify.android.learn.StudyReminderWorker
import ai.abhify.android.learn.CourseEdit
import ai.abhify.android.learn.StudyCore
import ai.abhify.android.learn.StudyData
import ai.abhify.android.learn.NoNewQuestions
import ai.abhify.android.learn.StudyError
import ai.abhify.android.learn.StudyService
import ai.abhify.android.llm.LlmEngine
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 7.2 Study state: Today, Courses (one learning journey per course), Interview plan and STAR stories, like the desktop's
 * Study tab. Records live in filesDir/study.json (phone only: not backed up, not synced). The AI is the model on this
 * phone (never online, never downloaded by Study); without one, Study says so and points to AI Models.
 * Every AI call runs off the main thread and is cancelled when its screen is left.
 */
class StudyState(private val vm: AppViewModel) {
    private val g = vm.g

    enum class Section(val label: String, val glyph: String) { TODAY("Today", "☀"), COURSES("Courses", "📘"), CUSTOM("Custom", "✏"), MCQS("Course MCQs", "✅"),
        PLAN("Interview plan", "🗓"), STORIES("STAR stories", "⭐"),
        PROGRESS("Progress", "📈") }
    enum class Screen { HOME, PREFS, COURSE, LESSON, REVISION, STORY, MOCK, TAILOR, EDITOR }
    enum class CourseTab(val label: String) { ROADMAP("Roadmap"), PRACTICE("MCQs"), INTERVIEW("Interview"), CARDS("Flashcards"), CAPSTONE("Capstone"), PROGRESS("Progress") }

    /** One practice question on screen; [picked] once answered. */
    class PracticeQ(val q: StudyData.Question, val picked: Int? = null)
    /** One revision step: a flashcard or a missed question. */
    sealed class RevItem { class CardItem(val id: String, val card: StudyData.Card) : RevItem(); class Missed(val due: StudyService.DueReview) : RevItem() }
    class TutorTurn(val question: String, val answer: String? = null, val error: String? = null)

    private val deviceAi = StudyAi { prompt, json, maxTokens ->
        if (vm.generating.value || vm.learnBusy.value) throw StudyError("The AI is busy with another answer. Try again when it has finished.")
        if (g.store.active() == null) throw StudyError(NO_MODEL)
        vm.learnBusy.value = true
        try {
            if (!vm.readyDevice()) throw StudyError((vm.engine.value as? AppViewModel.Engine.Error)?.message ?: "The AI on this phone couldn't start.")
            val ctx = g.store.active()?.context ?: 2048
            val budget = maxOf(256, ctx - prompt.length / 3 - 96)                 // the answer must fit the model's context
            val sb = StringBuilder(); var err: String? = null
            g.engine.generate(listOf(PromptBuilder.Msg("system", SYSTEM), PromptBuilder.Msg("user", prompt)), minOf(maxTokens, budget),
                if (json) 0.4f else 0.6f, seed = (System.nanoTime() % 100_000).toInt()).collect { e ->
                when (e) { is LlmEngine.Event.Token -> sb.append(e.text); is LlmEngine.Event.Failed -> err = e.message; is LlmEngine.Event.Finished -> {} }
            }
            err?.let { throw StudyError("The AI on this phone couldn't answer: $it") }
            sb.toString()
        } finally { vm.learnBusy.value = false }
    }

    /** filesDir/study.json, shared (one lock) with the reminder, the lesson-pack worker and the widget, which refreshes after each save. */
    val service = StudyAndroid.service(g.context, deviceAi, StudyAndroid.brainSource(g))

    val section = mutableStateOf(Section.TODAY)
    val screen = mutableStateOf(Screen.HOME)
    val courseTab = mutableStateOf(CourseTab.ROADMAP)
    val loading = mutableStateOf(false)
    val busy = mutableStateOf<String?>(null)                    // an AI task running for the current screen (its label)
    val error = mutableStateOf<String?>(null)                   // why the current screen couldn't load / the last action failed
    val message = mutableStateOf<String?>(null)                 // a short confirmation
    val noModel get() = error.value == NO_MODEL

    val st = mutableStateOf<StudyService.State?>(null)
    val tracks = mutableStateOf<StudyService.Tracks?>(null)
    /** 10.1.0-dev.3: the catalogue entry of a course (where its title and outline come from); null for a custom course. */
    fun trackOf(id: String?): StudyService.Track? = id?.let { tid ->
        (tracks.value ?: runCatching { service.tracks() }.getOrNull())?.tracks?.firstOrNull { it.id == tid } }
    val cid = mutableStateOf<String?>(null)
    val dash = mutableStateOf<StudyService.Dashboard?>(null)
    val detail = mutableStateOf<StudyService.CourseDetail?>(null)
    val lessonId = mutableStateOf<String?>(null)
    val lesson = mutableStateOf<StudyService.LessonResult?>(null)
    val tutor = mutableStateListOf<TutorTurn>()
    val cardsMade = mutableStateOf(false)
    val cardsDue = mutableIntStateOf(0)
    val review = mutableStateOf<StudyService.ReviewToday?>(null)     // 9.8: one Due today queue, forecast and statistics
    val decksDue = mutableIntStateOf(0)                               // 9.8 (D3): Studio deck cards due (their own queue)
    val progress = mutableStateOf<ai.abhify.android.learn.LearningCore.Dashboard?>(null)   // 9.8 dev.5: the Learning progress page
    val progressSkills = mutableStateOf<Map<String, Any?>?>(null)
    val progressMs = mutableStateOf<Long?>(null)                     // how long the page took to build (shown in Speed check notes)

    // practice (unlimited: the next batch loads when the end of the list is reached)
    val practice = mutableStateListOf<PracticeQ>()
    val practiceModule = mutableStateOf<String?>(null)
    val practiceWeak = mutableStateOf(false)
    val practiceReason = mutableStateOf("")                      // 10.5.0 (S2): why the questions got harder or easier
    val practiceBusy = mutableStateOf(false)
    val practiceError = mutableStateOf<String?>(null)
    val practiceRight = mutableIntStateOf(0)
    val practiceAnswered = mutableIntStateOf(0)
    private var practiceRound = 0
    private var practiceJob: Job? = null

    // revision
    val revItems = mutableStateListOf<RevItem>()
    val revIndex = mutableIntStateOf(0)
    val revRight = mutableIntStateOf(0)
    val revWeekly = mutableStateOf(false)
    val revCourse = mutableStateOf<String?>(null)

    // plan and stories
    val stories = mutableStateListOf<StudyData.Story>()
    val editing = mutableStateOf<StudyData.Story?>(null)        // null + Screen.STORY = a new story
    val coach = mutableStateOf<StudyData.Coach?>(null)
    val planForm = mutableStateOf(false)
    val planPrefill = mutableStateOf<String?>(null)                 // 9.8: a job description handed over by the job check
    val offerCustom = mutableStateOf<String?>(null)            // a skill no ready-made course covers: offer a custom course

    private var job: Job? = null

    private fun fail(e: Throwable) = (e as? StudyError)?.message ?: e.message ?: e.toString()

    /** Runs [block] off the main thread for the current screen; a newer task (or leaving) cancels it. */
    private fun task(label: String?, block: suspend () -> Unit) {
        job?.cancel()
        busy.value = label; error.value = null
        job = vm.viewModelScope.launch {
            try { block() }
            catch (e: CancellationException) { throw e }
            catch (e: Exception) { error.value = fail(e) }
            finally { if (busy.value == label) busy.value = null }
        }
    }
    private suspend fun <T> io(block: suspend () -> T): T = withContext(Dispatchers.IO) { block() }
    fun cancel() { job?.cancel(); job = null; busy.value = null; stopPractice(); stopTest() }

    // ------------------------------------------------------------------ navigation
    fun open(s: Section) { cancel(); closeTest(); mcqMode.value = null; section.value = s; screen.value = Screen.HOME; error.value = null; refresh() }
    fun refresh() = task(null) {
        loading.value = true
        try {
            tracks.value = io { service.tracks() }
            st.value = io { service.state() }
            val rv = io { service.reviewToday() }
            review.value = rv; cardsDue.intValue = rv.cards.size
            decksDue.intValue = io { runCatching { g.db.dueCards(null).size }.getOrDefault(0) }
            quality.value = io { service.qualityStatus(modelId()) }
            if (section.value == Section.STORIES) { stories.clear(); stories.addAll(io { service.stories() }) }
            if (section.value == Section.MCQS && mcqMode.value == null) {               // Course MCQs: the chosen (or first) course's modules
                val ids = st.value?.courses?.map { it.id }.orEmpty()
                val pick = mcqCourse.value?.takeIf { it in ids } ?: ids.firstOrNull()
                mcqCourse.value = pick
                if (pick != null) {
                    if (cid.value != pick) { practice.clear(); practiceModule.value = null; practiceWeak.value = false }
                    cid.value = pick; detail.value = io { service.courseDetail(pick) }; dash.value = io { service.dashboard(pick) }
                }
            }
            if (section.value == Section.PROGRESS) {
                val t0 = android.os.SystemClock.elapsedRealtime()
                progress.value = io { service.progress() }
                progressMs.value = android.os.SystemClock.elapsedRealtime() - t0
                progressSkills.value = runCatching { skillsSummary(vm).first }.getOrNull()
            }
        } finally { loading.value = false }
    }
    /** System Back inside Study: lesson → course → list. Returns false when there's nothing to go back to. */
    fun back(): Boolean {
        when (screen.value) {
            Screen.LESSON -> { cancel(); openCourse(cid.value ?: return false) }
            Screen.COURSE, Screen.PREFS -> { cancel(); screen.value = Screen.HOME; section.value = Section.COURSES; refresh() }
            Screen.REVISION -> { cancel(); if (revCourse.value != null) openCourse(revCourse.value!!, CourseTab.CARDS) else { screen.value = Screen.HOME; refresh() } }
            Screen.STORY -> { cancel(); screen.value = Screen.HOME; refresh() }
            Screen.MOCK -> { cancel()
                val course = mock.value?.courseId                           // 9.8: a course interview goes back to its course
                if (course != null) { mock.value = null; openCourse(course, CourseTab.INTERVIEW); loadCourseMocks() }
                else if (mock.value != null) { mock.value = null; loadMocks() } else { screen.value = Screen.HOME; refresh() } }
            Screen.TAILOR -> { cancel(); screen.value = Screen.HOME; tailored.value = null; refresh() }
            Screen.EDITOR -> { cancel(); draft.value = null; screen.value = Screen.HOME; section.value = Section.CUSTOM; refresh() }
            Screen.HOME -> { if (section.value == Section.MCQS && mcqMode.value != null) { mcqMenu(); return true }; return false }
        }
        return true
    }

    // ------------------------------------------------------------------ courses
    fun addTrack(trackId: String) = task(null) { val c = io { service.createCourse(trackId) }; openCourse(c.id) }
    fun customCourse(topic: String) = task("Writing a course outline for \"${topic.trim().take(60)}\"…") {
        val c = io { service.customCourse(topic) }; openCourse(c.id)
    }
    /** 10.5.0 (S1): a course from the user's notes (pasted, or a text file read on the phone). */
    val notesDraft = mutableStateOf("")
    var notesName = ""
    fun notesCourse() = task("Making a course outline from your notes…") {
        val r = io { service.notesCourse(notesDraft.value, notesName) }
        notesDraft.value = ""; notesName = ""
        if (r.cut) message.value = "Your notes were long, so the outline was made from the first part."
        openCourse(r.course.id)
    }
    fun notesFrom(uri: android.net.Uri, name: String) = task("Reading the file…") {
        val text = io { g.context.contentResolver.openInputStream(uri)?.use { s -> val buf = ByteArray(400_000); var n = 0
            while (n < buf.size) { val k = s.read(buf, n, buf.size - n); if (k < 0) break; n += k }
            String(buf, 0, n, Charsets.UTF_8) } ?: throw StudyError("Couldn't read the file.") }
        if (text.take(2000).contains('\u0000')) throw StudyError("Choose a text file (.txt or .md), or paste your notes.")
        notesDraft.value = text.take(100_000); notesName = name
        message.value = "Read $name. Check the text, then press Make the course."
    }
    fun deleteCourse(id: String) = task(null) { io { service.deleteCourse(id) }; message.value = "Course deleted"; screen.value = Screen.HOME; refresh() }

    fun openCourse(id: String, tab: CourseTab? = null) {
        cancel()
        if (cid.value != id) { practice.clear(); practiceModule.value = null; practiceWeak.value = false; lesson.value = null; closeTest() }
        cid.value = id; tab?.let { courseTab.value = it }
        task(null) {
            loading.value = true
            try {
                detail.value = io { service.courseDetail(id) }; dash.value = io { service.dashboard(id) }
                screen.value = if (dash.value?.prefs?.chosen == true) Screen.COURSE else Screen.PREFS
                if (screen.value == Screen.COURSE && courseTab.value == CourseTab.PRACTICE && practice.isEmpty() && testModule.value == null) startPractice(practiceModule.value, practiceWeak.value)
                if (screen.value == Screen.COURSE && courseTab.value == CourseTab.INTERVIEW) courseMocks.apply { clear(); addAll(io { service.mockList(id) }) }
            } finally { loading.value = false }
        }
    }
    private suspend fun reloadCourse() { val id = cid.value ?: return; detail.value = io { service.courseDetail(id) }; dash.value = io { service.dashboard(id) } }
    fun editPrefs() { cancel(); screen.value = Screen.PREFS }
    fun cancelPrefs() { screen.value = Screen.COURSE }

    fun savePrefs(target: String, level: String, minutes: Int) {
        val id = cid.value ?: return
        if (target.isBlank() || level.isBlank()) { error.value = "Choose a goal and a level (or type your own)."; return }
        task("Building your learning plan from this course's syllabus…") {
            io { service.setPrefs(id, target, level, minutes) }
            try { io { service.buildOverview(id) } }
            catch (e: CancellationException) { throw e }
            catch (e: Exception) { message.value = "Your choices are saved. The overview couldn't be written now (${fail(e)}); try \"Build overview\" later." }
            reloadCourse(); screen.value = Screen.COURSE; courseTab.value = CourseTab.ROADMAP
        }
    }
    fun buildOverview() { val id = cid.value ?: return; task("Building the course overview…") { io { service.buildOverview(id) }; reloadCourse() } }

    fun pickTab(t: CourseTab) {
        if (t != CourseTab.PRACTICE) { stopPractice(); closeTest() }
        courseTab.value = t
        when (t) {
            CourseTab.PRACTICE -> if (practice.isEmpty()) startPractice(null, false)
            CourseTab.CARDS -> openRevision(weekly = false, course = cid.value)
            CourseTab.INTERVIEW -> loadCourseMocks()
            else -> {}
        }
    }

    fun makeCapstone() { val id = cid.value ?: return; task("Designing a capstone project for your goal…") { io { service.makeCapstone(id) }; reloadCourse() } }
    fun capstoneStep(i: Int, done: Boolean) {
        val id = cid.value ?: return
        vm.viewModelScope.launch { runCatching { io { service.capstoneStep(id, i, done) }; reloadCourse() }.onFailure { error.value = fail(it) } }
    }

    // ------------------------------------------------------------------ lessons
    fun openLesson(lid: String, refresh: Boolean = false) {
        val id = cid.value ?: return
        cancel(); lessonId.value = lid; screen.value = Screen.LESSON; tutor.clear(); cardsMade.value = false
        if (!refresh) lesson.value = null
        val ready = detail.value?.modules?.flatMap { it.lessons }?.firstOrNull { it.id == lid }?.ready == true
        task(if (ready && !refresh) "Opening the lesson…" else "Writing your lesson for your goal and level… on this phone this can take a few minutes.") {
            lesson.value = io { service.lesson(id, lid, refresh) }
            detail.value = io { service.courseDetail(id) }
        }
    }
    /**
     * 10.4 (P2): a lesson's "done" and "exercise done" change on screen at once; the saved course replaces them when it
     * reloads, and a failed save puts them back (with the error). Repeat taps while saving are ignored.
     */
    val pendingMarks = androidx.compose.runtime.mutableStateMapOf<String, Boolean>()
    fun lessonDone(det: StudyService.CourseDetail, lid: String) = pendingMarks["done:$lid"] ?: (lid in det.course.done)
    fun exerciseDone(det: StudyService.CourseDetail, lid: String) = pendingMarks["ex:$lid"] ?: (lid in det.course.exercises)
    private fun mark(kind: String, now: Boolean, save: suspend (String, String, Boolean) -> Unit, done: String?) {
        val id = cid.value ?: return; val lid = lessonId.value ?: return
        val key = "$kind:$lid"
        vm.optimistic.run("study:$id/$key", apply = { pendingMarks[key] = now; error.value = null }, rollback = { pendingMarks.remove(key) },
            persist = { save(id, lid, now) },
            onError = { pendingMarks.remove(key); error.value = fail(it) },
            onSuccess = { runCatching { reloadCourse() }.onFailure { error.value = fail(it) }; pendingMarks.remove(key); if (now && done != null) message.value = done })
    }
    fun toggleLessonDone() {
        val det = detail.value ?: return; val lid = lessonId.value ?: return
        mark("done", !lessonDone(det, lid), { c, l, v -> service.setDone(c, l, v) }, "Lesson done. Nice work!")
    }
    fun toggleExercise() {
        val det = detail.value ?: return; val lid = lessonId.value ?: return
        mark("ex", !exerciseDone(det, lid), { c, l, v -> service.setExercise(c, l, v) }, null)
    }
    fun makeCards() {
        val id = cid.value ?: return; val lid = lessonId.value ?: return
        task("Making flashcards…") { val n = io { service.makeCards(id, lid) }.size; cardsMade.value = true; message.value = "$n flashcards added to today's revision" }
    }
    fun askTutor(question: String) {
        val id = cid.value ?: return; val lid = lessonId.value ?: return
        val q = question.trim(); if (q.isEmpty()) return
        tutor.add(0, TutorTurn(q))
        task("Thinking…") {
            val r = runCatching { io { service.tutor(id, lid, q) } }
            r.exceptionOrNull()?.let { if (it is CancellationException) throw it }
            val i = tutor.indexOfFirst { it.question == q && it.answer == null && it.error == null }
            if (i >= 0) tutor[i] = TutorTurn(q, r.getOrNull(), r.exceptionOrNull()?.let(::fail))
        }
    }
    fun nextLessonAfter(lid: String): String? {
        val all = detail.value?.modules?.flatMap { it.lessons } ?: return null
        return all.getOrNull(all.indexOfFirst { it.id == lid } + 1)?.id
    }

    /** Real study time: the screen reports seconds while a lesson or practice is visible (at most 600 s per report). */
    fun reportTime(courseId: String, seconds: Long) {
        if (seconds <= 0) return
        vm.viewModelScope.launch(NonCancellable) { runCatching { io { service.addTime(courseId, minOf(StudyService.MAX_TIME_REPORT, seconds)) } } }
    }

    // ------------------------------------------------------------------ practice
    fun startPractice(moduleId: String?, weak: Boolean) {
        stopPractice()
        practice.clear(); practiceRound = 0; emptyRuns = 0; practiceRight.intValue = 0; practiceAnswered.intValue = 0
        practiceModule.value = moduleId; practiceWeak.value = weak; practiceError.value = null
        morePractice()
    }
    fun practiseModule(moduleId: String?, weak: Boolean = false) {
        val id = cid.value ?: return
        cancel(); closeTest(); courseTab.value = CourseTab.PRACTICE
        if (screen.value == Screen.COURSE) { startPractice(moduleId, weak); return }
        practice.clear(); practiceModule.value = moduleId; practiceWeak.value = weak; practiceError.value = null
        openCourse(id, CourseTab.PRACTICE)                       // starts this practice once the course is open
    }
    fun stopPractice() { practiceJob?.cancel(); practiceJob = null; practiceBusy.value = false }

    /**
     * The next batch of 5 (one request at a time; after an error only Retry asks again). A batch with no new question
     * is retried once automatically; after 2 such batches in a row auto-loading stops with [NO_NEW].
     */
    fun morePractice(force: Boolean = false) {
        val id = cid.value ?: return
        if (practiceBusy.value || (practiceError.value != null && !force)) return
        if (force) emptyRuns = 0
        practiceBusy.value = true; practiceError.value = null
        val round = practiceRound
        practiceJob = vm.viewModelScope.launch {
            var again = false
            try {
                val b = io { service.courseMcq(id, round, practice.map { it.q.q }.takeLast(40), practiceModule.value, practiceWeak.value, difficulty = "auto") }
                practiceRound = round + 1; emptyRuns = 0
                practiceReason.value = b.difficultyReason
                practice.addAll(b.questions.map { PracticeQ(it) })
            } catch (e: CancellationException) { throw e }
            catch (e: NoNewQuestions) {
                practiceRound = round + 1; emptyRuns++
                if (emptyRuns >= 2) practiceError.value = NO_NEW else again = true
            }
            catch (e: Exception) { practiceError.value = fail(e) }
            finally { practiceBusy.value = false }
            if (again) morePractice()
        }
    }
    private var emptyRuns = 0
    fun pick(index: Int, k: Int) {
        val p = practice.getOrNull(index) ?: return
        if (p.picked != null) return
        practice[index] = PracticeQ(p.q, k)
        val ok = k == p.q.answer
        practiceAnswered.intValue++; if (ok) practiceRight.intValue++
        vm.viewModelScope.launch(NonCancellable) {
            runCatching { io { service.answer(p.q, ok, p.q.skill.ifEmpty { detail.value?.course?.title ?: "General" }, p.q.courseId ?: cid.value) } }
                .onFailure { message.value = "Your answer couldn't be saved." }
        }
    }

    // ------------------------------------------------------------------ Custom tab: write or edit your own course (CourseEdit rules)
    data class DraftLesson(val id: String? = null, val title: String = "", val done: Boolean = false)
    data class DraftModule(val id: String? = null, val title: String = "", val lessons: List<DraftLesson> = listOf(DraftLesson()))
    /** The course being written ([cid] null) or edited, and its finished lessons (removing one asks first). */
    class Draft(val cid: String?, val doneIds: List<String>)
    val draft = mutableStateOf<Draft?>(null)
    val draftTitle = mutableStateOf("")
    val draftModules = mutableStateListOf<DraftModule>()
    val draftFocus = mutableStateOf<Pair<Int, Int>?>(null)        // (module, lesson) to focus after adding a row

    fun openEditor(courseId: String?) {
        cancel(); section.value = Section.CUSTOM; error.value = null
        if (courseId == null) {
            draftTitle.value = ""; draftModules.clear(); draftModules += DraftModule(); draft.value = Draft(null, emptyList()); screen.value = Screen.EDITOR
            return
        }
        task(null) {
            val det = io { service.courseDetail(courseId) }
            if (det.course.track != null) throw StudyError("Ready-made courses can't be edited. Write your own course in the Custom tab instead.")
            draftModules.clear()
            draftModules.addAll(det.modules.map { mv -> DraftModule(mv.module.id, mv.module.title, mv.lessons.map { DraftLesson(it.id, it.title, it.done) }) })
            draftTitle.value = det.course.title
            draft.value = Draft(courseId, det.modules.flatMap { m -> m.lessons.filter { it.done }.map { it.id } })
            screen.value = Screen.EDITOR
        }
    }
    fun setModuleTitle(mi: Int, t: String) { draftModules.getOrNull(mi)?.let { draftModules[mi] = it.copy(title = t.replace('\n', ' ').take(CourseEdit.MAX_TITLE)) } }
    /** A pasted list (one lesson per line) becomes one lesson per line. */
    fun setLessonTitle(mi: Int, li: Int, t: String) {
        val m = draftModules.getOrNull(mi) ?: return
        if (li !in m.lessons.indices) return
        if ('\n' !in t) { draftModules[mi] = m.copy(lessons = m.lessons.toMutableList().also { it[li] = it[li].copy(title = t.take(CourseEdit.MAX_TITLE)) }); return }
        val lines = t.split('\n').map { it.replace(LIST_MARK, "").trim() }.filter { it.isNotEmpty() }
        if (lines.isEmpty()) return
        val ls = m.lessons.toMutableList()
        ls[li] = ls[li].copy(title = lines.first().take(CourseEdit.MAX_TITLE))
        ls.addAll(li + 1, lines.drop(1).map { DraftLesson(title = it.take(CourseEdit.MAX_TITLE)) })
        draftModules[mi] = m.copy(lessons = ls); draftFocus.value = mi to li + lines.size - 1
    }
    fun addModule() { draftModules += DraftModule(); draftFocus.value = draftModules.size - 1 to -1 }
    fun addLesson(mi: Int, after: Int) {
        val m = draftModules.getOrNull(mi) ?: return
        draftModules[mi] = m.copy(lessons = m.lessons.toMutableList().also { it.add((after + 1).coerceIn(0, it.size), DraftLesson()) })
        draftFocus.value = mi to (after + 1).coerceIn(0, m.lessons.size)
    }
    fun moveModule(mi: Int, by: Int) { val j = mi + by; if (mi in draftModules.indices && j in draftModules.indices) { val x = draftModules[mi]; draftModules[mi] = draftModules[j]; draftModules[j] = x } }
    fun moveLesson(mi: Int, li: Int, by: Int) {
        val m = draftModules.getOrNull(mi) ?: return; val j = li + by
        if (li !in m.lessons.indices || j !in m.lessons.indices) return
        draftModules[mi] = m.copy(lessons = m.lessons.toMutableList().also { val x = it[li]; it[li] = it[j]; it[j] = x })
    }
    fun removeModule(mi: Int) { if (mi in draftModules.indices) draftModules.removeAt(mi); if (draftModules.isEmpty()) draftModules += DraftModule() }
    fun removeLesson(mi: Int, li: Int) {
        val m = draftModules.getOrNull(mi) ?: return
        val ls = m.lessons.toMutableList().also { if (li in it.indices) it.removeAt(li) }
        draftModules[mi] = m.copy(lessons = ls.ifEmpty { listOf(DraftLesson()) })
    }
    /** Finished lessons this save would remove (their progress goes with them). */
    fun lostOnSave(): Int {
        val d = draft.value ?: return 0
        val kept = draftModules.filter { it.title.isNotBlank() }.flatMap { m -> m.lessons.filter { it.title.isNotBlank() }.mapNotNull { it.id } }.toSet()
        return d.doneIds.count { it !in kept }
    }
    fun saveDraft() {
        val d = draft.value ?: return
        val mods = draftModules.map { m -> CourseEdit.ModuleIn(m.id, m.title, m.lessons.map { CourseEdit.LessonIn(it.id, it.title) }) }
        val title = draftTitle.value
        task(if (d.cid == null) "Creating your course…" else "Saving your course…") {
            val c = io { if (d.cid == null) service.ownCourse(title, mods) else service.editCourse(d.cid, title, mods) }
            draft.value = null; message.value = if (d.cid == null) "Course created" else "Course saved"
            openCourse(c.id, CourseTab.ROADMAP)
        }
    }

    // ------------------------------------------------------------------ module test: 10 questions on one module, scored at the end
    val testModule = mutableStateOf<String?>(null)
    val testQs = mutableStateListOf<PracticeQ>()
    val testBusy = mutableStateOf(false)
    val testError = mutableStateOf<String?>(null)
    val testDone = mutableStateOf(false)
    val testResult = mutableStateOf<StudyService.TestOutcome?>(null)
    private var testJob: Job? = null

    fun startTest(moduleId: String) {
        val id = cid.value ?: return
        stopPractice(); stopTest()
        testModule.value = moduleId; testQs.clear(); testError.value = null; testDone.value = false; testResult.value = null; testBusy.value = true
        if (screen.value == Screen.COURSE) courseTab.value = CourseTab.PRACTICE
        testJob = vm.viewModelScope.launch {
            try {
                val asked = ArrayList<String>()
                var round = 0
                while (round < 5 && testQs.size < CourseEdit.TEST_SIZE) {
                    val b = try { io { service.courseMcq(id, round, asked.takeLast(40), moduleId, false) } } catch (e: NoNewQuestions) { null }
                    round++
                    b?.questions?.forEach { q -> if (testQs.size < CourseEdit.TEST_SIZE && asked.none { it.equals(q.q, ignoreCase = true) }) { asked += q.q; testQs += PracticeQ(q) } }
                }
                if (testQs.size < 5) { testQs.clear(); testError.value = "Couldn't write enough questions for a test. Try again, or pick another module." }
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { if (testQs.size < 5) { testQs.clear(); testError.value = fail(e) } }
            finally { testBusy.value = false }
        }
    }
    fun testPick(i: Int, k: Int) { if (testDone.value) return; val p = testQs.getOrNull(i) ?: return; testQs[i] = PracticeQ(p.q, k) }
    fun finishTest() {
        val id = cid.value ?: return; val mid = testModule.value ?: return
        if (testDone.value || testQs.isEmpty() || testQs.any { it.picked == null }) return
        testDone.value = true
        val qs = testQs.toList()
        vm.viewModelScope.launch(NonCancellable) {
            val answers = qs.map { it.picked == it.q.answer }
            qs.forEachIndexed { i, p ->                                       // each answer counts for mastery and review, like practice
                runCatching { io { service.answer(p.q, answers[i], p.q.skill.ifEmpty { detail.value?.course?.title ?: "General" }, id, mid) } }
            }
            runCatching { io { service.recordTest(id, mid, answers) } }
                .onSuccess { r -> testResult.value = r; runCatching { dash.value = io { service.dashboard(id) } } }
                .onFailure { testError.value = "Your test score couldn't be saved: ${fail(it)}" }
        }
    }
    fun stopTest() { testJob?.cancel(); testJob = null; testBusy.value = false }
    fun closeTest() { stopTest(); testModule.value = null; testQs.clear(); testResult.value = null; testDone.value = false; testError.value = null }

    // ------------------------------------------------------------------ Course MCQs tab: any course, then a module's practice or test
    val mcqCourse = mutableStateOf<String?>(null)
    val mcqMode = mutableStateOf<String?>(null)                    // null = the module list, MODE_PRACTICE or MODE_TEST

    fun openMcqCourse(id: String) {
        cancel(); closeTest(); mcqMode.value = null; mcqCourse.value = id
        if (cid.value != id) { practice.clear(); practiceModule.value = null; practiceWeak.value = false }
        cid.value = id
        task(null) { loading.value = true; try { detail.value = io { service.courseDetail(id) }; dash.value = io { service.dashboard(id) } } finally { loading.value = false } }
    }
    fun mcqPractice(moduleId: String?, weak: Boolean) { closeTest(); mcqMode.value = MODE_PRACTICE; startPractice(moduleId, weak) }
    fun mcqTest(moduleId: String) { mcqMode.value = MODE_TEST; startTest(moduleId) }
    fun mcqMenu() {
        cancel(); closeTest(); mcqMode.value = null
        val id = cid.value ?: return
        task(null) { dash.value = io { service.dashboard(id) } }
    }

    // ------------------------------------------------------------------ revision (flashcards + missed questions)
    fun openRevision(weekly: Boolean, course: String? = null) {
        cancel()
        revWeekly.value = weekly; revCourse.value = course; revIndex.intValue = 0; revRight.intValue = 0; revItems.clear()
        if (course == null) screen.value = Screen.REVISION
        task(null) {
            loading.value = true
            try {
                if (!weekly && course == null) {                       // 9.8: the capped Due today queue
                    val rv = io { service.reviewToday() }
                    revItems.addAll(rv.cards.map { RevItem.CardItem(it.first, it.second) } + rv.questions.map { RevItem.Missed(it) })
                } else revItems.addAll(io { service.dueCards(course, weekly) }.map { RevItem.CardItem(it.first, it.second) })
            } finally { loading.value = false }
        }
    }
    fun gradeCard(id: String, remembered: Boolean) = gradeCard(id, ai.abhify.android.learn.LearningCore.legacyGrade(remembered))
    /** 9.8: Again / Hard / Good / Easy. */
    fun gradeCard(id: String, grade: String) {
        vm.viewModelScope.launch {
            runCatching { io { service.gradeCard(id, grade) } }.onFailure { error.value = fail(it); return@launch }
            if (grade != "again") revRight.intValue++
            revIndex.intValue++
        }
    }
    /** The Studio decks keep their own review screen (Studio → Review due). */
    fun openDecks() { vm.learnMode.value = 3; vm.studio.review(StudioState.DUE_ALL) }
    fun answerMissed(r: StudyService.DueReview, k: Int) {
        val ok = k == r.review.question.answer
        if (ok) revRight.intValue++
        vm.viewModelScope.launch(NonCancellable) { runCatching { io { service.answer(r.review.question, ok, r.review.skill.ifEmpty { "General" }, r.review.course) } } }
    }
    fun nextRevision() { revIndex.intValue++ }

    // ------------------------------------------------------------------ interview plan
    fun makePlan(jd: String, resume: String, date: String?, minutes: Int) = task("Making your plan…") {
        io { service.makePlan(jd, resume, date, minutes) }; planForm.value = false; st.value = io { service.state() }
    }
    fun planItem(key: String, done: Boolean) {
        val (d, i) = key.split(':').map { it.toInt() }
        vm.viewModelScope.launch { runCatching { io { service.planItem(d, i, done) } }.onFailure { error.value = fail(it) }; st.value = io { service.state() } }
    }
    fun deletePlan() = task(null) { io { service.deletePlan() }; st.value = io { service.state() } }
    /** The text of the resume chosen in Career (to compare with the job), read on this phone. */
    fun resumeText(onText: (String) -> Unit) {
        val id = vm.career.active()?.id ?: run { message.value = "No resume yet: add one in Career → Resumes, or paste your skills."; return }
        vm.viewModelScope.launch { onText(io { runCatching { g.db.docText(id) }.getOrNull().orEmpty() }) }
    }

    /**
     * From the plan or weak areas: open the ready-made course that teaches [skill] (its module's first lesson not done,
     * or practice on that module). Without one, offer a custom course.
     */
    fun studySkill(skill: String, practise: Boolean = false): Boolean {
        val t = tracks.value ?: runCatching { service.tracks() }.getOrNull() ?: return false
        for (tr in t.tracks) {
            if (tr.hidden) continue                                          // 10.1.0-dev.3: never send anyone to a retired bundle
            val mod = tr.modules.firstOrNull { skill in it.skills } ?: continue
            cancel(); section.value = Section.COURSES
            task(null) {
                val c = io { service.createCourse(tr.id) }
                cid.value = c.id
                detail.value = io { service.courseDetail(c.id) }; dash.value = io { service.dashboard(c.id) }
                if (dash.value?.prefs?.chosen != true) { screen.value = Screen.PREFS; message.value = "Choose your goal and level first; then the course opens."; return@task }
                screen.value = Screen.COURSE
                if (practise) { courseTab.value = CourseTab.PRACTICE; startPractice(mod.id, false); return@task }
                val m = detail.value?.modules?.firstOrNull { it.module.id == mod.id } ?: return@task
                openLesson((m.lessons.firstOrNull { !it.done } ?: m.lessons.first()).id)
            }
            return true
        }
        return false
    }

    // ------------------------------------------------------------------ export / import (a file the user picks)
    fun exportTo(uri: android.net.Uri) = task(null) {
        io { val json = service.exportJson(); g.context.contentResolver.openOutputStream(uri)?.use { it.write(json.toByteArray(Charsets.UTF_8)) } ?: throw StudyError("Couldn't write the file.") }
        message.value = "Study data exported"
    }
    /** 10.5.0 (S3): the copies kept by imports, and removing the older ones when the user asks. */
    val copies = mutableStateOf<StudyService.Copies?>(null)
    fun loadCopies() = vm.viewModelScope.launch { copies.value = runCatching { io { service.importCopies() } }.getOrNull() }
    fun removeOlderCopies() = task(null) {
        val n = io { service.removeOlderCopies() }
        message.value = "Removed $n older ${if (n == 1) "copy" else "copies"}"; copies.value = io { service.importCopies() }
    }
    fun importFrom(uri: android.net.Uri) = task("Importing…") {
        val text = io { g.context.contentResolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) } ?: throw StudyError("Couldn't read the file.") }
        val r = io { service.importJson(text) }
        message.value = "Imported ${r.courses} course${if (r.courses == 1) "" else "s"}, ${r.stories} stor${if (r.stories == 1) "y" else "ies"} and ${r.cards} flashcard${if (r.cards == 1) "" else "s"}."
        screen.value = Screen.HOME; refresh(); copies.value = io { service.importCopies() }
    }

    // ------------------------------------------------------------------ STAR stories
    fun newStory() { cancel(); editing.value = null; coach.value = null; screen.value = Screen.STORY }
    fun editStory(s: StudyData.Story) { cancel(); editing.value = s; coach.value = s.coach; screen.value = Screen.STORY }
    fun saveStory(input: StudyService.StoryInput, getCoaching: Boolean) = task(if (getCoaching) "Your coach is reading the story…" else null) {
        val s = io { service.saveStory(input) }
        editing.value = s
        if (!getCoaching) { message.value = "Story saved"; screen.value = Screen.HOME; refresh(); return@task }
        coach.value = io { service.coach(s.id) }
        editing.value = io { service.stories() }.firstOrNull { it.id == s.id }
    }
    fun deleteStory(id: String) = task(null) { io { service.deleteStory(id) }; screen.value = Screen.HOME; refresh() }

    // ------------------------------------------------------------------ 7.2.0-dev.2: Personal AI Brain opt-in (per course, off by default)
    val brainSources = mutableStateOf<StudyService.BrainSources?>(null)
    fun loadBrainSources() { vm.viewModelScope.launch { brainSources.value = runCatching { io { service.brainSources() } }.getOrNull() } }
    fun saveBrain(enabled: Boolean, memories: List<Long>, projects: List<String>) {
        val id = cid.value ?: return
        task(null) { io { service.setBrain(id, enabled, memories, projects) }; reloadCourse()
            message.value = if (enabled) "Personal context saved for this course. New lessons and tutor answers use only what you ticked." else "Personal context is off for this course." }
    }

    // ------------------------------------------------------------------ 7.2.0-dev.2: model quality check
    val quality = mutableStateOf<StudyData.Quality?>(null)
    fun modelId(): String? = g.store.active()?.id
    fun modelName(): String? = modelId()?.let { id -> g.catalog.byId(id)?.name ?: id }
    fun checkQuality() = task("Checking the model on this phone with 3 short tests… this can take a few minutes.") {
        val m = modelId() ?: throw StudyError(NO_MODEL)
        quality.value = io { service.qualityCheck(m) }
    }

    // ------------------------------------------------------------------ 7.2.0-dev.2: daily reminder and offline lesson packs (off by default)
    val reminderOn = mutableStateOf(g.prefs.getBoolean(StudyReminderWorker.PREF_ON, false))
    val reminderHour = mutableIntStateOf(g.prefs.getInt(StudyReminderWorker.PREF_HOUR, 19))
    val reminderMinute = mutableIntStateOf(g.prefs.getInt(StudyReminderWorker.PREF_MINUTE, 0))
    fun setReminder(on: Boolean, hour: Int = reminderHour.intValue, minute: Int = reminderMinute.intValue) {
        reminderOn.value = on; reminderHour.intValue = hour; reminderMinute.intValue = minute
        g.prefs.edit().putBoolean(StudyReminderWorker.PREF_ON, on).putInt(StudyReminderWorker.PREF_HOUR, hour).putInt(StudyReminderWorker.PREF_MINUTE, minute).apply()
        StudyReminderWorker.schedule(g.context, on, hour, minute)
    }
    val packsOn = mutableStateOf(g.prefs.getBoolean(LessonPackWorker.PREF_ON, false))
    fun setPacks(on: Boolean) { packsOn.value = on; g.prefs.edit().putBoolean(LessonPackWorker.PREF_ON, on).apply(); LessonPackWorker.schedule(g.context, on) }
    /** When the last pack ran and what it wrote (null before the first run). */
    fun packStatus(): String? {
        val at = g.prefs.getLong(LessonPackWorker.PREF_LAST, 0L).takeIf { it > 0 } ?: return null
        val n = g.prefs.getInt(LessonPackWorker.PREF_COUNT, 0)
        val note = g.prefs.getString(LessonPackWorker.PREF_NOTE, null)
        val whenText = java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.MEDIUM, java.text.DateFormat.SHORT).format(java.util.Date(at))
        return "Last run $whenText: $n lesson${if (n == 1) "" else "s"} written." + (note?.let { " $it" } ?: "")
    }

    // ------------------------------------------------------------------ 7.2.0-dev.2: course progress report (PDF, recorded numbers only)
    fun reportFile(onReady: (File) -> Unit) {
        val d = dash.value ?: return
        task("Preparing the progress report…") {
            val f = io { StudyAndroid.writeReport(g.context, StudyExtras.reportLines(d, System.currentTimeMillis()), "study-report-${d.id.filter { it.isLetterOrDigit() || it == '-' }}.pdf") }
            onReady(f)
        }
    }

    // ------------------------------------------------------------------ 7.2.0-dev.2: mock interview
    val mocks = mutableStateListOf<StudyService.MockListItem>()
    val mock = mutableStateOf<StudyData.MockSession?>(null)
    val mockIndex = mutableIntStateOf(0)
    val mockNote = mutableStateOf<String?>(null)
    fun openMock() { cancel(); screen.value = Screen.MOCK; mock.value = null; loadMocks() }
    fun loadMocks() = task(null) { loading.value = true; try { val l = io { service.mockList() }; mocks.clear(); mocks.addAll(l) } finally { loading.value = false } }
    fun startMock(count: Int) = task("Writing your interview questions… on this phone this can take a minute.") {
        val m = io { service.mockStart(count) }; mockNote.value = null; mockIndex.intValue = 0; mock.value = m
    }
    fun openMockSession(id: String) = task(null) {
        val m = io { service.mockGet(id) }; mockNote.value = null
        mockIndex.intValue = m.questions.indexOfFirst { it.answer == null }.let { if (it < 0) m.questions.lastIndex else it }; mock.value = m
    }
    fun answerMock(text: String, seconds: Int) {
        val m = mock.value ?: return; val i = mockIndex.intValue
        task("Scoring your answer…") {
            val r = io { service.mockAnswer(m.id, i, text, seconds) }
            mockNote.value = r.note; mock.value = io { service.mockGet(m.id) }
        }
    }
    fun nextMockQuestion() { mockNote.value = null; mockIndex.intValue++ }
    // 9.8 dev.3: a practice interview on the open course or one of its modules (written questions: ready at once), and its history
    val courseMocks = mutableStateListOf<StudyService.MockListItem>()
    fun loadCourseMocks() { val id = cid.value ?: return; task(null) { val l = io { service.mockList(id) }; courseMocks.clear(); courseMocks.addAll(l) } }
    fun startCourseMock(moduleId: String?, count: Int) {
        val id = cid.value ?: return
        task(null) { val m = io { service.courseMockStart(id, moduleId, count) }; mockNote.value = null; mockIndex.intValue = 0; mock.value = m; screen.value = Screen.MOCK }
    }
    fun openCourseMock(sid: String) { screen.value = Screen.MOCK; openMockSession(sid) }

    /** 9.8 dev.4: a job-check gap. learn: open the module's course (added first when not started); practise: a practice
     *  interview on that module; plan: the interview-plan form with the job description filled in. */
    fun fromJob(action: String, track: String?, module: String?, moduleTitle: String?, courseId: String?, jd: String) {
        cancel()
        if (action == "plan" || track == null) { planPrefill.value = jd; planForm.value = true; section.value = Section.PLAN; screen.value = Screen.HOME; refresh(); return }
        task(null) {
            val id = courseId ?: io { service.createCourse(track) }.id.also { message.value = "Course added to My courses." }
            cid.value = id
            if (action == "practise") {
                val m = io { service.courseMockStart(id, module, 4) }; mockNote.value = null; mockIndex.intValue = 0; mock.value = m; screen.value = Screen.MOCK
            } else {
                openCourse(id, CourseTab.ROADMAP)
                moduleTitle?.let { message.value = "Start with the module \"$it\"." }
            }
        }
    }
    fun finishMock() { val m = mock.value ?: return; task(null) { mock.value = io { service.mockFinish(m.id) } } }
    fun deleteMock(id: String) = task(null) {
        io { service.mockDelete(id) }; if (mock.value?.id == id) mock.value = null
        val l = io { service.mockList() }; mocks.clear(); mocks.addAll(l); message.value = "Interview deleted"
    }

    // ------------------------------------------------------------------ 7.2.0-dev.2: resume tailoring (nothing stored)
    val tailored = mutableStateOf<StudyService.Tailored?>(null)
    fun openTailor() { cancel(); tailored.value = null; screen.value = Screen.TAILOR }
    fun tailor(resume: String, jd: String) = task("Rewriting your bullet points for this job… on this phone this can take a few minutes.") {
        tailored.value = io { service.tailor(resume, jd) }
    }

    companion object {
        const val NO_NEW = "No new questions for this module right now. Try another module or come back later."
        const val MODE_PRACTICE = "practice"
        const val MODE_TEST = "test"
        private val LIST_MARK = Regex("^\\s*(?:[-*•]|\\d+[.)])\\s+")   // "1. ", "- " before a pasted lesson
        const val SYSTEM = "You are a patient, accurate tutor helping someone prepare for job interviews."
        const val NO_MODEL = "No AI model is on this phone yet. Study writes lessons and questions with the model on this phone: download one in Model Hub (Study never downloads anything by itself)."
        val MINUTES = listOf(30, 45, 60, 90, 120)
        fun duration(sec: Long): String { val m = Math.round(sec / 60.0); return if (m < 60) "$m min" else "${m / 60} h ${m % 60} min" }
        fun levelLabel(r: StudyCore.Mastery) = "${r.lessonsDone}/${r.lessonsTotal} · ${r.level}"
    }
}
