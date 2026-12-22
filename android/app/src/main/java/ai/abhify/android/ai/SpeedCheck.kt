package ai.abhify.android.ai

import ai.abhify.android.agent.WorkflowCore

/**
 * 9.7 dev.5 phone Speed check (Model Hub → In use → Speed check): Benchmark's fixed test (unchanged), plus a 5-step agent
 * run timed on the same model (not saved as a workflow), compared with the owner's 9.6.0 Benchmark on their phone (the
 * 9.7 limit: model load, first token and tokens/s within 10 %, and no rise in memory while loaded). The comparison is made
 * only for the same model, context and threads on a real phone; an emulator is never compared. Numbers only; nothing is sent.
 */
object SpeedCheck {
    /** One Benchmark, as measured (first token and tokens/s: the average of the 3 runs, as Benchmark saves them). */
    data class Bench(val modelId: String, val context: Int, val threads: Int, val loadMs: Long, val firstTokenMs: Double, val tps: Double,
                     val peakMb: Int, val inUseMb: Int, val emulator: Boolean)

    /** The owner's 9.6.0 Benchmark (2026-12-22, Xiaomi 22041216I, Dimensity 8100, Android 14): the "before" numbers. */
    val BASELINE = Bench("qwen2.5-1.5b-instruct-q4_k_m", 2048, 4, 4000, (890.0 + 445.0 + 411.0) / 3, (19.2 + 26.9 + 27.3) / 3, 2506, 2214, false)
    const val LIMIT = 0.10
    const val MEMORY_NOISE = 0.02          // "no rise": within 2 % (the same model reports a few MB differently from run to run)

    data class Line(val label: String, val now: String, val before: String, val changePct: Int, val ok: Boolean)

    /** The model id of the baseline may be written with or without the file suffix. */
    fun sameSetup(b: Bench, base: Bench = BASELINE): Boolean =
        !b.emulator && b.modelId.lowercase().removeSuffix(".gguf") == base.modelId && b.context == base.context && b.threads == base.threads

    /** null when the setups differ (then only this phone's numbers are shown, never a comparison). */
    fun compare(b: Bench, base: Bench = BASELINE): List<Line>? {
        if (!sameSetup(b, base)) return null
        fun pct(now: Double, before: Double) = Math.round((now - before) / before * 100).toInt()
        return listOf(
            Line("Model load", "%.1f s".format(b.loadMs / 1000.0), "%.1f s".format(base.loadMs / 1000.0), pct(b.loadMs.toDouble(), base.loadMs.toDouble()),
                b.loadMs <= base.loadMs * (1 + LIMIT)),
            Line("First token (average of 3)", "%.0f ms".format(b.firstTokenMs), "%.0f ms".format(base.firstTokenMs), pct(b.firstTokenMs, base.firstTokenMs),
                b.firstTokenMs <= base.firstTokenMs * (1 + LIMIT)),
            Line("Tokens per second (average of 3)", "%.1f".format(b.tps), "%.1f".format(base.tps), pct(b.tps, base.tps), b.tps >= base.tps * (1 - LIMIT)),
            Line("Memory while loaded", "${b.inUseMb} MB", "${base.inUseMb} MB", pct(b.inUseMb.toDouble(), base.inUseMb.toDouble()),
                b.inUseMb <= base.inUseMb * (1 + MEMORY_NOISE)))
    }

    /** The 5-step agent run: Learning's writing steps on a fixed topic, each step given the one before (as a workflow does). */
    const val WORKFLOW_REQUEST = "Teach me what a neural network is, for a beginner."
    val WORKFLOW_STEPS = listOf("plan_study" to "Make a study plan", "lesson" to "Write a lesson", "quiz" to "Make a quiz",
        "summarise" to "Summarise", "write_report" to "Write the report")
    const val STEP_TOKENS = 96

    fun stepPrompt(cat: WorkflowCore.Catalog, i: Int, previous: String?): WorkflowCore.Prompt {
        val (type, title) = WORKFLOW_STEPS[i]
        val inputs = previous?.let { listOf((WORKFLOW_STEPS[i - 1].second) to it) }.orEmpty()
        return WorkflowCore.stepPrompt(cat, WORKFLOW_REQUEST, WorkflowCore.Step("s$i", type, title, emptyMap(), emptyList()), inputs, 1200)
    }

    fun report(benchText: String, b: Bench?, stepMs: List<Long>, at: String): String = buildString {
        appendLine("Abhify Speed check · 9.7 · $at")
        appendLine(benchText.trim())
        appendLine()
        if (stepMs.isNotEmpty()) {
            appendLine("5-step agent run (Learning's writing steps, up to $STEP_TOKENS tokens each, not saved): total %.1f s".format(stepMs.sum() / 1000.0))
            appendLine("Steps: " + stepMs.joinToString(" · ") { "%.1f s".format(it / 1000.0) })
        } else appendLine("5-step agent run: not run (the model couldn't start).")
        appendLine()
        val cmp = b?.let { compare(it) }
        when {
            b == null -> append("Compared with 9.6.0: not possible (the Benchmark didn't finish).")
            b.emulator -> append("Compared with 9.6.0: not done. This is an emulator; only a real phone is compared.")
            cmp == null -> append("Compared with 9.6.0: not done. The 9.6.0 numbers are for ${BASELINE.modelId}, context ${BASELINE.context}, ${BASELINE.threads} threads; this check used ${b.modelId}, context ${b.context}, ${b.threads} threads.")
            else -> {
                appendLine("Compared with your 9.6.0 Benchmark (limit: within 10 %, and no rise in memory while loaded):")
                cmp.forEach { l -> appendLine("${if (l.ok) "✓" else "✗"} ${l.label}: ${l.now} (9.6.0: ${l.before}, ${if (l.changePct >= 0) "+" else ""}${l.changePct} %)") }
                append(if (cmp.all { it.ok }) "Within the 9.7 limit." else "Outside the 9.7 limit on the lines marked ✗.")
            }
        }
    }
}
