package ai.abhify.android.memory

import ai.abhify.android.chat.MemoryItem

/**
 * Advanced personal memory (v3.8): possible contradictions, a review queue, provenance labels, context-aware ranking
 * and a dashboard. Everything here only SUGGESTS: nothing is merged, replaced or deleted without the user's choice.
 */
object MemoryReview {
    private const val DAY = 86_400_000L

    // ------------------------------------------------------------------ contradictions
    /** "Preferred framework: Flask" → key "preferred framework", value "flask". [against] = the "over X" part of "prefers A over B". */
    data class Slot(val key: String, val value: String, val against: String? = null)

    private fun norm(v: String) = v.lowercase().trim().trim('.', ',', ';', '!', '"', '\'', '।').removePrefix("a ").removePrefix("an ").removePrefix("the ").trim()
    private val LEAD = Regex("^(?:the user(?:'s)?|user(?:'s)?|i am|i'm|i|my|he|she|they)\\s+", RegexOption.IGNORE_CASE)
    private const val HI_TAIL = "(?:\\s+(?:hoon|hun|hu|hoo|hai|h|हूँ|हूं|हैं|है))?"
    private fun deva(v: String) = v.any { it in 'ऀ'..'ॿ' }
    private val PATTERNS: List<Pair<Regex, (MatchResult) -> Slot>> = listOf(
        Regex("^(preferred|favou?rite|main|primary|current|target|dream|native) ([a-z][a-z ]{1,30}?)\\s*(?:is|:|=|-)\\s*(.+)$", RegexOption.IGNORE_CASE) to
            { m -> Slot("${m.groupValues[1].lowercase().replace("favourite", "favorite")} ${m.groupValues[2].lowercase().trim()}", norm(m.groupValues[3])) },
        Regex("^(?:lives|live|living|is based|based) in (.+)$", RegexOption.IGNORE_CASE) to { m -> Slot("lives in", norm(m.groupValues[1])) },
        Regex("^(?:works|work|working) (?:at|for) (.+)$", RegexOption.IGNORE_CASE) to { m -> Slot("works at", norm(m.groupValues[1])) },
        Regex("^(?:is |am )?(?:works|work|working) as (.+)$", RegexOption.IGNORE_CASE) to { m -> Slot("works as", norm(m.groupValues[1])) },
        Regex("^name is (.+)$", RegexOption.IGNORE_CASE) to { m -> Slot("name", norm(m.groupValues[1])) },
        Regex("^uses (.+?) for (.+)$", RegexOption.IGNORE_CASE) to { m -> Slot("uses for ${norm(m.groupValues[2])}", norm(m.groupValues[1])) },
        // 9.6 dev.3: Hinglish and Hindi ("main Pune mein rehta hoon", "मैं पुणे में रहता हूँ", "mera naam Ravi hai", …); same as Windows/Web
        Regex("^(?:main|mai|mein|मैं)\\s+(.+?)\\s+(?:mein|me|mai|में)\\s+(?:rehta|rehti|rahta|rahti|रहता|रहती)$HI_TAIL$", RegexOption.IGNORE_CASE) to
            { m -> Slot("lives in", norm(m.groupValues[1])) },
        Regex("^(?:main|mai|mein|मैं)\\s+(.+?)\\s+(?:mein|me|mai|par|pe|में|पर)\\s+(?:kaam|kam|naukri|काम|नौकरी)\\s+(?:karta|karti|करता|करती)$HI_TAIL$", RegexOption.IGNORE_CASE) to
            { m -> Slot("works at", norm(m.groupValues[1])) },
        Regex("^(?:mera|meri|मेरा)\\s+(?:naam|नाम)\\s+(.+?)\\s+(?:hai|h|है)$", RegexOption.IGNORE_CASE) to { m -> Slot("name", norm(m.groupValues[1])) },
        Regex("^(?:mera|meri|मेरा|मेरी)\\s+(?:favourite|favorite|pasandida|pasandeeda|पसंदीदा)\\s+(\\S+)\\s+(.+?)\\s+(?:hai|h|है)$", RegexOption.IGNORE_CASE) to
            { m -> Slot("favorite ${m.groupValues[1].lowercase()}", norm(m.groupValues[2])) },
        Regex("^(?:prefers|prefer|likes|like) (.+?)(?: (?:over|to|rather than|instead of) (.+))?$", RegexOption.IGNORE_CASE) to
            { m -> Slot("prefers", norm(m.groupValues[1]), m.groupValues[2].takeIf { it.isNotBlank() }?.let(::norm)) },
    )

    fun slot(content: String): Slot? {
        val c = content.trim().trimEnd('.', '।').replace(LEAD, "").trim()
        for ((re, f) in PATTERNS) re.matchEntire(c)?.let { return f(it) }
        return null
    }

    /**
     * Two memories that may contradict each other: the same slot with different values ("lives in Pune" / "lives in
     * Bengaluru"). Bare preferences only count when they are opposite ("A over B" vs "B over A") or the values are
     * [related] alternatives (e.g. Flask and FastAPI in the skill taxonomy) — "prefers dark mode" never conflicts with "prefers PyTorch".
     */
    fun contradicts(a: String, b: String, related: (String, String) -> Boolean = { _, _ -> false }): Boolean {
        val x = slot(a) ?: return false; val y = slot(b) ?: return false
        if (x.key != y.key || x.value == y.value || MemoryKit.similar(x.value, y.value)) return false
        if (deva(x.value) != deva(y.value)) return false              // "Pune" vs "पुणे": can't tell without transliteration, never flagged
        if (x.key != "prefers") return true
        return x.value == y.against || y.value == x.against || related(x.value, y.value)
    }
    fun conflictWith(content: String, items: List<MemoryItem>, related: (String, String) -> Boolean = { _, _ -> false }): MemoryItem? =
        items.firstOrNull { contradicts(content, it.content, related) }

    /** Skills that are alternatives in the skill taxonomy (e.g. Flask and FastAPI): the same rule the Memory screen uses. */
    val skillRelated: (String, String) -> Boolean = { a, b -> ai.abhify.android.career.SkillTaxonomy.current?.let { t ->
        val x = t.normalize(a); val y = t.normalize(b); x != null && y != null && t.related(x, y) } ?: false }

    /**
     * 9.6 dev.1 (B4): "remember that …" in chat gets the Memory screen's checks. Returns why it is NOT saved (shown under
     * the answer), or null to save it. Sensitive content, a near-duplicate or a possible contradiction is never saved
     * silently: the user decides in Personal memory, where keep-both / replace is offered.
     */
    fun chatRememberBlock(content: String, items: List<MemoryItem>, related: (String, String) -> Boolean = skillRelated): String? {
        val sens = MemoryKit.sensitive(content)
        if (sens.isNotEmpty()) return "Not saved to memory: it looks like a ${sens.joinToString()}. Add it in Personal memory if you really want to."
        MemoryKit.duplicateOf(content, items)?.let { return "Already in memory: \"${it.content.take(80)}\". Nothing new was saved." }
        conflictWith(content, items, related)?.let { return "Not saved to memory: it may contradict \"${it.content.take(80)}\". Open Personal memory to keep both or replace it." }
        return null
    }

    // ------------------------------------------------------------------ 7.3.3 weekly review: "What Abhi learned about me"
    /** The weekly card's content. [due] only when 7 days have passed since it was last closed AND there is something to show. */
    data class Weekly(val due: Boolean, val learned: List<MemoryItem>, val expiring: Int, val expired: Int, val stale: Int, val needsReview: Int)

    fun weekly(items: List<MemoryItem>, lastClosedAt: Long, reviewCount: Int, now: Long = System.currentTimeMillis(), staleDays: Int = 90): Weekly {
        val since = maxOf(lastClosedAt, now - 7 * DAY)
        val learned = items.filter { it.createdAt >= since }.sortedByDescending { it.createdAt }
        val expiring = items.count { e -> e.expiresAt?.let { it in now..(now + 14 * DAY) } == true }
        val expired = items.count { it.expired(now) }
        val stale = items.count { (it.lastUsedAt ?: it.updatedAt) < now - staleDays * DAY && !it.expired(now) }
        val something = learned.isNotEmpty() || expiring > 0 || expired > 0 || reviewCount > 0
        return Weekly(now - lastClosedAt >= 7 * DAY && something, learned, expiring, expired, stale, reviewCount)
    }

    // ------------------------------------------------------------------ review queue
    enum class Kind(val label: String) {
        CONFLICT("Possible contradiction"), DUPLICATE("Duplicates"), COMBINE("Could be combined"), EXPIRED("Expired"), EXPIRING("Expires soon"), STALE("Not used for a long time"),
        UNUSED("Never used")                                            // 9.6 dev.3: only when the user turned the review on
    }
    data class Item(val kind: Kind, val memories: List<MemoryItem>, val reason: String) { val key get() = pairKey(kind, memories) }

    /** Stable key for a decision about these memories ("keep both" is remembered and not suggested again). */
    fun pairKey(kind: Kind, ms: List<MemoryItem>) = kind.name + ":" + ms.map { it.uid }.sorted().joinToString("|")

    /**
     * What needs the user's attention. Stale = low importance, not given to the AI, edited or reviewed for [staleDays];
     * Expiring = within [soonDays]. Combine = same category and 40–70% shared words (below the duplicate threshold).
     */
    fun review(items: List<MemoryItem>, now: Long = System.currentTimeMillis(), dismissed: Set<String> = emptySet(),
               related: (String, String) -> Boolean = { _, _ -> false }, staleDays: Int = 180, soonDays: Int = 14, unusedDays: Int = 0): List<Item> {
        val out = mutableListOf<Item>()
        val sorted = items.sortedByDescending { it.updatedAt }
        for (i in sorted.indices) for (j in i + 1 until sorted.size) {
            val a = sorted[i]; val b = sorted[j]
            when {
                contradicts(a.content, b.content, related) -> out += Item(Kind.CONFLICT, listOf(a, b), "Same topic (${slot(a.content)!!.key}), different answers.")
                MemoryKit.similar(a.content, b.content) -> out += Item(Kind.DUPLICATE, listOf(a, b), "Almost the same text.")
                a.category == b.category && overlap(a.content, b.content) in 0.4..0.7 -> out += Item(Kind.COMBINE, listOf(a, b), "Same category and many shared words.")
            }
        }
        for (m in sorted) {
            val touched = maxOf(m.updatedAt, m.lastUsedAt ?: 0, m.reviewedAt ?: 0)
            when {
                m.expired(now) -> out += Item(Kind.EXPIRED, listOf(m), "Expired; it is no longer used in answers.")
                m.expiresAt != null && m.expiresAt - now < soonDays * DAY -> out += Item(Kind.EXPIRING, listOf(m), "Expires within $soonDays days.")
                m.importance <= 1 && now - touched > staleDays * DAY -> out += Item(Kind.STALE, listOf(m), "Low importance and not used for $staleDays+ days.")
                // 9.6 dev.3: a suggestion only ("Keep" marks it reviewed and it isn't suggested again)
                unusedDays > 0 && m.useCount == 0 && m.lastUsedAt == null && m.reviewedAt == null && m.createdAt < now - unusedDays * DAY ->
                    out += Item(Kind.UNUSED, listOf(m), "Never used in an answer in $unusedDays+ days. Keep it, or delete it if it no longer helps.")
            }
        }
        return out.filter { it.key !in dismissed }.sortedBy { it.kind.ordinal }
    }
    private fun overlap(a: String, b: String): Double {
        val ta = MemoryKit.terms(a); val tb = MemoryKit.terms(b)
        return if (ta.isEmpty() || tb.isEmpty()) 0.0 else ta.intersect(tb).size.toDouble() / ta.union(tb).size
    }

    // ------------------------------------------------------------------ provenance
    /** How a memory was created, from what was recorded. Unknown stays unknown (never guessed). */
    fun provenance(source: String?, chatTitle: (Long) -> String? = { null }, docName: (Long) -> String? = { null }): String = when {
        source == null -> "Source not recorded (added before v3.4)"
        source == "manual" -> "Added by you"
        source == "chat" -> "\"Remember that…\" in a chat (which chat was not recorded)"
        source.startsWith("remember:") -> "\"Remember that…\" in " + (source.substringAfter(':').toLongOrNull()?.let(chatTitle)?.let { "the chat \"$it\"" } ?: "a chat that no longer exists")
        source.startsWith("chat:") -> "Suggested from " + (source.substringAfter(':').toLongOrNull()?.let(chatTitle)?.let { "the chat \"$it\"" } ?: "a chat that no longer exists") + ", approved by you"
        source.startsWith("doc:") -> "Suggested from " + (source.substringAfter(':').toLongOrNull()?.let(docName)?.let { "the document \"$it\"" } ?: "a document that was deleted") + ", approved by you"
        source == "restore" -> "Restored from a backup"
        else -> "Source: $source"
    }
    fun chatIdOf(source: String?): Long? = source?.takeIf { it.startsWith("chat:") || it.startsWith("remember:") }?.substringAfter(':')?.toLongOrNull()

    // ------------------------------------------------------------------ dashboard
    data class Dashboard(val total: Int, val byCategory: List<Pair<String, Int>>, val expiringSoon: Int, val expired: Int, val duplicates: Int, val conflicts: Int,
                         val recentlyUpdated: List<MemoryItem>, val neverUsed: Int)
    fun dashboard(items: List<MemoryItem>, reviews: List<Item>, now: Long = System.currentTimeMillis()) = Dashboard(
        items.size, items.groupingBy { it.category }.eachCount().entries.sortedByDescending { it.value }.map { it.key to it.value },
        reviews.count { it.kind == Kind.EXPIRING }, items.count { it.expired(now) }, reviews.count { it.kind == Kind.DUPLICATE }, reviews.count { it.kind == Kind.CONFLICT },
        items.sortedByDescending { it.updatedAt }.take(3), items.count { it.useCount == 0 })
}
