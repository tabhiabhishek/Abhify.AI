package ai.abhify.android

import ai.abhify.android.chat.Companion
import ai.abhify.android.chat.MemoryItem
import ai.abhify.android.memory.MemoryCorrections
import ai.abhify.android.memory.MemoryKit
import ai.abhify.android.memory.MemoryReview
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.6 dev.3 memory intelligence: the shared cases Windows and the Web app also run, plus the phone's own wiring. */
class MemoryChecks96Test {
    private val day = 86_400_000L
    private val cases: JSONObject by lazy {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/memory_checks_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/memory_checks_cases.json").readText())
    }
    private fun JSONArray.objs() = (0 until length()).map { getJSONObject(it) }
    private fun JSONArray.strs() = (0 until length()).map { getString(it) }
    private fun item(id: Long, content: String, createdAt: Long = 0, useCount: Int = 0) =
        MemoryItem(id, "u$id", content, "General", 2, true, "manual", null, createdAt, createdAt, null, useCount, null)
    private fun items(a: JSONArray) = a.strs().mapIndexed { i, c -> item(i + 1L, c) }
    private fun kind(block: String?) = when {
        block == null -> null
        block.startsWith("Already in memory") -> "duplicate"
        block.contains("may contradict") -> "conflict"
        else -> "sensitive"
    }

    @Test fun sharedCases() {
        val failed = mutableListOf<String>()
        for (o in cases.getJSONArray("similar").objs())
            if (MemoryKit.similar(o.getString("a"), o.getString("b")) != o.getBoolean("want")) failed += "similar: " + o.getString("a")
        for (o in cases.getJSONArray("contradicts").objs()) {
            val a = o.getString("a"); val b = o.getString("b"); val w = o.getBoolean("want")
            if (MemoryReview.contradicts(a, b) != w || MemoryReview.contradicts(b, a) != w) failed += "contradicts: $a | $b"
        }
        for (o in cases.getJSONArray("sensitive").objs())
            if (MemoryKit.sensitive(o.getString("q")) != o.getJSONArray("want").strs()) failed += "sensitive: " + o.getString("q")
        for (o in cases.getJSONArray("remember").objs()) {
            val got = kind(MemoryReview.chatRememberBlock(o.getString("q"), items(o.getJSONArray("items")), related = { _, _ -> false }))
            if (got != o.optString("want").takeIf { !o.isNull("want") }) failed += "remember: " + o.getString("q") + " -> $got"
        }
        for (o in cases.getJSONArray("correction").objs()) {
            val want = if (o.isNull("want")) null else o.getString("want")
            if (MemoryCorrections.correction(o.getString("q")) != want) failed += "correction: " + o.getString("q")
            if (Companion.turn(o.getString("q"), emptyList()).contains(MemoryCorrections.CORRECTION_NOTE) != (want != null)) failed += "note: " + o.getString("q")
        }
        for (o in cases.getJSONArray("offer").objs()) {
            val want = if (o.isNull("want")) null else o.getString("want")
            if (MemoryCorrections.offerContent(o.getString("q"), o.getString("prev"), o.getJSONArray("items").strs()) != want) failed += "offer: " + o.getString("q")
        }
        for (o in cases.getJSONArray("why").objs()) {
            val m = o.getJSONObject("m")
            if (MemoryCorrections.whyUseful(m.optString("purpose"), m.optInt("use_count"), m.optString("category")) != o.getString("want")) failed += "why: " + o.getString("want")
        }
        assertEquals(emptyList<String>(), failed)
    }

    @Test fun sharedFindingsAndKeep() {
        val f = cases.getJSONObject("findings")
        val now = f.getLong("now_days") * day
        val ms = f.getJSONArray("items").objs().map { item(it.getLong("id"), it.getString("content"), now - it.getLong("created_days") * day, it.getInt("use_count")) }
        val shared = setOf(MemoryReview.Kind.CONFLICT, MemoryReview.Kind.DUPLICATE, MemoryReview.Kind.UNUSED)
        fun keys(dismissed: Set<String>) = MemoryReview.review(ms, now, dismissed, unusedDays = f.getInt("unused_days")).filter { it.kind in shared }
            .map { r -> r.kind.name.lowercase() + ":" + r.memories.map { it.id.toString() }.sorted().joinToString("|") }
        assertEquals(f.getJSONArray("want").strs(), keys(emptySet()))
        // "Keep both" is remembered by the phone's own key (uids)
        val dup = MemoryReview.review(ms, now, unusedDays = f.getInt("unused_days")).first { it.kind == MemoryReview.Kind.DUPLICATE }
        assertEquals(f.getJSONArray("want_after_dismiss").strs(), keys(setOf(dup.key)))
        // off unless the user turns it on; a kept (reviewed) memory isn't suggested again
        assertTrue(MemoryReview.review(ms, now).none { it.kind == MemoryReview.Kind.UNUSED })
        val reviewed = ms.map { if (it.id == 3L) it.copy(reviewedAt = now) else it }
        assertTrue(MemoryReview.review(reviewed, now, unusedDays = 30).none { it.kind == MemoryReview.Kind.UNUSED })
    }

    @Test fun hindiRememberIsCheckedInChat() {
        val block = MemoryReview.chatRememberBlock("main Mumbai mein rehta hoon", listOf(item(1, "Lives in Pune")), related = { _, _ -> false })
        assertTrue(block!!.contains("may contradict"))
    }

    @Test fun viewModelOnlyOffersAndRespectsSwitches() {
        val src = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertTrue(src.contains("correctionOffer(question, history, project?.useMemory == false)"))
        assertTrue(src.contains("if (privateChat.value || projectWithoutMemory || !g.memoriesEnabled || !g.consent.allows(\"assistant.memories.local\")) return null"))
        val fn = src.substringAfter("private suspend fun correctionOffer").substringBefore("\n    }\n")
        for (write in listOf("addMemoryItem", "updateMemory", "deleteMemory", "setMemory")) assertFalse(write, fn.contains(write))
        val screens = File("src/main/java/ai/abhify/android/ui/V34Screens.kt").readText()
        assertTrue(screens.contains("MemoryCorrections.whyUseful(it2)") && screens.contains("vm.setMemoryUnusedDays(d)"))
    }
}
