package ai.abhify.android

import ai.abhify.android.backup.Backup
import ai.abhify.android.backup.RecoveryKit
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.util.concurrent.atomic.AtomicLong

/** 10.4.0 open item B4: heap used while a large Recovery Kit is built and opened again (synthetic data only).
 *  This is a MEASUREMENT, not a phone test: it runs in the PC's Java test runtime, so it shows how much memory the kit
 *  code itself needs for a given amount of data, not the phone's limit. Runs only with ABHIFY_MEASURE=1; writes
 *  build/recovery-kit-memory.json. */
class RecoveryKitMemoryMeasure {
    private val words = "tide pool starfish anemone kelp current harbour lighthouse ferry notebook kettle".split(' ')
    private fun text(n: Int, seed: Int) = buildString { var i = seed; while (length < n) { append(words[i % words.size]).append(' '); i = i * 31 + 7 and 0x7fffffff } }

    private fun tables(memories: Int, chats: Int, msgsPerChat: Int, msgChars: Int): Map<String, JSONArray> {
        val mem = JSONArray(); repeat(memories) { mem.put(JSONObject().put("id", it + 1).put("content", text(300, it)).put("category", "General").put("deleted", 0)) }
        val conv = JSONArray(); val msgs = JSONArray(); var id = 0
        repeat(chats) { c ->
            conv.put(JSONObject().put("id", c + 1).put("title", "synthetic chat ${c + 1}").put("deleted", 0))
            repeat(msgsPerChat) { m -> msgs.put(JSONObject().put("id", ++id).put("conversation_id", c + 1).put("role", if (m % 2 == 0) "user" else "assistant").put("content", text(msgChars, id)).put("deleted", 0)) }
        }
        return mapOf("memories" to mem, "conversations" to conv, "messages" to msgs, "settings" to JSONArray().put(JSONObject().put("theme", "dark")))
    }

    private fun used(): Long = Runtime.getRuntime().let { it.totalMemory() - it.freeMemory() }
    private fun <T> peak(block: () -> T): Pair<T, Long> {
        System.gc(); Thread.sleep(200)
        val base = used(); val top = AtomicLong(base); var run = true
        val t = Thread { while (run) { top.accumulateAndGet(used(), ::maxOf); Thread.sleep(2) } }.apply { isDaemon = true; start() }
        val r = block(); run = false; t.join()
        top.accumulateAndGet(used(), ::maxOf)
        return r to (top.get() - base)
    }

    @Test fun measure() {
        assumeTrue(System.getenv("ABHIFY_MEASURE") == "1")
        val mb = 1024.0 * 1024.0
        val rows = JSONArray()
        val secret = "ABCD-EFGH-JKLM-NPQR-STUV-WXYZ-2345-6789-ABCD"      // TEST-ONLY passphrase-style secret (passphrase kit)
        val out = JSONObject().put("what", "Recovery Kit build + open, Java test runtime on the PC (not a phone), synthetic data")
            .put("jvm_max_heap_mb", Runtime.getRuntime().maxMemory() / (1024 * 1024)).put("rows", rows)
        val sizes = listOf("2 MB-class" to listOf(1000, 100, 20, 400), "10 MB-class" to listOf(5000, 500, 20, 500),
            "25 MB-class" to listOf(10000, 1000, 25, 500), "50 MB-class" to listOf(20000, 2000, 25, 500))
        for ((label, size) in sizes) {
            val row = JSONObject().put("data", label).put("memories", size[0]).put("chats", size[1]).put("messages", size[1] * size[2])
            try {
                var tb: Map<String, JSONArray>? = tables(size[0], size[1], size[2], size[3])
                row.put("data_json_mb", "%.1f".format(tb!!.values.sumOf { it.toString().length.toLong() } / mb))
                val (kit, buildPeak) = peak { RecoveryKit.build(tb!!, Backup.CATEGORIES.keys.toList(), "10.4.0", "passphrase", secret) }
                val n = tb.getValue("messages").length(); tb = null
                row.put("kit_backup_file_mb", "%.1f".format(kit.files.values.maxOf { it.size } / mb)).put("build_peak_heap_mb", "%.0f".format(buildPeak / mb))
                val (opened, openPeak) = peak { RecoveryKit.open(kit.files, secret, "passphrase") }
                assertEquals(n, opened.parsed.tables.getValue("messages").length())
                row.put("open_peak_heap_mb", "%.0f".format(openPeak / mb)).put("result", "ok")
            } catch (e: OutOfMemoryError) {
                row.put("result", "OUT OF MEMORY with a ${Runtime.getRuntime().maxMemory() / (1024 * 1024)} MB heap")
            }
            rows.put(row)
            File("build/recovery-kit-memory.json").writeText(out.toString(1))
            System.gc()
        }
        println(out.toString(1))
    }
}
