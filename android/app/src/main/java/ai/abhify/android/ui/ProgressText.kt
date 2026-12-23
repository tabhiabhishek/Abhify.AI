package ai.abhify.android.ui

import ai.abhify.android.learn.LearningCore

/** 9.8 dev.5: the text of the Learning progress page (pure, so it is unit-tested). */
object ProgressText {
    private val TREND = mapOf("up" to "going up", "down" to "going down", "flat" to "steady")

    /** Calendar cell opacity by activity level 1-4 (0 is drawn as an empty cell). */
    fun alpha(level: Int): Float = when (level) { 1 -> 0.3f; 2 -> 0.5f; 3 -> 0.75f; else -> 1f }

    fun interviewLine(iv: LearningCore.InterviewOut): String =
        "${iv.scores.size} scored · last ${iv.scores.last()}%" + (iv.trend?.let { " · ${TREND[it]}" } ?: "")

    fun interviewText(iv: LearningCore.InterviewOut): String =
        "${iv.title} interview scores, oldest first: ${iv.scores.joinToString(", ") { "$it%" }}" + (iv.trend?.let { ", ${TREND[it]}" } ?: "") + "."
}
