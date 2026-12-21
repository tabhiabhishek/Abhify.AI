package ai.abhify.android.model

import android.content.SharedPreferences
import org.json.JSONObject

/**
 * 9.1 Phase 2: notices when the app was closed while a phone model was starting (Android stops the app when memory runs
 * out during a load, or a GPU driver crashes), so a model that keeps failing is not started again and again.
 *
 * A "starting" marker is written (synchronously) just before the native load and removed right after it returns. A marker
 * still present when the app next starts means that load never finished: the model's count goes up, and if the load used
 * the GPU, the GPU is switched off for it (the CPU is always the fallback). After [BLOCK_AFTER] interruptions in a row the
 * model is not started automatically; the user can try again from Model Hub. A load that finishes resets the count.
 * Only a model id, a count and a flag are kept. Not in backups (prefs keys outside the settings whitelist).
 */
object LoadGuard {
    const val PENDING = "load_pending_v1"            // "<model id>|gpu" or "<model id>|cpu"
    const val COUNTS = "load_interrupted_v1"          // {"<model id>": n}
    const val BLOCK_AFTER = 2

    data class Interrupted(val modelId: String, val gpu: Boolean, val count: Int)

    fun begin(prefs: SharedPreferences, modelId: String, gpu: Boolean) {
        prefs.edit().putString(PENDING, "$modelId|${if (gpu) "gpu" else "cpu"}").commit()   // must survive a kill a moment later
    }

    fun end(prefs: SharedPreferences, modelId: String, ok: Boolean) {
        val e = prefs.edit().remove(PENDING)
        if (ok) e.putString(COUNTS, counts(prefs).apply { remove(modelId) }.toString())
        e.commit()
    }

    /** Called once when the app starts. Returns the load that was interrupted last time, or null. */
    fun onAppStart(prefs: SharedPreferences): Interrupted? {
        val p = prefs.getString(PENDING, null) ?: return null
        val id = p.substringBefore('|')
        val gpu = p.substringAfter('|', "cpu") == "gpu"
        val c = counts(prefs)
        val n = c.optInt(id, 0) + 1
        prefs.edit().remove(PENDING).putString(COUNTS, c.put(id, n).toString()).commit()
        return if (id.isBlank()) null else Interrupted(id, gpu, n)
    }

    fun count(prefs: SharedPreferences, modelId: String): Int = counts(prefs).optInt(modelId, 0)
    fun blocked(prefs: SharedPreferences, modelId: String): Boolean = count(prefs, modelId) >= BLOCK_AFTER

    /** "Try again anyway" in Model Hub. */
    fun reset(prefs: SharedPreferences, modelId: String) {
        prefs.edit().putString(COUNTS, counts(prefs).apply { remove(modelId) }.toString()).commit()
    }

    private fun counts(prefs: SharedPreferences): JSONObject = runCatching { JSONObject(prefs.getString(COUNTS, "{}")!!) }.getOrDefault(JSONObject())
}
