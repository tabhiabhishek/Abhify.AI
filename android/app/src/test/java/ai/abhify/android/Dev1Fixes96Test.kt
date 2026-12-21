package ai.abhify.android

import ai.abhify.android.chat.DbSafety
import ai.abhify.android.chat.MemoryItem
import ai.abhify.android.memory.KnowledgeUpdates
import ai.abhify.android.memory.KnowledgeUpdates.Kind
import ai.abhify.android.memory.KnowledgeUpdates.Status
import ai.abhify.android.memory.MemoryReview
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.6 dev.1 fixes B4–B7 (docs/ABHIFY_9_6_IMPLEMENTATION_PLAN.md, section 2.1). */
class Dev1Fixes96Test {
    private fun mem(id: Long, text: String, expires: Long? = null) = MemoryItem(id, "u$id", text, "General", 2, true, null, expires, 1_000, 1_000)
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    // ---------------------------------------------------------------- B4: "remember that …" gets the Memory screen's checks
    @Test fun chatRememberNeverSavesADuplicateOrContradictionSilently() {
        val items = listOf(mem(1, "Lives in Pune"), mem(2, "Preferred editor is VS Code"))
        assertNull(MemoryReview.chatRememberBlock("My sister's birthday is on 4 May", items, { _, _ -> false }))   // new: saved
        assertTrue(MemoryReview.chatRememberBlock("Preferred editor is VS Code", items, { _, _ -> false })!!.startsWith("Already in memory"))
        assertTrue(MemoryReview.chatRememberBlock("Lives in Bengaluru", items, { _, _ -> false })!!.contains("may contradict \"Lives in Pune\""))
        assertTrue(MemoryReview.chatRememberBlock("My password is hunter22", items, { _, _ -> false })!!.startsWith("Not saved to memory: it looks like a password"))
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("val block = cmd?.let { ai.abhify.android.memory.MemoryReview.chatRememberBlock(it, g.db.memoryItems()) }"))
        assertTrue(vm.contains("val f = cmd?.takeIf { block == null }"))
    }

    // ---------------------------------------------------------------- B5: no expired memory in briefings
    @Test fun briefingRecordsLeaveOutExpiredMemories() {
        assertTrue(src("ui/BrainState.kt").contains("g.db.memoryItems().filter { it.confirmed && !it.expired() }"))
    }

    // ---------------------------------------------------------------- B6: a deleted memory leaves no text in the correction log
    @Test fun deletedMemoryTextLeavesTheCorrectionLog() {
        fun u(id: String, status: Status, related: Long?, relatedText: String?, memoryId: Long?, previous: String?, text: String = "new text") =
            KnowledgeUpdates.Update(id, text, "chat 1", "q", Kind.UPDATES_EXISTING, related, relatedText, emptyList(), status, 1, null, memoryId, previous)
        val log = listOf(
            u("pending", Status.PENDING, 5, "OLD SECRET TEXT", null, null),
            u("approved", Status.APPROVED, 6, "OLD 6", 6, "OLD BEFORE 6", "CORRECTED 6"),
            u("kept", Status.APPROVED, 7, "OLD 7", 7, "BEFORE 7", "CORRECTED 7"))
        val out = KnowledgeUpdates.forgetDeleted(log, live = setOf(7L))!!
        assertNull(out[0].relatedText)                                                         // memory 5 deleted
        assertEquals(listOf(null, null, KnowledgeUpdates.DELETED), listOf(out[1].relatedText, out[1].previous, out[1].text))
        assertEquals(log[2], out[2])                                                           // memory 7 still kept: untouched
        assertNull(KnowledgeUpdates.forgetDeleted(out, live = setOf(7L)))                     // nothing left to change
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("init { forgetDeletedMemoryText() }") && vm.contains("if (knowledgeLazy.isInitialized()) knowledge.forgetDeleted(live)"))
        assertTrue(src("ui/V34State.kt").contains("g.db.deleteMemory(m.id) }; load(); g.localChanged(); vm.forgetDeletedMemoryText() }"))
    }

    // ---------------------------------------------------------------- B7: a corrupt database is copied, never only deleted
    @Test fun aDamagedDatabaseIsCopiedCompletelyBeforeAnythingElse() {
        val dir = java.nio.file.Files.createTempDirectory("dbs").toFile()
        val db = File(dir, "abhify.db").apply { writeBytes(ByteArray(4096) { it.toByte() }) }
        File(dir, "abhify.db-wal").writeBytes(ByteArray(100) { 7 })
        val keep = File(dir, DbSafety.DIR)
        val copies = DbSafety.keepCopy(db, keep, "20261221-120000")!!
        assertEquals(setOf("abhify.db.20261221-120000", "abhify.db-wal.20261221-120000"), copies.map { it.name }.toSet())
        assertTrue(copies.first { it.name.startsWith("abhify.db.") }.readBytes().contentEquals(db.readBytes()))
        assertTrue(db.exists())                                                                // keepCopy never deletes
        assertNull(DbSafety.keepCopy(db, keep, "20261221-120000"))                            // never overwrites an earlier copy
        assertNull(DbSafety.keepCopy(File(dir, "missing.db"), keep, "x"))
        val h = src("chat/DbSafety.kt")
        assertTrue(h.indexOf("val copies = keepCopy(") < h.indexOf("SQLiteDatabase.deleteDatabase(f)"))
        assertTrue(h.contains("if (copies.isNullOrEmpty()) return"))                           // no copy -> nothing deleted
        assertTrue(src("chat/ChatDb.kt").contains("DbSafety.KeepCopyErrorHandler("))
        assertTrue(src("AppGraph.kt").contains("DbSafety.quickCheck(db.readableDatabase)"))
        dir.deleteRecursively()
    }

    @Test fun storageShowsADatabaseProblemOnlyWhenThereIsOne() {
        val p = FakePrefs()
        assertNull(DbSafety.status(p))
        DbSafety.record(p, "ok"); assertNull(DbSafety.status(p))
        DbSafety.record(p, "row 3 missing from index x"); assertNotNull(DbSafety.status(p))
        assertTrue(DbSafety.status(p)!!.contains("row 3 missing"))
        val q = FakePrefs(); q.edit().putString(DbSafety.PREF_COPY, "/data/x/damaged-databases/abhify.db.1").apply()
        assertTrue(DbSafety.status(q)!!.contains("abhify.db.1") && !DbSafety.status(q)!!.contains("check found"))
        assertFalse(src("ui/V34Screens.kt").isEmpty())
        assertTrue(src("ui/V34Screens.kt").contains("ai.abhify.android.chat.DbSafety.status(vm.g.prefs)"))
    }

    /** A minimal in-memory SharedPreferences (only what DbSafety uses). */
    private class FakePrefs : android.content.SharedPreferences {
        val m = mutableMapOf<String, Any?>()
        override fun getAll() = m
        override fun getString(k: String, d: String?) = m[k] as String? ?: d
        override fun getStringSet(k: String, d: MutableSet<String>?) = d
        override fun getInt(k: String, d: Int) = d
        override fun getLong(k: String, d: Long) = m[k] as Long? ?: d
        override fun getFloat(k: String, d: Float) = d
        override fun getBoolean(k: String, d: Boolean) = d
        override fun contains(k: String) = k in m
        override fun registerOnSharedPreferenceChangeListener(l: android.content.SharedPreferences.OnSharedPreferenceChangeListener?) {}
        override fun unregisterOnSharedPreferenceChangeListener(l: android.content.SharedPreferences.OnSharedPreferenceChangeListener?) {}
        override fun edit(): android.content.SharedPreferences.Editor = object : android.content.SharedPreferences.Editor {
            override fun putString(k: String, v: String?) = apply { m[k] = v }
            override fun putStringSet(k: String, v: MutableSet<String>?) = this
            override fun putInt(k: String, v: Int) = this
            override fun putLong(k: String, v: Long) = apply { m[k] = v }
            override fun putFloat(k: String, v: Float) = this
            override fun putBoolean(k: String, v: Boolean) = this
            override fun remove(k: String) = apply { m.remove(k) }
            override fun clear() = apply { m.clear() }
            override fun commit() = true
            override fun apply() {}
        }
    }
}
