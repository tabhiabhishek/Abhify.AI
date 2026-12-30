package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.voice.VocabCore
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.3 P1: the phone reproduces every shared vocabulary case (backend/tests/data/vocab_cases.json) exactly. */
@Suppress("UNCHECKED_CAST")
class VocabCore103Test {
    private val root: File = run {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/vocab_cases.json").isFile) d = d.parentFile
        d!!
    }
    private val data = WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/vocab_cases.json").readText())) as Map<String, Any?>
    private val entries = data["entries"] as List<Map<String, Any?>>

    private fun resultMap(r: VocabCore.Result): Map<String, Any?> = mapOf("text" to r.text, "heard" to r.heard,
        "changes" to r.changes.map { mapOf("from" to it.from, "to" to it.to, "kind" to it.kind) },
        "skipped" to r.skipped.map { mapOf("from" to it.from, "options" to it.options) })

    @Test fun cleanAndHints() {
        assertEquals(data["clean"], VocabCore.cleanList(entries).map { it.toMap() })
        assertEquals(data["hint_terms"], VocabCore.hintTerms(entries))
    }

    @Test fun everyCorrection() {
        val cases = data["corrections"] as List<Map<String, Any?>>
        assertTrue(cases.size >= 8)
        for (c in cases) {
            val r = VocabCore.correct(c["text"] as String, entries)
            assertEquals(c["text"].toString(), c["result"], resultMap(r))
            assertEquals("explain: ${c["text"]}", c["explain"], VocabCore.explain(r))
        }
    }

    @Test fun everyValidation() {
        for (c in data["validate"] as List<Map<String, Any?>>) {
            val (clean, err) = VocabCore.validate(c["entry"] as Map<String, Any?>)
            assertEquals(c["entry"].toString(), c["clean"], clean?.toMap())
            assertEquals(c["entry"].toString(), c["error"], err)
        }
    }

    @Test fun alternativeResolvesAnAmbiguousPhraseOnlyWhenExactlyOneTermIsThere() {
        val r = VocabCore.correct("robbie said hello", entries)
        assertEquals(1, r.skipped.size)
        val a = VocabCore.preferAlternative(r, listOf("Ravi said hello"))
        assertEquals("Ravi said hello", a.text); assertTrue(a.skipped.isEmpty()); assertEquals("alternative", a.changes.single().kind)
        assertEquals(r, VocabCore.preferAlternative(r, listOf("Ravi and Rabi said hello")))
        assertEquals(r, VocabCore.preferAlternative(r, emptyList()))
        assertNull(VocabCore.explain(VocabCore.correct("nothing here", entries)))
    }
}
