package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.intel.IntentCore
import ai.abhify.android.ui.AppViewModel
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.0 dev.1: the phone reproduces every shared intent case, and every page in destinations.json exists on the phone. */
@Suppress("UNCHECKED_CAST")
class Foundations100Test {
    private val root: File = run {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/intent_cases.json").isFile) d = d.parentFile
        d!!
    }
    private val dest = JSONObject(File("src/main/assets/destinations.json").readText())
    private val list = (0 until dest.getJSONArray("destinations").length()).map { dest.getJSONArray("destinations").getJSONObject(it) }
    private val destinations = list.map { o -> IntentCore.Destination(o.getString("id"), o.getString("label"),
        (0 until o.getJSONArray("words").length()).map { o.getJSONArray("words").getString(it) }) }

    @Test fun everyIntentCase() {
        val cases = (WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/intent_cases.json").readText())) as Map<String, Any?>)["cases"] as List<Map<String, Any?>>
        assertTrue(cases.size >= 30)
        for (c in cases) {
            val want = (c["intent"] as Map<String, Any?>?)?.mapValues { (k, v) -> if (k == "days") (v as Number).toInt() else v }
            assertEquals(c["text"].toString(), want, IntentCore.classify(c["text"] as String, destinations))
        }
    }

    @Test fun everyPhonePageExists() {
        assertEquals(JSONObject(File(root, "backend/destinations.json").readText()).toString(), dest.toString())       // the same list everywhere
        for (o in list) {
            val a = o.optString("android").takeIf { it.isNotEmpty() && it != "null" } ?: continue
            val (kind, name) = a.split(":")
            if (kind == "route") AppViewModel.Route.valueOf(name) else AppViewModel.Tab.valueOf(name)                   // throws when missing
        }
        assertTrue(list.count { !it.isNull("android") } >= 25)
    }
}
