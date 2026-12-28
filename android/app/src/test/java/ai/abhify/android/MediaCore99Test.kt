package ai.abhify.android

import ai.abhify.android.agent.WorkflowCore
import ai.abhify.android.media.MediaCore
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.io.File

/** 9.9 dev.1: the Kotlin port reproduces every shared case in backend/tests/data/media_cases.json. */
@Suppress("UNCHECKED_CAST")
class MediaCore99Test {
    private val root: File = run {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/media_cases.json").isFile) d = d.parentFile
        d!!
    }
    private val cases = WorkflowCore.plain(JSONObject(File(root, "backend/tests/data/media_cases.json").readText())) as Map<String, Any?>
    private fun list(k: String) = cases.getValue(k) as List<Map<String, Any?>>

    private fun num(v: Any?) = (v as Number).toDouble()
    private fun numOrNull(v: Any?) = (v as Number?)?.toDouble()
    private fun segs(v: Any?) = (v as List<Map<String, Any?>>).map { MediaCore.Segment(num(it["start"]), num(it["end"]), it["text"] as String) }
    private fun segMaps(l: List<MediaCore.Segment>) = l.map { mapOf("start" to it.start, "end" to it.end, "text" to it.text) }
    private fun nums(v: Any?) = (v as List<Any?>).map { numOrNull(it) }

    @Test fun timeCases() {
        for (c in list("clock")) assertEquals(c.toString(), c["clock"], MediaCore.clock(num(c["seconds"])))
        for (c in list("sub_time")) {
            assertEquals(c.toString(), c["srt"], MediaCore.subTime(num(c["seconds"])))
            assertEquals(c.toString(), c["vtt"], MediaCore.subTime(num(c["seconds"]), true))
        }
        for (c in list("parse_time")) assertEquals(c.toString(), numOrNull(c["seconds"]), MediaCore.parseTime(c["text"] as String))
    }

    @Test fun subtitleCases() {
        for (c in list("subtitles")) assertEquals(c.toString(), segMaps(segs(c["segments"])), segMaps(MediaCore.parseSubtitles(c["text"] as String)))
        for (c in list("texts")) assertEquals(c.toString(), c["rows"], MediaCore.rowsFromText(c["text"] as String))
        for (c in list("cells")) assertEquals(c.toString(), c["rows"], MediaCore.rowsFromCells(c["text"] as String))
        for (c in list("lines")) assertEquals(c.toString(), c["rows"], MediaCore.rowsFromLines(c["text"] as String))
        for (c in list("transcripts")) {
            val want = c["transcript"] as Map<String, Any?>; val got = MediaCore.parseTranscript(c["text"] as String)
            assertEquals(c.toString(), listOf(want["format"], want["timed"], segMaps(segs(want["segments"]))), listOf(got.format, got.timed, segMaps(got.segments)))
        }
        for (c in list("write")) {
            val s = segs(c["segments"])
            assertEquals(c.toString(), c["srt"], MediaCore.toSrt(s)); assertEquals(c.toString(), c["vtt"], MediaCore.toVtt(s))
        }
    }

    @Test fun sectionAndSearchCases() {
        for (c in list("sections")) {
            val want = (c["sections"] as List<Map<String, Any?>>).map {
                MediaCore.Section(num(it["start"]), num(it["end"]), (it["first"] as Number).toInt(), (it["last"] as Number).toInt(), it["title"] as String, it["time"] as String, it["why"] as String)
            }
            assertEquals(c.toString(), want, MediaCore.sections(segs(c["segments"])))
        }
        for (c in list("search")) {
            val want = (c["matches"] as List<Map<String, Any?>>).map { MediaCore.Match((it["index"] as Number).toInt(), num(it["start"]), it["time"] as String, it["text"] as String) }
            assertEquals(c.toString(), want, MediaCore.search(segs(c["segments"]), c["query"] as String, (c["limit"] as Number).toInt()))
        }
    }

    @Test fun citationCases() {
        for (c in list("cite")) {
            val s = c["source"] as Map<String, Any?>
            val src = MediaCore.Source(s["name"] as String?, s["kind"] as String?, (s["page"] as Number?)?.toInt(), numOrNull(s["start"]))
            assertEquals(c.toString(), c["text"], MediaCore.cite(src))
        }
        for (c in list("check")) {
            val w = c["check"] as Map<String, Any?>
            assertEquals(c.toString(), MediaCore.Check(w["ok"] == true, nums(w["cited"]).map { it!! }, nums(w["missing"]).map { it!! }),
                MediaCore.checkTimes(c["text"] as String, segs(c["segments"])))
        }
    }

    @Test fun chartCases() {
        for (c in list("csv")) assertEquals(c.toString(), c["rows"], MediaCore.parseCsv(c["text"] as String))
        for (c in list("number")) assertEquals(c.toString(), numOrNull(c["number"]), MediaCore.number(c["cell"] as String))
        for (c in list("datelike")) assertEquals(c.toString(), c["datelike"], MediaCore.datelike(c["label"] as String))
        for (c in list("charts")) {
            val got = MediaCore.chartSeries(c["rows"] as List<List<String?>>, c["kind"] as String?, (c["max_points"] as Number).toInt())
            val w = c["chart"] as Map<String, Any?>
            if (w.containsKey("error")) { assertNull(c.toString(), got); continue }
            val series = (w["series"] as List<Map<String, Any?>>).map { MediaCore.Series(it["name"] as String, nums(it["values"])) }
            assertEquals(c.toString(), MediaCore.Chart(w["kind"] as String, w["labels"] as List<String>, series, w["label_name"] as String,
                w["truncated"] == true, (w["skipped"] as Number).toInt(), w["text"] as String), got)
        }
    }

    private fun model(m: Map<String, Any?>) = MediaCore.Model(m["name"] as String?, num(m["memory_gb"]), numOrNull(m["download_gb"]) ?: 0.0, m["installed"] == true)
    private fun device(d: Map<String, Any?>) = MediaCore.Device(num(d["ram_gb"]), numOrNull(d["vram_gb"]) ?: 0.0, numOrNull(d["disk_free_gb"]))

    @Test fun fitCases() {
        for (c in list("fit")) {
            val w = c["fit"] as Map<String, Any?>
            assertEquals(c.toString(), MediaCore.Fit(w["fits"] == true, w["comfortable"] == true, w["where"] as String?, w["reason"] as String),
                MediaCore.modelFit(model(c["model"] as Map<String, Any?>), device(c["device"] as Map<String, Any?>)))
        }
        for (c in list("best")) {
            val ms = (c["models"] as List<Map<String, Any?>>).map { model(it) }
            assertEquals(c.toString(), c["best"], MediaCore.bestFit(ms, device(c["device"] as Map<String, Any?>)))
        }
    }
}
