package ai.abhify.android

import ai.abhify.android.backup.AppFiles
import ai.abhify.android.backup.Backup
import ai.abhify.android.backup.BackupIo
import ai.abhify.android.chat.SchemaV10
import ai.abhify.android.chat.SchemaV11
import ai.abhify.android.chat.SchemaV12
import ai.abhify.android.chat.SchemaV13
import ai.abhify.android.chat.SchemaV14
import ai.abhify.android.chat.SchemaV15
import ai.abhify.android.chat.SchemaV16
import ai.abhify.android.chat.SchemaV17
import ai.abhify.android.chat.SchemaV9
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.sql.Connection

/**
 * 10.0 dev.1 (approved D1, the 9.9.1 data-safety fix): phone backups cover every table and app file the app writes,
 * except those listed in AppFiles.EXCLUDED with a reason; review history, quiz answers, viewed interview questions,
 * dismissed memory findings and project links now restore, with their references remapped.
 */
class Backup100Test {
    private fun v17(): Connection = v8Db().also { c ->
        c.createStatement().use { st ->
            listOf(SchemaV9.STATEMENTS, SchemaV10.STATEMENTS, SchemaV11.STATEMENTS, SchemaV12.STATEMENTS, SchemaV13.STATEMENTS, SchemaV14.STATEMENTS,
                SchemaV15.STATEMENTS, SchemaV16.STATEMENTS, SchemaV17.STATEMENTS).flatten().forEach { st.execute(it) }
            st.execute("CREATE TABLE IF NOT EXISTS quiz_answers (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, question TEXT NOT NULL, correct INTEGER NOT NULL, created_at INTEGER NOT NULL)")
            st.execute("CREATE TABLE IF NOT EXISTS interview_views (question TEXT PRIMARY KEY, category TEXT NOT NULL, created_at INTEGER NOT NULL)")
        }
    }

    @Test fun everyTableAndFileIsBackedUpOrExcludedWithAReason() {
        val src = File("src/main/java/ai/abhify/android")
        val kt = src.walkTopDown().filter { it.extension == "kt" }.map { it.readText() }.toList()
        val tables = kt.flatMap { Regex("CREATE TABLE (?:IF NOT EXISTS )?([a-z_]+)").findAll(it).map { m -> m.groupValues[1] }.toList() }.toSet() - setOf("messages_fts")
        val files = kt.flatMap { Regex("File\\([^,()]+(?:\\([^)]*\\))?[^,()]*, \"([a-z_]+(?:\\.json(?:\\.tmp)?|\\.txt))\"\\)").findAll(it).map { m -> m.groupValues[1] }.toList() }.toSet()
        assertTrue(tables.size >= 30 && "card_reviews" in tables && "workspace_links" in tables)
        assertTrue(files.size >= 15 && "study.json" in files && "workflows.json" in files)
        val backedTables = Backup.CATEGORIES.values.flatten().toSet()
        val excluded = AppFiles.EXCLUDED.keys
        fun isExcluded(n: String) = n in excluded || excluded.any { it.contains('*') && Regex(it.replace(".", "\\.").replace("*", ".*")).matches(n) }
        assertEquals("tables neither backed up nor excluded", emptyList<String>(), tables.filter { it !in backedTables && !isExcluded(it) }.sorted())
        assertEquals("files neither backed up nor excluded", emptyList<String>(), files.filter { it !in AppFiles.NAMES && !isExcluded(it) }.sorted())
        assertTrue(AppFiles.EXCLUDED.values.all { it.length > 10 })
        assertTrue((backedTables + AppFiles.NAMES).none { it in excluded })
        for (f in listOf("study.json", "routines.json", "workflows.json", "agent_runs.json", "task_meta.json", "task_reminders.json", "knowledge_updates.json"))
            assertTrue(f, f in AppFiles.NAMES)
    }

    @Test fun reviewsQuizAnswersAndProjectLinksRestoreWithTheirReferences() {
        val a = v17()
        a.exec("INSERT INTO conversations (title, created_at, updated_at, uid) VALUES ('RAG chat', 1, 1, 'c-rag')")
        a.exec("INSERT INTO memories (content, created_at, uid) VALUES ('Prefers short answers', 1, 'm-1')")
        a.exec("INSERT INTO library_docs (uid, name, kind, size_bytes, chars, text, created_at, updated_at) VALUES ('d-1', 'notes.pdf', 'PDF', 1, 5, 'Hello', 1, 1)")
        a.exec("INSERT INTO workspaces (name, kind, created_at) VALUES ('Thesis', 'project', 1)")
        a.exec("INSERT INTO flashcards (deck, front, back, created_at, updated_at) VALUES ('RAG', 'What is RAG?', 'Retrieval then answer', 5, 5)")
        a.exec("INSERT INTO card_reviews (card_id, rating, interval_days, reviewed_at) VALUES (1, 3, 1.0, 100), (1, 4, 3.0, 200)")
        a.exec("INSERT INTO quiz_answers (category, question, correct, created_at) VALUES ('llm', 'What is a token?', 1, 7)")
        a.exec("INSERT INTO interview_views (question, category, created_at) VALUES ('Explain RAG', 'genai', 8)")
        a.exec("INSERT INTO memory_dismissed (pair_key, kind, created_at) VALUES ('m-1|m-2', 'duplicate', 9)")
        for ((kind, ref) in listOf("chat" to 1, "doc" to 1, "memory" to 1)) a.exec("INSERT INTO workspace_links (workspace_id, kind, ref_id, created_at) VALUES (1, ?, ?, 10)", kind, ref)
        val exported = BackupIo.export(JdbcRows(a), Backup.CATEGORIES.keys.toList(), emptyMap())
        for (t in listOf("card_reviews", "quiz_answers", "interview_views", "memory_dismissed", "workspace_links")) assertTrue(t, (exported[t]?.length() ?: 0) > 0)

        val b = v17()                                                       // a phone that already has other data: ids shift
        b.exec("INSERT INTO conversations (title, created_at, updated_at, uid) VALUES ('Other', 1, 1, 'c-other')")
        b.exec("INSERT INTO memories (content, created_at, uid) VALUES ('Other memory', 1, 'm-other')")
        b.exec("INSERT INTO library_docs (uid, name, kind, size_bytes, chars, text, created_at, updated_at) VALUES ('d-other', 'x.pdf', 'PDF', 1, 1, 'x', 1, 1)")
        b.exec("INSERT INTO workspaces (name, kind, created_at) VALUES ('Other project', 'project', 1)")
        b.exec("INSERT INTO flashcards (deck, front, back, created_at, updated_at) VALUES ('Other', 'Q', 'A', 1, 1)")
        val parsed = Backup.Parsed(0, "10.0", exported, exported.keys.associateWith { true }, Backup.CATEGORIES.keys.toList())
        val rows = JdbcRows(b)
        BackupIo.restore(rows, parsed, exported.keys)
        assertEquals(2L, b.one("SELECT COUNT(*) FROM card_reviews WHERE card_id = (SELECT id FROM flashcards WHERE front = 'What is RAG?')").toLong())
        assertEquals("Explain RAG", b.one("SELECT question FROM interview_views"))
        assertEquals(1L, b.one("SELECT COUNT(*) FROM quiz_answers").toLong())
        assertEquals("m-1|m-2", b.one("SELECT pair_key FROM memory_dismissed"))
        val thesis = b.one("SELECT id FROM workspaces WHERE name = 'Thesis'")
        assertEquals(b.one("SELECT id FROM conversations WHERE uid = 'c-rag'").toLong(), b.one("SELECT ref_id FROM workspace_links WHERE kind = 'chat' AND workspace_id = ?", thesis).toLong())
        assertEquals(b.one("SELECT id FROM library_docs WHERE uid = 'd-1'").toLong(), b.one("SELECT ref_id FROM workspace_links WHERE kind = 'doc' AND workspace_id = ?", thesis).toLong())
        assertEquals(b.one("SELECT id FROM memories WHERE uid = 'm-1'").toLong(), b.one("SELECT ref_id FROM workspace_links WHERE kind = 'memory' AND workspace_id = ?", thesis).toLong())
        val counts = listOf("card_reviews", "quiz_answers", "interview_views", "memory_dismissed", "workspace_links").associateWith { b.one("SELECT COUNT(*) FROM $it").toLong() }
        BackupIo.restore(rows, parsed, exported.keys)                       // twice: nothing new
        assertEquals(counts, counts.keys.associateWith { b.one("SELECT COUNT(*) FROM $it").toLong() })
    }

    private fun Any?.toLong() = (this as Number).toLong()
}
