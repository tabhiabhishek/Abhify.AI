package ai.abhify.android

import ai.abhify.android.backup.Backup
import ai.abhify.android.backup.BackupException
import ai.abhify.android.backup.BackupSchedule
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/**
 * 10.1 (owner): backups on the phone are encrypted by default, checked before "saved", scheduled backups never write
 * plain text, the key settings are bounded, and backups made by 9.x still restore.
 */
class Backup101Test {
    private val tables = mapOf("memories" to JSONArray().put(JSONObject().put("id", 1).put("content", "fake memory")))
    private val plain = Backup.encode(tables, listOf("Personal memory"), "9.9.0", now = 1_700_000_000_000)

    /** The file format 9.x wrote: the same JSON envelope, 210,000 rounds (or no "iterations" key at all, as in early files). */
    private fun nineX(p: ByteArray, pass: String, iter: Int? = 210_000): ByteArray {
        val rnd = SecureRandom(); val salt = ByteArray(16).also(rnd::nextBytes); val iv = ByteArray(12).also(rnd::nextBytes)
        val key = SecretKeySpec(SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(PBEKeySpec(pass.toCharArray(), salt, iter ?: 210_000, 256)).encoded, "AES")
        val ct = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, iv)) }.doFinal(p)
        val b = Base64.getEncoder()
        return JSONObject().put("format", Backup.ENCRYPTED).put("version", 1).put("kdf", "PBKDF2WithHmacSHA256").apply { iter?.let { put("iterations", it) } }
            .put("salt", b.encodeToString(salt)).put("iv", b.encodeToString(iv)).put("data", b.encodeToString(ct)).toString().toByteArray()
    }

    @Test fun newBackupsUse600kRoundsAndOpen() {
        val enc = Backup.encrypt(plain, "correct horse battery")
        assertEquals(600_000, JSONObject(String(enc)).getInt("iterations"))
        assertTrue(Backup.decode(enc, "correct horse battery").intact)
    }

    @Test fun backupsFrom9xStillRestore() {
        val old = nineX(plain, "correct horse battery")
        assertEquals("fake memory", Backup.decode(old, "correct horse battery").tables["memories"]!!.getJSONObject(0).getString("content"))
        val noKey = nineX(plain, "correct horse battery", iter = null)          // no "iterations" key: 210,000 is assumed
        assertTrue(Backup.decode(noKey, "correct horse battery").intact)
        assertTrue(Backup.decode(plain).intact)                                 // a 9.x backup saved without a passphrase
    }

    @Test fun roundsOutsideTheSafeRangeAreRefusedBeforeAnyWork() {
        val good = JSONObject(String(Backup.encrypt(plain, "correct horse battery")))
        for (bad in listOf(1, 99_999, 5_000_001, Int.MAX_VALUE)) {
            val t0 = System.nanoTime()
            val e = runCatching { Backup.decode(good.put("iterations", bad).toString().toByteArray(), "correct horse battery") }.exceptionOrNull()
            assertTrue("$bad rounds", e is BackupException && e.message!!.contains("safe range"))
            assertTrue("refused at once", System.nanoTime() - t0 < 2_000_000_000L)
        }
        assertTrue(runCatching { Backup.encrypt(plain, "correct horse battery", iter = 50_000) }.isFailure)
    }

    @Test fun checkAcceptsOnlyTheExactReadableFile() {
        val enc = Backup.encrypt(plain, "correct horse battery")
        assertNull(Backup.check(enc.copyOf(), enc, "correct horse battery"))
        assertNull(Backup.check(plain.copyOf(), plain, null))
        assertNotNull(Backup.check(null, enc, "correct horse battery"))
        assertNotNull(Backup.check(enc.copyOf(enc.size - 10), enc, "correct horse battery"))      // cut short
        val flipped = enc.copyOf().also { it[it.size / 2] = (it[it.size / 2].toInt() xor 1).toByte() }
        assertNotNull(Backup.check(flipped, enc, "correct horse battery"))                         // changed on disk
        assertTrue(Backup.check(enc, enc, "wrong passphrase!")!!.contains("Wrong passphrase"))
        val badSums = JSONObject(String(plain)).put("checksums", JSONObject().put("memories", "0")).toString().toByteArray()
        assertTrue(Backup.check(badSums, badSums, null)!!.contains("integrity"))
    }

    @Test fun scheduleNeedsAPassphrase() {
        val c = BackupSchedule(enabled = true, categories = listOf("Personal memory"), folderUri = "content://tree/x")
        assertEquals(BackupSchedule.NEED_PASSPHRASE, c.problem(hasPassphrase = false, driveConnected = false))
        assertNull(c.problem(hasPassphrase = true, driveConnected = false))
        assertNull(c.copy(enabled = false).problem(false, false))               // turning it off needs nothing
    }

    private val root = File("src/main/java/ai/abhify/android")

    @Test fun scheduledWorkerNeverWritesPlainTextAndChecksTheFile() {
        val work = File(root, "backup/BackupWork.kt").readText().substringAfter("override suspend fun doWork()").substringBefore("private fun writeToFolder")
        assertTrue(!work.contains("if (pass != null) bytes = Backup.encrypt"))
        assertTrue(work.contains("Scheduled backup paused: set a passphrase"))
        val write = work.indexOf("writeToFolder("); val check = work.indexOf("Backup.check("); val record = work.indexOf("addBackupRecord(", write)
        assertTrue("read back and checked before it is recorded", write in 0 until check && check < record)
        assertTrue(work.indexOf("pruneFolder(") > check)                        // retention only after the new file passed
    }

    @Test fun manualBackupNeedsAPassphraseOrAnExplicitChoiceAndIsCheckedBeforeHistory() {
        val state = File(root, "ui/V34State.kt").readText()
        assertTrue(state.contains("val plaintext = mutableStateOf(false)"))      // off by default
        val create = state.substringAfter("suspend fun create(").substringBefore("fun passFor")
        assertTrue(create.indexOf("require(") in 0 until create.indexOf("backupTables("))
        assertTrue(state.substringAfter("fun toDrive(").substringBefore("fun ").contains("forUpload = true"))   // Drive is never plain
        val screens = File(root, "ui/V34Screens.kt").readText()
        val saver = screens.substringAfter("private fun rememberBackupSaver").substringBefore("// ======")
        assertTrue(saver.indexOf("Backup.check(") in 0 until saver.indexOf("b.record("))
        val screen = screens.substringAfter("fun BackupScreen(").substringBefore("ScheduleCard(vm)")
        assertTrue(!screen.contains("b.record("))                                // History only after the check
        assertTrue(screen.contains("Save without encryption") && screen.contains("anyone who gets this file"))
        assertTrue(screens.contains("forget it, nobody can open the backup"))
    }

    @Test fun retentionIsSpelledOut() {   // 10.1 owner decision: keep-N (default 5) stays and is explained
        val card = File(root, "ui/V34Screens.kt").readText().substringAfter("Text(\"Keep the newest\")").substringBefore("OutlinedTextField(pass")
        assertTrue(card.contains("Keeps the newest \${cfg.keep} scheduled backups in each place (default 5)"))
        assertTrue(card.contains("saved and checked") && card.contains("Drive's trash") && card.contains("manual backups and other files are never touched"))
        assertTrue(File(root, "backup/Schedule.kt").readText().contains("val keep: Int = 5"))
    }

    @Test fun forgettingTheSchedulePassphrasePausesTheSchedule() {
        val f = File(root, "ui/V34State.kt").readText().substringAfter("fun forgetSchedulePassphrase()").substringBefore("fun backupNow")
        assertTrue(f.contains("copy(enabled = false)") && f.contains("ScheduledBackupWorker.apply"))
    }
}
