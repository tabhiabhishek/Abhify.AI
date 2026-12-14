package ai.abhify.android

import ai.abhify.android.chat.ChatDb
import ai.abhify.android.chat.workspaces
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * 9.0 UI audit: the screen review showed "Personal" twice in Projects. On first use the default projects (Personal, Work)
 * were created by a check-then-insert that two screens could run at the same moment. Creating them is now one locked step.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class WorkspaceSeedConcurrencyTest {

    @Test fun manyScreensAskingAtOnceCreateTheDefaultsExactlyOnce() {
        repeat(5) { round ->
            val db = ChatDb(RuntimeEnvironment.getApplication(), "seed-race-$round.db")
            val threads = 12
            val start = CountDownLatch(1)
            val pool = Executors.newFixedThreadPool(threads)
            val results = (1..threads).map { pool.submit<List<String>> { start.await(); db.workspaces().map { it.name } } }
            start.countDown()
            val seen = results.map { it.get(20, TimeUnit.SECONDS) }
            pool.shutdown()
            assertEquals("round $round", listOf("Personal", "Work"), db.workspaces().map { it.name })
            seen.forEach { assertEquals("every caller sees the same two defaults (round $round)", listOf("Personal", "Work"), it) }
            db.close()
        }
    }

    @Test fun anExistingListIsNeverReseeded() {
        val db = ChatDb(RuntimeEnvironment.getApplication(), "seed-existing.db")
        val first = db.workspaces()
        assertEquals(first, db.workspaces())
        assertEquals(2, db.workspaces().size)
        db.close()
    }

    @Test fun theSeedingIsLocked() {
        val src = File("src/main/java/ai/abhify/android/chat/StudioDb.kt").readText()
        assertTrue(src.contains("fun ChatDb.workspaces(): List<Workspace> = synchronized(this) {"))
    }
}
