package ai.abhify.android.storage

import android.app.usage.StorageStatsManager
import android.content.Context
import android.os.Environment
import android.os.Process
import android.os.storage.StorageManager
import ai.abhify.android.chat.ChatDb
import java.io.File

/**
 * 9.2.0-dev.6 Storage & data: the Android side of [StorageCore]. No permission is needed: the app reads only its own
 * folders, and Android's own figures for this app come from StorageStatsManager for the app's own user id.
 * Only this phone's folders are measured or cleaned (the Windows and Web apps keep their own data on their own devices).
 */
object AndroidStorage {
    /** Android's own figures for this app (what Settings → Apps shows). Null when the phone doesn't give them. */
    data class SysStats(val appBytes: Long, val dataBytes: Long, val cacheBytes: Long) { val total get() = appBytes + dataBytes }

    fun system(ctx: Context): SysStats? = runCatching {
        val s = ctx.getSystemService(StorageStatsManager::class.java).queryStatsForUid(StorageManager.UUID_DEFAULT, Process.myUid())
        SysStats(s.appBytes, s.dataBytes, s.cacheBytes)
    }.getOrNull()

    /** The app's data folder, and its external folder when it exists (the path is built, not created). */
    @Suppress("DEPRECATION")
    fun roots(ctx: Context): Map<String, File> = buildMap {
        put("data", File(ctx.applicationInfo.dataDir))
        runCatching { File(Environment.getExternalStorageDirectory(), "Android/data/${ctx.packageName}") }.getOrNull()
            ?.takeIf { it.isDirectory }?.let { put("external", it) }
    }

    /** Text sizes inside the database (approximate: the stored text and vectors, not SQLite's page overhead). */
    fun databaseParts(db: ChatDb): List<Pair<String, Long>> = listOf(
        "Conversations (message text)" to "SELECT COALESCE(SUM(LENGTH(content)), 0) FROM messages",
        "Memories" to "SELECT COALESCE(SUM(LENGTH(content)), 0) FROM memories",
        "Imported documents' text" to "SELECT COALESCE(SUM(LENGTH(text)), 0) FROM library_docs",
        "Document sections (keyword search)" to "SELECT COALESCE(SUM(LENGTH(text)), 0) FROM doc_chunks",
        "Semantic search vectors" to "SELECT COALESCE(SUM(LENGTH(vector)), 0) FROM chunk_vectors",
    ).mapNotNull { (label, sql) -> runCatching { label to db.readableDatabase.rawQuery(sql, null).use { it.moveToFirst(); it.getLong(0) } }.getOrNull() }

    fun vectorBytes(db: ChatDb): Long = runCatching {
        db.readableDatabase.rawQuery("SELECT COALESCE(SUM(LENGTH(vector)), 0) FROM chunk_vectors", null).use { it.moveToFirst(); it.getLong(0) }
    }.getOrDefault(0)
}
