package ai.abhify.android.intel

/**
 * 10.3 P5-P7: which handler a request goes to, from [AssistCore]'s result alone (pure, unit-tested). Typed and spoken text
 * use the same rules. Everything not listed falls through ([Handler.PASS]) to the existing pipeline unchanged (music, app
 * actions, the command center, the chat).
 */
object AssistRouting {
    enum class Handler {
        /** The existing pipeline decides, as before. */
        PASS,
        /** Not sure enough: a short question with choices, nothing is run. */
        CLARIFY,
        /** "Delete my old note": the item is found and opened; the assistant never deletes anything (owner decision 1). */
        FIND_TO_DELETE,
        /** An app the phone can already open (the approved music apps; no new permissions). */
        OPEN_APP,
        /** Calls, messages, payments, device settings: the honest reason, no action. */
        UNSUPPORTED,
        /** A note or reminder the existing app actions didn't match: the same Confirm + Undo flow. */
        CONFIRM_CREATE,
    }

    /** Kinds that can be found on this phone and opened (the rest get the page to look in). */
    val FINDABLE = setOf("note", "task", "memory", "chat", "document", "project")

    /** [actionsOn]: "Abhi actions" (7.8) is on; then notes and reminders it understands stay with it (nothing regresses). */
    fun decide(r: Map<String, Any?>, actionsOn: Boolean = false): Handler {
        val cat = r["category"] as? String ?: return Handler.PASS
        if (AssistCore.needsClarify(r)) return if (cat in setOf("create_note", "create_task") && actionsOn) Handler.PASS else Handler.CLARIFY
        return when (cat) {
            "personal_data" -> if (r["op"] == "delete") Handler.FIND_TO_DELETE else Handler.PASS
            "open_app" -> Handler.OPEN_APP
            "unsupported", "system" -> Handler.UNSUPPORTED
            "create_note", "create_task" -> if (actionsOn) Handler.PASS else Handler.CONFIRM_CREATE
            else -> Handler.PASS
        }
    }

    /**
     * A delete request that the older "sensitive" rule would send to Privacy, but that names ONE findable item ("delete my chat
     * about pizza"): it is found and opened instead. Bulk requests ("clear all my chats") keep the Privacy path.
     */
    fun specificDelete(r: Map<String, Any?>): Boolean =
        r["category"] == "personal_data" && r["op"] == "delete" && r["kind"] in FINDABLE && !(r["target"] as? String).isNullOrBlank() && r["every"] != true

    enum class Followup { NONE, SEND_AS, ASK_WHICH }

    /**
     * P7, owner decision 2 (the 9.1 rule stays: an online model gets the current message only): a follow-up to an ONLINE model
     * is shown rewritten for the user to send or edit ([Followup.SEND_AS]), or "Which one do you mean?" ([Followup.ASK_WHICH]).
     * Local models, and online models the user allowed to see the chat history, are unchanged.
     */
    fun followup(online: Boolean, historyOnline: Boolean, f: AssistCore.Followup): Followup = when {
        !online || historyOnline || !f.followUp -> Followup.NONE
        f.ambiguous || f.rewritten == null -> Followup.ASK_WHICH
        else -> Followup.SEND_AS
    }
}
