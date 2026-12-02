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

    /** The app's reply shown in the chat while the model picker opens. */
    fun reply(current: String): String =
        "Opening the model picker. Right now **$current** answers. Pick another model there; it is used from your next message. " +
            "(You can also tap the model chip above the message box at any time.)"
}
