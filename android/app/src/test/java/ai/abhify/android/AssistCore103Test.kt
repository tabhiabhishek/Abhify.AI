package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.intel.AssistCore
import ai.abhify.android.intel.IntentCore
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.3 P5-P7: the phone reproduces every shared assist case (backend/tests/data/assist_cases.json) exactly. */
@Suppress("UNCHECKED_CAST")
class AssistCore103Test {
    private val root: File = run {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/assist_cases.json").isFile) d = d.parentFile
        d!!
    }
    private val data = WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/assist_cases.json").readText())) as Map<String, Any?>
    private val dest = JSONObject(File("src/main/assets/destinations.json").readText()).getJSONArray("destinations")
    private val destinations = (0 until dest.length()).map { dest.getJSONObject(it) }.map { o -> IntentCore.Destination(o.getString("id"), o.getString("label"),
        (0 until o.getJSONArray("words").length()).map { o.getJSONArray("words").getString(it) }) }

    /** Numbers compared as doubles (JSON 1 and 1.0 are the same value), maps and lists deeply. */
    private fun norm(v: Any?): Any? = when (v) {
        is Number -> v.toDouble()
        is Map<*, *> -> v.entries.associate { (k, x) -> k.toString() to norm(x) }
        is List<*> -> v.map { norm(it) }
        else -> v
    }

    private fun ctx(name: String): AssistCore.Ctx {
        val c = (data["ctx"] as Map<String, Any?>)[name] as Map<String, Any?>
        return AssistCore.Ctx((c["names"] as List<String>), (c["apps"] as List<Map<String, Any?>>).map { a ->
            AssistCore.App(a["id"] as String, a["label"] as String, a["words"] as List<String>) }, c["media"] as Boolean)
    }

    @Test fun everyUnderstandCase() {
        assertEquals(AssistCore.CLARIFY_BELOW, (data["clarify_below"] as Number).toDouble(), 0.0)
        val cases = data["cases"] as List<Map<String, Any?>>
        assertTrue(cases.size >= 40)
        for (c in cases) {
            val r = AssistCore.understand(c["text"] as String, destinations, ctx(c["ctx"] as String))
            assertEquals(c["text"].toString(), norm(c["result"]), norm(r))
            assertEquals("clarify: ${c["text"]}", c["clarify_needed"], AssistCore.needsClarify(r))
        }
    }

    @Test fun everyFollowupCase() {
        val cases = data["followups"] as List<Map<String, Any?>>
        assertTrue(cases.size >= 10)
        for (c in cases) {
            val r = AssistCore.resolveFollowup(c["q"] as String, c["prev_question"] as String?, c["prev_answer"] as String?)
            assertEquals(c["q"].toString(), norm(c["result"]), norm(r.toMap()))
        }
    }

    @Test fun wakeNamesAreStripped() {
        assertEquals("open my calendar.", AssistCore.stripWake("Hey Abhi! open my calendar."))
        assertEquals("what time is it", AssistCore.stripWake("Jarvis, what time is it", listOf("Jarvis")))
        assertEquals("Abhishek is here", AssistCore.stripWake("Abhishek is here"))
    }
}
