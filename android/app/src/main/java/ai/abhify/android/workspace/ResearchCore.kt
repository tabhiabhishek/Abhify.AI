package ai.abhify.android.workspace

import ai.abhify.android.hub.HubCore

/**
 * 7.7 Knowledge & Research rules on this phone: the same rules as backend/research_core.py and frontend/research-core.js
 * (shared cases in backend/tests/data/research_cases.json). Pure. Research notebooks pin sources from your own material;
 * the brief is drafted by the on-device model from the pinned sources only and every claim must cite [S#].
 */
object ResearchCore {
    val KINDS = listOf("document", "memory", "lesson", "story", "conversation", "project", "note", "transcript", "video_scene", "image_text")   // 9.9 dev.4
    val KIND_TEXT = mapOf("document" to "document", "memory" to "memory", "lesson" to "lesson", "story" to "STAR story",
        "conversation" to "chat", "project" to "project", "note" to "note",
        "transcript" to "transcript", "video_scene" to "video scene", "image_text" to "image text")
    const val MAX_PINS = 30; const val MAX_EXCERPT = 1200; const val MAX_NOTES = 10000; const val MAX_NOTEBOOKS = 100; const val CLAIM_WORDS = 4
    private val CITE = Regex("\\[S(\\d{1,3}(?:\\s*,\\s*S?\\d{1,3})*)\\]")
    private val SPLIT = Regex("(?<=[.!?])\\s+|\\n+")
    private val DIGITS = Regex("\\d+")
    private fun squash(s: Any?): String = (s as? String ?: "").split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

    fun validatePin(p: Map<String, Any?>): Map<String, Any?> {
        val kind = p["kind"] as? String ?: ""
        require(kind in KINDS) { "Unknown source type." }
        val ref = squash(p["ref"]).take(200)
        require(ref.isNotEmpty()) { "A source needs a reference." }
        val day = (p["day"] as? Number)?.toLong()
        return linkedMapOf("kind" to kind, "ref" to ref, "title" to squash(p["title"]).take(160).ifEmpty { KIND_TEXT.getValue(kind) },
            "excerpt" to (p["excerpt"] as? String ?: "").trim().take(MAX_EXCERPT), "day" to day)
    }

    fun addPin(pins: List<Map<String, Any?>>, pin: Map<String, Any?>): Map<String, Any?> {
        val p = validatePin(pin)
        if (pins.any { it["kind"] == p["kind"] && it["ref"] == p["ref"] }) return mapOf("pins" to pins.toList(), "added" to false)
        require(pins.size < MAX_PINS) { "A notebook holds up to $MAX_PINS sources." }
        return mapOf("pins" to pins + listOf(p), "added" to true)
    }

    @Suppress("UNCHECKED_CAST")
    fun validateNotebook(nb: Map<String, Any?>): Map<String, Any?> {
        val title = squash(nb["title"])
        require(title.isNotEmpty()) { "Give the notebook a title." }
        val pins = (nb["pins"] as? List<Map<String, Any?>>).orEmpty()
        require(pins.size <= MAX_PINS) { "A notebook holds up to $MAX_PINS sources." }
        return nb + mapOf("title" to title.take(120), "question" to (nb["question"] as? String ?: "").trim().take(500),
            "notes" to (nb["notes"] as? String ?: "").take(MAX_NOTES), "pins" to pins.map(::validatePin))
    }

    fun freshness(day: Long?, today: Long): String {
        if (day == null) return "date unknown"
        val n = today - day
        return when {
            n <= 0 -> "today"
            n == 1L -> "yesterday"
            n < 14 -> "$n days ago"
            n < 60 -> "${n / 7} weeks ago"
            n < 365 -> "${n / 30} months ago"
            else -> "over a year ago"
        }
    }

    fun prompt(question: String?, pins: List<Map<String, Any?>>, notes: String? = ""): String {
        val lines = mutableListOf("Answer the question using ONLY the numbered sources below. After every sentence that uses a source, cite it " +
            "with its number in square brackets, like [S1] or [S1, S2]. If the sources don't answer the question, say so " +
            "plainly. Do not use outside knowledge. Keep it under 250 words.", "", "Question: ${squash(question)}", "", "Sources:")
        pins.forEachIndexed { i, p -> lines += "[S${i + 1}] (${KIND_TEXT[p["kind"]] ?: p["kind"]}) ${p["title"]}: ${squash(p["excerpt"])}" }
        if (squash(notes).isNotEmpty()) lines += listOf("", "My notes (not a source, don't cite):", notes!!.trim().take(2000))
        return lines.joinToString("\n")
    }

    fun sentences(text: String?): List<String> = (text ?: "").split(SPLIT).map { it.trim() }.filter { it.isNotEmpty() }

    fun check(text: String?, nSources: Int): Map<String, Any?> {
        val cited = sortedSetOf<Int>(); val invalid = sortedSetOf<Int>(); val uncited = mutableListOf<Int>(); var claims = 0
        sentences(text).forEachIndexed { i, s ->
            val nums = CITE.findAll(s).flatMap { m -> DIGITS.findAll(m.groupValues[1]).map { it.value.toInt() } }.toList()
            val words = CITE.replace(s, " ").split(Regex("\\s+")).count { it.isNotEmpty() }
            for (n in nums) (if (n in 1..nSources) cited else invalid).add(n)
            if (words >= CLAIM_WORDS) { claims++; if (nums.none { it in 1..nSources }) uncited += i }
        }
        return mapOf("cited" to cited.toList(), "invalid" to invalid.toList(), "uncited" to uncited, "claims" to claims,
            "coverage" to if (claims > 0) HubCore.pct(claims - uncited.size, claims) else 100,
            "unused" to (1..nSources).filter { it !in cited }, "ok" to (invalid.isEmpty() && uncited.isEmpty() && claims > 0))
    }
}
