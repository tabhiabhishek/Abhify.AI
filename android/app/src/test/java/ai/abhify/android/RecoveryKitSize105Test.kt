package ai.abhify.android

import ai.abhify.android.backup.RecoveryKit
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.5.0 (B4 step 1, owner decision P3): large data is refused with a plain message before any kit work starts. */
class RecoveryKitSize105Test {
    private val mb = 1_048_576L

    @Test fun theEstimateIsTheBackupTextSize() {
        val rows = JSONArray().apply { repeat(100) { put(JSONObject().put("id", it).put("content", "x".repeat(200))) } }
        val est = RecoveryKit.estimateBytes(mapOf("memories" to rows))
        val real = rows.toString().length.toLong()
        assertTrue("estimate $est vs $real", est in real - 10..real + 10)
        assertEquals(2L, RecoveryKit.estimateBytes(mapOf("empty" to JSONArray())))
    }

    @Test fun smallDataPassesAndLargeDataGetsAPlainMessage() {
        assertNull(RecoveryKit.memoryProblem(5 * mb, 400 * mb))              // 60 MB needed
        assertNull(RecoveryKit.memoryProblem(30 * mb, 360 * mb))             // exactly 12 times
        val m = RecoveryKit.memoryProblem(100 * mb, 400 * mb)!!
        assertTrue(m, m.startsWith("Your data (about 100 MB) is too large to make a kit on this phone: it needs about 1200 MB of memory and the app can use about 400 MB. Nothing was changed."))
    }

    @Test fun theCheckRunsBeforeTheKitIsBuilt() {
        val s = File("src/main/java/ai/abhify/android/ui/RecoveryKitScreens.kt").readText().substringAfter("fun create(ctx: Context, tree: Uri)")
        val check = s.indexOf("RecoveryKit.memoryProblem(RecoveryKit.estimateBytes(tables)")
        assertTrue(check > 0 && check < s.indexOf("RecoveryKit.build(tables") && check < s.indexOf("RecoveryKitIo.write("))
        assertTrue("KitException(it, \"too-large\")" in s)
    }
}
