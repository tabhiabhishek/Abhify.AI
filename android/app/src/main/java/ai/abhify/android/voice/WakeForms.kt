package ai.abhify.android.voice

/**
 * 8.11 wake names the Vosk model doesn't know: the small English model has a fixed vocabulary without "abhi" or "abhify",
 * so a grammar with the name as written can never match it. Each unknown word is replaced by known spellings that sound the
 * same ("abhi" → "abby", "abhify" → "abby fi"), a few at once because real voices vary. Same rule as the Windows app
 * (backend/wake_vosk.py: _variants, alikes, spoken_forms), checked against backend/tests/data/wakeforms_cases.json. Pure.
 */
object WakeForms {
    private val ASPIRATED = listOf("bh" to "bb", "bh" to "b", "dh" to "d", "th" to "t", "kh" to "k", "gh" to "g", "ph" to "f", "jh" to "j",
        "chh" to "ch", "aa" to "a", "ee" to "i", "oo" to "u")
    private val ENDINGS = listOf("i" to listOf("y", "ie", "ee", "i"), "y" to listOf("i", "ie", "ai", "y"), "a" to listOf("ah", "a"), "u" to listOf("oo", "u"))

    fun norm(s: String): String = s.lowercase().replace(Regex("[^a-z' ]+"), " ").trim()

    fun variants(word: String): List<String> {
        val out = mutableListOf(word)
        for ((src, dst) in ASPIRATED) out += out.filter { src in it }.map { it.replace(src, dst) }
        val ordered = mutableListOf<String>()
        for (v in out) {
            for ((end, alts) in ENDINGS) if (v.endsWith(end)) ordered += alts.map { v.dropLast(end.length) + it }
            ordered += v
        }
        return ordered.distinct()
    }

    fun alikes(word: String, known: (String) -> Boolean, limit: Int = 3): List<String> {
        val singles = variants(word).filter(known).take(limit)
        if (singles.isNotEmpty()) return singles
        for (k in word.length - 2 downTo 2) {
            val a = variants(word.substring(0, k)).filter(known).take(2)
            val b = if (a.isNotEmpty()) variants(word.substring(k)).filter(known).take(3) else emptyList()
            if (a.isNotEmpty() && b.isNotEmpty()) return a.flatMap { x -> b.map { y -> "$x $y" } }.take(limit)
        }
        return emptyList()
    }

    /** Up to [limit] spellings the recogniser listens for; empty when a word has no known sound-alike. */
    fun forms(phrase: String, known: (String) -> Boolean, limit: Int = 4): List<String> {
        val n = norm(phrase)
        if (n.isEmpty()) return emptyList()
        var forms = listOf("")
        for (w in n.split(Regex("\\s+"))) {
            val opts = if (known(w)) listOf(w) else alikes(w, known)
            forms = forms.flatMap { f -> opts.map { o -> "$f $o".trim() } }.take(limit)
        }
        return if (forms == listOf("")) emptyList() else forms
    }
}
