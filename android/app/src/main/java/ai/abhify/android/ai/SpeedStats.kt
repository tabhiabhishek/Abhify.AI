package ai.abhify.android.ai

import android.content.SharedPreferences
import ai.abhify.android.hub.HubStore
import org.json.JSONObject

/**
 * 8.8 speed by model on this phone: after each on-device answer, its speed (tokens per second, seconds to the first word)
 * updates a running average over that model's last [MAX_SAMPLES] answers. Numbers only, never content; kept in the app's
 * preferences and never sent. [update] is the same rule as backend/adaptive_core.speed_update (adaptive_cases.json "speed").
 */
object SpeedStats {
    const val MAX_SAMPLES = 50
    private const val KEY = "model_speed_v1"

    private fun r(x: Double, digits: Int): Double = java.math.BigDecimal(x).setScale(digits, java.math.RoundingMode.HALF_EVEN).toDouble()

    fun update(entry: Map<String, Any?>?, tps: Double?, firstS: Double?): Map<String, Any?> {
        val e = LinkedHashMap<String, Any?>(entry ?: mapOf("answers" to 0, "tps" to null, "first_s" to null))
        if (tps == null || tps <= 0) return e
        val answers = (e["answers"] as? Number)?.toInt() ?: 0
        val n = minOf(answers + 1, MAX_SAMPLES)
        val old = (e["tps"] as? Number)?.toDouble()
        e["tps"] = r(if (old == null) tps else old + (tps - old) / n, 2)
        if (firstS != null && firstS >= 0) {
            val of = (e["first_s"] as? Number)?.toDouble()
            e["first_s"] = r(if (of == null) firstS else of + (firstS - of) / n, 3)
        }
        e["answers"] = answers + 1
        return e
    }

    @Suppress("UNCHECKED_CAST")
    fun all(prefs: SharedPreferences): Map<String, Map<String, Any?>> = runCatching {
        (HubStore.fromJson(JSONObject(prefs.getString(KEY, "{}") ?: "{}")) as? Map<String, Map<String, Any?>>).orEmpty()
    }.getOrDefault(emptyMap())

    @Synchronized fun record(prefs: SharedPreferences, model: String?, tps: Double?, firstS: Double?) {
        if (model.isNullOrBlank() || tps == null || tps <= 0) return
        val m = all(prefs).toMutableMap()
        m[model] = update(m[model], tps, firstS) + ("at" to System.currentTimeMillis())
        prefs.edit().putString(KEY, HubStore.toJson(m).toString()).apply()
    }

    fun clear(prefs: SharedPreferences) = prefs.edit().remove(KEY).apply()
}
