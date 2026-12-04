package ai.abhify.android

import ai.abhify.android.ui.AppViewModel.Route
import ai.abhify.android.ui.QuickAccess
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.8 dynamic pages: Quick access on More (most used pages) and the shared entrance motion. */
class Dynamic88Test {
    @Test fun quickAccessShowsMostUsedPagesOnly() {
        assertTrue(QuickAccess.top(emptyMap()).isEmpty())                                   // a new install shows nothing extra
        val uses = QuickAccess.parse("TASKS=5,GOALS=2,OVERVIEW=9,SKILLS=1,BOGUS=7,MEMORIES=x,CALENDAR=3,FOCUS=4")
        assertEquals(listOf(Route.OVERVIEW, Route.TASKS, Route.FOCUS, Route.CALENDAR), QuickAccess.top(uses))   // at most 4, ≥ 2 uses
        assertEquals(uses, QuickAccess.parse(QuickAccess.format(uses)))
    }

    @Test fun pagesRiseInOnceAndStayStillWithReducedMotion() {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "app/src/main/java/ai/abhify/android/ui/Aurora.kt").isFile) d = d.parentFile
        val ui = File(d!!, "app/src/main/java/ai/abhify/android/ui")
        val aurora = File(ui, "Aurora.kt").readText()
        val rise = aurora.substringAfter("fun Modifier.enterRise()").substringBefore("\n}\n")
        assertTrue(rise.contains("Animatable(if (reduced) 1f else 0f)") && rise.contains("graphicsLayer") && rise.contains("coerceAtMost(6)"))
        val comp = File(ui, "Components.kt").readText()
        assertTrue(comp.contains("LocalStagger provides stagger") && comp.contains("LocalStagger provides null"))   // nested cards don't animate twice
    }
}
