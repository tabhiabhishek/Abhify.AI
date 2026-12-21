package ai.abhify.android.ai

/**
 * 9.1 Adaptive AI (phone). What kind of request a message is, and whether another INSTALLED phone model suits it better.
 * Pure rules, no I/O: the classification matches the Windows reference (backend/adaptive_core.task_category, shared cases in
 * backend/tests/data/task_cases.json). The phone never switches by itself: a suggestion is shown and the user taps to use it
 * (owner decision 2026-12-14), because loading another model takes seconds and memory. Nothing is ever downloaded here.
 */
object TaskRouter {
    enum class Task(val label: String, val wants: String?) {
        GENERAL("General conversation", null),
        REASONING("Reasoning", "reasoning"),
        CODING("Coding", "coding"),
        DOCUMENT("Document analysis", null),
        SUMMARY("Summarization", null),
        RESEARCH("Research", null),
        MULTILINGUAL("Hindi and other languages", "multilingual"),
        TRANSLATION("Translation", "multilingual"),
        SPEECH("Speech", null),
        IMAGE("Image", "vision"),
    }

    // Shared with backend/adaptive_core.py (keep both lists identical; task_cases.json checks it)
    val HINGLISH = setOf("hai", "hain", "kya", "kaise", "kaisa", "kyun", "kyon", "nahi", "nahin", "mujhe", "mera", "meri", "aap", "tum",
        "batao", "bataiye", "samjhao", "karo", "kariye", "kar", "mein", "ka", "ki", "ko", "se", "aur", "bhi", "yeh", "woh", "kab", "kahan")
    private val TRANSLATE = Regex("\\b(translate|translation|in (hindi|english|marathi|tamil|telugu|bengali|gujarati|kannada|punjabi|urdu|french|spanish|german)\\b)|अनुवाद", RegexOption.IGNORE_CASE)
    private val SUMMARY = Regex("\\b(summari[sz]e|summary|tl;?dr|key points|in short|brief(ly)?)\\b|सारांश", RegexOption.IGNORE_CASE)
    private val CODE = Regex("```|\\b(code|function|bug|error|exception|stack ?trace|compile|python|kotlin|java|javascript|sql|regex|api|class|debug)\\b", RegexOption.IGNORE_CASE)
    private val REASON = Regex("\\b(why|prove|step by step|reason|logic|compare|calculate|solve|equation|maths?|puzzle|derive|which is better)\\b", RegexOption.IGNORE_CASE)
    private val RESEARCH = Regex("\\b(latest|news|current affairs|research|sources?|recent)\\b", RegexOption.IGNORE_CASE)

    /** Share of letters that are Devanagari (0.0–1.0). */
    fun devanagari(text: String): Double {
        val letters = text.filter { it.isLetter() }
        if (letters.isEmpty()) return 0.0
        return letters.count { it in 'ऀ'..'ॿ' }.toDouble() / letters.length
    }

    private fun hinglish(text: String): Boolean =
        text.lowercase().split(Regex("[^a-z]+")).count { it in HINGLISH } >= 2

    /**
     * [focus] is the chat focus the user picked (Intelligence.Focus name, "AUTO" when none); [attachment] "image", "document" or null.
     * Order matters and is the same as in Python: attachments, translation, language, summary, code, research, reasoning.
     */
    fun classify(text: String, focus: String? = null, attachment: String? = null): Task {
        val t = text.trim()
        when (attachment) { "image" -> return Task.IMAGE; "document" -> return if (SUMMARY.containsMatchIn(t)) Task.SUMMARY else Task.DOCUMENT }
        if (TRANSLATE.containsMatchIn(t)) return Task.TRANSLATION
        if (devanagari(t) >= 0.2 || hinglish(t)) return Task.MULTILINGUAL
        if (SUMMARY.containsMatchIn(t)) return Task.SUMMARY
        if (focus == "CODING" || CODE.containsMatchIn(t)) return Task.CODING
        if (focus == "RESEARCH" || RESEARCH.containsMatchIn(t)) return Task.RESEARCH
        if (focus == "DEEP" || REASON.containsMatchIn(t)) return Task.REASONING
        return Task.GENERAL
    }

    /** One installed phone model, with what is known about it (measured values are null until measured on this phone). */
    data class Candidate(val id: String, val name: String, val strengths: List<String>, val estimatedRuntimeMb: Int,
                        val tps: Double?, val startsNow: Boolean)

    data class Suggestion(val id: String, val name: String, val task: Task, val reason: String, val measured: Boolean)

    const val MIN_TPS = 3.0                       // measured slower than this: never suggested (answers would crawl)

    /**
     * A better installed model for [task], or null (the model in use stays; nothing is switched or downloaded).
     * Only models with the publisher-stated strength the task needs, that can start with the memory free now, and that are
     * not measured as too slow. Measured models win over unmeasured ones; unmeasured: the smallest first.
     */
    fun suggest(task: Task, activeId: String?, models: List<Candidate>): Suggestion? {
        val want = task.wants ?: return null
        if (task == Task.IMAGE) return null                                       // phone models here are text only
        val active = models.firstOrNull { it.id == activeId }
        if (active != null && want in active.strengths) return null
        val pool = models.filter { it.id != activeId && want in it.strengths && it.startsNow && (it.tps == null || it.tps >= MIN_TPS) }
        val best = pool.filter { it.tps != null }.maxByOrNull { it.tps!! } ?: pool.minByOrNull { it.estimatedRuntimeMb } ?: return null
        val speed = best.tps?.let { "measured %.1f tokens/s on this phone".format(java.util.Locale.ROOT, it) } ?: "speed not measured on this phone yet"
        return Suggestion(best.id, best.name, task, "${task.label}: ${best.name} is stronger at this ($want, according to its publisher) · $speed.", best.tps != null)
    }
}
