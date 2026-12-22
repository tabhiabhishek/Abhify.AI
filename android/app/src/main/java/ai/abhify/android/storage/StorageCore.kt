package ai.abhify.android.storage

import java.io.File
import java.nio.file.Files

/**
 * 9.2.0-dev.6 Storage & data (owner 2026-12-16): what Abhify keeps on this phone, MEASURED file by file, and the only
 * deletions the Storage page may do. Plain JVM code (no Android types) so every rule is tested on temporary folders.
 *
 * Safety rules, enforced here and not only in the screen:
 *  - every file is put into exactly one [Cat]; anything not recognised is [Cat.OTHER] and is shown, never deleted;
 *  - [execute] deletes only files whose category is in the plan's allowed set AND re-checks the category at deletion time;
 *  - saved content ([Cat.protectedCats]) can never be deleted by [execute], whatever plan it is given;
 *  - nothing outside the scanned roots is touched (canonical paths; symbolic links are never followed);
 *  - databases are never deleted (index cleanup inside the database is a separate, row-level operation).
 */
enum class Cat(val label: String, val what: String) {
    MODELS("AI models", "Downloaded models: the chat model(s) and the semantic search model"),
    SPEECH("Speech engine", "Offline \"Hey Abhi\" wake-word engine (Vosk)"),
    LEFTOVER("Unfinished downloads", "Partial model downloads, a model download that failed its check, downloaded app updates"),
    DATABASE("Conversations, memory and documents", "The database: chats, memories, imported documents' text, notes, flashcards, tasks"),
    SAVED("Saved files", "Goals, habits, calendar, study and career progress, notebooks, routines, activity records"),
    PROJECTS("Projects", "Project status, instructions and decisions (a project's documents and chats are counted with the database)"),   // 9.6 dev.5
    DRIVE("Google Drive files", "Files downloaded from your Google Drive, and uploads waiting to be sent"),
    INDEX("Search index", "Personal semantic search index (rebuilt from your chats, memories and notes)"),
    CACHE("Temporary cache", "News pages, OCR scratch files and other files Abhify can fetch or make again"),
    EXPORTS("Exports for sharing", "Files you exported to share (PDF, study packs)"),
    LOGS("Logs and diagnostics", "The last crash report and the voice pipeline log (no personal text)"),
    SETTINGS("Settings", "Your preferences"),
    SYSTEM("Managed by Android", "Compiled app code and web-view data that Android creates and manages"),
    OTHER("Not classified", "Files the Storage page doesn't recognise: shown, never deleted");

    companion object {
        /** Never deleted by [execute], whatever the plan says. */
        val protectedCats = setOf(DATABASE, SAVED, PROJECTS, DRIVE, SETTINGS, SYSTEM, OTHER, MODELS, SPEECH)
    }
}

/** One measured file. [rel] uses '/' and is relative to its root's name ("data/..." or "external/..."). [item]: e.g. the model id. */
data class Entry(val file: File, val rel: String, val size: Long, val modified: Long, val cat: Cat, val item: String? = null)

data class Scan(val entries: List<Entry>, val cancelled: Boolean = false) {
    val total get() = entries.sumOf { it.size }
    fun bytes(c: Cat) = entries.filter { it.cat == c }.sumOf { it.size }
    fun byCat(): Map<Cat, Long> = Cat.entries.associateWith { bytes(it) }
    /** Per item inside one category (model id → bytes), largest first. */
    fun items(c: Cat): List<Pair<String, Long>> = entries.filter { it.cat == c }.groupBy { it.item ?: "" }
        .map { (k, v) -> k to v.sumOf { it.size } }.sortedByDescending { it.second }
}

/** A deletion that has been previewed. [allowed]: the only categories it may delete from. */
data class Plan(val title: String, val delete: List<Entry>, val allowed: Set<Cat>, val keeps: String, val consequence: String,
                val reversible: Boolean = false, val blocked: String? = null) {
    val bytes get() = delete.sumOf { it.size }
}

data class Outcome(val deleted: Int, val bytesDeleted: Long, val failed: List<String>, val refused: List<String>, val cancelled: Boolean)

object StorageCore {
    /** Files changed this recently may still be in use (an OCR page being read, a share in progress) and are left alone. */
    const val IN_USE_MS = 2 * 60_000L

    /** [rel] is relative to the app's data folder (files/…, cache/…, no_backup/…) or "external/…" for the app's external folder. */
    fun classify(rel: String): Pair<Cat, String?> {
        val p = rel.replace('\\', '/').trimStart('/')
        fun under(d: String) = p == d || p.startsWith("$d/")
        return when {
            under("no_backup/models/staging") -> Cat.LEFTOVER to p.substringAfterLast('/').removeSuffix(".part")
            under("no_backup/models/installed") -> {
                val id = p.removePrefix("no_backup/models/installed/").substringBefore('/')
                if (p.endsWith(".gguf.new")) Cat.LEFTOVER to id else Cat.MODELS to id      // an unverified copy being moved in
            }
            under("no_backup/models/embedding") -> if (p.endsWith(".part")) Cat.LEFTOVER to "semantic search model" else Cat.MODELS to "semantic search model"
            under("no_backup/models") -> Cat.MODELS to "model records"
            under("no_backup/vosk") -> Cat.SPEECH to "vosk"
            under("no_backup/updates") -> Cat.LEFTOVER to "app update"
            under("no_backup") -> Cat.OTHER to null
            under("cache/exports") -> Cat.EXPORTS to p.substringAfterLast('/')
            p.startsWith("cache/") && p.endsWith(".zip.part") -> Cat.LEFTOVER to "speech engine download"
            under("cache") -> Cat.CACHE to (if (under("cache/news")) "news" else null)
            p == "files/semantic_index.json" -> Cat.INDEX to "semantic index"
            under("files/crash") -> Cat.LOGS to p.substringAfterLast('/')
            p == "files/news_cache.json" -> Cat.CACHE to "news"
            under("files/drive") || under("files/drive_queue") -> Cat.DRIVE to null
            under("files/lib") -> Cat.SYSTEM to null
            p == "files/projects.json" || under("files/projects") -> Cat.PROJECTS to "projects"      // 9.6 dev.5: its own line
            under("files") -> Cat.SAVED to p.removePrefix("files/").substringBefore('/')
            under("databases") -> Cat.DATABASE to null
            under("shared_prefs") || under("datastore") -> Cat.SETTINGS to null
            under("code_cache") || p.startsWith("app_") || under("lib") || under("oat") -> Cat.SYSTEM to null
            under("external/cache") -> Cat.CACHE to "external"
            else -> Cat.OTHER to null
        }
    }

    /** Measures every file under [roots] (name → folder; "data" = the app's data folder, "external" = its external folder). */
    fun scan(roots: Map<String, File>, isCancelled: () -> Boolean = { false }): Scan {
        val out = ArrayList<Entry>()
        var stopped = false
        fun walk(f: File, rel: String) {
            if (stopped) return
            if (isCancelled()) { stopped = true; return }
            if (runCatching { Files.isSymbolicLink(f.toPath()) }.getOrDefault(true)) return      // e.g. data/lib → the APK's libraries
            if (f.isDirectory) { f.listFiles()?.forEach { walk(it, if (rel.isEmpty()) it.name else "$rel/${it.name}") }; return }
            if (!f.isFile) return
            val (cat, item) = classify(rel)
            out += Entry(f, rel, f.length(), f.lastModified(), cat, item)
        }
        roots.forEach { (name, dir) -> if (dir.isDirectory) walk(dir, if (name == "data") "" else name) }
        return Scan(out, stopped)
    }

    // ------------------------------------------------------------------ previews (nothing is deleted here)
    private val KEEP = "Kept: conversations, memories, documents, notes, projects, goals, study progress, calendar, Drive files, exports, models and settings."

    fun planCache(s: Scan, now: Long, busy: Set<String> = emptySet()): Plan {
        val (recent, old) = s.entries.filter { it.cat == Cat.CACHE }.partition { now - it.modified < IN_USE_MS || it.rel in busy }
        return Plan("Clear temporary cache only", old, setOf(Cat.CACHE), KEEP + if (recent.isEmpty()) "" else " ${recent.size} file(s) in use right now are skipped.",
            "News and text-recognition scratch files are fetched or made again when needed (the first news load may be slower).")
    }

    fun planLeftovers(s: Scan, downloadRunning: Boolean): Plan {
        val files = s.entries.filter { it.cat == Cat.LEFTOVER }
        return Plan("Remove unfinished downloads", files, setOf(Cat.LEFTOVER), KEEP + " Installed models are kept.",
            "A paused model download starts again from the beginning; a downloaded app update is downloaded again if you still want it.",
            blocked = if (downloadRunning) "A download is running. Wait for it to finish or cancel it first." else null)
    }

    /** [keepLastCrash]: the last crash report stays (needed to report the problem) unless the user chooses otherwise. */
    fun planLogs(s: Scan, keepLastCrash: Boolean): Plan {
        val files = s.entries.filter { it.cat == Cat.LOGS && !(keepLastCrash && it.rel.endsWith("/last-crash.txt")) }
        return Plan("Delete logs", files, setOf(Cat.LOGS), KEEP + if (keepLastCrash) " The last crash report is kept." else "",
            "New problems are logged again from now on. A deleted crash report can't be copied into a report later.")
    }

    fun planExports(s: Scan, selected: Set<String>): Plan {
        val files = s.entries.filter { it.cat == Cat.EXPORTS && it.rel in selected }
        return Plan("Delete selected exports", files, setOf(Cat.EXPORTS), KEEP.replace(" exports,", "") + " Exports you didn't select are kept.",
            "Copies you already shared or saved elsewhere are not affected; these copies can be exported again from the app.")
    }

    /** The semantic index file only; the vectors inside the database are cleared row by row by the caller (never the database file). */
    fun planIndex(s: Scan): Plan = Plan("Rebuild search indexes", s.entries.filter { it.cat == Cat.INDEX }, setOf(Cat.INDEX),
        KEEP + " Every document's text and its sections are kept; only the search vectors are rebuilt from them.",
        "Search uses keywords until the index is built again (Knowledge → Build index, or it fills in as you ask). The database file itself doesn't shrink; the freed room inside it is reused.")

    // ------------------------------------------------------------------ the only deletion
    /** Deletes [plan]'s files, re-checking each one first. Partial failures are reported, never hidden. */
    fun execute(plan: Plan, roots: Map<String, File>, isCancelled: () -> Boolean = { false }): Outcome {
        if (plan.blocked != null) return Outcome(0, 0, emptyList(), plan.delete.map { it.rel }, false)
        val canon = roots.values.mapNotNull { runCatching { it.canonicalPath + File.separator }.getOrNull() }
        var n = 0; var bytes = 0L; val failed = ArrayList<String>(); val refused = ArrayList<String>()
        for (e in plan.delete) {
            if (isCancelled()) return Outcome(n, bytes, failed, refused, true)
            val cat = classify(e.rel).first
            val inside = runCatching { e.file.canonicalPath }.getOrNull()?.let { p -> canon.any { p.startsWith(it) } } == true
            val link = runCatching { Files.isSymbolicLink(e.file.toPath()) }.getOrDefault(true)
            if (cat in Cat.protectedCats || cat !in plan.allowed || cat != e.cat || !inside || link) { refused += e.rel; continue }
            if (!e.file.exists()) continue
            val size = e.file.length()
            if (e.file.delete()) { n++; bytes += size } else failed += e.rel
        }
        return Outcome(n, bytes, failed, refused, false)
    }

    fun human(b: Long): String = when { b >= 1L shl 30 -> "%.2f\u00A0GB".format(b / (1L shl 30).toDouble()); b >= 1L shl 20 -> "%.1f\u00A0MB".format(b / (1L shl 20).toDouble())
        b >= 1024 -> "%.0f\u00A0KB".format(b / 1024.0); else -> "$b\u00A0B" }      // 9.2 dev.7: number and unit stay together
}
