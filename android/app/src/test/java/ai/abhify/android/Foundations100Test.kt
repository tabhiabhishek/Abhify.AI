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
        val guide = (WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/intent_cases.json").readText())) as Map<String, Any?>)["guide"] as List<Map<String, Any?>>
        for (c in guide) assertEquals(c["text"].toString(), c["target"], IntentCore.guideTarget(c["text"] as String, destinations))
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

    /** 10.0 dev.2: the launcher and quick-access lists use the page list's icon and label (no more drift between them). */
    @Test fun launcherAndQuickAccessMatchThePageList() {
        val byKey = list.filter { !it.isNull("android") }.associateBy { it.getString("android") }
        fun want(key: String) = byKey[key]?.let { it.getString("icon") to (it.optString("label_android").ifEmpty { it.getString("label") }) }
        val ui = "src/main/java/ai/abhify/android/ui/"
        val launcher = Regex("LaunchItem\\(\"([^\"]*)\", \"([^\"]*)\", Accent\\.\\w+, (route|tab) = AppViewModel\\.\\w+\\.(\\w+)")
            .findAll(File(ui + "Aurora.kt").readText()).map { m -> "${m.groupValues[3]}:${m.groupValues[4]}" to (m.groupValues[1] to m.groupValues[2]) }.toList()
        val quick = Regex("Route\\.(\\w+) to \\(\"([^\"]*)\" to \"([^\"]*)\"\\)")
            .findAll(File(ui + "QuickAccess.kt").readText()).map { m -> "route:${m.groupValues[1]}" to (m.groupValues[2] to m.groupValues[3]) }.toList()
        assertTrue(launcher.size >= 25 && quick.size >= 15)
        val wrong = (launcher + quick).filter { (k, v) -> k != "tab:MORE" && want(k) != v }
        assertEquals(emptyList<Pair<String, Pair<String, String>>>(), wrong)
    }
}
