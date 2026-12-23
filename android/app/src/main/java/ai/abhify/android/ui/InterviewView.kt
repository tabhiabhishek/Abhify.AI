package ai.abhify.android.ui

import ai.abhify.android.learn.LearningCore

/** 9.8 dev.3: text for the course practice interview. Pure, so it is unit-tested. */
object InterviewView {
    /** "Scores so far, oldest first: 40% → 55% → 70% (going up)", or null with fewer than two scored interviews. */
    fun trendLine(oldestFirst: List<Int>): String? {
        if (oldestFirst.size < 2) return null
        val word = when (LearningCore.trend(oldestFirst.map { it.toDouble() }, 5.0)) { "up" -> "going up"; "down" -> "going down"; else -> "steady" }
        return "Scores so far, oldest first: ${oldestFirst.takeLast(8).joinToString(" → ") { "$it%" }} ($word)"
    }
}
