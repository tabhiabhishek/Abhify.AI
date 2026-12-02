package ai.abhify.android

import ai.abhify.android.docs.Embedder
import ai.abhify.android.workspace.PersonalSemantic
import ai.abhify.android.workspace.PersonalSemantic.Item
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** 7.3.4 (Android): the local semantic index (fake embedder: bag of words). Changed items re-embedded, deleted items never
 *  returned, damaged file rebuilt, model change re-embeds, wiring is permission-gated and additive. JVM tests, not a device. */
class PersonalSemantic734Test {
    private class Fake(override val id: String = "fake", override val version: Int = 1) : Embedder {
        override val dims = 4096                       // wide enough that unrelated test words never share a slot
        var calls = 0
        override fun embed(texts: List<String>, query: Boolean): List<FloatArray> = texts.map { t ->
            calls++; FloatArray(dims).also { v -> t.lowercase().split(Regex("\\W+")).filter { it.length > 2 }.forEach { w -> v[Math.floorMod(w.hashCode(), dims)] += 1f } } }
    }
    private fun file() = File(Files.createTempDirectory("abhify-734").toFile(), "semantic_index.json")
    private val items = listOf(Item("chat:1", "chat", 10, "Kubernetes", "You: how do I autoscale kubernetes pods"),
        Item("memory:2", "memory", 2, "Memory (Goals)", "I am learning kubernetes for my platform job"),
        Item("note:3", "note", 7, "Groceries", "buy milk bread eggs"))

    @Test fun findsByMeaningWithReferencesAndPreviews() {
        val s = PersonalSemantic(file()); val e = Fake()
        assertEquals(Triple(3, 3, 0), s.sync(items, e))
        val hits = s.search("kubernetes autoscale", items, e)
        assertEquals("chat:1", hits.first().id); assertEquals(10L, hits.first().ref)
        assertTrue(hits.none { it.id == "note:3" }); assertTrue(hits.first().preview.contains("kubernetes"))
    }

    @Test fun onlyChangedItemsAreReEmbeddedAndDeletedNeverReturn() {
        val f = file(); val s = PersonalSemantic(f); val e = Fake()
        s.sync(items, e); val before = e.calls
        assertEquals(Triple(3, 0, 0), s.sync(items, e)); assertEquals(before, e.calls)              // nothing changed
        val edited = items.map { if (it.id == "memory:2") it.copy(text = "I am learning kubernetes and helm") else it }
        assertEquals(1, s.sync(edited, e).second)
        val withoutMemory = edited.filter { it.id != "memory:2" }                                   // deleted (or permission revoked)
        assertTrue(s.search("kubernetes", withoutMemory, e).none { it.id == "memory:2" })          // never shown even before a sync
        assertEquals(1, s.sync(withoutMemory, e).third)
        assertFalse(f.readText().contains("memory:2"))
    }

    @Test fun damagedFileIsRebuiltAndModelChangeReEmbeds() {
        val f = file(); f.writeText("{not json"); val s = PersonalSemantic(f)
        assertEquals(3, s.sync(items, Fake()).second)
        assertEquals(3, s.sync(items, Fake(version = 2)).second)                                    // a new model version: everything again
    }

    @Test fun wiringIsPermissionGatedAndAdditive() {
        val st = File("src/main/java/ai/abhify/android/ui/V40State.kt").readText()
        assertTrue(st.contains("if (!g.consent.allows(\"search.semantic.local\")) return@launch"))
        assertTrue(st.contains("if (g.consent.allows(\"assistant.memories.local\")) g.db.memoryItems().filter { it.confirmed && !it.expired() }"))
        assertTrue(st.contains("val raw = g.db.unifiedSearch(q, allowed"))                           // the keyword search is unchanged
        assertTrue(File("src/main/java/ai/abhify/android/ui/V40Screens.kt").readText().contains("🧭 By meaning"))
    }
}
