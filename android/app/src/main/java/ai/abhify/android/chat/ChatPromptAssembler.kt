package ai.abhify.android.chat

import ai.abhify.android.docs.Library

/**
 * 7.3.2: the chat's local and online prompts, built from already-gathered context by small named components (previously
 * inline in AppViewModel.answer). Pure: no database, network or Android types, so each component and the final privacy
 * validation are unit-tested, and PromptEquivalenceTest proves the result is byte-identical to the 7.3.1 composition.
 *
 * Gathering (memories, retrieval, live evidence, consent reads) stays in the view model; it passes the outcome here.
 */
object ChatPromptAssembler {

    /** Consent for this answer (read once per answer by the caller). */
    data class Grants(
        val nameLocal: Boolean,            // assistant.preferences.local
        val nameOnline: Boolean,           // assistant.preferences.online
        val historyOnline: Boolean,        // assistant.chat_history.online
        val memoriesOnline: Boolean,       // assistant.memories.online (includes the memory switch)
        val docsConsented: Boolean,        // selected docs / workspace / knowledge: consent for this chat (+ Knowledge online)
        val attachmentConsented: Boolean,  // the attached document: consent for this file
    )

    data class Project(val name: String, val instructions: String, val usesMemory: Boolean)

    /** Document context already retrieved: texts of the local and online budgets. */
    data class Docs(
        val useRag: Boolean,
        val knowledge: Boolean,
        val workspaceName: String?,
        val workspacePartsPresent: Boolean,
        val localRagText: String,
        val onlineRagText: String,
        val workspaceLocalText: String,
        val workspaceOnlineText: String,
        val attachedLocal: PromptBuilder.Doc?,
        val attachedOnline: PromptBuilder.Doc?,
    )

    data class Inputs(
        val assistantName: String,
        val question: String,
        val history: List<PromptBuilder.Msg>,
        val memories: List<String>,                 // already limited by assistant.memories.local (and the memory switch)
        val userName: String,
        val grants: Grants,
        val effectiveInstructions: String,
        val intelligenceInstructions: String,
        val voiceInstruction: String?,              // null = not a voice turn
        val project: Project?,                      // a project (workspace) chat
        val historyWindow: Int,
        val staleWarning: String,
        val docs: Docs,
        val evidenceLocal: String?,                 // local: own records + public evidence
        val evidenceOnline: String?,                // online: public evidence only
    )

    data class Assembled(val local: List<PromptBuilder.Msg>, val online: List<PromptBuilder.Msg>, val memoriesUsed: List<String>)

    // ------------------------------------------------------------------ components
    /** Memories for this chat: none in a project that has memory off. */
    fun projectMemories(memories: List<String>, project: Project?): List<String> = if (project?.usesMemory == false) emptyList() else memories

    /** The instruction block: the user's own instructions, the focus rules, the spoken style of a voice turn, the project's instructions. */
    fun instructions(i: Inputs): String = listOf(i.effectiveInstructions, i.intelligenceInstructions, i.voiceInstruction.orEmpty(),
        i.project?.let { ai.abhify.android.workspace.ProjectStore.instructionBlock(it.name, it.instructions) }.orEmpty())
        .filter { it.isNotBlank() }.joinToString("\n\n")

    /** The companion layer (earlier-turn summary, follow-up context); [withHistory] false = built without the chat's history. */
    fun companion(i: Inputs, withHistory: Boolean): String =
        listOf(Companion.turn(i.question, if (withHistory) i.history else emptyList(), i.historyWindow), i.staleWarning)
            .filter { it.isNotBlank() }.joinToString("\n")

    /** Selected documents / workspace / knowledge as one numbered-source document, or null when there is none. */
    fun ragDoc(d: Docs, ragText: String, workspaceText: String): PromptBuilder.Doc? =
        if (!d.useRag && workspaceText.isBlank()) null else PromptBuilder.Doc(
            if (d.workspaceName != null) "your workspace \"${d.workspaceName}\"" else if (d.knowledge) "your knowledge (documents and saved items)"
            else if (d.useRag) "your selected documents" else "your own records on this phone",          // 9.6 dev.2: no documents, only records
            workspaceText.let { if (it.isBlank()) "" else it + "\n\n" } + (if (!d.useRag) "" else
                Library.CITE + "\n\n" + ragText.ifBlank { if (d.knowledge) "(Nothing in the user's knowledge matches this question. Say that " +
                    "their documents and saved knowledge don't contain it, then answer from general knowledge only if that is clearly marked.)"
                    else "(No section of the selected documents matches this question.)" }), false)

    /** Evidence placed before the document text (or alone). */
    fun withEvidence(d: PromptBuilder.Doc?, evidence: String?): PromptBuilder.Doc? = when {
        evidence == null -> d
        d == null -> PromptBuilder.Doc("recent web evidence", evidence, false)
        else -> d.copy(text = evidence + "\n\n" + d.text)
    }

    /** Local document: retrieval, else the attached file. */
    fun localDocument(i: Inputs): PromptBuilder.Doc? =
        withEvidence(ragDoc(i.docs, i.docs.localRagText, i.docs.workspaceLocalText) ?: i.docs.attachedLocal, i.evidenceLocal)

    /** Online document: private material only after consent; public evidence on top. */
    fun onlineDocument(i: Inputs): PromptBuilder.Doc? = withEvidence(
        if (i.docs.useRag || i.docs.workspacePartsPresent) (if (i.grants.docsConsented) ragDoc(i.docs, i.docs.onlineRagText, i.docs.workspaceOnlineText) else null)
        else if (i.grants.attachmentConsented) i.docs.attachedOnline else null, i.evidenceOnline)

    // ------------------------------------------------------------------ prompts
    fun local(i: Inputs): List<PromptBuilder.Msg> {
        val mems = projectMemories(i.memories, i.project)
        return PromptBuilder.buildNamed(i.assistantName, i.question, i.history, mems, if (i.grants.nameLocal) i.userName else "",
            custom = listOf(instructions(i), companion(i, withHistory = true)).filter { it.isNotBlank() }.joinToString("\n\n"),
            doc = localDocument(i), historyMessages = i.historyWindow)
    }

    /** What may leave the phone: recent chat only if allowed, memories only if allowed, the name only if allowed, documents only after consent. */
    fun online(i: Inputs): List<PromptBuilder.Msg> {
        val mems = projectMemories(i.memories, i.project)
        return PromptBuilder.buildNamed(i.assistantName, i.question, if (i.grants.historyOnline) i.history else emptyList(),
            if (i.grants.memoriesOnline) mems else emptyList(), if (i.grants.nameOnline) i.userName else "", onDevice = false,
            custom = listOf(instructions(i), companion(i, withHistory = i.grants.historyOnline)).filter { it.isNotBlank() }.joinToString("\n\n"),
            doc = onlineDocument(i), historyMessages = i.historyWindow)
    }

    fun assemble(i: Inputs): Assembled = Assembled(local(i), online(i), projectMemories(i.memories, i.project))

    // ------------------------------------------------------------------ final validation (defence in depth)
    /**
     * Problems in an online prompt: denied material that is present anyway. Empty = safe to send. The view model refuses to
     * send online when this is not empty (it never strips and sends: a non-empty result means a bug upstream).
     */
    fun validateOnline(i: Inputs, online: List<PromptBuilder.Msg>): List<String> {
        val system = online.firstOrNull()?.content.orEmpty()
        val out = ArrayList<String>()
        val name = i.userName.trim()
        if (!i.grants.nameOnline && name.length >= 2 && system.contains("The user's name is $name")) out += "name"
        if (!i.grants.memoriesOnline && projectMemories(i.memories, i.project).any { it.length >= 12 && system.contains(it) }) out += "memories"
        if (!i.grants.historyOnline && online.size > 2) out += "history"
        if (!i.grants.docsConsented) {
            listOf(i.docs.onlineRagText, i.docs.workspaceOnlineText, i.docs.localRagText, i.docs.workspaceLocalText)
                .filter { it.length >= 40 }.forEach { if (system.contains(it)) { out += "documents"; return@forEach } }
        }
        if (!i.grants.attachmentConsented) listOfNotNull(i.docs.attachedOnline, i.docs.attachedLocal)
            .filter { it.text.length >= 40 }.forEach { if (system.contains(it.text)) out += "attachment" }
        return out.distinct()
    }
}
