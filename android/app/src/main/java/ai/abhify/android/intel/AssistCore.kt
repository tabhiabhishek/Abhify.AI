package ai.abhify.android.intel

/**
 * 10.3 P5/P6/P7: what a request means, how sure the app is, what it will do, and what a follow-up refers to. Port of
 * backend/assist_core.py; backend/tests/data/assist_cases.json pins Python, JS and Kotlin. Typed and spoken text use the same
 * rules. Fixed rules only, nothing is sent anywhere. [understand] returns a map shaped like the Python dict ("category",
 * "confidence", "text", "clarify", "preview" plus the category's fields). Deleting is never done by the assistant (owner
 * decision 2026-12-29): it finds the item and opens it. [resolveFollowup] finds what "which one / the second one / it" means.
 */
object AssistCore {
    const val CLARIFY_BELOW = 0.6
    const val MAX_LEN = 200

    /** One app the phone can open without new permissions (the approved music apps). */
    data class App(val id: String, val label: String, val words: List<String>)
    data class Ctx(val names: List<String> = emptyList(), val apps: List<App> = emptyList(), val media: Boolean = false)

    private const val WAKE = "^(?:(?:hey|hi|hello|ok|okay)[\\s,!.]+)?(?:%s)(?:[\\s,!.:;?-]+)(?=\\S)"
    private val SMALL = Regex("^(?:hi|hello|hey|namaste|good (?:morning|afternoon|evening|night)|thanks|thank you(?: so much)?|ok|okay|cool|great|nice|bye|see you)$")
    private val PERSONAL = Regex("\\b(?:my|mine|our|i (?:saved|wrote|noted|stored|uploaded|added|kept)|notes?|documents?|docs|files?|pdfs?|chats?|" +
        "conversations?|memories|memory|transcripts?|projects?|meri|mera|mere)\\b")
    private val WEB = Regex("\\b(?:latest|today'?s?|news|currently|current|right now|live|prices?|weather|scores?|stocks?|on the (?:web|internet)|online|" +
        "google|internet|this week'?s?|yesterday'?s?)\\b")
    private val KNOW = Regex("^(?:what|who|how|why|when|which|the meaning of|meaning of|definition of|define)\\b|\\b(?:capital|population|meaning|definition|" +
        "history|inventor|author|formula) of\\b")
    private val WEB_CMD = Regex("^(?:search|look up|look for|find)\\s+(?:on\\s+)?(?:the\\s+)?(?:web|internet|online|google)\\s+(?:for\\s+)?(.+)$|^google\\s+(.+)$|" +
        "^(?:search|look up)\\s+(.+?)\\s+(?:on|in)\\s+(?:the\\s+)?(?:web|internet|google)$")
    private val KINDS = mapOf("note" to "note", "notes" to "note", "task" to "task", "tasks" to "task", "to-do" to "task", "todo" to "task", "to do" to "task",
        "reminder" to "task", "reminders" to "task", "memory" to "memory", "memories" to "memory", "chat" to "chat", "chats" to "chat", "conversation" to "chat",
        "conversations" to "chat", "document" to "document", "documents" to "document", "file" to "document", "files" to "document",
        "project" to "project", "projects" to "project", "goal" to "goal", "goals" to "goal", "habit" to "habit", "habits" to "habit",
        "event" to "event", "events" to "event")
    private const val KIND_RE = "(?:to-do|todo|to do|reminders?|notes?|tasks?|memories|memory|chats?|conversations?|documents?|files?|projects?|goals?|habits?|events?)"
    private val DELETE = Regex("^(?:delete|remove|erase|clear|wipe|trash|get rid of)\\s+(.*)$")
    private val DELETE_HI = Regex("^(.*?)\\s*(?:delete kar do|delete karo|hata do|hatao|mita do|mitao)$")
    private val KIND_IN = Regex("^(?:(?:my|the|this|that|all|all my|all the|a)\\s+)*(.*?)\\b($KIND_RE)\\b\\s*(?:(?:about|called|named|on|for|titled|with)\\s+)?(.*)$")
    private val NOTE = Regex("^(?:(?:create|make|add|write|take|save)\\s+(?:a\\s+)?(?:new\\s+|quick\\s+)?note|note down|jot down)(?:\\s*(?::|that|saying|to say|about)\\s*|\\s+)?(.*)$")
    private val NOTE_HI = Regex("^(.+?)\\s+(?:note karo|note kar lo|likh lo|likho)$")
    private val TODO = Regex("^(?:add|create|make|set|put)\\s+(?:a\\s+|an\\s+)?(?:new\\s+)?(reminder|task|to-do|todo|to do)(?:\\s+(?:to|for|that|about|:))?\\s*(.*)$")
    private val REMIND = Regex("^remind me (?:to |about |that )?(.+)$")
    private val TODO_HI = Regex("^(.+?)\\s+(?:ka|ki|ke)\\s+(?:reminder|task)\\s+(?:laga do|lagao|set karo|bana do|banao)$|^(.+?)\\s+yaad dila(?:na| dena| do)$")
    private val WHEN = Regex("\\s*\\b(today|tonight|tomorrow(?: morning| evening| night)?|kal|aaj|this (?:morning|afternoon|evening)|next week|" +
        "on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|(?:at|by) \\d{1,2}(?::\\d{2})?\\s*(?:am|pm)?)\\b")
    private val MEDIA = Regex("^(?:play|pause|resume|stop|skip|next|previous|shuffle)\\b.*\\b(?:music|songs?|tracks?|playlist|album|spotify|youtube music)\\b|" +
        "^(?:pause|resume)$|^(?:next|previous|skip)(?: (?:song|track))?$|^(?:volume|turn the volume|turn volume)\\b|\\b(?:gaana|gaane|music) (?:bajao|chalao|band karo|roko)$")
    private val APP = Regex("^(?:open|launch|start|run)\\s+(?:the\\s+)?(.+?)(\\s+app)?$|^(.+?)\\s+(?:app\\s+)?(?:kholo|khol do|chalao)$")
    private val SYSTEM = Regex("^(?:shut ?down|restart|reboot|turn (?:on|off)|switch (?:on|off)|enable|disable)\\b.*\\b(?:computer|pc|laptop|phone|wi-?fi|bluetooth|" +
        "airplane mode|flight mode|hotspot|location|gps|brightness)\\b|^(?:shut ?down|restart|reboot)$|^(?:lock|sleep)\\s+(?:the\\s+)?(?:computer|pc|screen|phone)$")
    private val UNSUPPORTED = Regex("^(?:call|phone|dial|ring|text|sms|whatsapp|email|e-mail|send (?:a |an )?(?:message|email|text|sms|whatsapp))\\b|" +
        "^(?:book|order|buy|pay|purchase|transfer)\\b")
    private val QUESTION = Regex("^(?:how|what|why|when|which|who|whom|whose|is|are|was|were|does|do|did|should|can|could|would|will|where|kya|kaise|kyun|kyon|kab|kahan|kaun)\\b")

    private fun ws(s: String) = s.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

    /** The request without "Abhi," / "Hey Abhify!" / the user's own assistant name in front (any punctuation). */
    fun stripWake(text: String?, names: List<String> = emptyList()): String {
        val t = ws(text ?: "")
        val alts = (listOf("abhi", "abhify") + names).map { it.trim().lowercase() }.filter { it.isNotEmpty() }.toSet().sortedByDescending { it.length }
        val rx = Regex(WAKE.format(alts.joinToString("|") { Regex.escape(it) }), RegexOption.IGNORE_CASE)
        return rx.replaceFirst(t, "").trim()
    }

    private fun low(t: String) = Regex("[\\s.!?,;:]+$").replace(t.lowercase().replace('’', '\''), "").trim()
    private fun polite(t: String) = Regex("^(?:please |pls |kindly )?(?:can you |could you |would you |will you )?(?:please )?").replaceFirst(t, "").trim()
    private fun quote(s: String, n: Int = 80) = ws(s).trim(' ', '"', '\'').take(n)
    private fun Regex.at(s: String) = find(s)?.takeIf { it.range.first == 0 }                       // Python re.match

    private fun result(cat: String, conf: Double, text: String, vararg extra: Pair<String, Any?>): Map<String, Any?> {
        val r = linkedMapOf<String, Any?>("category" to cat, "confidence" to conf, "text" to text, "clarify" to null, "preview" to null)
        extra.forEach { (k, v) -> r[k] = v }
        return r
    }
    private fun preview(understood: String, action: String, resource: String?, confirm: Boolean): Map<String, Any?> =
        linkedMapOf("understood" to understood, "action" to action, "resource" to resource, "confirm" to confirm)
    private fun option(id: String, label: String) = linkedMapOf<String, Any?>("id" to id, "label" to label)
    private fun clarify(q: String, options: List<Map<String, Any?>> = emptyList()) = linkedMapOf<String, Any?>("question" to q, "options" to options)

    private fun searchKind(raw: String, low: String, q: String, scope: String): MutableMap<String, Any?> {
        if (scope != "all" || low.startsWith("where did i"))
            return result("personal_search", 0.95, raw, "query" to q, "scope" to scope,
                "preview" to preview("Search your ${if (scope == "notes") "notes" else if (scope == "documents") "documents" else "things"} for \"$q\"",
                    "Searching on this device", scope, false)).toMutableMap()
        val ql = q.lowercase()
        if (PERSONAL.containsMatchIn(ql))
            return result("personal_search", 0.9, raw, "query" to q, "scope" to "all",
                "preview" to preview("Search your own things for \"$q\"", "Searching on this device", "all", false)).toMutableMap()
        if (WEB.containsMatchIn(ql))
            return result("web_search", 0.85, raw, "query" to q,
                "preview" to preview("Look up \"$q\" on the web", "Web search (asks first if web search is off)", null, false)).toMutableMap()
        if (KNOW.containsMatchIn(ql)) return result("knowledge", 0.75, raw, "query" to q).toMutableMap()
        return result("personal_search", 0.5, raw, "query" to q, "scope" to "all",
            "clarify" to clarify("Should I search your own notes and documents for \"$q\", or answer it?",
                listOf(option("personal_search", "Search my notes & files"), option("knowledge", "Answer it"), option("web_search", "Search the web")))).toMutableMap()
    }

    private fun delete(raw: String, rest: String): Map<String, Any?> {
        val m = KIND_IN.at(rest.trim())
            ?: return result("personal_data", 0.4, raw, "op" to "delete", "kind" to null, "target" to "",
                "clarify" to clarify("What should I find for you to delete? I can find a note, task, memory, chat, document or project and open it; " +
                    "you delete it yourself."))
        val before = m.groupValues[1].trim(); val kindWord = m.groupValues[2]; val after = m.groupValues[3].trim()
        val kind = KINDS.getValue(kindWord)
        val target = quote(listOf(before, after).filter { it.isNotEmpty() }.joinToString(" "))
        val every = Regex("^(?:all|every|everything)\\b").at(rest.trim()) != null || (kindWord.endsWith("s") && target.isEmpty())
        val what = if (target.isNotEmpty()) "the $kind matching \"$target\"" else if (every) "all your $kindWord" else "the $kind"
        return result("personal_data", if (target.isNotEmpty()) 0.9 else 0.7, raw, "op" to "delete", "kind" to kind, "target" to target, "every" to every,
            "preview" to preview("Delete $what", "I'll find it and open it so you can delete it yourself. I don't delete anything.", kind, true))
    }

    /** See the object doc. */
    fun understand(text: String?, destinations: List<IntentCore.Destination>, ctx: Ctx = Ctx()): Map<String, Any?> {
        val raw0 = text ?: ""
        if (raw0.isBlank()) return result("conversation", 1.0, "")
        val raw = stripWake(raw0, ctx.names)
        val low = polite(low(raw))
        if (low.isEmpty()) return result("conversation", 1.0, raw)
        if (raw.length > MAX_LEN || '\n' in raw.trim()) return result("conversation", 0.9, raw)
        if (SMALL.at(low) != null) return result("conversation", 0.95, raw)
        DELETE.at(low)?.let { return delete(raw, it.groupValues[1]) }
        DELETE_HI.at(low)?.let { if (it.groupValues[1].isNotEmpty()) return delete(raw, it.groupValues[1]) }
        if (UNSUPPORTED.at(low) != null) return result("unsupported", 0.8, raw, "reason" to "I can't call, message, book or pay for things from Abhify.AI.")
        if (SYSTEM.containsMatchIn(low)) return result("system", 0.85, raw, "supported" to false, "reason" to "I can't change your device's system settings. You can do that in its own settings.")
        if (MEDIA.containsMatchIn(low)) {
            if (ctx.media) return result("media", 0.85, raw, "preview" to preview("Music: \"${quote(raw)}\"", "Using your music app", "music", false))
            return result("unsupported", 0.8, raw, "reason" to "Music control is only available in the phone app.")
        }
        WEB_CMD.at(low)?.let { m ->
            val g = m.groups.drop(1).first { it != null && it.value.isNotEmpty() }!!.value
            val q = quote(IntentCore.rawCase(raw, g))
            return result("web_search", 0.95, raw, "query" to q,
                "preview" to preview("Look up \"$q\" on the web", "Web search (asks first if web search is off)", null, false))
        }
        val hit = IntentCore.classify(raw, destinations)
        if (hit != null) {
            when (val kind = hit["intent"]) {
                "open" -> {
                    val target = hit["target"] as String
                    val label = destinations.firstOrNull { it.id == target }?.let { it.label.ifEmpty { it.id } } ?: target
                    return result("open_page", 0.95, raw, "target" to target, "intent" to hit,
                        "preview" to preview("Open $label", "Opening $label", target, false))
                }
                "search" -> {
                    val r = searchKind(raw, low, hit["query"] as String, hit["scope"] as String)
                    r["intent"] = if (r["category"] == "personal_search") hit else null
                    return r
                }
                else -> {
                    val (cat, what, arg) = when (kind) {
                        "task" -> Triple("ai_task", "Start an AI task", hit["request"])
                        "project" -> Triple("project", "Create a project", hit["name"])
                        else -> Triple("study_plan", "Make a study plan", hit["topic"])
                    }
                    return result(cat, 0.9, raw, "intent" to hit, "preview" to preview("$what: \"$arg\"", "Shown for you to check and start", null, true))
                }
            }
        }
        APP.at(low)?.let { m ->
            val name = Regex("^(?:my|the)\\s+").replaceFirst((m.groups[1]?.value?.takeIf { it.isNotEmpty() } ?: m.groups[3]?.value ?: "").trim(), "")
            for (a in ctx.apps) {
                if (name.isNotEmpty() && name in listOf(a.label.lowercase(), a.id.lowercase()) + a.words.map { it.lowercase() }) {
                    val l = a.label.ifEmpty { a.id }
                    return result("open_app", 0.9, raw, "app" to a.id, "preview" to preview("Open $l", "Opening $l", a.id, false))
                }
            }
            if (!m.groups[2]?.value.isNullOrEmpty() || !m.groups[3]?.value.isNullOrEmpty())
                return result("unsupported", 0.75, raw, "reason" to "I can't open \"${quote(name, 40)}\" from Abhify.AI on this device.")
        }
        (NOTE.at(low) ?: NOTE_HI.at(low))?.let { m ->
            val body = quote(IntentCore.rawCase(raw, (m.groups[1]?.value ?: "").trim()), 160)
            if (body.isEmpty()) return result("create_note", 0.5, raw, "body" to "", "clarify" to clarify("What should the note say?"))
            return result("create_note", 0.9, raw, "body" to body, "preview" to preview("A note: \"$body\"", "Shown for you to confirm before it is saved", "note", true))
        }
        val m = TODO.at(low)
        val hi = if (m == null) TODO_HI.at(low) else null
        val rem = if (m == null && hi == null) REMIND.at(low) else null
        if (m != null || hi != null || rem != null) {
            val body = when {
                m != null -> m.groups[2]?.value
                hi != null -> hi.groups[1]?.value?.takeIf { it.isNotEmpty() } ?: hi.groups[2]?.value
                else -> rem!!.groups[1]?.value
            } ?: ""
            val w = WHEN.find(body)
            val `when` = w?.groupValues?.get(1)
            val title = quote(IntentCore.rawCase(raw, if (w != null) WHEN.replace(body, "").trim(' ', ',') else body.trim()), 120)
            if (title.isEmpty()) return result("create_task", 0.5, raw, "title" to "", "when" to `when`, "clarify" to clarify("What should the reminder be about?"))
            val label = "\"$title\"" + (if (`when` != null) " · ${`when`}" else "")
            return result("create_task", 0.9, raw, "title" to title, "when" to `when`,
                "preview" to preview("A reminder: $label", "Shown for you to confirm before it is saved", "task", true))
        }
        if (QUESTION.at(low) != null || raw.trimEnd().endsWith("?")) {
            if (PERSONAL.containsMatchIn(low)) return result("conversation", 0.8, raw, "personal" to true)
            val fresh = WEB.containsMatchIn(low)
            return result("knowledge", if (!fresh) 0.8 else 0.7, raw, "fresh" to fresh)
        }
        return result("conversation", 0.6, raw)
    }

    fun needsClarify(r: Map<String, Any?>): Boolean {
        val c = r["clarify"]
        val hasClarify = c is Map<*, *> && c.isNotEmpty()
        return hasClarify || (r["category"] !in listOf("conversation", "knowledge") && ((r["confidence"] as? Number)?.toDouble() ?: 1.0) < CLARIFY_BELOW)
    }

    // --------------------------------------------------------------------------- P7 follow-ups
    private val ORD = mapOf("first" to 0, "1st" to 0, "pehla" to 0, "pehle" to 0, "second" to 1, "2nd" to 1, "doosra" to 1, "dusra" to 1, "doosre" to 1,
        "third" to 2, "3rd" to 2, "teesra" to 2, "tisra" to 2, "fourth" to 3, "4th" to 3, "fifth" to 4, "5th" to 4, "last" to -1, "aakhri" to -1, "akhri" to -1)
    private val ORD_RE = Regex("\\b(?:the\\s+)?(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last)\\s+(?:one|option|model|item|choice)\\b|" +
        "\\b(pehla|pehle|doosra|dusra|doosre|teesra|tisra|aakhri|akhri)\\s+wal[aei]\\b|\\b(?:number|option|no\\.?)\\s*(\\d{1,2})\\b")
    private val WHICH = Regex("^(?:which one|which of (?:them|these|those)|which|kaunsa|kaun sa|kaun si|kaunsi)\\b(.*)$")
    private val WHICH_ONE = Regex("^(?:which one|which of (?:them|these|those)|kaunsa wala|kaun sa wala|kaunsi wali)\\b")
    private val PRON = Regex("\\b(?:it|its|that|this|those|these|they|them|the same|ye|yeh|woh|wo|iska|uska|isko|usko)\\b")
    private val ITEM = Regex("^\\s*(?:[-*•]|\\d{1,2}[.)])\\s+(.+?)\\s*$")
    private val BOLD = Regex("\\*\\*(.+?)\\*\\*")

    /** The items an answer listed (bullets or numbers; else two or more bold names), short. */
    fun referents(answer: String?, limit: Int = 10): List<String> {
        val out = ArrayList<String>()
        for (line in (answer ?: "").lines()) {
            val m = ITEM.at(line) ?: continue
            var item = BOLD.replace(m.groupValues[1], "$1")
            item = item.split(Regex("\\s+[—–-]\\s+|:\\s"), limit = 2)[0].trim(' ', '*', '_', '`')
            if (item.isNotEmpty() && item !in out) out += item.take(60)
        }
        if (out.isEmpty()) {
            val bold = ArrayList<String>()
            for (b0 in BOLD.findAll(answer ?: "")) {
                val b = b0.groupValues[1].trim(' ', ':')
                if (b.isNotEmpty() && b !in bold) bold += b.take(60)
            }
            if (bold.size >= 2) out += bold
        }
        return out.take(limit)
    }

    private fun join(items: List<String>) = if (items.size == 1) items[0] else items.dropLast(1).joinToString(", ") + " or " + items.last()

    data class Followup(val followUp: Boolean, val items: List<String>, val pick: String?, val rewritten: String?, val ambiguous: Boolean) {
        fun toMap(): Map<String, Any?> = mapOf("follow_up" to followUp, "items" to items, "pick" to pick, "rewritten" to rewritten, "ambiguous" to ambiguous)
    }

    /** See assist_core.resolve_followup: the rewritten question is shown to the user before an online model gets it. */
    fun resolveFollowup(q: String?, prevQuestion: String?, prevAnswer: String?): Followup {
        val t = ws(q ?: "")
        val low = low(t)
        val items = referents(prevAnswer ?: "")
        val none = Followup(false, items, null, null, false)
        if (low.isEmpty()) return none
        val o = ORD_RE.find(low)
        val w = WHICH.at(low)
        val short = low.split(Regex("\\s+")).filter { it.isNotEmpty() }.size <= 6
        val hasPrev = !prevQuestion.isNullOrEmpty()
        if (!(o != null || (w != null && (items.isNotEmpty() || hasPrev)) || WHICH_ONE.at(low) != null || (short && PRON.containsMatchIn(low)))) return none
        if (!hasPrev && items.isEmpty()) {
            if (o != null || WHICH_ONE.at(low) != null) return Followup(true, items, null, null, true)
            return none
        }
        if (o != null) {
            val word = (o.groups[1]?.value ?: o.groups[2]?.value ?: "").lowercase()
            val idx = o.groups[3]?.value?.let { it.toInt() - 1 } ?: ORD.getValue(word)
            if (items.isEmpty() || idx !in -items.size until items.size) return Followup(true, items, null, null, true)
            val pick = items[if (idx < 0) items.size + idx else idx]
            val start = o.range.first.coerceAtMost(t.length); val end = (o.range.last + 1).coerceAtMost(t.length)
            return Followup(true, items, pick, (t.substring(0, start) + pick + t.substring(end)).trim(), false)
        }
        if (w != null && items.isNotEmpty()) {
            val rest = w.groupValues[1].trim()
            val s = "Which ${if (rest.isNotEmpty()) "$rest: " else "one: "}${join(items)}?".replace("?:", ":").replace(" :", ":")
            return Followup(true, items, null, s, false)
        }
        val topic = quote(prevQuestion ?: "", 120)
        return Followup(true, items, null, if (topic.isNotEmpty()) "$t (about: \"$topic\")" else null, topic.isEmpty())
    }
}
