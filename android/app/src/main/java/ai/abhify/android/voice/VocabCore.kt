package ai.abhify.android.voice

/**
 * 10.3 P1: Personal Vocabulary, the shared rules (port of backend/vocab_core.py; backend/tests/data/vocab_cases.json pins
 * Python, JS and Kotlin). An entry is a word or phrase the speech recognizer often gets wrong, with what it "sounds like" and a
 * language. The list stays on this phone (never synced, never sent anywhere).
 *
 * Used in two honest ways, and the app says which one happened: as a HINT to recognizers that accept one (Android 13+
 * biasing strings: [hintTerms]) and as a CORRECTION after recognition ([correct]). Only whole words that equal a "sounds like"
 * phrase of exactly one entry are replaced; a phrase claimed by two entries is left alone and reported as skipped; a term
 * written in other capitals is re-capitalised. Every change is listed with the text as heard, so nothing changes silently.
 */
object VocabCore {
    const val MAX_ENTRIES = 200
    const val MAX_TEXT = 60
    const val MAX_SOUNDS = 5
    const val MAX_WORDS = 6
    val LANGS = listOf("en", "hi", "hinglish")
    const val HINT_LIMIT = 30

    data class Entry(val term: String, val soundsLike: List<String>, val lang: String) {
        fun toMap(): Map<String, Any?> = mapOf("term" to term, "sounds_like" to soundsLike, "lang" to lang)
    }
    data class Change(val from: String, val to: String, val kind: String)
    data class Skip(val from: String, val options: List<String>)
    data class Result(val text: String, val heard: String, val changes: List<Change>, val skipped: List<Skip>) {
        val changed get() = changes.isNotEmpty()
    }

    /** A "sounds like" phrase made only of these would change ordinary sentences: refused when the entry is saved. */
    val COMMON: Set<String> = """
a an the and or but if so to of in on at by for with from up down out over into is am are was were be been being do does
did have has had i me my mine you your he she it its we us our they them their this that these those what which who whom
whose when where why how not no yes ok okay please thanks thank hi hello hey open close show find search play stop start
go get make take call send note notes task tasks one two three four five six seven eight nine ten all any some more most
very just only also then there here now today tomorrow yesterday time new old good bad
hai hain tha thi the ho hoga kya kyun kaise kab kahan kaun ka ki ke ko se me mein main mera meri mere tum aap hum yeh ye
woh wo vo aur ya par pe na nahi nahin haan ji abhi bas kuch sab ek do teen karo kar kare raha rahi
है हैं था थी का की के को से में मैं मेरा मेरी तुम आप हम यह वह और या पर नहीं हाँ जी अभी कुछ सब एक दो
""".split(Regex("\\s+")).filter { it.isNotEmpty() }.toSet()

    private fun squash(s: Any?): String = (s?.toString() ?: "").split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

    /** Letters, marks (Devanagari vowel signs) and digits make words; everything else separates them (Unicode L*, M*, N*). */
    fun wordChar(cp: Int): Boolean = when (Character.getType(cp)) {
        Character.UPPERCASE_LETTER.toInt(), Character.LOWERCASE_LETTER.toInt(), Character.TITLECASE_LETTER.toInt(), Character.MODIFIER_LETTER.toInt(),
        Character.OTHER_LETTER.toInt(), Character.NON_SPACING_MARK.toInt(), Character.ENCLOSING_MARK.toInt(), Character.COMBINING_SPACING_MARK.toInt(),
        Character.DECIMAL_DIGIT_NUMBER.toInt(), Character.LETTER_NUMBER.toInt(), Character.OTHER_NUMBER.toInt() -> true
        else -> false
    }

    /** The text as alternating runs: (run, isWord). */
    fun segments(text: String?): List<Pair<String, Boolean>> {
        val out = ArrayList<Pair<String, Boolean>>()
        val s = text ?: ""
        var i = 0
        while (i < s.length) {
            val cp = s.codePointAt(i); val n = Character.charCount(cp); val ch = s.substring(i, i + n); val w = wordChar(cp)
            if (out.isNotEmpty() && out.last().second == w) out[out.lastIndex] = (out.last().first + ch) to w else out += ch to w
            i += n
        }
        return out
    }

    fun words(text: String?): List<String> = segments(text).filter { it.second }.map { it.first.lowercase() }

    private fun isSpace(s: String) = s.isNotEmpty() && s.all { it.isWhitespace() || Character.isSpaceChar(it) }

    /** A cleaned entry, or null and a short reason the user can act on. [soundsLike]: a list or one comma-separated string. */
    fun validate(term: Any?, soundsLike: Any?, lang: Any?): Pair<Entry?, String?> {
        val t = squash(term).take(MAX_TEXT)
        if (words(t).isEmpty()) return null to "Type the word or phrase as it should be written."
        val raw: List<Any?> = when (soundsLike) {
            null -> emptyList()
            is String -> if (soundsLike.isEmpty()) emptyList() else soundsLike.split(",")
            is List<*> -> soundsLike
            else -> emptyList()
        }
        val sounds = ArrayList<String>()
        val termWords = words(t)
        for (x in raw) {
            val s = squash(x).take(MAX_TEXT)
            val w = words(s)
            if (w.isEmpty()) continue
            if (w.size > MAX_WORDS) return null to "\"$s\" is too long: use at most $MAX_WORDS words."
            if (w == termWords) continue
            if (w.all { it in COMMON }) return null to "\"$s\" is a common word, so correcting it could change what you meant."
            if (w.joinToString(" ") !in sounds.map { words(it).joinToString(" ") }) sounds += s
        }
        val l = (lang as? String)?.takeIf { it in LANGS } ?: "en"
        return Entry(t, sounds.take(MAX_SOUNDS), l) to null
    }

    fun validate(e: Entry): Pair<Entry?, String?> = validate(e.term, e.soundsLike, e.lang)
    fun validate(m: Map<String, Any?>): Pair<Entry?, String?> = validate(m["term"], m["sounds_like"], m["lang"])

    /** Valid entries only, one per term (the first wins), at most [MAX_ENTRIES]. Accepts [Entry] or maps. */
    fun cleanList(entries: List<Any?>?): List<Entry> {
        val out = ArrayList<Entry>(); val seen = HashSet<String>()
        for (e in entries.orEmpty()) {
            @Suppress("UNCHECKED_CAST")
            val c = when (e) { is Entry -> validate(e).first; is Map<*, *> -> validate(e as Map<String, Any?>).first; else -> continue }
            if (c != null) {
                val key = words(c.term).joinToString(" ")
                if (seen.add(key)) out += c
            }
            if (out.size >= MAX_ENTRIES) break
        }
        return out
    }

    /** The terms to give a recognizer as a hint, in the user's order. */
    fun hintTerms(entries: List<Any?>?, limit: Int = HINT_LIMIT): List<String> = cleanList(entries).map { it.term }.take(limit)

    /** Corrects [text] after recognition (see the object doc). Phrases match whole words separated only by spaces; longest first. */
    fun correct(text: String?, entries: List<Any?>?): Result {
        val heard = text ?: ""
        val es = cleanList(entries)
        if (es.isEmpty() || heard.isBlank()) return Result(heard, heard, emptyList(), emptyList())
        val sounds = LinkedHashMap<List<String>, LinkedHashSet<String>>()
        val terms = LinkedHashMap<List<String>, String>()
        for (e in es) {
            terms.getOrPut(words(e.term)) { e.term }
            for (s in e.soundsLike) sounds.getOrPut(words(s)) { LinkedHashSet() }.add(e.term)
        }
        val longest = (sounds.keys.map { it.size } + terms.keys.map { it.size } + 1).max()
        val segs = segments(heard)
        val widx = segs.indices.filter { segs[it].second }
        val out = StringBuilder(); val changes = ArrayList<Change>(); val skipped = ArrayList<Skip>()
        var pos = 0
        var i = 0
        while (i < widx.size) {
            var hit: Pair<Int, List<String>>? = null
            for (n in minOf(longest, widx.size - i) downTo 1) {
                val span = widx.subList(i, i + n)
                val gapOk = (0 until span.size - 1).all { k -> (span[k] + 1 until span[k + 1]).all { isSpace(segs[it].first) } }
                if (!gapOk) continue
                val key = span.map { segs[it].first.lowercase() }
                if (key in sounds || key in terms) { hit = n to key; break }
            }
            if (hit == null) { i += 1; continue }
            val (n, key) = hit
            val span = widx.subList(i, i + n)
            val said = (span.first()..span.last()).joinToString("") { segs[it].first }
            val options = LinkedHashSet(sounds[key].orEmpty())
            terms[key]?.let { options += it }
            if (options.size > 1) skipped += Skip(said, options.sortedBy { it.lowercase() })
            else {
                val to = options.first()
                if (said != to) {
                    for (k in pos until span.first()) out.append(segs[k].first)
                    out.append(to)
                    pos = span.last() + 1
                    changes += Change(said, to, if (key in terms) "case" else "sounds_like")
                }
            }
            i += n
        }
        for (k in pos until segs.size) out.append(segs[k].first)
        return Result(out.toString(), heard, changes, skipped)
    }

    /** One line for the screen: what was changed after recognition, or what was left alone. Null when nothing happened. */
    fun explain(r: Result): String? {
        val parts = r.changes.map { "\"${it.from}\" → \"${it.to}\"" }
        val skips = r.skipped.map { "\"${it.from}\" (could be ${it.options.joinToString(" or ")})" }
        if (parts.isEmpty() && skips.isEmpty()) return null
        var line = if (parts.isNotEmpty()) "Corrected after recognition with your vocabulary: " + parts.joinToString(", ") + "." else ""
        if (skips.isNotEmpty()) line += (if (line.isNotEmpty()) " " else "") + "Left as heard: " + skips.joinToString(", ") + "."
        return line
    }

    /**
     * 10.3 P3: when the top result left an ambiguous phrase as heard and exactly one of its candidate terms appears in another
     * recognizer alternative, that term is used (shown as a change, like every correction). Otherwise [r] unchanged.
     */
    fun preferAlternative(r: Result, alternatives: List<String>): Result {
        if (r.skipped.isEmpty() || alternatives.isEmpty()) return r
        var text = r.text; val changes = ArrayList(r.changes); val skipped = ArrayList<Skip>()
        for (s in r.skipped) {
            val found = s.options.filter { o -> alternatives.any { alt -> containsWords(alt, o) } }
            val idx = Regex("(?<![\\p{L}\\p{M}\\p{N}])" + Regex.escape(s.from) + "(?![\\p{L}\\p{M}\\p{N}])").find(text)
            if (found.size == 1 && idx != null) {
                text = text.substring(0, idx.range.first) + found[0] + text.substring(idx.range.last + 1)
                changes += Change(s.from, found[0], "alternative")
            } else skipped += s
        }
        return Result(text, r.heard, changes, skipped)
    }

    private fun containsWords(text: String, term: String): Boolean {
        val w = words(text); val t = words(term)
        if (t.isEmpty() || t.size > w.size) return false
        return (0..w.size - t.size).any { w.subList(it, it + t.size) == t }
    }
}
