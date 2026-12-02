package ai.abhify.android.productivity

/**
 * 7.4 Focus Mode rules on this phone: the same rules as backend/focus_core.py and frontend/focus-core.js (shared cases in
 * backend/tests/data/focus_cases.json). A session is timestamps, never a running timer, so it survives the app being closed
 * or the phone restarting: [settle] completes a session whose time ran out meanwhile, at its real end time.
 */
object FocusCore {
    const val MIN = 60_000L
    const val DAY = 86_400_000L
    val DEFAULTS = mapOf("focus" to 25, "short_break" to 5, "long_break" to 15, "long_every" to 4)
    val KINDS = listOf("focus", "short_break", "long_break")

    data class Task(val type: String, val ref: String?, val title: String)
    data class Session(val id: String, val kind: String, val label: String, val task: Task?, val plannedMs: Long, val startedAt: Long,
                       val pausedTotalMs: Long = 0, val pausedAt: Long? = null, val endedAt: Long? = null, val state: String = "running")

    fun start(kind: String, minutes: Int, now: Long, sid: String, label: String = "", task: Task? = null): Session {
        require(kind in KINDS) { "Unknown session type." }
        require(minutes in 1..240) { "Choose between 1 and 240 minutes." }
        return Session(sid, kind, label.trim().take(120), task, minutes * MIN, now)
    }
    fun elapsed(s: Session, now: Long): Long {
        val end = s.endedAt ?: s.pausedAt ?: now
        return maxOf(0, minOf(s.plannedMs, end - s.startedAt - s.pausedTotalMs))
    }
    fun remaining(s: Session, now: Long) = s.plannedMs - elapsed(s, now)
    fun settle(s: Session, now: Long): Session =
        if (s.state == "running" && now - s.startedAt - s.pausedTotalMs >= s.plannedMs) s.copy(state = "completed", endedAt = s.startedAt + s.pausedTotalMs + s.plannedMs) else s
    fun pause(s0: Session, now: Long): Session { val s = settle(s0, now); return if (s.state == "running") s.copy(state = "paused", pausedAt = now) else s }
    fun resume(s: Session, now: Long): Session = if (s.state != "paused") s else s.copy(state = "running", pausedTotalMs = s.pausedTotalMs + (now - s.pausedAt!!), pausedAt = null)
    fun cancel(s0: Session, now: Long): Session {
        val s = settle(s0, now)
        if (s.state == "completed" || s.state == "cancelled") return s
        return s.copy(state = "cancelled", endedAt = now, pausedTotalMs = s.pausedTotalMs + (s.pausedAt?.let { now - it } ?: 0), pausedAt = null)
    }
    fun nextKind(history: List<Session>, settings: Map<String, Int> = DEFAULTS): String {
        val every = settings["long_every"] ?: 4
        val done = history.filter { it.state == "completed" }
        if (done.isEmpty() || done.last().kind != "focus") return "focus"
        var sinceLong = 0
        for (h in done.asReversed()) { if (h.kind == "long_break") break; if (h.kind == "focus") sinceLong++ }
        return if (sinceLong % every == 0) "long_break" else "short_break"
    }
    data class Stats(val todayMinutes: Int, val todaySessions: Int, val weekMinutes: Int, val weekSessions: Int, val week: List<Int>)
    fun stats(history: List<Session>, now: Long, offsetMin: Int = 0): Stats {
        fun day(ts: Long) = Math.floorDiv(ts + offsetMin * MIN, DAY)
        val today = day(now)
        val mins = LongArray(7); val sessions = IntArray(7)
        for (h in history) if (h.kind == "focus" && h.state == "completed" && h.endedAt != null) {
            val i = (today - day(h.endedAt)).toInt()
            if (i in 0..6) { mins[i] += Math.round(elapsed(h, h.endedAt).toDouble() / MIN); sessions[i]++ }
        }
        val week = (6 downTo 0).map { mins[it].toInt() }
        return Stats(mins[0].toInt(), sessions[0], week.sum(), sessions.sum(), week)
    }
}
