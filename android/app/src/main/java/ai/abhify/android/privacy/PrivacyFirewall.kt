package ai.abhify.android.privacy

import java.security.MessageDigest

/**
 * 9.0 AI Privacy Firewall for Android (owner brief "Cross-Platform Privacy Firewall"): personal data must never reach an online
 * AI provider, the Abhify account server's AI, or an online search service. The same rule as backend/privacy_firewall.py
 * (reference) and frontend/privacy-core.js; checked against backend/tests/data/firewall_cases.json (assets/privacy_cases.json).
 * Deterministic, local, no model, no network. Fail closed.
 *
 * Only these sources can leave the phone: the current user message, Abhi's fixed generic instructions, public live results
 * and a setting the user configured for that purpose. History, memories, documents, attachments, knowledge, projects,
 * profile, personal system context and tool arguments block the whole request. PUBLIC may go online (with consent);
 * UNCERTAIN and PRIVATE stay on the phone. Nothing is stripped or rewritten automatically.
 */
object PrivacyFirewall {
    const val PUBLIC = "PUBLIC"
    const val UNCERTAIN = "UNCERTAIN"
    const val PRIVATE = "PRIVATE"
    private val RANK = mapOf(PUBLIC to 0, UNCERTAIN to 1, PRIVATE to 2)

    private val I = setOf(RegexOption.IGNORE_CASE)
    private val EMAIL = Regex("[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)*\\.[A-Za-z]{2,}")
    private val SECRET = Regex("(?:\\bsk-[A-Za-z0-9_\\-]{8,}|\\bsk-or-[A-Za-z0-9_\\-]{8,}|\\bgsk_[A-Za-z0-9]{8,}|\\bAIza[0-9A-Za-z_\\-]{10,}|\\bghp_[A-Za-z0-9]{10,}" +
        "|\\bxox[abpr]-[A-Za-z0-9-]{8,}|\\bAKIA[0-9A-Z]{16}\\b|\\beyJ[A-Za-z0-9_\\-]{10,}\\.[A-Za-z0-9_\\-]{10,}|\\bBearer\\s+[A-Za-z0-9._\\-]{8,})")
    private val SECRET_FIELD = Regex("\\b(?:password|passwd|passcode|pwd|pin|otp|secret|api[\\s_-]?key|access[\\s_-]?token|token)\\s*(?:is|=|:)\\s*\\S+", I)
    private val PAN = Regex("\\b[A-Z]{5}[0-9]{4}[A-Z]\\b")
    private val ACCOUNT = Regex("\\b(?:account|a/c|acct|iban|ifsc|upi)\\s*(?:no\\.?|number|id)?\\s*[:#]?\\s*[A-Z0-9@.\\-]{6,}", I)
    private val ADDRESS = Regex(
        "(?:\\b(?:flat|house|plot|apartment|apt|h\\.?\\s?no|room|building|bldg)\\s*(?:no\\.?|number|#)?\\s*[A-Za-z]?-?\\d+" +
        "|\\b\\d{1,5}[A-Za-z]?,?\\s+(?:[A-Za-z]+\\s+){0,3}(?:street|st\\.|road|rd\\.?|lane|ln\\.|nagar|colony|sector|avenue|ave\\.|marg|layout|society|chowk|cross)\\b" +
        "|\\b(?:pin\\s*code|pincode|zip\\s*code|postal\\s*code)\\s*[:#]?\\s*\\d{5,6}\\b)", I)
    private val PATH = Regex("(?:\\b[A-Za-z]:\\\\(?:Users|Documents and Settings)\\\\|/home/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+)")
    private val SENSITIVE = Regex("\\b(?:diagnos\\w*|disease|illness|medicin\\w*|medication|prescription|symptoms?|pregnan\\w*|therapy|therapist|depress\\w*|anxiety|hiv|cancer" +
        "|diabet\\w*|blood\\s+pressure|surgery|salary|bank|loan|debt|credit\\s+score|income|tax\\s+return|investments?|insurance|lawsuit|divorce)\\b", I)
    private val FIRST_PERSON = Regex("\\b(?:i|i'm|i am|i've|my|me|mine|we|our)\\b", I)
    private val PERSONAL_REF = Regex("\\b(?:my|our)\\s+(?:wife|husband|son|daughter|kids?|children|mother|father|mom|mum|dad|parents?|brother|sister|friend|boss|manager|family" +
        "|home|house|flat|office|address|name|account|project|document|file|notes?|tasks?|meeting|plan|schedule|order|results?|marks|job|company" +
        "|team|client|customer|email|number|phone|health|doctor|bill)\\b", I)
    private val PRIOR_CONTEXT = Regex("\\b(?:what i told you|i told you|did i (?:tell|say|mention|share)|as i (?:said|told you|mentioned)|remember (?:when|that|what)" +
        "|you (?:remember|know) (?:my|me|what)|that file|the (?:document|file|pdf|notes?) i|from my (?:notes|documents?|files?|memories|knowledge)|in my (?:notes|documents?|knowledge)" +
        "|my previous|earlier (?:chat|conversation)|remind me)\\b", I)
    private val PHONE_CAND = Regex("(?<![\\w.])\\+?\\d[\\d\\s().-]{8,18}\\d(?![\\w.])")
    private val CARD_CAND = Regex("(?<!\\d)(?:\\d[ -]?){13,19}(?!\\d)")

    data class Verdict(val classification: String, val reasons: List<String>)
    data class Item(val source: String, val text: String, val approved: Boolean = false)
    data class Decision(val allowed: Boolean, val classification: String, val reasons: List<String>)

    private fun luhn(n: String): Boolean {
        var total = 0; var alt = false
        for (i in n.indices.reversed()) { var d = n[i] - '0'; if (alt) { d *= 2; if (d > 9) d -= 9 }; total += d; alt = !alt }
        return total % 10 == 0
    }

    private fun phoneOrId(t: String): List<String> {
        val out = mutableListOf<String>()
        PHONE_CAND.findAll(t).forEach { m ->
            val raw = m.value; val d = raw.filter { it.isDigit() }
            if (d.length == 12 && Regex("\\d{4}\\s?\\d{4}\\s?\\d{4}").matches(raw.trim())) out += "ID_NUMBER"
            else if (d.length in 10..15 && (raw.trim().startsWith("+") || Regex("[\\s().-]").containsMatchIn(raw) || (d.length == 10 && d[0] in "6789"))) out += "PHONE"
        }
        CARD_CAND.findAll(t).forEach { m -> val d = m.value.filter { it.isDigit() }; if (d.length in 13..19 && luhn(d)) out += "CARD_NUMBER" }
        return out
    }

    /** PUBLIC / UNCERTAIN / PRIVATE with reason codes. [terms]: words that identify the user on this phone. Pure. */
    fun classify(text: String, terms: List<String> = emptyList()): Verdict {
        val priv = mutableListOf<String>(); val unc = mutableListOf<String>()
        if (EMAIL.containsMatchIn(text)) priv += "EMAIL"
        if (SECRET.containsMatchIn(text) || SECRET_FIELD.containsMatchIn(text)) priv += "SECRET"
        priv += phoneOrId(text)
        if (PAN.containsMatchIn(text)) priv += "ID_NUMBER"
        if (ACCOUNT.containsMatchIn(text)) priv += "ACCOUNT_NUMBER"
        if (ADDRESS.containsMatchIn(text)) priv += "ADDRESS"
        if (PATH.containsMatchIn(text)) priv += "LOCAL_PATH"
        val low = text.lowercase()
        for (t0 in terms) {
            val t = t0.trim()
            if (t.length >= 3 && Regex("(?<![\\w])" + Regex.escape(t.lowercase()) + "(?![\\w])").containsMatchIn(low)) { priv += "PERSONAL_IDENTIFIER"; break }
        }
        if (SENSITIVE.containsMatchIn(text) && FIRST_PERSON.containsMatchIn(text)) priv += "SENSITIVE_PERSONAL"
        if (PERSONAL_REF.containsMatchIn(text)) unc += "PERSONAL_REFERENCE"
        if (PRIOR_CONTEXT.containsMatchIn(text)) unc += "PRIVATE_CONTEXT_REFERENCE"
        return when {
            priv.isNotEmpty() -> Verdict(PRIVATE, priv.toSortedSet().toList())
            unc.isNotEmpty() -> Verdict(UNCERTAIN, unc.toSortedSet().toList())
            else -> Verdict(PUBLIC, emptyList())
        }
    }

    val OUTBOUND = setOf("user_message", "system_generic", "public_live", "approved_setting")
    val PRIVATE_SOURCES = setOf("history", "memory", "document", "attachment", "knowledge", "project", "profile", "system_personal", "tool", "note", "task",
        "transcript", "image", "audio")   // 10.0: media text (transcripts, OCR, image answers, audio) is private
    private fun worse(a: String, b: String) = if ((RANK[b] ?: 1) > (RANK[a] ?: 1)) b else a

    /** The decision for a whole payload (pure, fail closed). */
    fun decide(items: List<Item>, terms: List<String> = emptyList()): Decision = try {
        if (items.isEmpty()) Decision(false, UNCERTAIN, listOf("EMPTY_PAYLOAD")) else {
            var w = PUBLIC; val reasons = sortedSetOf<String>()
            for (it in items) {
                val st = it.source
                when {
                    st in PRIVATE_SOURCES -> { w = PRIVATE; reasons += "PRIVATE_SOURCE:$st" }
                    st !in OUTBOUND -> { w = worse(w, UNCERTAIN); reasons += "UNKNOWN_SOURCE:$st" }
                    st == "approved_setting" && !it.approved -> { w = worse(w, UNCERTAIN); reasons += "SETTING_NOT_APPROVED" }
                    else -> {
                        val v = when (st) {
                            "public_live" -> classify(it.text, terms).reasons.filter { r -> r in setOf("SECRET", "PERSONAL_IDENTIFIER", "LOCAL_PATH") }
                                .let { r -> Verdict(if (r.isEmpty()) PUBLIC else PRIVATE, r) }
                            "approved_setting" -> Verdict(PUBLIC, emptyList())
                            else -> classify(it.text, terms)
                        }
                        w = worse(w, v.classification); v.reasons.forEach { r -> reasons += "$r@$st" }
                    }
                }
            }
            val allowed = w == PUBLIC
            Decision(allowed, w, reasons.toList().ifEmpty { if (allowed) listOf("PUBLIC") else emptyList() })
        }
    } catch (e: Exception) { Decision(false, UNCERTAIN, listOf("INSPECTION_FAILED")) }

    // ------------------------------------------------------------------ approvals: only approved message lists can leave
    private val approved = java.util.Collections.synchronizedSet(LinkedHashSet<String>())

    fun digest(texts: List<String>): String {
        val md = MessageDigest.getInstance("SHA-256")
        texts.forEach { md.update(it.toByteArray(Charsets.UTF_8)); md.update(0) }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    /** Called by the chat after [decide] allowed exactly these message texts. */
    fun approve(texts: List<String>) { synchronized(approved) { approved += digest(texts); while (approved.size > 50) approved.remove(approved.first()) } }
    fun isApproved(texts: List<String>): Boolean = approved.contains(digest(texts))

    fun blockMessage(d: Decision, search: Boolean = false): String {
        val what = if (search) "Online search" else "Online processing"
        return if (d.reasons.any { it.startsWith("DESTINATION") }) "$what was blocked: the destination isn't on the approved list."
        else "$what was blocked because this request ${if (d.classification == UNCERTAIN) "may contain" else "contains"} personal or private context. " +
            "Abhi will continue using the AI on this phone."
    }

    // ------------------------------------------------------------------ activity log (local, never content)
    data class Entry(val ts: Long, val destination: String, val decision: String, val classification: String, val reasons: List<String>, val consent: Boolean)
    private val log = java.util.Collections.synchronizedList(ArrayList<Entry>())
    /** AppGraph sets this to persist entries in the app's private preferences (time, destination, decision, reasons only). */
    @Volatile var persist: ((List<Entry>) -> Unit)? = null

    fun record(destination: String, d: Decision, consent: Boolean = false) {
        synchronized(log) {
            log += Entry(System.currentTimeMillis() / 1000, destination, if (d.allowed) "ALLOWED" else "BLOCKED", d.classification,
                d.reasons.map { it.substringBefore('@') }.take(8), consent)
            while (log.size > 200) log.removeAt(0)
        }
        runCatching { persist?.invoke(activity()) }
    }
    fun activity(): List<Entry> = synchronized(log) { log.toList() }
    fun restore(entries: List<Entry>) = synchronized(log) { log.clear(); log += entries.takeLast(200) }

    // ------------------------------------------------------------------ 9.0 daily limit of online AI requests (local)
    @Volatile var dailyLimit: Int = 0                        // 0 = no limit; the app sets 50 (or your choice) at start-up
    @Volatile var usageDay: String = ""
    @Volatile var usageCount: Int = 0
    @Volatile var persistUsage: ((String, Int) -> Unit)? = null
    private fun today() = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date())
    fun usedToday(): Int = if (usageDay == today()) usageCount else 0
    /** Takes one online request from today's allowance; false when the limit is reached (nothing is sent then). */
    @Synchronized fun takeUsage(): Boolean {
        val d = today(); if (usageDay != d) { usageDay = d; usageCount = 0 }
        if (dailyLimit in 1..usageCount) return false
        usageCount++; runCatching { persistUsage?.invoke(usageDay, usageCount) }; return true
    }
    const val USAGE_MESSAGE = "Today's limit of online AI requests is reached, so nothing was sent. Change it in Settings → Privacy → AI Privacy Firewall."

    // approved destinations for the guarded HTTP client (provider APIs)
    val AI_HOSTS = setOf("openrouter.ai", "api.groq.com", "generativelanguage.googleapis.com")
    fun hostAllowed(host: String, allowed: Set<String> = AI_HOSTS) = host.isNotEmpty() && allowed.any { host == it || host.endsWith(".$it") }

    /** Settings → AI Privacy Firewall → Test: the shared synthetic cases (JSON from assets). Returns (passed, failed names). */
    fun selfTest(casesJson: String): Pair<Int, List<String>> {
        val cases = org.json.JSONObject(casesJson).getJSONArray("cases")
        val failed = mutableListOf<String>(); var passed = 0
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            val items = c.getJSONArray("items").let { a -> (0 until a.length()).map { j -> a.getJSONObject(j).let { o -> Item(o.getString("source"), o.getString("text"), o.optBoolean("approved", false)) } } }
            val terms = c.getJSONArray("terms").let { a -> (0 until a.length()).map { a.getString(it) } }
            val d = decide(items, terms)
            if (d.allowed == c.getBoolean("allowed") && d.classification == c.getString("classification")) passed++ else failed += c.getString("name")
        }
        return passed to failed
    }
}
