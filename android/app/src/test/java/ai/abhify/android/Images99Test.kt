package ai.abhify.android

import ai.abhify.android.ui.AppViewModel
import ai.abhify.android.ui.CameraShot
import ai.abhify.android.ui.ShareIn
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.9 dev.2 (phone): "Share to Abhify", Hindi text in images (D4) and the camera through the phone's camera app (D5). */
class Images99Test {
    private val manifest = File("src/main/AndroidManifest.xml").readText()

    @Test fun sharedTextGoesToTheChatBox() {
        assertEquals("Read this", ShareIn.text("  Read this \n"))
        assertNull(ShareIn.text("   ")); assertNull(ShareIn.text(null))
        assertEquals(ShareIn.MAX_TEXT, ShareIn.text("x".repeat(20_000))!!.length)
    }

    @Test fun aShareNeverSkipsTheFirstRunSetup() {
        for (r in listOf(AppViewModel.Route.WELCOME, AppViewModel.Route.SETUP, AppViewModel.Route.PROFILE, AppViewModel.Route.LOGIN))
            assertTrue(r.name, r in ShareIn.ONBOARDING)
        for (r in listOf(AppViewModel.Route.HOME, AppViewModel.Route.IMAGE_TEXT, AppViewModel.Route.SETTINGS)) assertFalse(r.name, r in ShareIn.ONBOARDING)
        assertTrue(ShareIn.NOT_READY.startsWith("Finish setting up"))
    }

    @Test fun shareFiltersAndCameraNeedNoNewPermission() {
        assertFalse("no camera permission", "android.permission.CAMERA" in manifest)
        assertFalse("no media read permission", "READ_MEDIA_IMAGES" in manifest || "READ_EXTERNAL_STORAGE" in manifest)
        assertTrue("android.intent.action.SEND\"" in manifest && "android.intent.action.SEND_MULTIPLE" in manifest)
        val send = manifest.substringAfter("android.intent.action.SEND\"").substringBefore("</intent-filter>")
        for (t in listOf("image/*", "application/pdf", "text/plain")) assertTrue(t, "android:mimeType=\"$t\"" in send)
        assertTrue("<intent><action android:name=\"android.media.action.IMAGE_CAPTURE\" /></intent>" in manifest)   // a query, not a permission
        val paths = File("src/main/res/xml/shared_files.xml").readText()
        assertTrue("<cache-path name=\"camera\" path=\"camera/\" />" in paths && "<cache-path name=\"exports\" path=\"exports/\" />" in paths)
        assertEquals("camera", CameraShot.DIR)
    }

    @Test fun hindiTextUsesTheDevanagariModelOnlyWhenChosen() {
        val gradle = File("build.gradle.kts").readText()
        assertTrue("implementation(libs.mlkit.text.recognition.devanagari)" in gradle && "implementation(libs.mlkit.text.recognition)" in gradle)
        val ocr = File("src/main/java/ai/abhify/android/ocr/AndroidOcr.kt").readText()
        assertTrue("class MlKitOcr(devanagari: Boolean = false)" in ocr && "DevanagariTextRecognizerOptions" in ocr)
        val reader = File("src/main/java/ai/abhify/android/docs/DocumentReader.kt").readText()
        assertTrue("MlKitOcr(g.ocrHindi)" in reader)
        val graph = File("src/main/java/ai/abhify/android/AppGraph.kt").readText()
        assertTrue("prefs.getBoolean(\"ocr_hindi\", false)" in graph)                       // off by default: Latin only, as before
    }
}
