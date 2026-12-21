package ai.abhify.android.chat

/**
 * 9.2 dev.8 (owner 2026-12-16, "Ask each time"): cloud help for one question. Off by default (Settings → AI providers).
 *
 * When a question needs current information the phone can't look up, or the phone's model fails, gives no answer or
 * declines, Abhi asks "send this one question to <provider>?". Only that message goes (the AI Privacy Firewall still
 * blocks anything personal, current message only); the next message is answered by the phone's model again, because
 * the AI mode never changes. Pure rules here, unit-tested; the chat wires them in AppViewModel.answer.
 */
object CloudHelp {
    /** Added to the online instructions for a current-information question: a cloud model without search may not know today. */
    const val LIVE_NOTE = "This question needs current information. If you don't have reliable up-to-date information about it, " +
        "say so plainly and mention that your knowledge stops at a training date. Never invent current figures, scores, prices or news."

    const val REASON_LIVE = "This question needs current information, and the phone couldn't look it up."
    const val REASON_FAILED = "The phone's model couldn't answer this question."
    const val REASON_REFUSED = "The phone's model declined to answer this question."

    /** Shown under a cloud-helped answer. */
    fun note(provider: String, live: Boolean) =
        "☁ $provider answered this one question" + (if (live) " (it may not know events after its training date)" else "") +
            " · your next message is answered on this phone"

    private val APOS = "(?:'|’)"
    private val REFUSALS = listOf(
        // "I'm sorry, but I can't assist with that." (seen from Qwen 2.5 0.5B on a Hinglish question)
        Regex("^\\W*(?:i${APOS}?m|i am)\\s+(?:really\\s+|very\\s+|so\\s+)?sorry[,.!]?\\s*(?:but\\s+)?i\\s+(?:can${APOS}?t|cannot|can not|am unable to|am not able to|won${APOS}?t be able to)\\s+" +
            "(?:assist|help|provide|answer|do|fulfil|fulfill|comply|respond)", RegexOption.IGNORE_CASE),
        Regex("^\\W*(?:sorry[,.!]?\\s*)?i\\s+(?:can${APOS}?t|cannot|can not|am unable to)\\s+(?:assist|help)\\s+(?:you\\s+)?with\\s+(?:that|this)", RegexOption.IGNORE_CASE),
        Regex("^\\W*as an ai(?: language model| assistant)?[^.!?]{0,60}(?:can${APOS}?t|cannot|am unable to|am not able to)", RegexOption.IGNORE_CASE),
    )

    /** 9.2 dev.9 (R2): honest wording: the model didn't decline, it only repeated the question. */
    const val REASON_ECHO = "The phone's model only repeated your question instead of answering it."

    /** Asking to repeat, translate, spell or quote: an answer that looks like the question is then the right answer. */
    private val REPEAT_ASK = Regex("\\b(?:repeat|say|copy|echo|type|write|spell|translate|translation|quote|paraphrase|rephrase|rewrite|correct|fix|" +
        "proofread|dohra\\w*|likh\\w*|bolo|anuvad|tarjuma)\\b|दोहरा|लिख|बोलो|अनुवाद", RegexOption.IGNORE_CASE)
    private val ECHO_PREFIX = Regex("^(?:you asked|your question(?: is| was)?|question|user|q|aapka sawal(?: hai)?|सवाल)\\s*[:：-]?\\s*", RegexOption.IGNORE_CASE)

    /** Letters (any script, with their marks) and digits; punctuation and case ignored; NFKC so look-alike forms compare equal. */
    fun words(s: String): List<String> = java.text.Normalizer.normalize(s, java.text.Normalizer.Form.NFKC).lowercase()
        .replace(Regex("[^\\p{L}\\p{M}\\p{N}]+"), " ").trim().split(' ').filter { it.isNotEmpty() }
        .map { it.replace(Regex("(.)\\1+"), "$1") }                       // "kaiseee" = "kaise": transliteration varies in doubled letters

    /** Words a model swaps when it parrots a question back ("kya tum … ho" → "kya aap … hain"); they add no content. */
    private val SWAPS = setOf("i", "me", "my", "you", "your", "am", "are", "is", "please", "aap", "aapko", "aapka", "tum", "tumhe", "tu", "main", "mai",
        "mujhe", "mera", "hain", "hai", "ho", "hu", "hun", "hoon", "ji", "kripya", "मैं", "मुझे", "आप", "तुम", "हैं", "है", "हो", "हूँ", "हूं", "कृपया")
        .map { it.replace(Regex("(.)\\1+"), "$1") }.toSet()                   // compared after [words] ("aap" → "ap")

    /**
     * 9.2 dev.9 (R2): true when [answer] is substantially just [question] again (exactly or nearly, any language), so the
     * model gave no answer. Conservative, all of these must hold:
     * - a question of 4+ words, an answer of 3+ words and at most 3 words longer;
     * - the answer adds no content words (only pronoun/verb swaps such as tum → aap): "Yes, …", "… Paris." or a
     *   clarifying "What is your budget …?" add words, so they are answers;
     * - 70% of the question's words come back, in the same order;
     * - it is still shaped like the question (same first word, or it ends with "?"): "Python is easy to learn." answers
     *   "Is Python easy to learn?";
     * - no code, and the question doesn't ask to repeat, translate, quote or correct something.
     */
    fun echo(question: String, answer: String): Boolean {
        val a0 = answer.trim()
        if (a0.isEmpty() || a0.contains("```") || REPEAT_ASK.containsMatchIn(question)) return false
        val q = words(question); val a = words(ECHO_PREFIX.replace(a0, ""))
        if (q.size < 4 || a.size < 3 || a.size > q.size + 3) return false
        val qs = q.toSet()
        if (a.any { it !in qs && it !in SWAPS }) return false
        if (lcs(q, a).toDouble() / q.size < 0.7) return false
        return a.first() == q.first() || a0.trimEnd().endsWith("?") || a0.trimEnd().endsWith("？") || a0.trimEnd().endsWith("।?")
    }

    private fun lcs(x: List<String>, y: List<String>): Int {
        val d = Array(x.size + 1) { IntArray(y.size + 1) }
        for (i in 1..x.size) for (j in 1..y.size) d[i][j] = if (x[i - 1] == y[j - 1]) d[i - 1][j - 1] + 1 else maxOf(d[i - 1][j], d[i][j - 1])
        return d[x.size][y.size]
    }

    /** True for a short answer that only declines (a long answer with a caveat is a real answer and is kept). */
    fun refusal(answer: String): Boolean {
        val t = answer.trim()
        return t.length in 1..320 && REFUSALS.any { it.containsMatchIn(t) }
    }
}
