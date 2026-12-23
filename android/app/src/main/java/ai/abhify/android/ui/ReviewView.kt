package ai.abhify.android.ui

import ai.abhify.android.learn.LearningCore
import ai.abhify.android.learn.StudyData
import java.time.LocalDate
import java.time.format.TextStyle
import java.time.temporal.ChronoUnit
import java.util.Locale

/** 9.8 dev.2: the text of the review screens (four buttons, statistics, the next 7 days). Pure, so it is unit-tested. */
object ReviewView {
    /** A card's scheduler state; a card from before 9.8 starts from its old step (LearningCore.srsState). */
    fun state(c: StudyData.Card): LearningCore.State = LearningCore.srsState(mapOf("times_right" to c.timesRight, "done" to c.done, "lapses" to c.lapses,
        "ease" to c.srs.ease, "interval" to c.srs.interval, "reviews" to c.srs.reviews))

    fun label(grade: String) = grade.replaceFirstChar { it.uppercase() }

    /** When a card comes back: "today", "tomorrow", "8 days", "3 months". */
    fun whenText(due: String, today: String): String {
        val n = ChronoUnit.DAYS.between(LocalDate.parse(today), LocalDate.parse(due))
        return when {
            n <= 0 -> "today"
            n == 1L -> "tomorrow"
            n < 60 -> "$n days"
            else -> "${Math.round(n / 30.0)} months"
        }
    }

    fun statsLine(s: LearningCore.Stats): String =
        "Reviewed today ${s.today} · last 7 days ${s.last7} · remembered ${s.retention30?.let { "$it%" } ?: "–"} (last 30 days) · " +
            "streak ${s.streak} day${if (s.streak == 1) "" else "s"}"

    fun dayLabels(today: LocalDate, locale: Locale = Locale.getDefault()): List<String> =
        listOf("Today", "Tmrw") + (2..6).map { today.plusDays(it.toLong()).dayOfWeek.getDisplayName(TextStyle.SHORT, locale) }

    fun forecastText(next: List<Int>, labels: List<String>): String =
        next.mapIndexed { k, n -> "${if (k == 1) "Tomorrow" else labels.getOrElse(k) { "" }} $n" }.joinToString(", ")
}
