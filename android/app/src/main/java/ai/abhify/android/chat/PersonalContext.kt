package ai.abhify.android.chat

import ai.abhify.android.workspace.ContextOrchestrator

/**
 * 9.6 dev.2 unified personal context: what this phone already knows about the user, added to the *local* prompt only
 * when it is relevant to the question. It reuses the existing stores (no new database, no new download):
 *  - the saved summary of this chat (Chats → Summarize), when the chat is longer than the prompt window;
 *  - Home's goals, today's agenda, habits, study and focus lines ([ai.abhify.android.hub.HubCore.sections]), when the
 *    question is about them;
 *  - the best-matching question and answer from the user's **other chats** (owner decision D2: on by default, with a switch).
 * Ranking is relevance × recency × reliability; everything shares one budget, which is what the documents left over
 * (priority: this chat > memories > documents > other chats). Each part used is listed under the answer.
 * The online prompt is built separately (9.0 AI Privacy Firewall) and never contains any of this.
 * Pure: the view model reads the stores and passes them here.
 */
object PersonalContext {
    /** Owner decision D2: "Use my earlier chats as context" (default on). */
    const val PREF_EARLIER_CHATS = "earlier_chats_context"
    /** The whole step's time cap on the phone; a slow source is skipped, never waited for. */
    const val TIME_CAP_MS = 400L
    const val MAX_BUDGET = 900
    const val SUMMARY_CHARS = 500

    data class ChatHit(val conversationId: Long, val title: String, val at: Long, val question: String, val answer: String)
    data class Result(val text: String, val labels: List<String>) { companion object { val NONE = Result("", emptyList()) } }

    private val STOP = setOf("the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was", "were", "what", "how", "why", "when", "for", "on",
        "with", "my", "me", "i", "it", "this", "that", "you", "your", "do", "does", "did", "can", "about", "tell", "please", "kya", "hai", "ka", "ki",
        "ke", "ko", "se", "me", "mein", "aur", "tha", "thi", "क्या", "है", "का", "की", "के", "को", "से", "में", "और")
    /** Words of 3+ letters (Devanagari marks included, 9.6 B2/B3), without common question words. */
    fun terms(s: String): Set<String> = Regex("[\\p{L}\\p{M}\\p{N}]{3,}").findAll(s.lowercase()).map { it.value }.filter { it !in STOP }.toSet()

    // ------------------------------------------------------------------ Home topics
    private val PERSONAL = Regex("(?i)(?<![\\p{L}\\p{M}])(my|mine|i|i'm|i've|am i|do i|have i|mera|meri|mere|mujhe|maine|मेरा|मेरी|मेरे|मुझे|मैंने)(?![\\p{L}\\p{M}])")
    private val TOPIC_WORDS = linkedMapOf(
        "agenda" to Regex("(?i)(?<![\\p{L}\\p{M}])(agenda|schedule|calendar|meetings?|appointments?|events? today|plans? (for )?today|आज का (प्लान|शेड्यूल))(?![\\p{L}\\p{M}])"),
        "goals" to Regex("(?i)(?<![\\p{L}\\p{M}])(goals?|targets?|milestones?|lakshya|लक्ष्य)(?![\\p{L}\\p{M}])"),
        "habits" to Regex("(?i)(?<![\\p{L}\\p{M}])(habits?|streaks?|routines?|aadat|आदत|आदतें)(?![\\p{L}\\p{M}])"),
        "study" to Regex("(?i)(?<![\\p{L}\\p{M}])(study|studies|studying|courses?|lessons?|syllabus|padhai|पढ़ाई)(?![\\p{L}\\p{M}])"),
        "focus" to Regex("(?i)(?<![\\p{L}\\p{M}])(focus (time|sessions?|minutes)|pomodoros?)(?![\\p{L}\\p{M}])"),
    )
    /** Words that are about the user's own day even without "my" (a calendar is always personal). */
    private val ALWAYS_PERSONAL = setOf("agenda", "focus")

    /** The Home sections ([HubCore.Section.id]) this question is about: a topic word, plus "my/I/mera…" unless the topic is always personal. */
    fun topics(question: String): Set<String> {
        val personal = PERSONAL.containsMatchIn(question)
        return TOPIC_WORDS.filter { (id, rx) -> rx.containsMatchIn(question) && (personal || id in ALWAYS_PERSONAL) }.keys
    }

    /** The asked-about Home sections as context parts (title + lines with their source). */
    fun hubParts(sections: List<ai.abhify.android.hub.HubCore.Section>, topics: Set<String>): List<ContextOrchestrator.Part> =
        sections.filter { it.id in topics && it.items.isNotEmpty() }.map { s ->
            ContextOrchestrator.Part("your ${s.title.lowercase()} (Home, on this phone)", s.items.joinToString("\n") { "- " + it.text })
        }

    // ------------------------------------------------------------------ this chat's saved summary
    /** The saved summary, only when older turns have left the prompt window (a short chat is already all there). */
    fun summaryPart(summary: String?, historySize: Int, window: Int): ContextOrchestrator.Part? =
        summary?.trim()?.takeIf { it.isNotEmpty() && historySize > window }?.let {
            ContextOrchestrator.Part("saved summary of this chat (older messages)", it.take(SUMMARY_CHARS))
        }

    // ------------------------------------------------------------------ other chats
    data class Ranked(val hit: ChatHit, val score: Double, val shared: Int)

    /**
     * The best [limit] earlier Q&As for [question]: relevance (shared words; the user's own question counts fully, the AI's
     * answer at 0.6, since what the user said is more reliable than what a model replied) × recency (half weight after
     * 30 days). A floor keeps loose matches out: at least two shared words, or the only word of a one-word question.
     * "Remember that …" turns are never used (a memory deleted later must not come back through the old chat), and at
     * most one Q&A per chat.
     */
    fun rankChats(question: String, hits: List<ChatHit>, now: Long, limit: Int = 2): List<Ranked> {
        val q = terms(question); if (q.isEmpty()) return emptyList()
        val floor = minOf(2, q.size)
        return hits.asSequence()
            .filter { it.question.isNotBlank() && it.answer.isNotBlank() && PromptBuilder.memoryCommand(it.question) == null }
            .map { h ->
                val inQ = terms(h.question).count { it in q }; val inA = (terms(h.answer) - terms(h.question)).count { it in q }
                val days = maxOf(0L, now - h.at) / 86_400_000.0
                Ranked(h, (inQ + 0.6 * inA) / q.size * (1.0 / (1.0 + days / 30.0)), inQ + inA)
            }
            .filter { it.shared >= floor }
            .sortedByDescending { it.score }
            .distinctBy { it.hit.conversationId }
            .take(limit).toList()
    }

    fun chatPart(r: Ranked, now: Long): ContextOrchestrator.Part = ContextOrchestrator.Part(
        "earlier chat \"${r.hit.title.take(40)}\" (${ai.abhify.android.intel.ProjectBrief.age(now - r.hit.at)})",
        "The user asked: " + r.hit.question.replace('\n', ' ').trim().take(200) + "\nThe answer then: " + r.hit.answer.replace('\n', ' ').trim().take(360))

    // ------------------------------------------------------------------ one budget
    /**
     * Everything in one budget, in priority order (this chat's summary, the asked-about Home sections, other chats).
     * [budget] is what the documents left; under ~120 characters nothing is added.
     */
    fun assemble(summary: ContextOrchestrator.Part?, hub: List<ContextOrchestrator.Part>, chats: List<ContextOrchestrator.Part>, budget: Int): Result {
        val b = minOf(budget, MAX_BUDGET); if (b < 120) return Result.NONE
        val parts = listOfNotNull(summary) + hub + chats
        if (parts.isEmpty()) return Result.NONE
        val built = ContextOrchestrator.build(parts, b, cap = 420)
        if (built.parts.isEmpty()) return Result.NONE
        return Result("[Personal context from this phone: use it only if it helps answer this question]\n\n" + built.text,
            built.parts.map { (label, _) -> "💬 " + label })
    }

    /** The memories-used line shows *why* a memory was picked: the question's words it shares (9.6 dev.2). */
    fun withWhy(memory: String, question: String): String {
        val shared = terms(memory).intersect(terms(question)).take(3)
        return if (shared.isEmpty()) memory else "$memory  (matched: ${shared.joinToString(", ")})"
    }
}
