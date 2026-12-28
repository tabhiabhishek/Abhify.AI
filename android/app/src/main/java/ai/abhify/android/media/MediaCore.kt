package ai.abhify.android.media

/**
 * 9.9 Multimodal 2.0: the shared media rules (port of backend/media_core.py; backend/tests/data/media_cases.json pins
 * Python, JS and Kotlin). Pure functions, no I/O:
 * - clock, SRT and WebVTT times; reading and writing .srt / .vtt;
 * - transcript sections (pauses and topic changes, no model) and search with times;
 * - citations with page or time, and a check that each cited time exists in the transcript;
 * - CSV rows into a bar, line or pie chart series with a text summary;
 * - whether a model fits this device (memory, GPU memory, disk), with the reason.
 * Numbers are rounded half up, as in Python and JS.
 */
object MediaCore {
    const val SECTION_PAUSE = 4.0
    const val SECTION_MIN = 60.0
    const val SECTION_MAX = 600.0
    const val TOPIC_WINDOW = 3
    const val TOPIC_OVERLAP = 0.1
    const val TITLE_MAX = 60
    const val SEARCH_LIMIT = 50
    const val TRANSCRIPT_MAX_SEGMENTS = 20000
    const val CITE_TOLERANCE = 2.0
    const val CSV_MAX_ROWS = 500
    const val CHART_MAX_POINTS = 50
    const val CHART_MAX_SERIES = 4
    const val DISK_HEADROOM_GB = 1.0
    const val RAM_HEADROOM_GB = 2.0
    const val RAM_COMFORT_GB = 4.0

    data class Segment(val start: Double, val end: Double, val text: String)
    data class Transcript(val format: String, val timed: Boolean, val segments: List<Segment>)
    data class Section(val start: Double, val end: Double, val first: Int, val last: Int, val title: String, val time: String, val why: String)
    data class Match(val index: Int, val start: Double, val time: String, val text: String)
    data class Source(val name: String?, val kind: String? = null, val page: Int? = null, val start: Double? = null)
    data class Check(val ok: Boolean, val cited: List<Double>, val missing: List<Double>)
    data class Series(val name: String, val values: List<Double?>)
    data class Chart(val kind: String, val labels: List<String>, val series: List<Series>, val labelName: String, val truncated: Boolean, val skipped: Int, val text: String)
    data class Model(val name: String?, val memoryGb: Double, val downloadGb: Double = 0.0, val installed: Boolean = false)
    data class Device(val ramGb: Double, val vramGb: Double = 0.0, val diskFreeGb: Double? = null)
    data class Fit(val fits: Boolean, val comfortable: Boolean, val where: String?, val reason: String)

    private val STOP = """the and for are but not you your with this that from have has had was were will would can could should
there their they them then than what when where which who why how all any into out about over also just very more most
some such only own same too here hai hain kya aur bhi yeh woh nahi mein main toh""".split(Regex("\\s+")).toSet()
    private val WORD = Regex("[a-z0-9ऀ-ॿ]+")
    private val TAG = Regex("<[^>]*>|\\{\\\\[^}]*\\}")
    private val TIME = Regex("^(?:(\\d+):)?(\\d{1,2}):(\\d{1,2})(?:[.,](\\d{1,3}))?$")
    private val CITED = Regex("(?<![\\d:])(?:(\\d{1,2}):)?(\\d{1,2}):(\\d{2})(?![\\d:])")
    private val SENT = Regex("[.?!।](?:\\s|$)")
    private const val T_ = "(?:\\d+:)?\\d{1,2}:\\d{2}(?:[.,]\\d{1,3})?"
    private val STAMP = Regex("^(?:\\[($T_)\\]\\s*[-–—:]?\\s*|($T_)(?:\\s*[-–—:]\\s*|\\s+|$))(.*)$")
    private val DATE = Regex("^(\\d{4}([-/.]\\d{1,2}([-/.]\\d{1,2})?)?|\\d{1,2}[-/.]\\d{1,2}[-/.]\\d{2,4}|q[1-4]( \\d{4})?|\\d{4} ?q[1-4])$")
    private val MONTH = Regex("^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\\.?([ '-]?\\d{2,4})?$")
    private val GROUPED = Regex("^-?(\\d{1,3}(,\\d{3})+|\\d{1,2}(,\\d{2})+,\\d{3})(\\.\\d+)?$")
    private val PLAIN = Regex("^-?(\\d+(\\.\\d*)?|\\.\\d+)$")

    private fun p2(n: Long) = n.toString().padStart(2, '0')
    private fun flat(t: String?): String = (t ?: "").splitWhen { it.isWhitespace() }.filter { it.isNotEmpty() }.joinToString(" ")
    private fun String.splitWhen(isSep: (Char) -> Boolean): List<String> {
        val out = ArrayList<String>(); val b = StringBuilder()
        for (c in this) if (isSep(c)) { out.add(b.toString()); b.setLength(0) } else b.append(c)
        out.add(b.toString()); return out
    }

    fun numText(x: Double): String {
        val v = (Math.abs(x) * 10 + 0.5).toLong()
        val sign = if (x < 0 && v != 0L) "-" else ""
        return if (v % 10 == 0L) "$sign${v / 10}" else "$sign${v / 10}.${v % 10}"
    }

    fun words(text: String?): List<String> = WORD.findAll((text ?: "").lowercase()).map { it.value }.toList()
    private fun content(text: String) = words(text).filter { it.length >= 3 && it !in STOP }.toSet()

    private fun clean(text: String?): String {
        var t = TAG.replace(text ?: "", "")
        for ((a, b) in listOf("&nbsp;" to " ", "&lt;" to "<", "&gt;" to ">", "&quot;" to "\"", "&#39;" to "'", "&amp;" to "&")) t = t.replace(a, b)
        return flat(t)
    }

    // ---------------------------------------------------------------- times
    fun clock(seconds: Double): String {
        val s = maxOf(0L, seconds.toLong())
        return if (s >= 3600) "${s / 3600}:${p2(s % 3600 / 60)}:${p2(s % 60)}" else "${p2(s / 60)}:${p2(s % 60)}"
    }

    fun subTime(seconds: Double, vtt: Boolean = false): String {
        val ms = maxOf(0L, (seconds * 1000 + 0.5).toLong())
        return "${p2(ms / 3600000)}:${p2(ms % 3600000 / 60000)}:${p2(ms % 60000 / 1000)}${if (vtt) "." else ","}${(ms % 1000).toString().padStart(3, '0')}"
    }

    fun parseTime(text: String?): Double? {
        val m = TIME.matchEntire((text ?: "").trim()) ?: return null
        val h = m.groups[1]?.value; val mi = m.groupValues[2].toInt(); val s = m.groupValues[3].toInt()
        if (s > 59 || (h != null && mi > 59)) return null
        val ms = (m.groups[4]?.value ?: "0").padEnd(3, '0').toInt()
        return ((h?.toLong() ?: 0L) * 3600 + mi * 60 + s).toDouble() + ms / 1000.0
    }

    // ---------------------------------------------------------------- subtitles
    fun parseSubtitles(text: String?): List<Segment> {
        val t = (text ?: "").replace("\uFEFF", "").replace("\r\n", "\n").replace("\r", "\n")
        val out = ArrayList<Segment>()
        for (block in t.split(Regex("\n[ \t]*\n"))) {
            val lines = block.split("\n").filter { it.isNotBlank() }
            val i = lines.indexOfFirst { "-->" in it }
            if (i < 0) continue
            val k = lines[i].indexOf("-->")
            val start = parseTime(lines[i].substring(0, k))
            val end = parseTime(flat(lines[i].substring(k + 3)).split(" ").first())
            val body = clean(lines.drop(i + 1).joinToString(" "))
            if (start == null || end == null || body.isEmpty()) continue
            out.add(Segment(start, maxOf(start, end), body))
        }
        return out.sortedBy { it.start }
    }

    /** A transcript from an imported .srt, .vtt or .txt (see media_core.parse_transcript). */
    fun parseTranscript(text: String?): Transcript {
        val t = (text ?: "").replace("\uFEFF", "").replace("\r\n", "\n").replace("\r", "\n")
        if ("-->" in t) {
            val subs = parseSubtitles(t)
            if (subs.isNotEmpty()) return Transcript(if (t.trimStart().startsWith("WEBVTT")) "vtt" else "srt", true, subs.take(TRANSCRIPT_MAX_SEGMENTS))
        }
        val timed = ArrayList<Triple<Double, Double, StringBuilder>>()
        for (line in t.split("\n")) {
            val ln = line.trim()
            if (ln.isEmpty()) continue
            val m = STAMP.matchEntire(ln)
            val start = m?.let { parseTime(it.groups[1]?.value ?: it.groups[2]?.value) }
            if (m != null && start != null) timed.add(Triple(start, start, StringBuilder(clean(m.groupValues[3]))))
            else if (timed.isNotEmpty()) timed.last().third.let { b -> val x = (b.toString() + " " + clean(ln)).trim(); b.setLength(0); b.append(x) }
        }
        val segs = timed.map { Segment(it.first, it.second, it.third.toString()) }.filter { it.text.isNotEmpty() }.sortedBy { it.start }
        if (segs.size >= 2) {
            val out = segs.mapIndexed { i, s -> if (i < segs.size - 1) s.copy(end = maxOf(s.start, segs[i + 1].start)) else s }
            return Transcript("timed_text", true, out.take(TRANSCRIPT_MAX_SEGMENTS))
        }
        var paras = t.split(Regex("\n[ \t]*\n")).map { clean(it) }.filter { it.isNotEmpty() }
        if (paras.size == 1) paras = t.split("\n").map { clean(it) }.filter { it.isNotEmpty() }
        return Transcript("text", false, paras.take(TRANSCRIPT_MAX_SEGMENTS).map { Segment(0.0, 0.0, it) })
    }

    private fun usable(segments: List<Segment>) = segments.filter { flat(it.text).isNotEmpty() }
    private fun vttText(t: String) = flat(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    fun toSrt(segments: List<Segment>): String {
        val blocks = usable(segments).mapIndexed { i, s -> "${i + 1}\n${subTime(s.start)} --> ${subTime(s.end)}\n${flat(s.text)}" }
        return if (blocks.isEmpty()) "" else blocks.joinToString("\n\n") + "\n"
    }

    fun toVtt(segments: List<Segment>): String {
        val blocks = usable(segments).map { s -> "${subTime(s.start, true)} --> ${subTime(s.end, true)}\n${vttText(s.text)}" }
        return "WEBVTT\n\n" + blocks.joinToString("\n\n") + (if (blocks.isEmpty()) "" else "\n")
    }

    // ---------------------------------------------------------------- sections and search
    private fun title(text: String): String {
        var t = flat(text)
        SENT.find(t)?.let { t = t.substring(0, it.range.first + 1) }
        if (t.length <= TITLE_MAX) return t
        val cut = t.substring(0, TITLE_MAX - 1)
        val sp = cut.lastIndexOf(' ')
        return (if (sp > TITLE_MAX / 2) cut.substring(0, sp) else cut).trimEnd(' ', ',', ';', ':') + "…"
    }

    private fun overlap(a: List<Segment>, b: List<Segment>): Double {
        val wa = a.flatMap { content(it.text) }.toSet(); val wb = b.flatMap { content(it.text) }.toSet()
        if (wa.isEmpty() || wb.isEmpty()) return 1.0
        val both = wa.count { it in wb }
        return both.toDouble() / (wa.size + wb.size - both)
    }

    private fun section(segs: List<Segment>, a: Int, b: Int, why: String) =
        Section(segs[a].start, segs[b].end, a, b, title(segs[a].text), clock(segs[a].start), why)

    fun sections(segments: List<Segment>): List<Section> {
        val segs = usable(segments)
        if (segs.isEmpty()) return emptyList()
        val out = ArrayList<Section>()
        var first = 0
        for (i in 1 until segs.size) {
            val length = segs[i - 1].end - segs[first].start
            if (length < SECTION_MIN) continue
            val pause = segs[i].start - segs[i - 1].end >= SECTION_PAUSE
            val topic = i - first >= TOPIC_WINDOW && segs.size - i >= TOPIC_WINDOW &&
                overlap(segs.subList(i - TOPIC_WINDOW, i), segs.subList(i, i + TOPIC_WINDOW)) < TOPIC_OVERLAP
            if (pause || topic || length >= SECTION_MAX) {
                out.add(section(segs, first, i - 1, if (pause) "pause" else if (topic) "topic" else "length"))
                first = i
            }
        }
        out.add(section(segs, first, segs.size - 1, "end"))
        return out
    }

    fun search(segments: List<Segment>, query: String?, limit: Int = SEARCH_LIMIT): List<Match> {
        val q = (query ?: "").trim()
        val phrases = Regex("\"([^\"]+)\"").findAll(q).map { words(it.groupValues[1]).joinToString(" ") }.filter { it.isNotEmpty() }.toList()
        val rest = words(q.replace(Regex("\"[^\"]*\""), " "))
        if (phrases.isEmpty() && rest.isEmpty()) return emptyList()
        val out = ArrayList<Match>()
        for ((i, s) in segments.withIndex()) {
            val ws = words(s.text)
            val joined = " " + ws.joinToString(" ") + " "
            if (rest.all { it in ws } && phrases.all { " $it " in joined }) {
                out.add(Match(i, s.start, clock(s.start), clean(s.text)))
                if (out.size >= limit) break
            }
        }
        return out
    }

    // ---------------------------------------------------------------- citations
    fun cite(source: Source): String {
        val name = (source.name ?: "").ifEmpty { "Untitled" }.trim().ifEmpty { "Untitled" }
        val kind = source.kind ?: "document"
        val start = source.start
        return when {
            kind == "image_text" -> "$name, image text"
            kind == "video_scene" && start != null -> "$name, scene at ${clock(start)}"
            (kind == "transcript" || kind == "video_scene") && start != null -> "$name, ${clock(start)}"
            source.page != null -> "$name, page ${source.page}"
            else -> name
        }
    }

    fun citedTimes(text: String?): List<Double> {
        val out = ArrayList<Double>()
        for (m in CITED.findAll(text ?: "")) {
            val h = m.groups[1]?.value; val mi = m.groupValues[2].toInt(); val s = m.groupValues[3].toInt()
            if (s > 59 || (h != null && mi > 59)) continue
            val v = ((h?.toLong() ?: 0L) * 3600 + mi * 60 + s).toDouble()
            if (v !in out) out.add(v)
        }
        return out
    }

    fun checkTimes(text: String?, segments: List<Segment>, tolerance: Double = CITE_TOLERANCE): Check {
        val cited = citedTimes(text)
        val missing = cited.filter { t -> segments.none { it.start - tolerance <= t && t <= it.end + tolerance } }
        return Check(missing.isEmpty(), cited, missing)
    }

    // ---------------------------------------------------------------- charts from data
    private fun countOutsideQuotes(line: String, d: Char): Int {
        var n = 0; var q = false
        for (c in line) if (c == '"') q = !q else if (c == d && !q) n++
        return n
    }

    fun parseCsv(text: String?, maxRows: Int = CSV_MAX_ROWS): List<List<String>> {
        val t = (text ?: "").replace("\uFEFF", "").replace("\r\n", "\n").replace("\r", "\n")
        val firstLine = t.substringBefore('\n')
        var delim = ','; var best = -1
        for (d in listOf(',', ';', '\t')) {
            val n = countOutsideQuotes(firstLine, d)
            if (n > best || (n == best && d == ',')) { best = n; delim = d }
        }
        val rows = ArrayList<List<String>>()
        var row = ArrayList<String>(); val cell = StringBuilder(); var quoted = false
        var i = 0
        while (i < t.length) {
            val c = t[i]
            if (quoted) {
                if (c == '"') {
                    if (i + 1 < t.length && t[i + 1] == '"') { cell.append('"'); i++ } else quoted = false
                } else cell.append(c)
            } else if (c == '"' && cell.isBlank()) { cell.setLength(0); quoted = true }
            else if (c == delim) { row.add(cell.toString().trim()); cell.setLength(0) }
            else if (c == '\n') {
                row.add(cell.toString().trim())
                if (row.any { it.isNotEmpty() }) { rows.add(row); if (rows.size >= maxRows) return rows }
                row = ArrayList(); cell.setLength(0)
            } else cell.append(c)
            i++
        }
        row.add(cell.toString().trim())
        if (row.any { it.isNotEmpty() } && rows.size < maxRows) rows.add(row)
        return rows
    }

    fun number(cell: String?): Double? {
        var s = (cell ?: "").trim()
        val neg = s.startsWith("(") && s.endsWith(")") && s.length >= 2
        if (neg) s = s.substring(1, s.length - 1)
        for (ch in listOf("₹", "$", "€", "£", "%", " ", " ")) s = s.replace(ch, "")
        if (s.lowercase().startsWith("rs.")) s = s.substring(3)
        if (GROUPED.matches(s)) s = s.replace(",", "")
        if (!PLAIN.matches(s)) return null
        val v = s.toDouble()
        return if (neg) -v else v
    }

    /** Table rows from text read out of an image or pasted (see media_core.rows_from_lines). */
    fun rowsFromLines(text: String?, maxRows: Int = CSV_MAX_ROWS): List<List<String>> {
        val rows = ArrayList<List<String>>()
        for (line in (text ?: "").replace("\r\n", "\n").replace("\r", "\n").split("\n")) {
            val ln = Regex("(\\d) ,(\\d)").replace(line.trim(), "$1,$2")
            if (ln.isEmpty()) continue
            var cells = ln.split(Regex("\t| {2,}")).map { it.trim() }.filter { it.isNotEmpty() }
            if (cells.size < 2) {
                val toks = ln.split(Regex("\\s+"))
                var k = toks.size
                while (k > 0 && number(toks[k - 1]) != null) k--
                cells = when {
                    k < toks.size -> (if (k > 0) listOf(toks.take(k).joinToString(" ")) else emptyList()) + toks.drop(k)
                    rows.isEmpty() && toks.size > 1 -> toks
                    else -> listOf(ln)
                }
            }
            rows.add(cells)
            if (rows.size >= maxRows) break
        }
        return rows
    }

    /** Table rows from a workbook as Abhify reads it (see media_core.rows_from_cells). */
    fun rowsFromCells(text: String?, maxRows: Int = CSV_MAX_ROWS): List<List<String>> {
        val rows = ArrayList<List<String>>(); var sheets = 0
        val ref = Regex("^([A-Z]{1,3})\\d+=([\\s\\S]*)$")
        for (line in (text ?: "").replace("\r\n", "\n").split("\n")) {
            if (line.startsWith("[Sheet:")) { sheets++; if (sheets > 1) break; continue }
            val cells = HashMap<Int, String>()
            for (part in line.split(" | ")) {
                val m = ref.matchEntire(part.trim()) ?: continue
                var col = 0
                for (ch in m.groupValues[1]) col = col * 26 + (ch.code - 64)
                cells[col - 1] = m.groupValues[2].trim()
            }
            if (cells.isNotEmpty()) {
                rows.add(List(cells.keys.max() + 1) { cells[it] ?: "" })
                if (rows.size >= maxRows) break
            }
        }
        return rows
    }

    /** Pasted text or a .txt file (see media_core.rows_from_text). */
    fun rowsFromText(text: String?, maxRows: Int = CSV_MAX_ROWS): List<List<String>> {
        val t = text ?: ""
        val lines = t.replace("\r\n", "\n").replace("\r", "\n").split("\n").filter { it.isNotBlank() }
        if (lines.isNotEmpty() && '\t' !in t && !Regex("\\d").containsMatchIn(lines[0])) {
            val rows = parseCsv(t, maxRows)
            if (rows.size >= 2 && rows[0].size >= 2 && rows.all { it.size == rows[0].size }) return rows
        }
        return rowsFromLines(t, maxRows)
    }

    fun datelike(label: String?): Boolean {
        val s = (label ?: "").trim().lowercase()
        return DATE.matches(s) || MONTH.matches(s)
    }

    /** Null when no column holds numbers (Python's {"error": "no_numbers"}). */
    fun chartSeries(rowsIn: List<List<String?>>, kind: String? = null, maxPoints: Int = CHART_MAX_POINTS): Chart? {
        var rows = rowsIn.filter { r -> r.any { !it.isNullOrBlank() } }.map { r -> r.map { (it ?: "").trim() } }
        if (rows.isEmpty()) return null
        val width = rows.maxOf { it.size }
        rows = rows.map { it + List(width - it.size) { "" } }
        val header = rows.size > 1 && rows[0].drop(1).any { it.isNotEmpty() && number(it) == null } && rows[1].any { number(it) != null }
        val names = if (header) rows[0] else List(width) { "Column ${it + 1}" }
        val data = if (header) rows.drop(1) else rows
        fun numeric(col: Int): Boolean {
            val cells = data.map { it[col] }.filter { it.isNotEmpty() }
            return cells.isNotEmpty() && cells.count { number(it) != null } >= 0.8 * cells.size
        }
        var labelCol: Int? = (0 until width).firstOrNull { !numeric(it) }
        if (labelCol == null && width > 1 && data.count { datelike(it[0]) } >= 0.8 * data.size) labelCol = 0
        val numCols = (0 until width).filter { it != labelCol && numeric(it) }.take(CHART_MAX_SERIES)
        if (numCols.isEmpty()) return null
        var kept = data.filter { r -> numCols.any { number(r[it]) != null } }
        val skipped = data.size - kept.size
        val truncated = kept.size > maxPoints
        kept = kept.take(maxPoints)
        val labels = kept.mapIndexed { i, r -> (if (labelCol != null) r[labelCol] else (i + 1).toString()).ifEmpty { (i + 1).toString() } }
        val series = numCols.map { c -> Series(names[c].ifEmpty { "Column ${c + 1}" }, kept.map { number(it[c]) }) }
        val dated = labels.size >= 3 && labels.count { datelike(it) } >= 0.8 * labels.size
        val pieOk = series.size == 1 && series[0].values.all { (it ?: 0.0) >= 0 } && series[0].values.any { it != null && it != 0.0 }
        val k = when {
            kind == "pie" && pieOk -> "pie"
            kind == "bar" || kind == "line" -> kind
            dated -> "line"
            else -> "bar"
        }
        val labelName = if (labelCol != null) names[labelCol] else ""
        return Chart(k, labels, series, labelName, truncated, skipped, chartText(k, labels, series, labelName))
    }

    fun chartText(kind: String, labels: List<String>, series: List<Series>, labelName: String): String {
        val what = mapOf("bar" to "Bar chart", "line" to "Line chart", "pie" to "Pie chart").getValue(kind)
        val names = series.joinToString(", ") { it.name }
        val by = if (labelName.isNotEmpty()) " by $labelName" else ""
        val vals = series[0].values.withIndex().filter { it.value != null }
        if (vals.isEmpty()) return "$what of $names$by: no values."
        var hi = vals[0]; var lo = vals[0]
        for (p in vals) { if (p.value!! > hi.value!!) hi = p; if (p.value!! < lo.value!!) lo = p }
        val n = labels.size
        return "$what of $names$by, $n point${if (n != 1) "s" else ""}: highest ${labels[hi.index]} (${numText(hi.value!!)}), " +
            "lowest ${labels[lo.index]} (${numText(lo.value!!)})."
    }

    // ---------------------------------------------------------------- model fit
    fun modelFit(model: Model, device: Device): Fit {
        val need = model.memoryGb; val ram = device.ramGb; val vram = device.vramGb; val disk = device.diskFreeGb
        if (!model.installed && disk != null) {
            val want = model.downloadGb + DISK_HEADROOM_GB
            if (disk < want) return Fit(false, false, null, "Needs ${numText(want)} GB of free disk space; this device has ${numText(disk)} GB.")
        }
        if (need > 0 && vram >= need) return Fit(true, true, "gpu", "Runs on the graphics card (${numText(vram)} GB).")
        if (ram >= need + RAM_HEADROOM_GB) {
            val comfy = ram >= need + RAM_COMFORT_GB
            return Fit(true, comfy, "cpu", "Runs in memory (${numText(ram)} GB)${if (comfy) "" else "; other apps may slow down while it runs"}.")
        }
        return Fit(false, false, null, "Needs about ${numText(need + RAM_HEADROOM_GB)} GB of memory; this device has ${numText(ram)} GB.")
    }

    fun bestFit(models: List<Model>, device: Device): String? {
        val fits = models.map { it to modelFit(it, device) }
        return fits.firstOrNull { it.second.comfortable }?.first?.name ?: fits.firstOrNull { it.second.fits }?.first?.name
    }
}
