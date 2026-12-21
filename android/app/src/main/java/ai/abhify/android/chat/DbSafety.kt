package ai.abhify.android.chat

import android.content.SharedPreferences
import android.database.DatabaseErrorHandler
import android.database.sqlite.SQLiteDatabase
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * 9.6 dev.1 (B7): the chat database is never lost to a corruption without a copy.
 *
 * Android's default [DatabaseErrorHandler] DELETES a database file it finds corrupt (and the app starts empty). Here the
 * damaged files are first copied to `files/damaged-databases/` (never uploaded, never deleted by the app); only when
 * that copy succeeded is the damaged file removed so the app can start. If the copy fails, nothing is deleted.
 * At start, a read-only `PRAGMA quick_check` records whether the database is healthy (shown in Storage & data).
 */
object DbSafety {
    const val DIR = "damaged-databases"
    const val PREF_RESULT = "db_check_result"
    const val PREF_AT = "db_check_at"
    const val PREF_COPY = "db_damaged_copy"
    private val SUFFIXES = listOf("", "-wal", "-shm", "-journal")

    /** Copies [dbFile] and its -wal/-shm/-journal files into [keepDir] with a time [stamp]. The copies, or null on any failure. */
    fun keepCopy(dbFile: File, keepDir: File, stamp: String): List<File>? = runCatching {
        if (!dbFile.exists()) return null
        keepDir.mkdirs()
        SUFFIXES.mapNotNull { s ->
            val src = File(dbFile.path + s)
            if (!src.exists()) null else src.copyTo(File(keepDir, "${dbFile.name}$s.$stamp"), overwrite = false)
                .also { check(it.length() == src.length()) { "incomplete copy" } }
        }
    }.getOrNull()

    fun stamp(now: Long = System.currentTimeMillis()): String = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date(now))

    /** Copy first; delete the damaged database only after a complete copy, so the app can start again. */
    class KeepCopyErrorHandler(private val keepDir: File, private val onKept: (File) -> Unit = {}) : DatabaseErrorHandler {
        override fun onCorruption(db: SQLiteDatabase) {
            val path = db.path
            if (path.isNullOrEmpty() || path == ":memory:") return
            runCatching { db.close() }
            val f = File(path)
            val copies = keepCopy(f, keepDir, stamp())
            android.util.Log.e("AbhifyDb", "database corrupt; copy ${if (copies != null) "kept (${copies.size} files)" else "FAILED: nothing deleted"}")
            if (copies.isNullOrEmpty()) return
            runCatching { SQLiteDatabase.deleteDatabase(f) }
            onKept(copies.first())
        }
    }

    /** "ok", or the first problems SQLite reports (read-only check, run in the background at start). */
    fun quickCheck(db: SQLiteDatabase): String = runCatching {
        db.rawQuery("PRAGMA quick_check", null).use { c -> buildList { while (c.moveToNext() && size < 5) add(c.getString(0)) } }
            .joinToString("; ").ifEmpty { "no result" }
    }.getOrElse { "check failed: ${it.javaClass.simpleName}" }

    fun record(prefs: SharedPreferences, result: String, now: Long = System.currentTimeMillis()) =
        prefs.edit().putString(PREF_RESULT, result.take(300)).putLong(PREF_AT, now).apply()

    /** Shown in Storage & data: null when healthy and no copy was ever kept. */
    fun status(prefs: SharedPreferences): String? {
        val copy = prefs.getString(PREF_COPY, null)
        val res = prefs.getString(PREF_RESULT, null)
        return listOfNotNull(
            res?.takeIf { it != "ok" }?.let { "The last database check found a problem: $it" },
            copy?.let { "A damaged database was found and a copy was kept in the app's folder ($DIR/${File(it).name}); a new one was started." },
        ).joinToString(" ").ifEmpty { null }
    }
}
