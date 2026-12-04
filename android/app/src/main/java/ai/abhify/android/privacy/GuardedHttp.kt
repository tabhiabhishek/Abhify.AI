package ai.abhify.android.privacy

import ai.abhify.android.cloud.Http
import ai.abhify.android.cloud.HttpResult
import ai.abhify.android.cloud.NetworkException
import ai.abhify.android.cloud.StreamResult
import org.json.JSONObject

/**
 * 9.0 network gateway for online AI providers: wraps the provider client's HTTP. Only approved provider hosts can be reached,
 * and a request that carries chat messages is sent only if the AI Privacy Firewall approved exactly those message texts
 * (PrivacyFirewall.approve). Anything else fails closed and is recorded (destination and reason only).
 */
class GuardedHttp(private val inner: Http, private val allowedHosts: () -> Set<String> = { PrivacyFirewall.AI_HOSTS }) : Http {
    private fun check(url: String, body: String?) {
        val host = runCatching { java.net.URI(url).host?.lowercase().orEmpty() }.getOrDefault("")
        if (!PrivacyFirewall.hostAllowed(host, allowedHosts())) {
            val d = PrivacyFirewall.Decision(false, PrivacyFirewall.UNCERTAIN, listOf("DESTINATION_NOT_ALLOWED"))
            PrivacyFirewall.record(host.ifEmpty { "?" }, d); throw NetworkException(PrivacyFirewall.blockMessage(d))
        }
        if (body == null) return                                                // model lists: no user text
        val texts = runCatching {
            val msgs = JSONObject(body).optJSONArray("messages") ?: return@runCatching null
            (0 until msgs.length()).map { msgs.getJSONObject(it).optString("content") }
        }.getOrNull()
        if (texts == null) {                                                    // a body that isn't a chat request: not ours to send
            if (body.isBlank() || body == "{}") return
            val d = PrivacyFirewall.Decision(false, PrivacyFirewall.UNCERTAIN, listOf("NO_VALID_PASS"))
            PrivacyFirewall.record(host, d); throw NetworkException(PrivacyFirewall.blockMessage(d))
        }
        if (!PrivacyFirewall.isApproved(texts)) {
            val d = PrivacyFirewall.Decision(false, PrivacyFirewall.UNCERTAIN, listOf("NO_VALID_PASS"))
            PrivacyFirewall.record(host, d); throw NetworkException(PrivacyFirewall.blockMessage(d))
        }
    }

    override fun request(method: String, url: String, headers: Map<String, String>, body: String?): HttpResult { check(url, body); return inner.request(method, url, headers, body) }
    override fun stream(url: String, headers: Map<String, String>, body: String, onLine: (String) -> Boolean): Int { check(url, body); return inner.stream(url, headers, body, onLine) }
    override fun streamFull(url: String, headers: Map<String, String>, body: String, onLine: (String) -> Boolean): StreamResult { check(url, body); return inner.streamFull(url, headers, body, onLine) }
}
