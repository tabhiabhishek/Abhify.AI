package ai.abhify.android.chat

import android.database.Cursor

/**
 * 9.6 dev.2: candidate Q&As from the user's other chats for [PersonalContext.rankChats] (read-only).
 * Complete messages only (stopped, failed or partial answers are left out), never deleted chats or messages, never the
 * current chat. Uses the message full-text index when it exists, else LIKE on the first words.
 */
private fun <T> Cursor.rows(row: Cursor.() -> T): List<T> = use { c -> generateSequence { if (c.moveToNext()) c.row() else null }.toList() }

fun ChatDb.earlierChatHits(words: Collection<String>, excludeConversation: Long, limit: Int = 40): List<PersonalContext.ChatHit> {
    val w = words.filter { it.length >= 3 }.distinct().take(12)
    if (w.isEmpty()) return emptyList()
    val base = "SELECT m.id, m.conversation_id, m.role, m.content, m.created_at, c.title FROM messages m JOIN conversations c ON c.id = m.conversation_id " +
        "WHERE m.deleted = 0 AND c.deleted = 0 AND m.status IS NULL AND m.conversation_id <> ? AND m.role IN ('user', 'assistant') AND "
    data class Row(val id: Long, val conv: Long, val role: String, val content: String, val at: Long, val title: String)
    fun Cursor.row() = Row(getLong(0), getLong(1), getString(2), getString(3) ?: "", getLong(4), getString(5) ?: "")
    val fts = SearchIndex.anyOf(w)
    val found: List<Row> = (if (ftsReady && fts != null) runCatching {
        readableDatabase.rawQuery("$base m.id IN (SELECT docid FROM messages_fts WHERE messages_fts MATCH ?) ORDER BY m.created_at DESC LIMIT $limit",
            arrayOf(excludeConversation.toString(), fts)).rows { row() }
    }.getOrNull() else null) ?: run {
        val likes = w.take(4).map { "%" + it.replace("%", "").replace("_", "") + "%" }
        readableDatabase.rawQuery(base + "(" + likes.joinToString(" OR ") { "m.content LIKE ?" } + ") ORDER BY m.created_at DESC LIMIT $limit",
            (listOf(excludeConversation.toString()) + likes).toTypedArray()).rows { row() }
    }
    // each hit becomes a question + answer pair: the user's message and the complete answer right after it
    return found.distinctBy { it.conv to it.id }.take(16).mapNotNull { r ->
        if (r.role == "user") pairAfter(r.conv, r.id)?.let { a -> PersonalContext.ChatHit(r.conv, r.title, r.at, r.content, a) }
        else pairBefore(r.conv, r.id)?.let { q -> PersonalContext.ChatHit(r.conv, r.title, r.at, q, r.content) }
    }.distinctBy { it.conversationId to it.question }
}

/** The complete assistant answer directly after user message [id] (null if the next message isn't one). */
private fun ChatDb.pairAfter(conv: Long, id: Long): String? = readableDatabase.rawQuery(
    "SELECT role, content, status FROM messages WHERE conversation_id = ? AND deleted = 0 AND id > ? ORDER BY id LIMIT 1", arrayOf(conv.toString(), id.toString()))
    .rows { Triple(getString(0), getString(1), getString(2)) }.firstOrNull()?.takeIf { it.first == "assistant" && it.third == null }?.second

/** The user message directly before assistant message [id]. */
private fun ChatDb.pairBefore(conv: Long, id: Long): String? = readableDatabase.rawQuery(
    "SELECT role, content FROM messages WHERE conversation_id = ? AND deleted = 0 AND id < ? ORDER BY id DESC LIMIT 1", arrayOf(conv.toString(), id.toString()))
    .rows { getString(0) to getString(1) }.firstOrNull()?.takeIf { it.first == "user" }?.second

/** This chat's saved summary (Chats → Summarize), or null. */
fun ChatDb.conversationSummary(id: Long): String? = readableDatabase.rawQuery(
    "SELECT summary FROM conversations WHERE id = ? AND deleted = 0", arrayOf(id.toString())).rows { if (isNull(0)) null else getString(0) }.firstOrNull()
