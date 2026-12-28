package ai.abhify.android

import ai.abhify.android.hub.HomeLayout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 10.0 (D3): the phone's Home has "Your review" like Windows and the Web; a saved 9.x order gets it after Learning progress. */
class HomeReview100Test {
    @Test fun reviewCardJoinsSavedOrders() {
        val saved = "today_abhi,today_plan,week_agenda,learning,recent,continue,suggestions,spaces,news,phone_ai,shortcuts"   // a 9.9 phone
        val o = HomeLayout.order(saved)
        assertEquals(o.indexOf("learning") + 1, o.indexOf("review"))
        assertTrue(HomeLayout.order("news,learning").let { it.indexOf("review") == it.indexOf("learning") + 1 })
    }

    @Test fun homeDrawsItOffTheMainThread() {
        val s = File("src/main/java/ai/abhify/android/ui/V45Screens.kt").readText()
        assertTrue(s.contains("\"review\" -> ReviewHomeCard(vm)"))
        assertTrue(s.contains("m = runCatching { monthlyReview(vm) }"))                // monthlyReview reads on Dispatchers.IO
    }
}
