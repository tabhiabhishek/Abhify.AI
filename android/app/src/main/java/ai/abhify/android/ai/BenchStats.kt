package ai.abhify.android.ai

import android.content.SharedPreferences
import org.json.JSONObject

/**
 * 9.1 Benchmark records per phone model, measured on THIS phone by Model Hub → In use → Benchmark (never estimated):
 * load time, first token, tokens/s, peak app memory, memory given back after unloading, a long-context check, a Hindi
 * check, whether repeated runs were stable, the battery temperature and thermal status, and whether it ran on an emulator. Numbers only (no prompts or answers are kept). Not in backups.
 */
object BenchStats {
    private const val KEY = "bench_v1"

    data class Record(val loadMs: Long?, val firstTokenMs: Double?, val tps: Double?, val peakMb: Int?, val releasedMb: Int?,
                      val longContextOk: Boolean?, val hindiOk: Boolean?, val stable: Boolean?, val at: Long,
                      // 9.1 Phase 2: battery temperature before/after the test, Android's thermal status, and whether this was an emulator
                      val tempStartC: Double? = null, val tempEndC: Double? = null, val thermal: Int? = null, val emulator: Boolean? = null)

    /** Android's thermal status in words (PowerManager.THERMAL_STATUS_*). */
    fun thermalLabel(s: Int?): String = when (s) { null, -1 -> "unknown"; 0 -> "normal"; 1 -> "light"; 2 -> "moderate"; 3 -> "severe"
        4 -> "critical"; 5 -> "emergency"; 6 -> "shutdown"; else -> "level $s" }

    /** A benchmark on an emulator measures the computer, not a phone: such records are labelled, never used as phone numbers. */
    fun isEmulator(fingerprint: String?, hardware: String?, product: String?): Boolean {
        val f = fingerprint.orEmpty().lowercase(); val h = hardware.orEmpty().lowercase(); val p = product.orEmpty().lowercase()
        return f.startsWith("generic") || f.contains("/sdk_g") || f.contains("emulator") || h == "goldfish" || h == "ranchu" ||
            p.startsWith("sdk_") || p.contains("emulator") || p.contains("simulator")
    }
    fun isEmulator(): Boolean = isEmulator(android.os.Build.FINGERPRINT, android.os.Build.HARDWARE, android.os.Build.PRODUCT)

    /** Repeated runs are stable when every run wrote tokens and their speeds differ by less than 25 % from the average. */
    fun stable(tps: List<Double>): Boolean {
        if (tps.size < 2 || tps.any { it <= 0.0 }) return false
        val avg = tps.average()
        return tps.all { kotlin.math.abs(it - avg) / avg < 0.25 }
    }

    /** The Hindi check passes when at least half of the answer's letters are Devanagari (a script check, not a quality score). */
    fun hindiOk(answer: String): Boolean = answer.isNotBlank() && TaskRouter.devanagari(answer) >= 0.5

    const val CODE_WORD = "MANGO-73"
    /** The long-context check passes when the model repeats the code word given at the start of a long prompt. */
    fun longOk(answer: String): Boolean = answer.contains("73")

    /** A prompt of about 500 tokens with the code word at the start. */
    fun longPrompt(): String = "Remember this code word: $CODE_WORD.\n" +
        (1..40).joinToString(" ") { "Note $it: rivers carry water from the hills to the sea and feed the fields on the way." } +
        "\nWhat was the code word at the start? Answer with the code word only."

    /** The fixed workload of Benchmark and of the CPU/GPU comparison (the same prompt, so the numbers compare). */
    const val WORKLOAD_SYSTEM = "You are a concise AI tutor."
    const val WORKLOAD_USER = "Explain what a neural network is in about 100 words."

    // ---------------------------------------------------------------- 9.1 Phase 2: CPU vs GPU on the same workload
    private const val GPU_KEY = "gpu_cmp_v1"

    /** One side of the comparison, measured on this phone. memMb = app memory while the model was loaded. */
    data class Side(val loadMs: Long, val firstTokenMs: Double, val tps: Double, val memMb: Int)
    /** gpu == null: the GPU run failed to start. sameAnswer: the first 40 characters match (temperature 0). */
    data class GpuCompare(val cpu: Side, val gpu: Side?, val sameAnswer: Boolean, val gpuChosen: Boolean, val lite: Boolean, val at: Long)

    /** The rule Test GPU has used since 4.6: the GPU is chosen only when it gives the same answer and is more than 10 % faster. */
    fun gpuWins(cpuText: String, gpuText: String?, cpuTps: Double?, gpuTps: Double?): Boolean =
        gpuText != null && gpuText.take(40) == cpuText.take(40) && cpuTps != null && gpuTps != null && gpuTps > cpuTps * 1.1

    fun gpuAll(prefs: SharedPreferences): Map<String, GpuCompare> = runCatching {
        val o = JSONObject(prefs.getString(GPU_KEY, "{}")!!)
        fun side(j: JSONObject?) = j?.let { Side(it.getLong("loadMs"), it.getDouble("firstTokenMs"), it.getDouble("tps"), it.getInt("memMb")) }
        o.keys().asSequence().associateWith { k -> o.getJSONObject(k).let { r ->
            GpuCompare(side(r.getJSONObject("cpu"))!!, side(r.optJSONObject("gpu")), r.getBoolean("sameAnswer"), r.getBoolean("gpuChosen"),
                r.optBoolean("lite"), r.optLong("at"))
        } }
    }.getOrDefault(emptyMap())

    @Synchronized fun saveGpu(prefs: SharedPreferences, modelId: String, c: GpuCompare) {
        fun side(x: Side) = JSONObject().put("loadMs", x.loadMs).put("firstTokenMs", x.firstTokenMs).put("tps", x.tps).put("memMb", x.memMb)
        val o = runCatching { JSONObject(prefs.getString(GPU_KEY, "{}")!!) }.getOrDefault(JSONObject())
        o.put(modelId, JSONObject().put("cpu", side(c.cpu)).put("gpu", c.gpu?.let { side(it) }).put("sameAnswer", c.sameAnswer)
            .put("gpuChosen", c.gpuChosen).put("lite", c.lite).put("at", c.at))
        prefs.edit().putString(GPU_KEY, o.toString()).apply()
    }

    fun all(prefs: SharedPreferences): Map<String, Record> = runCatching {
        val o = JSONObject(prefs.getString(KEY, "{}")!!)
        o.keys().asSequence().associateWith { k -> o.getJSONObject(k).let { r ->
            fun d(n: String) = if (r.has(n) && !r.isNull(n)) r.getDouble(n) else null
            fun i(n: String) = if (r.has(n) && !r.isNull(n)) r.getInt(n) else null
            fun b(n: String) = if (r.has(n) && !r.isNull(n)) r.getBoolean(n) else null
            Record(if (r.has("loadMs") && !r.isNull("loadMs")) r.getLong("loadMs") else null, d("firstTokenMs"), d("tps"), i("peakMb"),
                i("releasedMb"), b("longContextOk"), b("hindiOk"), b("stable"), r.optLong("at"), d("tempStartC"), d("tempEndC"), i("thermal"), b("emulator"))
        } }
    }.getOrDefault(emptyMap())

    @Synchronized fun save(prefs: SharedPreferences, modelId: String, r: Record) {
        val o = runCatching { JSONObject(prefs.getString(KEY, "{}")!!) }.getOrDefault(JSONObject())
        o.put(modelId, JSONObject().put("loadMs", r.loadMs).put("firstTokenMs", r.firstTokenMs).put("tps", r.tps).put("peakMb", r.peakMb)
            .put("releasedMb", r.releasedMb).put("longContextOk", r.longContextOk).put("hindiOk", r.hindiOk).put("stable", r.stable).put("at", r.at)
            .put("tempStartC", r.tempStartC).put("tempEndC", r.tempEndC).put("thermal", r.thermal).put("emulator", r.emulator))
        prefs.edit().putString(KEY, o.toString()).apply()
    }
}
