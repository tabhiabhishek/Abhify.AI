package ai.abhify.android.hub

/**
 * 9.6 dev.3 Home customisation (like the Windows app): every Home card can be hidden or moved, plus three cards built only
 * from records on this phone (a 7-day agenda from the app's own events, a learning progress line, a "recently changed" list).
 * Pure: no storage, no network. The phone's calendar is never read (no READ_CALENDAR): the agenda uses the app's own events.
 *
 * The hero (Ask box), "What's new", the model upgrade offer and the weekly memory card are not in the list: they show only when
 * they have something to say.
 */
object HomeLayout {
    const val PREF_ORDER = "home_order_v1"
    /** The existing 8.12 hidden-cards set (ids of hidden cards); kept as it is so earlier choices still apply. */
    const val PREF_HIDDEN = "home_hidden_v1"
    private const val DAY = 86_400_000L

    data class Card(val id: String, val title: String, val about: String)

    /** The default order = the 9.3.0 Home order, with the three new cards after "Today's plan". */
    val CARDS = listOf(
        Card("today_abhi", "Today with Abhi", "Top 3, agenda, focus, goals and habits as tiles."),
        Card("today_plan", "Today's plan", "Your plan for today from open to-dos, with the briefing."),
        Card("week_agenda", "Next 7 days", "Events from the app's own calendar for the coming week (never your phone's calendar)."),
        Card("learning", "Learning progress", "Cards due, your study plan and quiz score in one line."),
        Card("review", "Your review", "This month's highlights: study days, lessons, focus minutes and goals completed (10.0)."),
        Card("recent", "Recently changed", "Memories, documents, projects and study plans changed in the last 7 days."),
        Card("continue", "Continue working", "Your last chat, project, unfinished AI task and study plan in progress."),
        Card("suggestions", "Suggestions", "From your projects, to-dos, study and corrections on this phone."),
        Card("spaces", "Your spaces", "Chat, Study, Documents, Knowledge, Memory, Projects, AI tasks and Career."),
        Card("news", "News", "The last saved news (Home never fetches it)."),
        Card("phone_ai", "Phone AI", "The model on this phone and its state."),
        Card("shortcuts", "Shortcuts", "Pages you pinned to Home."),
    )
    private val IDS = CARDS.map { it.id }
    fun card(id: String) = CARDS.first { it.id == id }

    /** The saved order: unknown ids dropped, duplicates removed, cards added in a later version inserted at their default place. */
    fun order(saved: String?): List<String> {
        val out = saved.orEmpty().split(',').map { it.trim() }.filter { it in IDS }.distinct().toMutableList()
        IDS.forEachIndexed { i, id ->
            if (id in out) return@forEachIndexed
            val before = IDS.take(i).lastOrNull { it in out }
            out.add(if (before == null) 0 else out.indexOf(before) + 1, id)
        }
        return out
    }
    fun encode(order: List<String>) = order.joinToString(",")
    /** [id] one place up ([delta] = -1) or down (+1); unchanged at either end. */
    fun move(order: List<String>, id: String, delta: Int): List<String> {
        val i = order.indexOf(id); val j = i + delta
        if (i < 0 || j !in order.indices) return order
        return order.toMutableList().also { it[i] = it[j]; it[j] = id }
    }
    fun visible(order: List<String>, hidden: Set<String>) = order.filter { it !in hidden }

    // ------------------------------------------------------------------ 7-day agenda (the app's own events)
    data class Day(val iso: String, val label: String, val items: List<HubCore.Item>)
    /** Today and the next [days]-1 days that have events (empty days are left out). */
    fun weekAgenda(events: List<Map<String, Any?>>, now: Long, offsetMin: Int = 0, days: Int = 7): List<Day> {
        val t = HubCore.today(now, offsetMin)
        return (0 until days).mapNotNull { k ->
            val items = HubCore.agenda(events, now + k * DAY, offsetMin)
            if (items.isEmpty()) null else Day(HubCore.isoOf(t + k), dayLabel(k, t + k), items)
        }
    }
    private val WEEKDAYS = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    private fun dayLabel(k: Int, day: Long) = when (k) { 0 -> "Today"; 1 -> "Tomorrow"; else -> WEEKDAYS[HubCore.weekday(day)] + " " + HubCore.isoOf(day).substring(8).trimStart('0') }

    // ------------------------------------------------------------------ learning progress line
    data class Plan(val topic: String, val done: Int, val total: Int, val lastActivity: Long)
    /** One line, or null when there is nothing to show yet (the card is then not shown). */
    fun learningLine(dueCards: Int, decks: Int, plans: List<Plan>, quizCorrect: Int, quizAnswered: Int, coursesStarted: Int = 0, lessonsDone: Int = 0): String? {
        val parts = buildList {
            plans.filter { it.total > 0 }.maxByOrNull { it.lastActivity }?.let { p -> add("${p.topic}: ${HubCore.pct(p.done, p.total)}% (${p.done}/${p.total})") }
            if (lessonsDone > 0) add("$lessonsDone lesson${if (lessonsDone == 1) "" else "s"} done" + if (coursesStarted > 0) " in $coursesStarted course${if (coursesStarted == 1) "" else "s"}" else "")
            if (dueCards > 0) add("$dueCards card${if (dueCards == 1) "" else "s"} due") else if (decks > 0) add("all cards reviewed")
            if (quizAnswered > 0) add("quiz $quizCorrect/$quizAnswered")
        }
        return parts.takeIf { it.isNotEmpty() }?.joinToString(" · ")
    }

    // ------------------------------------------------------------------ recently changed
    enum class Kind(val glyph: String) { MEMORY("🧠"), DOCUMENT("📚"), PROJECT("🗂"), STUDY("🎓"), GOAL("🏁") }
    data class Change(val kind: Kind, val text: String, val at: Long)
    /** The newest changes of the last [days] days, at most [limit], newest first. */
    fun recent(changes: List<Change>, now: Long, days: Int = 7, limit: Int = 5): List<Change> =
        changes.filter { it.at in (now - days * DAY)..now && it.text.isNotBlank() }.sortedByDescending { it.at }.distinctBy { it.kind to it.text }.take(limit)
}
