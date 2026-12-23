package ai.abhify.android.ui

import ai.abhify.android.learn.LearningCore

/** 9.8 dev.4: the text of the job check (what do I still need for this job?). Pure, so it is unit-tested. */
object JobCheckView {
    @Suppress("UNCHECKED_CAST")
    fun summary(match: Map<String, Any?>): String {
        val req = (match["required"] as? List<Map<String, Any?>>).orEmpty()
        val pct = (match["match"] as Number?)?.toInt()
        return if (pct == null) "No required skills were found in this job description."
        else "You have $pct% of the required skills (${req.count { it["status"] == "have" }} of ${req.size})."
    }

    /** "required · developing (55) · RAG pipelines, Generative & Agentic AI Engineer (not started)". */
    fun gapLine(g: LearningCore.Gap): String =
        (if (g.required) "required" else "nice to have") + " · " +
            (if (g.status == "weak") "developing" + (g.score?.let { " ($it)" } ?: "") else "not practised yet") + " · " +
            (g.link?.let { "${it.moduleTitle}, ${it.trackTitle}" + if (g.courseId == null) " (not started)" else "" } ?: "no course module teaches this yet")
}
