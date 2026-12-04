package ai.abhify.android.intel

/**
 * 8.9 app guide: Abhi answers questions about the app from assets/app-guide.md (a copy of frontend/app-guide.md; a test
 * keeps them identical). A question about the app gets the 1-2 best-matching sections added to the prompt. Same rule as
 * backend/app_guide.py and frontend/app-guide.js (backend/tests/data/guide_cases.json).
 */
object AppGuide {
    data class Section(val title: String, val keys: List<String>, val text: String)
    const val MAX_SECTIONS = 2
    const val MAX_CHARS = 1800
    val INTENT = listOf("abhify", "what can you do", "this app", "the app", "app me", "app mein", "in the app", "setting", "settings", "feature",
        "how do i", "how to", "how can i", "where is", "where do i", "where can i", "turn on", "turn off", "enable", "disable", "kaise", "kahan",
        "kahaan", "kaha", "chalu")
    private val WORD = Regex("[a-z0-9]+")
    private fun norm(s: String?) = WORD.findAll((s ?: "").lowercase()).joinToString(" ") { it.value }

    fun parse(md: String): List<Section> {
        val out = ArrayList<Section>(); var title: String? = null; var keys = emptyList<String>(); val text = StringBuilder()
        fun flush() { title?.let { out += Section(it, keys, text.toString().trim()) } }
        for (line in md.lines()) {
            when {
                line.startsWith("## ") -> { flush(); title = line.substring(3).trim(); keys = emptyList(); text.clear() }
                title != null && line.startsWith("keys:") -> keys = line.substring(5).split(',').map { it.trim().lowercase() }.filter { it.isNotEmpty() }
                title != null && line.isNotBlank() -> { if (text.isNotEmpty()) text.append(' '); text.append(line.trim()) }
            }
        }
        flush(); return out
    }

    private fun has(q: String, words: Set<String>, phrase: String) = if (' ' in phrase) " $q ".contains(" $phrase ") else phrase in words

    fun match(question: String?, sections: List<Section>): List<Section> {
        val q = norm(question); val words = q.split(' ').filter { it.isNotEmpty() }.toSet()
        val intent = INTENT.any { has(q, words, it) }
        return sections.mapIndexedNotNull { i, s -> val score = s.keys.count { has(q, words, norm(it)) }
            if (score >= (if (intent) 1 else 2)) Triple(score, i, s) else null }
            .sortedWith(compareBy<Triple<Int, Int, Section>>({ -it.first }, { it.second })).take(MAX_SECTIONS).map { it.third }
    }

    fun block(question: String?, sections: List<Section>, state: String = ""): String {
        val hits = match(question, sections)
        if (hits.isEmpty()) return ""
        val body = hits.joinToString("\n") { "## ${it.title}\n${it.text}" }
        val text = ("\n\nAbout this app (the Abhify.AI guide; use it for questions about the app and point to where things are):\n$body").take(MAX_CHARS)
        return text + (if (state.isNotEmpty()) "\nCurrent settings on this device: $state" else "")
    }
}
