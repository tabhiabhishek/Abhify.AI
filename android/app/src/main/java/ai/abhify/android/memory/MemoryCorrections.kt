package ai.abhify.android.memory

import ai.abhify.android.chat.MemoryItem

/**
 * 9.6 dev.3 memory intelligence: in-chat corrections and "why it's useful" (same rules as Windows' memory_checks.py and the
 * Web app's memory-checks.js; shared cases in backend/tests/data/memory_checks_cases.json).
 *
 * "no, I meant …" is used by the answer at once (a per-turn note), and Abhi only OFFERS to update a saved memory that still
 * says the old thing. Nothing here changes a memory.
 */
object MemoryCorrections {
    private val CORRECTION = listOf(
        // "no, I mean X" / "sorry, I meant X" / "actually I meant X" / "what I meant was X" / "correction: X"
        Regex("^\\s*(?:(?:no|nope|nah|sorry|oops)[\\s,.!]+(?:actually[\\s,]+)?(?:i\\s+meant|i\\s+mean)|(?:actually[\\s,]+)?i\\s+meant|what\\s+i\\s+meant\\s+(?:was|is)|correction\\s*:)\\s+([\\s\\S]+)$",
            RegexOption.IGNORE_CASE),
        // "nahi, mera matlab X tha" / "mera matlab X tha" (a bare "matlab" is just "meaning": "iska matlab kya hai")
        Regex("^\\s*(?:(?:nahi|nahin|nai|na)[\\s,.!]+(?:mera\\s+)?|mera\\s+)matlab\\s+([\\s\\S]+?)(?:\\s+(?:tha|thi|hai|h))?\\s*[.!?]*$", RegexOption.IGNORE_CASE),
        Regex("^\\s*(?:(?:नहीं|ना)[\\s,.!।]+(?:मेरा\\s+)?|मेरा\\s+)मतलब\\s+([\\s\\S]+?)(?:\\s+(?:था|थी|है))?\\s*[.!?।]*$"),
    )
    const val CORRECTION_NOTE = "The user is correcting something said earlier in this chat. Use the corrected version from now on, say " +
        "briefly that you've taken it into account, and don't repeat the earlier mistake."

    /** The corrected part of "no, I meant X" / "mera matlab X tha" / "मेरा मतलब X था"; null for anything else. */
    fun correction(text: String): String? {
        for (re in CORRECTION) {
            val m = re.find(text) ?: continue
            val v = m.groupValues[1].trim()
            if (v.length >= 2) return v.trimEnd('.', '!', '?', '।').trim()
        }
        return null
    }
    fun correctionNote(text: String): String? = if (correction(text) != null) CORRECTION_NOTE else null

    /**
     * A saved memory that may still hold what the user just corrected: it contradicts the correction, or it is mostly about
     * the earlier message's detail that the correction replaced. Null when nothing matches.
     */
    fun offer(text: String, previousUser: String, items: List<MemoryItem>): MemoryItem? = offerContent(text, previousUser, items.map { it.content })
        ?.let { c -> items.firstOrNull { it.content == c } }

    fun offerContent(text: String, previousUser: String, contents: List<String>): String? {
        val fixed = correction(text) ?: return null
        contents.firstOrNull { MemoryReview.contradicts(fixed, it) }?.let { return it }
        val new = MemoryKit.terms(fixed); val old = MemoryKit.terms(previousUser) - new
        for (c in contents) {
            val mt = MemoryKit.terms(c)
            if (mt.isEmpty()) continue
            if (old.count { it in mt }.toDouble() / mt.size >= 0.5 && !mt.containsAll(new)) return c
        }
        return null
    }
    fun offerNote(content: String) = "You corrected something that your memory still has: \"${content.take(80)}\". " +
        "Edit it in Personal memory, or say \"remember that …\" with the right version. Nothing was changed."

    // ------------------------------------------------------------------ why it's useful
    private val CATEGORY_WHY = mapOf(
        "preference" to "Shapes how Abhi answers you.", "preferences" to "Shapes how Abhi answers you.",
        "goal" to "Keeps answers aimed at your goals.", "learning goals" to "Keeps answers aimed at your goals.", "career goals" to "Keeps answers aimed at your goals.",
        "weak_topic" to "Lets Abhi spend more time on topics you find hard.",
        "fact" to "Saves you repeating it.", "personal facts" to "Saves you repeating it.",
        "professional profile" to "Helps with job, interview and CV answers.",
        "technical skills" to "Lets Abhi match explanations to what you already know.",
        "active projects" to "Gives answers about your projects the right background.",
        "corrections" to "Stops Abhi repeating a mistake you corrected.",
    )
    /** One line for the memory list (the phone has no separate purpose field: how it was used, then what it is for). */
    fun whyUseful(purpose: String?, useCount: Int, category: String): String {
        if (!purpose.isNullOrBlank()) return "Why: " + purpose.trim()
        if (useCount > 0) return "Helped $useCount answer${if (useCount != 1) "s" else ""}."
        return CATEGORY_WHY[category.lowercase()] ?: "Not used in an answer yet."
    }
    fun whyUseful(m: MemoryItem) = whyUseful(null, m.useCount, m.category)
}
