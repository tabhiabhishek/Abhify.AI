package ai.abhify.android.chat

/**
 * 9.2 dev.8 (owner 2026-12-16): switching to a phone model by its name, by text or voice ("switch to qwen 1.5b",
 * "use the 0.5b model", "change to gemma"), checked against the models installed on this phone, like the desktop's
 * model_switch.match(). Before, such a message wasn't recognised ([ModelSwitchIntent.parseRoute] knows only provider and
 * mode words, and is kept identical to the desktop's reference cases), so it went to the model, which could pretend it
 * switched. Pure and unit-tested; the chat acts on the result in AppViewModel.
 */
object PhoneModelSwitch {
    data class Ask(val name: String, val rest: String)

    private const val LEAD = "(?:(?:hi|hii|hai|hey|hello|ok|okay)[\\s,!]+)?(?:[\\p{L}]{2,24}[\\s,!]+)?" +
        "(?:(?:can|could|would|will)\\s+you\\s+|please\\s+|pls\\s+|i\\s+(?:want|would\\s+like|need)\\s+to\\s+|let\\s+me\\s+|let's\\s+)?"
    private const val NAME = "(?<t>[a-z0-9][a-z0-9 .\\-]{0,40}?)"
    private const val TAIL = "(?:\\s+(?:model|llm))?(?:\\s+(?:please|now|instead))?(?:\\s*(?:and|then|,|:|-)\\s*(?<rest>.+))?\\s*[.!?]*$"
    private val OPTS = setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)
    private val RX = listOf(
        Regex("^\\W*$LEAD(?:switch|change|swap)\\s+(?:back\\s+)?(?:the\\s+model\\s+)?to\\s+(?:the\\s+|my\\s+)?$NAME$TAIL", OPTS),
        Regex("^\\W*$LEAD(?:use|try|load|select|pick)\\s+(?:the\\s+|my\\s+)?$NAME$TAIL", OPTS))
    /** A name only counts when it names a model family or a size ("switch to dark mode" stays an ordinary message). */
    private val MODEL_WORD = Regex("\\b(?:qwen[0-9.]*|gemma[0-9]*|phi[0-9-]*|llama[0-9.]*|mistral|e[24]b|[0-9]{1,2}(?:\\.[0-9])?b)\\b", RegexOption.IGNORE_CASE)

    /** The model name asked for, or null when the message isn't a request to switch to a named model. */
    fun parse(text: String?): Ask? {
        val t = (text ?: "").trim()
        if (t.isEmpty() || t.length > 300) return null
        for (rx in RX) {
            val m = rx.matchEntire(t) ?: continue
            val name = m.groups["t"]?.value.orEmpty().trim().trimEnd('.', '-')
            if (name.isEmpty() || name.split(Regex("\\s+")).size > 4 || !MODEL_WORD.containsMatchIn(name)) continue
            return Ask(name, m.groups["rest"]?.value.orEmpty().trim())
        }
        return null
    }

    /** Words of a model name: "Qwen2.5 1.5B Instruct" -> qwen2.5, qwen, 1.5b, instruct; "Phi-4-mini" -> phi, 4, mini, phi4. */
    fun tokens(s: String): Set<String> {
        val raw = s.lowercase().replace('_', ' ').split(Regex("[\\s\\-]+")).filter { it.isNotEmpty() }
        val out = LinkedHashSet<String>()
        raw.forEach { w ->
            out += w
            Regex("^([a-z]+)[0-9.]+$").find(w)?.let { out += it.groupValues[1] }          // qwen2.5 -> qwen
            if (Regex("^[0-9]+(?:\\.[0-9]+)?$").matches(w)) out += "${w}b"               // "1.5" -> "1.5b"
        }
        raw.zipWithNext().forEach { (a, b) -> if (Regex("^[a-z]+$").matches(a) && Regex("^[0-9]+$").matches(b)) out += a + b }   // phi 4 -> phi4
        return out
    }

    /** The installed models (id to name) whose name contains every word asked for. One = switch; several = ask which. */
    fun match(name: String, installed: List<Pair<String, String>>): List<String> {
        val all = tokens(name)
        val want = all.filter { it !in setOf("the", "model", "instruct", "it", "my") }
            .filter { w -> !(w.first().isDigit() && !w.endsWith("b") && "${w}b" in all) }     // "1.5" is asked as "1.5b"
        if (want.isEmpty()) return emptyList()
        // a size ("1.5b") must be exact; a name word may be the start of the model's ("qwen3" -> qwen3.5, "phi" -> phi4)
        fun has(have: Set<String>, w: String) = have.any { it == w || (w.first().isLetter() && !w.endsWith("b") && it.startsWith(w)) }
        return installed.filter { (id, n) -> val have = tokens(id) + tokens(n); want.all { has(have, it) } }.map { it.first }
    }

    /** 9.2 dev.9: what to say to switch to [name]: "Qwen2.5 1.5B Instruct" → "switch to qwen 1.5b" (and [parse]/[match] understand it). */
    fun phrase(name: String): String {
        val family = name.trim().split(' ').first().lowercase().replace(Regex("[0-9.\\-]+$"), "")
        val size = Regex("(?i)\\b([0-9]{1,2}(?:\\.[0-9])?b)\\b").find(name)?.groupValues?.get(1)?.lowercase()
        return "switch to " + if (size != null && family.isNotEmpty()) "$family $size" else name.lowercase()
    }
}
