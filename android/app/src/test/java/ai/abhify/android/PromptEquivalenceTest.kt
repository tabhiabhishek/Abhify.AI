package ai.abhify.android

import ai.abhify.android.chat.ChatPromptAssembler
import ai.abhify.android.chat.ChatPromptAssembler.Docs
import ai.abhify.android.chat.ChatPromptAssembler.Grants
import ai.abhify.android.chat.ChatPromptAssembler.Inputs
import ai.abhify.android.chat.ChatPromptAssembler.Project
import ai.abhify.android.chat.PromptBuilder
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 7.3.2 prompt refactoring safety net.
 *
 * [legacy] is a verbatim copy of the 7.3.1 composition in AppViewModel.answer (captured BEFORE the refactor). The golden
 * file src/test/resources/prompt_fixtures_732.json was written from it before the view model changed. The new
 * ChatPromptAssembler must produce byte-identical local and online prompts for every fixture, denied context must be absent,
 * and each component is tested on its own.
 */
class PromptEquivalenceTest {
    companion object {
        val GOLDEN = File("src/test/resources/prompt_fixtures_732.json")
        const val MEM = "Become an LLM engineer MEMORY-SECRET-5521"
        const val NAME = "Markername Qx"
        const val RAG = "[S1] plans.txt: The launch code word is DOC-SECRET-3307 and the date is in May."
        const val WS = "Project brief: Zephyr Ledger objective ZEPHYR-STATUS-7731; open to-do TASK-SECRET-9902."
        const val ATTACH = "Attached report text ATTACH-SECRET-4410 with enough words to be meaningful here."
        val HISTORY = listOf(PromptBuilder.Msg("user", "earlier question HIST-SECRET-1111"), PromptBuilder.Msg("assistant", "earlier answer HIST-SECRET-2222"))

        /** The 7.3.1 composition, copied from AppViewModel.answer (local + online), expressed over the same inputs. */
        fun legacy(i: Inputs): Pair<List<PromptBuilder.Msg>, List<PromptBuilder.Msg>> {
            val ws = i.docs.workspaceName
            val knowledge = i.docs.knowledge
            val useRag = i.docs.useRag
            fun ragDoc(cText: String, wText: String) =
                if (!useRag && wText.isBlank()) null else PromptBuilder.Doc(if (ws != null) "your workspace \"${ws}\"" else if (knowledge) "your knowledge (documents and saved items)" else "your selected documents",
                    wText.let { if (it.isBlank()) "" else it + "\n\n" } + (if (!useRag) "" else
                        ai.abhify.android.docs.Library.CITE + "\n\n" + cText.ifBlank { if (knowledge) "(Nothing in the user's knowledge matches this question. Say that " +
                            "their documents and saved knowledge don't contain it, then answer from general knowledge only if that is clearly marked.)"
                            else "(No section of the selected documents matches this question.)" }), false)
            fun withWeb(d: PromptBuilder.Doc?, web: String?): PromptBuilder.Doc? = when {
                web == null -> d
                d == null -> PromptBuilder.Doc("recent web evidence", web, false)
                else -> d.copy(text = web + "\n\n" + d.text)
            }
            val project = i.project
            val mems = if (project?.usesMemory == false) emptyList() else i.memories
            val custom = listOf(i.effectiveInstructions, i.intelligenceInstructions, i.voiceInstruction ?: "",
                project?.let { ai.abhify.android.workspace.ProjectStore.instructionBlock(it.name, it.instructions) }.orEmpty())
                .filter { it.isNotBlank() }.joinToString("\n\n")
            val win = i.historyWindow
            val stale = i.staleWarning
            val history = i.history; val question = i.question
            val companionLocal = listOf(ai.abhify.android.chat.Companion.turn(question, history, win), stale).filter { it.isNotBlank() }.joinToString("\n")
            val companionOnline = listOf(ai.abhify.android.chat.Companion.turn(question, if (i.grants.historyOnline) history else emptyList(), win), stale)
                .filter { it.isNotBlank() }.joinToString("\n")
            val local = PromptBuilder.buildNamed(i.assistantName, question, history, mems, if (i.grants.nameLocal) i.userName else "", custom = listOf(custom, companionLocal).filter { it.isNotBlank() }.joinToString("\n\n"),
                doc = withWeb(ragDoc(i.docs.localRagText, i.docs.workspaceLocalText) ?: i.docs.attachedLocal, i.evidenceLocal), historyMessages = win)
            val onlinePrompt = PromptBuilder.buildNamed(i.assistantName, question, if (i.grants.historyOnline) history else emptyList(),
                if (i.grants.memoriesOnline) mems else emptyList(), if (i.grants.nameOnline) i.userName else "", onDevice = false,
                custom = listOf(custom, companionOnline).filter { it.isNotBlank() }.joinToString("\n\n"),
                doc = withWeb(if (useRag || i.docs.workspacePartsPresent) (if (i.grants.docsConsented) ragDoc(i.docs.onlineRagText, i.docs.workspaceOnlineText) else null)
                    else if (i.grants.attachmentConsented) i.docs.attachedOnline else null, i.evidenceOnline),
                historyMessages = win)
            return local to onlinePrompt
        }

        private val ALL = Grants(nameLocal = true, nameOnline = true, historyOnline = true, memoriesOnline = true, docsConsented = true, attachmentConsented = true)
        private val NONE = Grants(nameLocal = false, nameOnline = false, historyOnline = false, memoriesOnline = false, docsConsented = false, attachmentConsented = false)
        private val NO_DOCS = Docs(false, false, null, false, "", "", "", "", null, null)
        private fun base(g: Grants = ALL, docs: Docs = NO_DOCS, project: Project? = null, memories: List<String> = listOf(MEM), voice: String? = null,
                         evidenceLocal: String? = null, evidenceOnline: String? = null, stale: String = "", history: List<PromptBuilder.Msg> = HISTORY, q: String = "What should I study next?") =
            Inputs("Abhify", q, history, memories, NAME, g, "Answer briefly.", "Focus: learning.", voice, project, 8, stale, docs, evidenceLocal, evidenceOnline)

        /** Representative fixtures: plain, denied everything, documents, workspace, knowledge, attachment, voice, evidence, project memory off. */
        val FIXTURES: List<Pair<String, Inputs>> by lazy { listOf(
            "plain_all_granted" to base(),
            "all_online_denied" to base(NONE),
            "name_local_only" to base(ALL.copy(nameOnline = false)),
            "memories_local_only" to base(ALL.copy(memoriesOnline = false)),
            "history_local_only" to base(ALL.copy(historyOnline = false), q = "and why?"),
            "no_memories_granted_locally" to base(memories = emptyList()),
            "selected_docs_consented" to base(docs = Docs(true, false, null, false, RAG, RAG, "", "", null, null)),
            "selected_docs_not_consented" to base(ALL.copy(docsConsented = false), docs = Docs(true, false, null, false, RAG, RAG, "", "", null, null)),
            "selected_docs_no_match" to base(docs = Docs(true, false, null, false, "", "", "", "", null, null)),
            "knowledge_no_match" to base(docs = Docs(true, true, null, false, "", "", "", "", null, null)),
            "workspace_consented" to base(docs = Docs(true, false, "Zephyr Ledger", true, RAG, RAG, WS, WS, null, null),
                project = Project("Zephyr Ledger", "Use British spelling ZEPHYR-INSTR-4410", true)),
            "workspace_not_consented" to base(ALL.copy(docsConsented = false), docs = Docs(true, false, "Zephyr Ledger", true, RAG, RAG, WS, WS, null, null),
                project = Project("Zephyr Ledger", "Use British spelling ZEPHYR-INSTR-4410", true)),
            "workspace_parts_only" to base(docs = Docs(false, false, "Zephyr Ledger", true, "", "", WS, WS, null, null), project = Project("Zephyr Ledger", "", true)),
            "project_memory_off" to base(project = Project("Quiet", "No memories here", false)),
            "attachment_consented" to base(docs = Docs(false, false, null, false, "", "", "", "", PromptBuilder.Doc("report.pdf", ATTACH, true), PromptBuilder.Doc("report.pdf", ATTACH, true))),
            "attachment_not_consented" to base(ALL.copy(attachmentConsented = false), docs = Docs(false, false, null, false, "", "", "", "", PromptBuilder.Doc("report.pdf", ATTACH, true), PromptBuilder.Doc("report.pdf", ATTACH, true))),
            "evidence_local_and_online" to base(evidenceLocal = "Your records: TASK-SECRET-9902. [W1] Python 3.14 released.", evidenceOnline = "[W1] Python 3.14 released."),
            "evidence_with_docs" to base(docs = Docs(true, false, null, false, RAG, RAG, "", "", null, null), evidenceLocal = "[W1] news", evidenceOnline = "[W1] news"),
            "voice_turn_stale" to base(voice = "Answer in two short spoken sentences.", stale = "Note: this may be out of date."),
            "empty_history" to base(history = emptyList()),
        ) }

        fun toJson(m: List<PromptBuilder.Msg>) = JSONArray().apply { m.forEach { put(JSONObject().put("role", it.role).put("content", it.content)) } }
    }

    /** Writes the golden file from [legacy] if it doesn't exist yet (it was generated before the refactor and is kept). */
    @Test fun goldenFileExistsAndMatchesTheLegacyComposition() {
        if (!GOLDEN.exists()) {
            GOLDEN.parentFile.mkdirs()
            val o = JSONObject()
            FIXTURES.forEach { (name, i) -> val (l, on) = legacy(i); o.put(name, JSONObject().put("local", toJson(l)).put("online", toJson(on))) }
            GOLDEN.writeText(o.toString(1))
        }
        val g = JSONObject(GOLDEN.readText())
        assertEquals(FIXTURES.size, g.length())
        FIXTURES.forEach { (name, i) -> val (l, on) = legacy(i)
            assertEquals("$name local", g.getJSONObject(name).getJSONArray("local").toString(), toJson(l).toString())
            assertEquals("$name online", g.getJSONObject(name).getJSONArray("online").toString(), toJson(on).toString()) }
    }

    @Test fun assemblerIsByteIdenticalToTheCapturedPrompts() {
        val g = JSONObject(GOLDEN.readText())
        FIXTURES.forEach { (name, i) -> val a = ChatPromptAssembler.assemble(i)
            assertEquals("$name local", g.getJSONObject(name).getJSONArray("local").toString(), toJson(a.local).toString())
            assertEquals("$name online", g.getJSONObject(name).getJSONArray("online").toString(), toJson(a.online).toString()) }
    }

    @Test fun deniedContextNeverReachesTheOnlinePrompt() {
        FIXTURES.forEach { (name, i) ->
            val online = ChatPromptAssembler.online(i); val sys = online.first().content; val all = online.joinToString("\n") { it.content }
            if (!i.grants.nameOnline) assertFalse("$name name", sys.contains(NAME))
            if (!i.grants.memoriesOnline || i.project?.usesMemory == false) assertFalse("$name memory", all.contains("MEMORY-SECRET-5521"))
            if (!i.grants.historyOnline) assertFalse("$name history", all.contains("HIST-SECRET"))
            if (!i.grants.docsConsented) { assertFalse("$name docs", all.contains("DOC-SECRET-3307")); assertFalse("$name workspace", all.contains("ZEPHYR-STATUS-7731")) }
            if (!i.grants.attachmentConsented) assertFalse("$name attachment", all.contains("ATTACH-SECRET-4410"))
            assertFalse("$name local records", all.contains("Your records: TASK-SECRET-9902"))     // online evidence is public only
            assertTrue("$name validator", ChatPromptAssembler.validateOnline(i, online).isEmpty())
        }
    }

    @Test fun permittedContextIsKeptAndOrderIsStable() {
        val i = FIXTURES.first { it.first == "plain_all_granted" }.second
        val local = ChatPromptAssembler.local(i)
        assertEquals("system", local.first().role); assertEquals("user", local.last().role); assertEquals(i.question, local.last().content)
        val sys = local.first().content
        assertTrue(sys.indexOf("The user's name is $NAME") < sys.indexOf("The user's instructions for you:"))
        assertTrue(sys.indexOf("The user's instructions for you:") < sys.indexOf("Things the user asked you to remember:"))
        assertTrue(sys.contains(MEM) && sys.contains("running entirely on the user's own phone"))
        assertEquals(listOf("system", "user", "assistant", "user"), local.map { it.role })
        assertFalse(ChatPromptAssembler.online(i).first().content.contains("running entirely on the user's own phone"))
    }

    // ---- components
    @Test fun componentProjectMemories() {
        assertEquals(listOf(MEM), ChatPromptAssembler.projectMemories(listOf(MEM), null))
        assertEquals(emptyList<String>(), ChatPromptAssembler.projectMemories(listOf(MEM), Project("p", "", false)))
    }

    @Test fun componentInstructions() {
        val i = FIXTURES.first { it.first == "workspace_consented" }.second
        val s = ChatPromptAssembler.instructions(i)
        assertTrue(s.startsWith("Answer briefly.\n\nFocus: learning.") && s.contains("ZEPHYR-INSTR-4410"))
        assertEquals("Answer briefly.\n\nFocus: learning.", ChatPromptAssembler.instructions(FIXTURES.first().second))
    }

    @Test fun componentRagDocAndEvidence() {
        val d = Docs(true, true, null, false, "", "", "", "", null, null)
        assertTrue(ChatPromptAssembler.ragDoc(d, "", "")!!.text.contains("Nothing in the user's knowledge matches"))
        assertEquals(null, ChatPromptAssembler.ragDoc(NO_DOCS, "", ""))
        assertEquals("recent web evidence", ChatPromptAssembler.withEvidence(null, "[W1]")!!.name)
        assertEquals("[W1]\n\nx", ChatPromptAssembler.withEvidence(PromptBuilder.Doc("a", "x", false), "[W1]")!!.text)
    }

    @Test fun componentCompanionHonoursHistoryPermission() {
        val i = base(q = "and why?")
        assertFalse(ChatPromptAssembler.companion(i, withHistory = false).contains("HIST-SECRET"))
    }

    @Test fun validatorCatchesLeaks() {
        val i = base(NONE)
        val leaked = PromptBuilder.buildNamed("Abhify", i.question, HISTORY, listOf(MEM), NAME, onDevice = false)
        assertEquals(setOf("name", "memories", "history"), ChatPromptAssembler.validateOnline(i, leaked).toSet())
        val docsLeak = PromptBuilder.buildNamed("Abhify", i.question, emptyList(), emptyList(), "", onDevice = false, doc = PromptBuilder.Doc("x", RAG, false))
        assertTrue(ChatPromptAssembler.validateOnline(base(NONE, docs = Docs(true, false, null, false, RAG, RAG, "", "", null, null)), docsLeak).contains("documents"))
    }

    @Test fun viewModelUsesTheAssemblerAndRefusesInvalidOnlinePrompts() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(vm.contains("ai.abhify.android.chat.ChatPromptAssembler.assemble("))
        assertTrue(vm.contains("ChatPromptAssembler.validateOnline("))
        assertFalse(vm.contains("fun ragDoc("))                                  // the inline composition is gone
    }
}
