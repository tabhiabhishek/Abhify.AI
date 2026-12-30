package ai.abhify.android.model

import java.util.Locale

/**
 * 10.3 P8: "Best for…" in Model Hub: for each kind of task, the best INSTALLED phone model, with a one-line reason built only
 * from known facts (installed, fits this phone's memory, speed measured on this phone, the publisher's stated strengths).
 * When no installed model fits, a catalog model that would suit is named as text only. Pure ranking, unit-tested. Nothing is
 * ever switched or downloaded here (owner decision 3): "Use this" is a tap, for installed models only.
 */
object TaskAdvice {
    enum class Task(val label: String, val wants: String?, val prefersSpeed: Boolean) {
        CONVERSATION("Conversation", null, true),
        REASONING("Reasoning", "reasoning", false),
        CODING("Coding", "coding", false),
        DOCUMENTS("Documents", null, false),
        SUMMARIZATION("Summarization", null, true),
        RESEARCH("Research", null, false),
        HINDI("Hindi & Hinglish", "multilingual", false),
        TRANSLATION("Translation", "multilingual", false),
    }

    /** One catalog model as the ranking sees it. [fits]: passes this phone's compatibility check (RAM, Android, processor). */
    data class Model(val id: String, val name: String, val sizeMb: Int, val estimatedRuntimeMb: Int, val strengths: List<String>,
                     val installed: Boolean, val fits: Boolean, val tps: Double?, val validated: Boolean = true)

    data class Advice(val task: Task, val id: String?, val name: String?, val installed: Boolean, val reason: String)

    /** Measured slower than this on this phone: not advised (answers would crawl); the same floor as the chat suggestion. */
    const val MIN_TPS = 3.0

    private fun strengthWords(s: String) = when (s) { "multilingual" -> "supports Hindi"; "reasoning" -> "strong at reasoning"; "coding" -> "strong at coding"; else -> s }
    private fun gb(mb: Int) = "${Math.round(mb / 1024.0)} GB"

    private fun score(t: Task, m: Model): List<Double> = listOf(
        if (t.wants != null && t.wants in m.strengths) 1.0 else 0.0,
        if (t.prefersSpeed) (m.tps ?: 0.0) else m.estimatedRuntimeMb.toDouble(),             // speed for chat and summaries, capability otherwise
        if (t.prefersSpeed) -m.estimatedRuntimeMb.toDouble() else (m.tps ?: 0.0),
    )
    private val order = Comparator<List<Double>> { a, b -> a.indices.firstNotNullOfOrNull { i -> a[i].compareTo(b[i]).takeIf { it != 0 } } ?: 0 }

    fun advise(t: Task, models: List<Model>, totalRamMb: Int): Advice {
        val usable = models.filter { it.installed && it.fits && (it.tps == null || it.tps >= MIN_TPS) }
        val best = usable.maxWithOrNull { a, b -> order.compare(score(t, a), score(t, b)) }
        if (best != null) {
            val parts = mutableListOf("installed", "fits ${gb(totalRamMb)}")
            parts += best.tps?.let { String.format(Locale.ROOT, "%.0f tok/s measured", it) } ?: "speed not measured yet"
            if (t.wants != null && t.wants in best.strengths) parts += strengthWords(t.wants)
            else if (!t.prefersSpeed && usable.size > 1) parts += "the most capable installed model"
            else if (t.prefersSpeed && usable.size > 1 && best.tps != null) parts += "the fastest measured"
            var reason = parts.joinToString(" · ")
            if (t.wants != null && t.wants !in best.strengths) {
                val other = models.filter { !it.installed && it.fits && it.validated && t.wants in it.strengths }.minByOrNull { it.sizeMb }
                    ?: models.filter { !it.installed && it.fits && t.wants in it.strengths }.minByOrNull { it.sizeMb }
                if (other != null) reason += " · Not installed: ${other.name} (${other.sizeMb} MB) is ${strengthWords(t.wants)}"
            }
            return Advice(t, best.id, best.name, true, reason)
        }
        val pool = models.filter { !it.installed && it.fits }
        val cand = pool.filter { it.validated }.maxWithOrNull { a, b -> order.compare(score(t, a), score(t, b)) }
            ?: pool.maxWithOrNull { a, b -> order.compare(score(t, a), score(t, b)) }
        if (cand != null) return Advice(t, cand.id, cand.name, false, "Not installed: ${cand.name} (${cand.sizeMb} MB) would suit this" +
            (if (t.wants != null && t.wants in cand.strengths) " (${strengthWords(t.wants)})" else "") + ". Nothing is downloaded unless you choose it.")
        return Advice(t, null, null, false, "No phone model fits this phone for this. An online provider can answer instead.")
    }

    fun adviseAll(models: List<Model>, totalRamMb: Int): List<Advice> = Task.entries.map { advise(it, models, totalRamMb) }
}
