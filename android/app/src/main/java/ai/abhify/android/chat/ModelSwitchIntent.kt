package ai.abhify.android.chat

/**
 * 8.1.1: a typed request to change the AI model ("hai abhi can you change the model", "switch model", "use a different model")
 * is answered by the app, not by the model. The small phone models refused it or pretended to switch. The app opens the
 * existing model picker instead; nothing switches without the user choosing. Same idea as the desktop's deterministic
 * model commands (backend/model_switch.py). Questions about models ("what is a model?") are not matched.
 */
object ModelSwitchIntent {
    private const val LEAD = "(?:(?:hi|hii|hai|hey|hello|ok|okay)[\\s,!]+)?(?:\\p{L}{2,24}[\\s,!]+)?" +       // optional greeting and assistant name
        "(?:(?:can|could|would|will)\\s+you\\s+|please\\s+|pls\\s+|i\\s+(?:want|would\\s+like|need)\\s+to\\s+|let\\s+me\\s+|let's\\s+|how\\s+(?:do|can)\\s+i\\s+)?"
    private val SWITCH = Regex("(?i)^\\W*$LEAD(?:change|switch|swap|select|choose|pick|use)\\s+(?:to\\s+)?(?:the\\s+|my\\s+|your\\s+|a\\s+|another\\s+|other\\s+|different\\s+)*" +
        "(?:ai\\s+|llm\\s+|language\\s+)?models?(?:\\s+(?:please|pls|now))?\\s*[?.!]*$")
    private val OPEN = Regex("(?i)^\\W*$LEAD(?:open|show)\\s+(?:me\\s+)?(?:the\\s+)?(?:ai\\s+)?model\\s+(?:picker|list|choices|settings)\\s*[?.!]*$")

    /** True when [message] asks to change or pick the model. */
    fun matches(message: String): Boolean {
        val t = message.trim()
        return t.length in 6..120 && (SWITCH.matches(t) || OPEN.matches(t))
    }

    // ------------------------------------------------------------------ 8.11 switching by text or voice (same rule as backend/model_switch.parse_provider)
    data class Route(val target: String, val value: String, val scope: String, val rest: String)
    val TARGETS: Map<String, Pair<String, String>> = mapOf(
        "groq" to ("provider" to "groq"), "gemini" to ("provider" to "gemini"), "google gemini" to ("provider" to "gemini"), "openrouter" to ("provider" to "openrouter"),
        "open router" to ("provider" to "openrouter"), "custom" to ("provider" to "custom"), "my server" to ("provider" to "custom"), "custom endpoint" to ("provider" to "custom"),
        "claude" to ("family" to "claude"), "anthropic" to ("family" to "claude"), "openai" to ("family" to "gpt"), "open ai" to ("family" to "gpt"), "chatgpt" to ("family" to "gpt"),
        "chat gpt" to ("family" to "gpt"), "gpt" to ("family" to "gpt"),
        "local" to ("local" to ""), "local model" to ("local" to ""), "my local model" to ("local" to ""), "my local" to ("local" to ""), "offline" to ("local" to ""),
        "this computer" to ("local" to ""), "ollama" to ("local" to ""), "default" to ("local" to ""), "default model" to ("local" to ""), "my default model" to ("local" to ""),
        "fastest" to ("fastest" to ""), "fastest model" to ("fastest" to ""), "fastest available model" to ("fastest" to ""), "my fastest model" to ("fastest" to ""),
        "fastest local model" to ("fastest" to ""), "best" to ("best" to ""), "best model" to ("best" to ""), "most capable model" to ("best" to ""),
        "the best model" to ("best" to ""), "most capable" to ("best" to ""), "best model on this device" to ("best" to ""),
        // phone words (Android only: same meaning as "local")
        "phone" to ("local" to ""), "this phone" to ("local" to ""), "phone model" to ("local" to ""), "on this phone" to ("local" to ""))
    private const val PLEAD = "(?:(?:hi|hii|hai|hey|hello|ok|okay)[\\s,!]+)?(?:[\\p{L}]{2,24}[\\s,!]+)?" +
        "(?:(?:can|could|would|will)\\s+you\\s+|please\\s+|pls\\s+|i\\s+(?:want|would\\s+like|need)\\s+to\\s+|let\\s+me\\s+|let's\\s+|how\\s+(?:do|can)\\s+i\\s+)?"
    private const val ONCE = "(?:for\\s+(?:this|the\\s+next|one)\\s+(?:question|answer|message|reply|one|time)|only\\s+for\\s+this\\s+(?:question|answer|message|reply)|just\\s+(?:for\\s+)?this\\s+(?:once|question|answer)|once)"
    private const val CONV = "(?:for\\s+(?:this|the)\\s+(?:conversation|chat)|for\\s+the\\s+rest\\s+of\\s+(?:this|the)\\s+(?:conversation|chat))"
    private const val TGT = "(?<t>[a-z][a-z .]{1,40}?)"
    private val OPTS = setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)
    private val ROUTE_RX = listOf(
        Regex("^\\W*$PLEAD(?:switch|change|swap|go|move)\\s+(?:back\\s+)?to\\s+(?:the\\s+|my\\s+)?$TGT(?:\\s+(?<scope>$ONCE|$CONV))?(?:\\s*(?:and|then|,|:|-)\\s*(?<rest>.+))?\\s*[.!?]*$", OPTS),
        Regex("^\\W*$PLEAD(?:use|ask|try)\\s+(?:the\\s+|my\\s+)?$TGT(?:\\s+(?<scope>$ONCE|$CONV))?(?:\\s*(?:to\\s+answer|and\\s+answer|and|then|,|:|-)\\s*(?<rest>.+))?\\s*[.!?]*$", OPTS),
        Regex("^\\W*$PLEAD(?:go\\s+)?back\\s+to\\s+(?:the\\s+|my\\s+)?$TGT(?<scope>)(?:\\s*(?:and|then|,|:|-)\\s*(?<rest>.+))?\\s*[.!?]*$", OPTS))
    private val ONCE_RX = Regex("^$ONCE", RegexOption.IGNORE_CASE)
    private val TRAIL = Regex("\\s+(?:instead|please|now|again)$")

    /** A switching command, or null. Only names in [TARGETS] count ("switch to dark mode" stays an ordinary message). Pure. */
    fun parseRoute(text: String?): Route? {
        val t = (text ?: "").trim()
        if (t.isEmpty() || t.length > 600) return null
        for (rx in ROUTE_RX) {
            val m = rx.matchEntire(t) ?: continue
            val raw = m.groups["t"]?.value.orEmpty().lowercase().replace('.', ' ')
            val name = TRAIL.replace(raw.split(Regex("\\s+")).filter { it.isNotEmpty() && it !in setOf("the", "please", "now", "model's") }.joinToString(" "), "").trim()
            val (kind, value) = TARGETS[name] ?: continue
            val sc = m.groups["scope"]?.value.orEmpty()
            val rest = m.groups["rest"]?.value.orEmpty().trim()
            var scope = if (sc.isNotEmpty() && ONCE_RX.containsMatchIn(sc)) "once" else "conversation"
            if (scope == "once" && rest.isEmpty()) scope = "next"
            return Route(kind, value, scope, rest)
        }
        return null
    }

    /** The app's reply shown in the chat while the model picker opens. */
    fun reply(current: String): String =
        "Opening the model picker. Right now **$current** answers. Pick another model there; it is used from your next message. " +
            "(You can also tap the model chip above the message box at any time.)"
}
