package ai.abhify.android.productivity

import java.time.DayOfWeek
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.temporal.TemporalAdjusters

/**
 * 7.4 local calendar import (.ics) on this phone: the same rules as backend/ics_core.py and frontend/ics-core.js (shared cases
 * in backend/tests/data/ics_cases.json). Pure. TZIDs are resolved only from the file's own VTIMEZONE so all platforms agree;
 * a TZID without one is kept as written and flagged tz_unresolved. An event is a Map with the same keys as the reference.
 */
object IcsCore {
    const val MAX_EVENTS = 5000
    private val DAYS = mapOf("MO" to 0, "TU" to 1, "WE" to 2, "TH" to 3, "FR" to 4, "SA" to 5, "SU" to 6)
    private val ISO = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss")
    private val RAW = DateTimeFormatter.ofPattern("yyyyMMdd'T'HHmmss")

    class Comp { var dtstart: LocalDateTime? = null; var to: Double? = null; var frm: Double? = null; var rrule: String? = null }
    class Tz(var id: String? = null, val components: MutableList<Comp> = ArrayList())

    fun unfold(text: String): List<String> {
        val out = ArrayList<String>()
        for (raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")) {
            if ((raw.startsWith(" ") || raw.startsWith("\t")) && out.isNotEmpty()) out[out.lastIndex] = out.last() + raw.substring(1)
            else if (raw.isNotBlank()) out += raw
        }
        return out
    }
    fun splitLine(line: String): Triple<String, Map<String, String>, String> {
        val i = line.indexOf(':'); val head = if (i >= 0) line.substring(0, i) else line; val value = if (i >= 0) line.substring(i + 1) else ""
        val parts = head.split(";"); val params = LinkedHashMap<String, String>()
        parts.drop(1).forEach { p -> val j = p.indexOf('='); params[(if (j >= 0) p.substring(0, j) else p).uppercase()] = (if (j >= 0) p.substring(j + 1) else "").trim('"') }
        return Triple(parts[0].uppercase(), params, value)
    }
    fun unescape(v: String): String = Regex("\\\\([nN\\\\;,])").replace(v) { m -> if (m.groupValues[1] == "n" || m.groupValues[1] == "N") "\n" else m.groupValues[1] }
    fun parseOffset(s0: String): Double {
        var s = s0.trim(); val sign = if (s.startsWith("-")) -1 else 1; s = s.trimStart('+', '-')
        return sign * (s.substring(0, 2).toInt() * 60 + s.substring(2, 4).toInt() + (if (s.length >= 6) s.substring(4, 6).toInt() / 60.0 else 0.0))
    }
    private fun local(v: String) = LocalDateTime.parse(v.take(15), RAW)
    private fun utc(l: LocalDateTime) = l.toInstant(ZoneOffset.UTC).toEpochMilli()
    private fun num(d: Double): Any = if (d == Math.floor(d)) d.toLong() else d

    private fun nthWeekday(year: Int, month: Int, byday: String): LocalDate {
        val m = Regex("^([+-]?\\d*)([A-Z]{2})$").matchEntire(byday)
        val n = m?.groupValues?.get(1)?.takeIf { it.isNotEmpty() && it != "+" && it != "-" }?.toInt() ?: 1
        val want = DayOfWeek.of((m?.let { DAYS[it.groupValues[2]] } ?: 6) + 1)
        val first = LocalDate.of(year, month, 1)
        return if (n > 0) first.with(TemporalAdjusters.nextOrSame(want)).plusWeeks((n - 1).toLong())
        else first.with(TemporalAdjusters.lastDayOfMonth()).with(TemporalAdjusters.previousOrSame(want)).minusWeeks((-n - 1).toLong())
    }
    private fun onsets(c: Comp, year: Int): List<LocalDateTime> {
        val start = c.dtstart!!; val rule = c.rrule ?: return listOf(start)
        val r = rule.split(";").filter { "=" in it }.associate { it.substringBefore("=") to it.substringAfter("=") }
        if (r["FREQ"] != "YEARLY" || "BYMONTH" !in r) return listOf(start)
        return listOf(year - 1, year).filter { it >= start.year }.map { y -> nthWeekday(y, r.getValue("BYMONTH").toInt(), r["BYDAY"] ?: "1SU").atTime(start.toLocalTime()) }
    }
    fun tzOffset(tz: Tz, l: LocalDateTime): Double {
        var best: LocalDateTime? = null; var off: Double? = null
        for (c in tz.components) for (o in onsets(c, l.year)) if (!o.isAfter(l) && (best == null || o.isAfter(best))) { best = o; off = c.to }
        return off ?: tz.components.minBy { it.dtstart!! }.frm!!
    }
    fun parseDuration(v: String): Duration? {
        val m = Regex("^([+-])?P(?:(\\d+)W)?(?:(\\d+)D)?(?:T(?:(\\d+)H)?(?:(\\d+)M)?(?:(\\d+)S)?)?$").matchEntire(v.trim()) ?: return null
        val n = (2..6).map { m.groupValues[it].ifEmpty { "0" }.toLong() }
        val d = Duration.ofDays(n[0] * 7 + n[1]).plusHours(n[2]).plusMinutes(n[3]).plusSeconds(n[4])
        return if (m.groupValues[1] == "-") d.negated() else d
    }

    private fun whenOf(value: String, params: Map<String, String>, tzs: Map<String, Tz>): MutableMap<String, Any?> {
        val v = value.trim()
        if (params["VALUE"] == "DATE" || Regex("^\\d{8}$").matches(v)) return mutableMapOf("all_day" to true, "date" to "${v.take(4)}-${v.substring(4, 6)}-${v.substring(6, 8)}")
        val l = local(v)
        if (v.endsWith("Z")) return mutableMapOf("all_day" to false, "local" to l.format(ISO), "offset" to 0L, "utc" to utc(l), "tzid" to "UTC")
        val tzid = params["TZID"]
        tzid?.let { tzs[it] }?.let { tz -> val off = tzOffset(tz, l)
            return mutableMapOf("all_day" to false, "local" to l.format(ISO), "offset" to num(off), "utc" to utc(l) - Math.round(off * 60_000), "tzid" to tzid) }
        return mutableMapOf("all_day" to false, "local" to l.format(ISO), "offset" to null, "utc" to null, "tzid" to tzid, "tz_unresolved" to (tzid != null))
    }
    private fun shift(w: Map<String, Any?>, d: Duration): Map<String, Any?> =
        if (w["all_day"] == true) mapOf("all_day" to true, "date" to LocalDate.parse(w["date"] as String).plusDays(d.toDays()).toString())
        else w + mapOf("local" to LocalDateTime.parse(w["local"] as String).plus(d).format(ISO), "utc" to (w["utc"] as Long?)?.plus(d.toMillis()))

    fun key(ev: Map<String, Any?>): String = (ev["uid"] as String?)?.let { "uid:$it" }
        ?: ("h:" + listOf((ev["title"] as String).lowercase().trim(), ev["start"].toString(), ev["end"].toString()).joinToString("|"))

    data class Result(val events: List<Map<String, Any?>>, val errors: List<Map<String, Any?>>, val name: String?)

    fun parse(text: String): Result {
        val lines = unfold(text)
        if (lines.isEmpty() || lines.none { it.uppercase().startsWith("BEGIN:VCALENDAR") })
            return Result(emptyList(), listOf(mapOf("index" to null, "message" to "This file isn't an iCalendar (.ics) file.")), null)
        val tzs = LinkedHashMap<String, Tz>(); val events = ArrayList<Map<String, Any?>>(); val errors = ArrayList<Map<String, Any?>>()
        val stack = ArrayList<String>(); var cur = ArrayList<Triple<String, Map<String, String>, String>>(); var comp = Comp(); var tz = Tz(); var name: String? = null; var n = 0
        loop@ for (line in lines) {
            val (prop, params, value) = splitLine(line)
            when {
                prop == "BEGIN" -> { val v = value.uppercase(); stack += v
                    when { v == "VEVENT" -> cur = ArrayList(); v == "VTIMEZONE" -> tz = Tz(); (v == "STANDARD" || v == "DAYLIGHT") && "VTIMEZONE" in stack -> comp = Comp() } }
                prop == "END" -> { val top = stack.removeLastOrNull()
                    when {
                        top == "VEVENT" -> { n += 1; val (ev, err) = event(cur, tzs, n)
                            if (err != null) errors += err else if (ev != null) events += ev
                            if (events.size >= MAX_EVENTS) { errors += mapOf("index" to n, "message" to "Only the first $MAX_EVENTS events were read."); break@loop } }
                        (top == "STANDARD" || top == "DAYLIGHT") && comp.dtstart != null -> tz.components += comp
                        top == "VTIMEZONE" && tz.id != null && tz.components.isNotEmpty() -> tzs[tz.id!!] = tz
                    } }
                else -> when (stack.lastOrNull()) {
                    "VEVENT" -> cur += Triple(prop, params, value)
                    "VTIMEZONE" -> if (prop == "TZID") tz.id = value.trim()
                    "STANDARD", "DAYLIGHT" -> when (prop) { "DTSTART" -> comp.dtstart = local(value.trim()); "TZOFFSETTO" -> comp.to = parseOffset(value)
                        "TZOFFSETFROM" -> comp.frm = parseOffset(value); "RRULE" -> comp.rrule = value.trim() }
                    "VCALENDAR" -> if (prop == "X-WR-CALNAME") name = unescape(value)
                }
            }
        }
        tzs.values.flatMap { it.components }.forEach { c -> if (c.frm == null) c.frm = c.to ?: 0.0; if (c.to == null) c.to = c.frm ?: 0.0 }
        return Result(events, errors, name)
    }

    private fun event(props: List<Triple<String, Map<String, String>, String>>, tzs: Map<String, Tz>, n: Int): Pair<Map<String, Any?>?, Map<String, Any?>?> {
        val p = LinkedHashMap<String, Pair<Map<String, String>, String>>()
        props.forEach { (k, params, v) -> p.putIfAbsent(k, params to v) }
        if ("RECURRENCE-ID" in p) return null to mapOf("index" to n, "message" to "A changed occurrence of a repeating event was skipped (the series itself is imported).")
        val ds = p["DTSTART"] ?: return null to mapOf("index" to n, "message" to "An event without a start time was skipped.")
        val start: Map<String, Any?>; val end: Map<String, Any?>
        try {
            start = whenOf(ds.second, ds.first, tzs)
            end = p["DTEND"]?.let { whenOf(it.second, it.first, tzs) }
                ?: p["DURATION"]?.let { parseDuration(it.second) }?.let { shift(start, it) }
                ?: shift(start, if (start["all_day"] == true) Duration.ofDays(1) else Duration.ZERO)
        } catch (e: Exception) { return null to mapOf("index" to n, "message" to "An event with an unreadable date was skipped (ValueError).") }
        val title = unescape(p["SUMMARY"]?.second ?: "").trim().ifEmpty { "(no title)" }.take(300)
        val ev = linkedMapOf<String, Any?>("uid" to p["UID"]?.second?.trim()?.ifEmpty { null }, "title" to title,
            "description" to unescape(p["DESCRIPTION"]?.second ?: "").take(5000), "location" to unescape(p["LOCATION"]?.second ?: "").take(300),
            "all_day" to start["all_day"], "start" to (start["date"] ?: start["local"]), "end" to (end["date"] ?: end["local"]),
            "start_utc" to start["utc"], "end_utc" to end["utc"], "offset" to start["offset"], "tzid" to start["tzid"],
            "tz_unresolved" to (start["tz_unresolved"] == true), "rrule" to p["RRULE"]?.second)
        val su = ev["start_utc"] as Long?; val eu = ev["end_utc"] as Long?
        if (su != null && eu != null && eu < su) return null to mapOf("index" to n, "message" to "\"$title\" ends before it starts and was skipped.")
        ev["key"] = key(ev)
        return ev to null
    }

    fun expand(ev: Map<String, Any?>, limit: Int = 20, until: String? = null): List<String> {
        val first = ev["start"] as String
        val rule = ev["rrule"] as String? ?: return listOf(first)
        val r = rule.split(";").filter { "=" in it }.associate { it.substringBefore("=") to it.substringAfter("=") }
        val freq = r["FREQ"] ?: ""; val interval = maxOf(1, (r["INTERVAL"] ?: "1").toInt())
        val count = r["COUNT"]?.takeIf { it.all(Char::isDigit) && it.isNotEmpty() }?.toInt()
        val stop = r["UNTIL"] ?: until?.replace("-", "")
        val isDate = ev["all_day"] == true
        val base = if (isDate) LocalDate.parse(first).atStartOfDay() else LocalDateTime.parse(first)
        fun fmt(d: LocalDateTime) = if (isDate) d.toLocalDate().toString() else d.format(ISO)
        val stopDt = stop?.let { LocalDate.parse("${it.take(4)}-${it.substring(4, 6)}-${it.substring(6, 8)}").plusDays(1).atStartOfDay() }
        val days = if (freq == "WEEKLY") (r["BYDAY"] ?: "").split(",").map { it.takeLast(2) }.mapNotNull { DAYS[it] }.sorted() else emptyList()
        val out = ArrayList<String>()
        var i = 0
        while (out.size < limit && i < 5000) {
            val cands: List<LocalDateTime> = when (freq) {
                "DAILY" -> listOf(base.plusDays((i * interval).toLong()))
                "WEEKLY" -> { val week = base.plusWeeks((i * interval).toLong()); val monday = week.minusDays(((week.dayOfWeek.value + 6) % 7).toLong())
                    if (days.isNotEmpty()) days.map { monday.plusDays(it.toLong()) } else listOf(week) }
                "MONTHLY" -> { val t = base.plusMonths((i * interval).toLong()); if (t.dayOfMonth == base.dayOfMonth) listOf(t) else emptyList() }
                "YEARLY" -> { val t = base.plusYears((i * interval).toLong()); if (t.dayOfMonth == base.dayOfMonth) listOf(t) else emptyList() }
                else -> return listOf(first)
            }
            for (c in cands) {
                if (c.isBefore(base)) continue
                if (stopDt != null && !c.isBefore(stopDt)) return out
                out += fmt(c)
                if ((count != null && out.size >= count) || out.size >= limit) return out
            }
            i++
        }
        return out
    }
}
