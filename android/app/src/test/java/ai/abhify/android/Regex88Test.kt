package ai.abhify.android

import ai.abhify.android.agent.OsCore
import ai.abhify.android.chat.Markdown
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** 8.8 regex audit: the chat markdown runs on every streamed token, so worst cases must stay fast; output unchanged. */
class Regex88Test {
    private fun ms(f: () -> Unit): Long { val t = System.nanoTime(); f(); return (System.nanoTime() - t) / 1_000_000 }

    @Test fun headingsAreTheSameAndFast() {
        fun head(s: String) = (Markdown.parse(s).single() as Markdown.Block.Heading).let { h -> h.level to h.spans.joinToString("") { it.text } }
        assertEquals(1 to "Title", head("# Title ###"))
        assertEquals(2 to "C", head("## C#"))                                   // closing #s were always dropped
        assertEquals(1 to "a # b", head("# a # b"))
        assertEquals(3 to "Spaced", head("   ### Spaced   "))
        assertTrue(ms { Markdown.parse("# a" + " ".repeat(8000) + "x") } < 300)  // was cubic: 800 spaces took ~0.4 s, 4000 never finished
    }

    @Test fun linksAndLongParagraphsAreFast() {
        val spans = Markdown.inline("see [docs](https://example.com/a) and https://x.org/p, here")
        assertEquals("https://example.com/a", spans.first { it.text == "docs" }.link)
        assertEquals("https://x.org/p", spans.first { it.text == "https://x.org/p" }.link)
        val para = (1..2000).joinToString(" ") { if (it % 7 == 0) "[W$it]" else "how here has" }   // ~24k chars, many h-words and [
        assertTrue(ms { repeat(5) { Markdown.parse(para) } } < 1500)
    }

    @Test fun claimCheckIsFastOnLongWhitespace() {
        assertTrue(ms { assertFalse(OsCore.claimsAction("task" + " ".repeat(20000) + "x")) } < 300)
        assertTrue(OsCore.claimsAction("Task created: Buy milk"))
    }
}
