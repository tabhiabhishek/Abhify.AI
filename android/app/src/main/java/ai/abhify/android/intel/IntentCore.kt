package ai.abhify.android.intel

/**
 * 10.0 dev.1: the command center's intent rules (port of backend/intent_core.py; backend/tests/data/intent_cases.json pins
 * Python, JS and Kotlin). [classify] returns a map like the Python dict ("intent" plus its fields) or null. Fixed rules only;
 * nothing is sent anywhere. Questions are never commands. Open and search only read; the rest are proposals.
 */
object IntentCore {
    const val MAX_LEN = 200
    const val PLAN_DAYS = 30

    data class Destination(val id: String, val label: String, val words: List<String>)

    private val PUNCT = Regex("[\\s.!?,;:]+$")
    private val POLITE = Regex("^(?:(?:hey |hi |ok |okay )?abhi[, ]+)?(?:please |pls |kindly )?(?:can you |could you |would you |will you )?(?:please )?")
    private val QUESTION = Regex("^(?:how|what|why|when|which|who|is|are|does|do|did|should|can i|could i|where (?:is|are|can|do))\\b")
    private val OPEN = Regex("^(?:open|show(?: me)?|go to|goto|take me to|launch|switch to|bring up)\\s+(?:my |the |me )?(.+?)(?:\\s+(?:page|screen|tab|section))?$")
    private val OPEN_HI = Regex("^(?:mera |meri |mere )?(.+?)\\s+(?:kholo|khol do|dikhao|dikha do|par jao|pe jao)$")
    private val SEARCH = Regex("^(?:find|search(?: for)?|look for|look up)\\s+(.+)$")
    private val WHERE = Regex("^where did i (?:note|save|write|put|keep)\\s+(.+)$")
    private val SCOPE = Regex("^(?:(?:my |the )?(documents?|files?|pdfs?|notes?)\\s+(?:about|on|for|with|mentioning)\\s+)(.+)$")
    private val TASK = Regex("^(?:start|run|create|make|begin)\\s+(?:an? )?(?:new )?(?:ai )?task(?:\\s+(?:to|that|for)\\s+|\\s*:\\s*)(.+)$")
    private val PROJECT = Regex("^(?:create|start|make|new|add)\\s+(?:a |an )?(?:new )?project(?:\\s+(?:called|named|for|:))?\\s+(.+)$")
    private val PLAN = Regex("^(?:create|make|build|give me|prepare)\\s+(?:me )?(?:a |an )?(?:new )?(?:learning|study)\\s+plan\\s+(?:for|on|about|to learn)\\s+(.+)$")
    private val SPAN = Regex("^(.+?)\\s+(?:for|over|in)\\s+(?:the\\s+)?(?:next\\s+)?(a|one|two|three|four|six|\\d{1,3})?\\s*(day|days|week|weeks|month|months)$")
    private val NUM = mapOf("a" to 1, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "six" to 6)
    private val UNIT = mapOf("day" to 1, "days" to 1, "week" to 7, "weeks" to 7, "month" to 30, "months" to 30)

    private fun ws(s: String) = s.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
    private fun norm(text: String): String = POLITE.replaceFirst(PUNCT.replace(ws(text.lowercase().replace('’', '\'')), ""), "").trim()

    private fun target(words: String, destinations: List<Destination>): String? {
        val w = Regex("^(?:my|the|me)\\s+").replaceFirst(words.trim(), "")
        var best: String? = null; var size = 0
        for (d in destinations) for (n in listOf(d.id.replace('_', ' '), d.label.lowercase()) + d.words.map { it.lowercase() })
            if (n.isNotEmpty() && n == w && n.length > size) { best = d.id; size = n.length }
        return best
    }

    private fun clean(s: String) = ws(s.trim().trim('"', '\''))

    /** The user's own capitals for a part of the message (see intent_core.raw_case). */
    fun rawCase(raw: String, lowered: String): String {
        val i = raw.lowercase().lastIndexOf(lowered)
        return if (i >= 0) raw.substring(i, i + lowered.length) else lowered
    }

    fun classify(text: String?, destinations: List<Destination>): Map<String, Any>? {
        val raw = text ?: ""
        if (raw.isBlank() || raw.length > MAX_LEN || '\n' in raw.trim()) return null
        val t = norm(raw)
        if (t.isEmpty() || QUESTION.containsMatchIn(t)) return null                     // anchored at the start: a question
        (OPEN.matchEntire(t) ?: OPEN_HI.matchEntire(t))?.let { m -> target(m.groupValues[1], destinations)?.let { return mapOf("intent" to "open", "target" to it) } }
        WHERE.matchEntire(t)?.let { return mapOf("intent" to "search", "query" to clean(rawCase(raw, it.groupValues[1])), "scope" to "notes") }
        SEARCH.matchEntire(t)?.let { m ->
            var q = m.groupValues[1]; var scope = "all"
            SCOPE.matchEntire(q)?.let { s -> q = s.groupValues[2]; scope = if (s.groupValues[1].startsWith("note")) "notes" else "documents" }
            q = clean(rawCase(raw, q))
            return if (q.isNotEmpty()) mapOf("intent" to "search", "query" to q, "scope" to scope) else null
        }
        TASK.matchEntire(t)?.let { m -> if (clean(m.groupValues[1]).isNotEmpty()) return mapOf("intent" to "task", "request" to clean(rawCase(raw, m.groupValues[1]))) }
        PROJECT.matchEntire(t)?.let { m -> if (clean(m.groupValues[1]).isNotEmpty()) return mapOf("intent" to "project", "name" to clean(rawCase(raw, m.groupValues[1]))) }
        PLAN.matchEntire(t)?.let { m ->
            var topic = m.groupValues[1]; var days = PLAN_DAYS
            SPAN.matchEntire(topic)?.let { s ->
                val n = s.groups[2]?.value
                val count = if (n != null && n.all { it.isDigit() }) n.toInt() else NUM[n ?: "a"] ?: 1
                topic = s.groupValues[1]; days = (count * UNIT.getValue(s.groupValues[3])).coerceIn(1, 365)
            }
            topic = clean(rawCase(raw, topic))
            return if (topic.isNotEmpty()) mapOf("intent" to "study_plan", "topic" to topic, "days" to days) else null
        }
        return null
    }

    private val GUIDE = Regex("^(?:how (?:do|can|should) i|how to|where (?:is|are|do i find|can i find)|where's|what is|what's|what does)\\b")
    private fun plain(s: String) = s.replace(Regex("[^a-z0-9& ]+"), " ").split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

    /** The page a question about using the app is about (see intent_core.guide_target). */
    fun guideTarget(text: String?, destinations: List<Destination>): String? {
        val raw = text ?: ""
        if (raw.isBlank() || raw.length > MAX_LEN) return null
        val t = norm(raw)
        if (!GUIDE.containsMatchIn(t)) return null
        val padded = " ${plain(t)} "
        var best: String? = null; var size = 0
        for (d in destinations) for (x in listOf(d.label.lowercase()) + d.words.map { it.lowercase() }) {
            val n = plain(x)
            if (n.length >= 4 && " $n " in padded && n.length > size) { best = d.id; size = n.length }
            else if (n.length >= 4 && n.endsWith("s") && " ${n.dropLast(1)} " in padded && n.length - 1 > size) { best = d.id; size = n.length - 1 }
        }
        return best
    }
}
