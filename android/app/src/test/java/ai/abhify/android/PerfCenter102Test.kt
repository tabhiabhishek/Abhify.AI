package ai.abhify.android

import ai.abhify.android.device.PerfCenter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.2 (P5): the phone's Performance Center history: numbers only, bounded, damaged values dropped, nothing invented. */
class PerfCenter102Test {
    private fun e(k: String, v: Double, t: Long = 1_000L, d: String? = null) = PerfCenter.Entry(k, v, t, d)

    @Test fun addKeepsTheNewestAndIgnoresNonMeasurements() {
        var list = emptyList<PerfCenter.Entry>()
        for (i in 1..(PerfCenter.MAX + 5)) list = PerfCenter.add(list, e("switch", i.toDouble(), i.toLong()))
        assertEquals(PerfCenter.MAX, list.size)
        assertEquals(6.0, list.first().v, 0.0)
        assertEquals(list, PerfCenter.add(list, e("switch", Double.NaN)))
        assertEquals(list, PerfCenter.add(list, e("cpu", 5.0)))            // unknown kind: not recorded
        assertEquals(list, PerfCenter.add(list, e("switch", -1.0)))
    }

    @Test fun encodeParseRoundTripAndDamagedValues() {
        val list = listOf(e("startup", 812.5, 5, null), e("model", 7.4, 6, "qwen · first words after 1.2 s"), e("switch", 16.0, 7, "HOME/STUDY"))
        assertEquals(list, PerfCenter.parse(PerfCenter.encode(list)))
        assertEquals(emptyList<PerfCenter.Entry>(), PerfCenter.parse("not json"))
        assertEquals(emptyList<PerfCenter.Entry>(), PerfCenter.parse(null))
        val mixed = """[{"k":"switch","v":12,"t":3},{"k":"x","v":1,"t":3},{"k":"switch","t":3},"junk"]"""
        assertEquals(listOf(e("switch", 12.0, 3)), PerfCenter.parse(mixed))
    }

    @Test fun summariesAndFormatting() {
        val list = listOf(e("switch", 10.0, 1), e("switch", 30.0, 2), e("switch", 20.0, 3), e("model", 8.0, 4))
        val s = PerfCenter.summarize(list, "switch")
        assertEquals(3, s.count); assertEquals(20.0, s.median!!, 0.0); assertEquals(20.0, s.last!!, 0.0); assertEquals(3L, s.lastAt)
        val none = PerfCenter.summarize(list, "startup")
        assertEquals(0, none.count); assertNull(none.median); assertNull(none.last)
        assertEquals(15.0, PerfCenter.median(listOf(10.0, 20.0))!!, 0.0)
        assertEquals("–", PerfCenter.fmtMs(null)); assertEquals("85 ms", PerfCenter.fmtMs(85.4)); assertEquals("1.4 s", PerfCenter.fmtMs(1400.0))
    }

    @Test fun phoneSourceRecordsOnlyNumbersAndNeedsNoPermission() {
        val root = generateSequence(File("").absoluteFile) { it.parentFile }.first { File(it, "app/src/main").exists() }
        val src = File(root, "app/src/main/java/ai/abhify/android/device/PerfCenter.kt").readText()
        val card = File(root, "app/src/main/java/ai/abhify/android/ui/PerfCenterCard.kt").readText()
        val manifest = File(root, "app/src/main/AndroidManifest.xml").readText()
        assertTrue(!src.contains("http") && !card.contains("http"))                     // nothing is sent anywhere
        assertTrue(card.contains("Not available") && card.contains("Clear history"))
        assertTrue(!manifest.contains("PACKAGE_USAGE_STATS") && !manifest.contains("READ_LOGS"))
        val router = File(root, "app/src/main/java/ai/abhify/android/ui/MainActivity.kt").readText()
        assertTrue(router.contains("PerfCenter.record(vm.g.prefs, \"startup\"") && router.contains("PerfCenter.record(vm.g.prefs, \"switch\""))
    }
}
