package ai.abhify.android

import ai.abhify.android.cloud.Http
import ai.abhify.android.cloud.HttpResult
import ai.abhify.android.cloud.NetworkException
import ai.abhify.android.privacy.GuardedHttp
import ai.abhify.android.privacy.PrivacyFirewall
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File

/** 9.0 AI Privacy Firewall on Android: the shared rule, the guarded provider gateway (fake network) and the wiring. Synthetic data. */
class PrivacyFirewall90Test {
    private fun root(): File { var d: File? = File("").absoluteFile; while (d != null && !File(d, "backend/tests/data/firewall_cases.json").isFile) d = d.parentFile; return d!! }

    @Test fun sharedCasesMatchTheReference() {
        val json = File(root(), "backend/tests/data/firewall_cases.json").readText()
        val (passed, failed) = PrivacyFirewall.selfTest(json)
        assertEquals(emptyList<String>(), failed)
        assertEquals(JSONObject(json).getJSONArray("cases").length(), passed)
        assertEquals(json, File("src/main/assets/privacy_cases.json").readText())         // the copy the app's self-test uses
    }

    /** A fake network: records everything that would have left the phone. */
    private class Recorder : Http {
        val sent = mutableListOf<String>()
        override fun request(method: String, url: String, headers: Map<String, String>, body: String?) = HttpResult(200, "{}").also { sent += url }
        override fun stream(url: String, headers: Map<String, String>, body: String, onLine: (String) -> Boolean): Int { sent += url; return 200 }
    }

    private fun chatBody(vararg texts: String) = JSONObject().put("model", "m").put("messages", JSONArray(texts.mapIndexed { i, t ->
        JSONObject().put("role", if (i == 0) "system" else "user").put("content", t) })).toString()

    @Test fun gatewayBlocksUnknownHostsAndUnapprovedMessages() {
        val net = Recorder(); val http = GuardedHttp(net)
        fun blocked(block: () -> Unit) = try { block(); false } catch (e: NetworkException) { true }
        assertTrue(blocked { http.request("GET", "https://collector.evil.example/x", emptyMap(), null) })                      // R16
        assertTrue(blocked { http.stream("https://api.groq.com/openai/v1/chat/completions", emptyMap(), chatBody("sys", "my email is a@b.example")) { true } })   // not approved
        assertEquals(emptyList<String>(), net.sent)                                                                             // nothing left
        http.request("GET", "https://api.groq.com/openai/v1/models", emptyMap(), null)                                           // model list: no user text
        PrivacyFirewall.approve(listOf("You are Abhi.", "Explain recursion."))
        http.stream("https://api.groq.com/openai/v1/chat/completions", emptyMap(), chatBody("You are Abhi.", "Explain recursion.")) { true }
        assertEquals(2, net.sent.size)
        assertTrue(blocked { http.stream("https://api.groq.com/openai/v1/chat/completions", emptyMap(), chatBody("You are Abhi.", "Explain recursion!", "retry")) { true } })   // R15: a changed retry
        assertEquals(2, net.sent.size)
        val log = PrivacyFirewall.activity()
        assertTrue(log.any { it.destination == "collector.evil.example" && it.decision == "BLOCKED" })
        assertFalse(log.toString().contains("a@b.example"))                                                                      // R18: never content
    }

    @Test fun decisionsFollowTheBrief() {
        val q = { t: String -> PrivacyFirewall.decide(listOf(PrivacyFirewall.Item("user_message", t))) }
        assertTrue(q("What is the latest AI news today?").allowed)                                      // keywords alone never decide; public
        assertFalse(q("Remind me to pay my bill").allowed)                                               // uncertain -> local
        assertFalse(PrivacyFirewall.decide(listOf(PrivacyFirewall.Item("user_message", "hi"), PrivacyFirewall.Item("memory", "likes chess"))).allowed)   // R7
        assertFalse(PrivacyFirewall.decide(emptyList()).allowed)
    }

    @Test fun wiredIntoEveryOnlinePath() {
        val src = { f: String -> File("src/main/java/ai/abhify/android/$f").readText() }
        val hybrid = src("ai/HybridAi.kt")
        assertEquals(2, Regex("PrivacyFirewall.isApproved\\(messages.map").findAll(hybrid).count())       // providers + account server
        assertTrue(src("AppGraph.kt").contains("ProviderClient(ai.abhify.android.privacy.GuardedHttp(UrlHttp("))
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("val onlinePrompt = listOf(PromptBuilder.Msg(\"system\", generic"))          // strict: no name/history/memories/docs
        assertTrue(vm.contains("if (pfDecision.allowed) ai.abhify.android.privacy.PrivacyFirewall.approve(onlinePrompt.map { it.content })"))
        assertTrue(vm.contains(".filter { searchAllowed || !it.external }"))                                // search/live lookups gated
        assertTrue(vm.contains("ai.abhify.android.privacy.PrivacyFirewall.Item(\"document\", userOnline)"))   // tasks: user material
        assertTrue(src("ui/ManageScreens.kt").contains("PrivacyFirewallCard(vm)"))
        // no other code calls a provider or the server's AI directly
        val direct = File("src/main/java/ai/abhify/android").walk().filter { it.isFile && it.extension == "kt" }
            .filter { f -> f.readText().let { it.contains(".chatFull(") || it.contains("\"/api/v1/ai/chat\"") } }.map { it.name }.toSet()
        assertEquals(setOf("HybridAi.kt"), direct)                                                       // the only caller (Providers.kt only defines it)
        val manifest = File("src/main/AndroidManifest.xml").readText()                                     // R21: no new permissions
        assertEquals(setOf("android.permission.INTERNET", "android.permission.ACCESS_NETWORK_STATE", "android.permission.RECORD_AUDIO",
            "android.permission.POST_NOTIFICATIONS", "android.permission.FOREGROUND_SERVICE", "android.permission.FOREGROUND_SERVICE_DATA_SYNC",
            "android.permission.FOREGROUND_SERVICE_MICROPHONE"),                                           // 9.2.0-dev.5 (owner-approved background "Hey Abhi")
            Regex("android:name=\"(android\\.permission\\.[A-Z_]+)\"").findAll(manifest).map { it.groupValues[1] }.toSet())   // exactly the 8.x set
    }
}
