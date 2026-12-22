package ai.abhify.android

import ai.abhify.android.storage.Cat
import ai.abhify.android.storage.Entry
import ai.abhify.android.storage.Plan
import ai.abhify.android.storage.StorageCore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/**
 * 9.2.0-dev.6 Storage & data (owner 2026-12-16): measured sizes, and no cleanup can delete saved content.
 * Everything runs on a temporary copy of the phone's folder layout; no real app data is involved.
 */
class StorageManager92Test {
    private val old = 1_000_000L                         // a modification time far in the past (not "in use")

    /** The phone's app folder layout with one file of a known size in every place Abhify writes. */
    private fun phone(): Pair<File, Map<String, Long>> {
        val root = Files.createTempDirectory("abhify-storage").toFile()
        val files = linkedMapOf(
            "databases/abhify.db" to 4000L, "databases/abhify.db-wal" to 300L,
            "files/projects.json" to 120L, "files/goals.json" to 80L, "files/habits.json" to 60L, "files/calendar.json" to 70L,
            "files/study.json" to 500L, "files/notebooks.json" to 90L, "files/career_mcq.json" to 50L, "files/tasks.json" to 40L,
            "files/agent_runs.json" to 30L, "files/knowledge_updates.json" to 20L, "files/drive/notes.pdf" to 700L, "files/drive_queue/up.bin" to 10L,
            "files/semantic_index.json" to 900L, "files/crash/last-crash.txt" to 25L, "files/crash/pipeline.log" to 400L,
            "files/news_cache.json" to 150L, "shared_prefs/abhify.xml" to 33L,
            "no_backup/models/state.json" to 12L, "no_backup/models/installed/qwen/model.gguf" to 9000L,
            "no_backup/models/installed/gemma/model.gguf" to 7000L, "no_backup/models/installed/gemma/model.gguf.new" to 500L,
            "no_backup/models/staging/llama.part" to 2500L, "no_backup/models/embedding/bge.gguf" to 1200L,
            "no_backup/vosk/am/final.mdl" to 800L, "no_backup/updates/update-9020006.apk" to 3000L,
            "cache/news/articles/a1.json" to 210L, "cache/ocr-123.pdf" to 330L, "cache/exports/study-pack.pdf" to 440L,
            "cache/exports/resume.pdf" to 220L, "cache/vosk-model-small.zip.part" to 640L,
            "code_cache/startup.art" to 77L, "app_webview/x" to 11L, "mystery/thing.bin" to 66L,
        )
        files.forEach { (rel, n) -> File(root, rel).apply { parentFile!!.mkdirs(); writeBytes(ByteArray(n.toInt())); setLastModified(old) } }
        return root to files
    }

    private val savedPrefixes = listOf("databases/", "files/projects", "files/goals", "files/habits", "files/calendar", "files/study", "files/notebooks",
        "files/career", "files/tasks", "files/agent_runs", "files/knowledge_updates", "files/drive", "shared_prefs/", "no_backup/models/installed/qwen/model.gguf",
        "no_backup/models/installed/gemma/model.gguf", "no_backup/vosk/", "cache/exports/")

    private fun assertSavedIntact(root: File, files: Map<String, Long>, except: String? = null) {
        files.filter { (rel, _) -> savedPrefixes.any { rel.startsWith(it) } && !rel.endsWith(".new") && (except == null || !rel.startsWith(except)) }.forEach { (rel, n) ->
            val f = File(root, rel); assertTrue("saved file deleted: $rel", f.isFile); assertEquals(rel, n, f.length())
        }
    }

    // ---------------------------------------------------------------- accounting
    @Test fun everyFileIsMeasuredOnceAndClassified() {
        val (root, files) = phone()
        val s = StorageCore.scan(mapOf("data" to root))
        assertEquals("the measured total is the sum of every file", files.values.sum(), s.total)
        assertEquals(files.size, s.entries.size)
        assertEquals(files.values.sum(), Cat.entries.sumOf { s.bytes(it) })           // each byte in exactly one category
        assertEquals(4300L, s.bytes(Cat.DATABASE))
        assertEquals(16012L, s.bytes(Cat.MODELS) - 1200L)                              // two chat models + records (search model listed too)
        assertEquals(listOf("qwen" to 9000L, "gemma" to 7000L, "semantic search model" to 1200L, "model records" to 12L), s.items(Cat.MODELS))
        assertEquals(500L + 2500L + 3000L + 640L, s.bytes(Cat.LEFTOVER))
        assertEquals(210L + 330L + 150L, s.bytes(Cat.CACHE))
        assertEquals(660L, s.bytes(Cat.EXPORTS)); assertEquals(425L, s.bytes(Cat.LOGS)); assertEquals(900L, s.bytes(Cat.INDEX))
        assertEquals(800L, s.bytes(Cat.SPEECH)); assertEquals(710L, s.bytes(Cat.DRIVE)); assertEquals(33L, s.bytes(Cat.SETTINGS))
        assertEquals(88L, s.bytes(Cat.SYSTEM)); assertEquals("unknown files are shown, not hidden", 66L, s.bytes(Cat.OTHER))
        assertEquals(80L + 60 + 70 + 500 + 90 + 50 + 40 + 30 + 20, s.bytes(Cat.SAVED))
        assertEquals("9.6 dev.5: projects on their own line", 120L, s.bytes(Cat.PROJECTS))
    }

    @Test fun symbolicLinksAreNotFollowed() {
        val (root, _) = phone()
        val outside = Files.createTempDirectory("abhify-outside").toFile().also { File(it, "big.bin").writeBytes(ByteArray(5000)) }
        val made = runCatching { Files.createSymbolicLink(File(root, "lib").toPath(), outside.toPath()) }.isSuccess
        val s = StorageCore.scan(mapOf("data" to root))
        if (made) assertFalse(s.entries.any { it.rel.startsWith("lib") })
        val plan = Plan("x", listOf(Entry(File(outside, "big.bin"), "cache/big.bin", 5000, old, Cat.CACHE)), setOf(Cat.CACHE), "", "")
        val out = StorageCore.execute(plan, mapOf("data" to root))
        assertTrue("a file outside the app's folders is never deleted", File(outside, "big.bin").isFile)
        assertEquals(1, out.refused.size)
    }

    @Test fun scanCanBeCancelled() {
        val (root, _) = phone()
        var n = 0
        val s = StorageCore.scan(mapOf("data" to root)) { ++n > 5 }
        assertTrue(s.cancelled); assertTrue(s.entries.size < phone().second.size)
    }

    // ---------------------------------------------------------------- safe cleanups keep saved content
    @Test fun clearTemporaryCacheOnlyKeepsSavedContentExportsAndFilesInUse() {
        val (root, files) = phone()
        File(root, "cache/news/articles/now.json").apply { writeBytes(ByteArray(99)) }            // written just now: may be in use
        val roots = mapOf("data" to root)
        val before = StorageCore.scan(roots)
        val plan = StorageCore.planCache(before, System.currentTimeMillis())
        assertEquals(setOf("cache/news/articles/a1.json", "cache/ocr-123.pdf", "files/news_cache.json"), plan.delete.map { it.rel }.toSet())
        assertTrue(plan.keeps.contains("in use"))
        val out = StorageCore.execute(plan, roots)
        assertEquals(3, out.deleted); assertEquals(690L, out.bytesDeleted)
        assertEquals("measured again: the freed space is real", 690L, before.total - StorageCore.scan(roots).total)
        assertSavedIntact(root, files)
        assertTrue(File(root, "cache/news/articles/now.json").isFile)
        assertTrue("an unfinished download is not \"cache\"", File(root, "cache/vosk-model-small.zip.part").isFile)
        assertTrue(File(root, "files/semantic_index.json").isFile)
    }

    @Test fun everySafeCleanupKeepsSavedContent() {
        val (root, files) = phone(); val roots = mapOf("data" to root)
        val s = StorageCore.scan(roots)
        listOf(StorageCore.planCache(s, System.currentTimeMillis()), StorageCore.planLeftovers(s, false), StorageCore.planLogs(s, true),
            StorageCore.planLogs(s, false), StorageCore.planIndex(s), StorageCore.planExports(s, setOf("cache/exports/resume.pdf")))
            .forEach { StorageCore.execute(it, roots) }
        assertSavedIntact(root.also { File(it, "cache/exports/resume.pdf").writeBytes(ByteArray(220)) }, files)   // the selected export was asked for
        assertTrue("the active and other installed models are never touched by a cleanup", File(root, "no_backup/models/installed/qwen/model.gguf").isFile)
    }

    @Test fun protectedFilesAreRefusedEvenInAForgedPlan() {
        val (root, files) = phone(); val roots = mapOf("data" to root)
        val s = StorageCore.scan(roots)
        val forged = Plan("forged", s.entries, Cat.entries.toSet(), "", "")              // "delete everything" must not be possible
        val out = StorageCore.execute(forged, roots)
        assertSavedIntact(root, files, except = "cache/exports/")          // exports are deletable only when selected (see below)
        assertTrue(out.refused.any { it.startsWith("databases/") }); assertTrue(out.refused.any { it.startsWith("no_backup/models/installed/qwen") })
        assertTrue("unknown files are never deleted", File(root, "mystery/thing.bin").isFile)
        // a plan that mislabels a database as cache is refused too (the category is re-checked from the path)
        val lie = Plan("lie", listOf(s.entries.first { it.rel == "databases/abhify.db" }.copy(cat = Cat.CACHE)), setOf(Cat.CACHE), "", "")
        assertEquals(1, StorageCore.execute(lie, roots).refused.size); assertTrue(File(root, "databases/abhify.db").isFile)
    }

    @Test fun logsKeepTheLastCrashReportUnlessChosen() {
        val (root, _) = phone(); val roots = mapOf("data" to root)
        StorageCore.execute(StorageCore.planLogs(StorageCore.scan(roots), keepLastCrash = true), roots)
        assertTrue(File(root, "files/crash/last-crash.txt").isFile); assertFalse(File(root, "files/crash/pipeline.log").exists())
        StorageCore.execute(StorageCore.planLogs(StorageCore.scan(roots), keepLastCrash = false), roots)
        assertFalse(File(root, "files/crash/last-crash.txt").exists())
    }

    @Test fun leftoversWaitForARunningDownloadAndKeepInstalledModels() {
        val (root, _) = phone(); val roots = mapOf("data" to root)
        val busy = StorageCore.planLeftovers(StorageCore.scan(roots), downloadRunning = true)
        assertNotNull(busy.blocked)
        assertEquals(0, StorageCore.execute(busy, roots).deleted)
        assertTrue(File(root, "no_backup/models/staging/llama.part").isFile)
        val out = StorageCore.execute(StorageCore.planLeftovers(StorageCore.scan(roots), downloadRunning = false), roots)
        assertEquals(4, out.deleted); assertEquals(6640L, out.bytesDeleted)
        assertTrue(File(root, "no_backup/models/installed/gemma/model.gguf").isFile)
    }

    @Test fun exportsAreDeletedOnlyWhenSelected() {
        val (root, _) = phone(); val roots = mapOf("data" to root)
        assertTrue(StorageCore.planExports(StorageCore.scan(roots), emptySet()).delete.isEmpty())
        StorageCore.execute(StorageCore.planExports(StorageCore.scan(roots), setOf("cache/exports/resume.pdf")), roots)
        assertFalse(File(root, "cache/exports/resume.pdf").exists()); assertTrue(File(root, "cache/exports/study-pack.pdf").isFile)
    }

    @Test fun indexRebuildRemovesOnlyTheIndexFile() {
        val (root, files) = phone(); val roots = mapOf("data" to root)
        val p = StorageCore.planIndex(StorageCore.scan(roots))
        assertEquals(listOf("files/semantic_index.json"), p.delete.map { it.rel })
        assertTrue(p.consequence.contains("doesn't shrink"))
        StorageCore.execute(p, roots); assertSavedIntact(root, files)
    }

    @Test fun partialFailuresAreReported() {
        val (root, _) = phone(); val roots = mapOf("data" to root)
        val s = StorageCore.scan(roots)
        val ghost = Entry(File(root, "cache/dir-not-file"), "cache/dir-not-file", 1, old, Cat.CACHE)
        File(root, "cache/dir-not-file/inner").apply { parentFile!!.mkdirs(); writeText("x") }       // a non-empty folder: delete() fails
        val out = StorageCore.execute(StorageCore.planCache(s, System.currentTimeMillis()).let { it.copy(delete = it.delete + ghost) }, roots)
        assertEquals(listOf("cache/dir-not-file"), out.failed); assertEquals(3, out.deleted)
    }

    // ---------------------------------------------------------------- the app wiring
    @Test fun storagePageWiring() {
        val src = File("src/main/java/ai/abhify/android/ui/V34Screens.kt").readText()
        assertTrue(src.contains("\"Clear temporary cache only"))
        assertFalse("no single delete-everything action", Regex("(?i)(delete all data|clean everything|clear all data)").containsMatchIn(src))
        val state = File("src/main/java/ai/abhify/android/ui/V34State.kt").readText()
        assertTrue("the active model is protected", state.contains("id == vm.g.store.activeId() -> \"In use."))
        assertTrue(state.contains("measured again"))
        val settings = File("src/main/java/ai/abhify/android/ui/ManageScreens.kt").readText()
        assertTrue(settings.contains("if (cat == \"app\") SettingsGroup(\"Storage & data\", at(\"storage\"))"))
        assertTrue(settings.contains("\"storage\" to \"Storage & data\""))
        listOf("storage/StorageCore.kt", "storage/AndroidStorage.kt").forEach { f ->
            val t = File("src/main/java/ai/abhify/android/$f").readText()
            assertFalse("$f works offline only", t.contains("http")); assertFalse("$f deletes no database", t.contains("deleteDatabase"))
            assertFalse("$f deletes nothing recursively", t.contains("deleteRecursively"))
        }
        assertTrue("old cache clear now follows the safe rules", File("src/main/java/ai/abhify/android/backup/BackupAndroid.kt").readText().contains("core.planCache"))
    }
}
