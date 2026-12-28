package ai.abhify.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.json.JSONObject

/**
 * 10.0 dev.4 (approved plan 2.5, D8): Integrations on the phone. Every outside connection the phone can make (assets/connectors.json):
 * whether it is on, what leaves the phone, the Privacy Center switch that gates it, and the existing page where it is turned
 * off; plus the firewall's activity log (time, host, decision: never text). No plugins: nothing else can connect.
 */
object Integrations {
    data class Item(val id: String, val label: String, val risk: String, val dataOut: String, val goesTo: String, val cells: List<String>,
                    val disconnect: String, val state: String, val manage: AppViewModel.Route?)

    /** Where each connection is managed on the phone. */
    val MANAGE = mapOf("ai_providers" to AppViewModel.Route.PROVIDERS, "abhify_server" to AppViewModel.Route.CONNECTION,
        "web_search" to AppViewModel.Route.SETTINGS, "news_search" to AppViewModel.Route.SETTINGS, "weather" to AppViewModel.Route.SETTINGS,
        "currency" to AppViewModel.Route.SETTINGS, "model_downloads" to AppViewModel.Route.MODELS, "app_updates" to AppViewModel.Route.ABOUT,
        "google_drive" to AppViewModel.Route.DRIVE)
    val STATE = mapOf("on" to "On", "off" to "Off", "when_used" to "Only when you use it", "not_set_up" to "Not set up")
    val RISK = mapOf("read" to "Reads public information", "online" to "Sends your words online", "sync" to "Syncs your data")

    /** The phone's connections from the registry text, each with its [state] (pure; tested). */
    fun parse(json: String, state: (String) -> String): List<Item> {
        val arr = JSONObject(json).getJSONArray("connectors")
        return (0 until arr.length()).map { arr.getJSONObject(it) }.filter { o ->
            (0 until o.getJSONArray("platforms").length()).any { i -> o.getJSONArray("platforms").getString(i) == "android" }
        }.map { o ->
            val id = o.getString("id")
            val hosts = (0 until o.getJSONArray("hosts").length()).map { o.getJSONArray("hosts").getString(it) } + listOfNotNull(o.optString("dynamic").takeIf { it.isNotEmpty() && it != "null" })
            Item(id, o.getString("label"), o.getString("risk"), o.getString("data_out"), hosts.joinToString(", ").ifEmpty { "—" },
                (0 until o.getJSONArray("cells").length()).map { o.getJSONArray("cells").getString(it) }, o.getString("disconnect"), state(id), MANAGE[id])
        }
    }
}

private fun state(vm: AppViewModel, id: String): String {
    val c = vm.g.consent; val rt = vm.realtimeSettings()
    return when (id) {
        "ai_providers" -> if (c.allows("providers.access.online")) "on" else "off"
        "abhify_server" -> if (vm.g.prefs.getBoolean("server_enabled", false)) "on" else "off"
        "web_search", "news_search" -> if (rt.enabled) "on" else "off"
        "weather" -> if (rt.enabled && rt.weather) "on" else "off"
        "currency" -> if (rt.enabled && rt.fx) "on" else "off"
        "google_drive" -> if (c.allows("backup.cloud.online")) "on" else "off"
        else -> "when_used"
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun IntegrationsScreen(vm: AppViewModel) {
    val items = remember { runCatching { Integrations.parse(vm.g.context.assets.open("connectors.json").bufferedReader().use { it.readText() }) { state(vm, it) } }.getOrDefault(emptyList()) }
    val log = remember { ai.abhify.android.privacy.PrivacyFirewall.activity().reversed().take(50) }
    Column(Modifier.fillMaxSize()) {
        ScreenTitle("Integrations", { vm.back() })
        PageBody {
            Text("Every outside connection this phone can make, whether it is on, what leaves the phone and where to turn it off. There are no plugins: nothing else can connect.",
                style = MaterialTheme.typography.bodySmall)
            items.forEach { i ->
                Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                    Text("${i.label} · ${Integrations.STATE[i.state] ?: i.state}", style = MaterialTheme.typography.titleSmall)
                    Text(Integrations.RISK[i.risk] ?: i.risk, style = MaterialTheme.typography.bodySmall)
                    Text("What leaves the phone: ${i.dataOut}", style = MaterialTheme.typography.bodySmall)
                    Text("Goes to: ${i.goesTo}" + if (i.cells.isNotEmpty()) " · Privacy Center switch: ${i.cells.joinToString()}" else "", style = MaterialTheme.typography.bodySmall)
                    Text("To stop it: ${i.disconnect}", style = MaterialTheme.typography.bodySmall)
                    i.manage?.let { r -> FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) { OutlinedButton({ vm.go(r) }) { Text("Open its settings") } } }
                }
            }
            Text("Activity (no text or addresses are recorded)", style = MaterialTheme.typography.titleSmall)
            if (log.isEmpty()) Text("Nothing recorded yet.", style = MaterialTheme.typography.bodySmall)
            log.forEach { e ->
                Text("${java.text.DateFormat.getDateTimeInstance().format(java.util.Date(e.ts * 1000))} · ${e.destination} · ${e.decision}", style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}
