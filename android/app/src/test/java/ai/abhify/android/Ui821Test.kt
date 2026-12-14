package ai.abhify.android

import ai.abhify.android.model.DeviceInfo
import ai.abhify.android.model.ModelCatalog
import ai.abhify.android.model.ModelSelector
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.2.1 foundation: the phone's better model is offered by its total memory (not the memory free this second), a better
 *  model already on the phone is offered first, the list marks "best for this phone", and the screen tests exist. */
class Ui821Test {
    private val cat = ModelCatalog.parse(File("src/main/assets/model_catalog.json").readText())
    private val small = cat.models.minByOrNull { it.minTotalRamMb }!!
    private val big = cat.models.filter { it.phoneValidated }.maxByOrNull { it.minTotalRamMb }!!   // 9.0: only measured models are offered automatically
    private fun dev(total: Int, avail: Int, thermal: Int = 0) = DeviceInfo(34, "14", "x", "y", "soc", listOf("arm64-v8a"),
        total, avail, false, false, 50_000, 8, setOf("asimd", "asimddp"), null, thermal)

    @Test fun anEightGigabytePhoneIsOfferedTheBetterModelEvenWhenLittleIsFreeRightNow() {
        // 8 GB phone with only 1.2 GB free at this moment: 8.2.0 hid the offer; the free memory is checked again before loading
        assertEquals(big.id, ModelSelector.upgrade(cat, dev(7_600, 1_200), setOf(small.id), small.id)?.id)
        assertNull(ModelSelector.upgrade(cat, dev(4_000, 3_000), setOf(small.id), small.id))            // a 4 GB phone: no
        assertNull(ModelSelector.upgrade(cat, dev(7_600, 6_000, thermal = 3), setOf(small.id), small.id))  // hot: no
        assertEquals(big.id, ModelSelector.best(cat, dev(7_600, 1_200))?.id)
        assertEquals(small.id, ModelSelector.best(cat, dev(4_000, 3_000))?.id)
    }

    @Test fun aBetterModelAlreadyOnThePhoneIsOfferedAsAOneTapSwitch() {
        assertEquals(big.id, ModelSelector.switchTo(cat, dev(7_600, 1_200), setOf(small.id, big.id), small.id)?.id)
        assertNull(ModelSelector.switchTo(cat, dev(7_600, 1_200), setOf(small.id, big.id), big.id))      // already using it
        assertNull(ModelSelector.switchTo(cat, dev(4_000, 3_000), setOf(small.id, big.id), small.id))    // doesn't suit this phone
        val card = File("src/main/java/ai/abhify/android/ui/IntelScreens80.kt").readText()
        assertTrue(card.contains("Button({ vm.pickModel(\"device:\${switchRec.id}\"); hidden = true })"))   // one tap, no download
        assertTrue(File("src/main/java/ai/abhify/android/ui/ManageScreens.kt").readText().contains("Pill(\"best for this phone\""))
    }

    @Test fun screenTestsRunOnRequestAndShipNothingInTheApp() {
        val gradle = File("build.gradle.kts").readText()
        assertTrue(gradle.contains("if (project.hasProperty(\"screens\"))") && gradle.contains("t.exclude(\"**/screens/**\")"))
        assertTrue(gradle.contains("testImplementation(libs.robolectric)") && !gradle.contains("debugImplementation(libs.compose.ui.test"))
        assertTrue(File("src/test/java/ai/abhify/android/screens/ScreensTest.kt").exists())
    }
}
