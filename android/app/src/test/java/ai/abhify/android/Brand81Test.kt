package ai.abhify.android

import ai.abhify.android.ui.Brand
import ai.abhify.android.ui.ThemeTokens
import ai.abhify.android.ui.contrast
import androidx.compose.ui.graphics.Color
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 8.1 look and feel (owner-approved): the Abhify logo palette and the particle-halo orb with the logo's A-mark. */
class Brand81Test {
    private val aurora = File("src/main/java/ai/abhify/android/ui/Aurora.kt").readText()

    @Test fun logoColoursAndTheirLightThemeVersions() {
        assertEquals(Color(0xFF2F6BFF), Brand.Synapse)          // logo blue
        assertEquals(Color(0xFF7ED957), Brand.Cyan)             // logo green
        assertEquals(Color(0xFF2456E0), Brand.LogoBlueLight)
        assertEquals(Color(0xFF3E9B1F), Brand.LogoGreenLight)
        // the logo green is too pale on white, so light mode uses the deepened green (>= 3:1 for graphics) ...
        assertTrue(contrast(Brand.Cyan, Color.White, Color.White) < 3.0)
        assertTrue(contrast(Brand.LogoGreenLight, Color.White, Color.White) >= 3.0)
        assertTrue(contrast(Color.White, Brand.LogoBlueLight, Brand.LogoBlueLight) >= 4.5)
        // ... and both logo colours stand out on the navy disc
        assertTrue(contrast(Brand.Synapse, Brand.OrbDisc, Brand.OrbDisc) >= 3.0)
        assertTrue(contrast(Brand.Cyan, Brand.OrbDisc, Brand.OrbDisc) >= 3.0)
        assertTrue(ThemeTokens.lightExtra.auroraA.alpha in 0.05f..0.2f)
    }

    @Test fun orbIsTheParticleHaloAroundTheAMark() {
        assertTrue(aurora.contains("drawLine(blue, p(50f, 76f), p(60f, 44f), 7f * u, round)"))     // A, blue left leg
        assertTrue(aurora.contains("drawLine(green, p(60f, 44f), p(70f, 76f), 7f * u, round)"))    // A, green right leg
        assertTrue(aurora.contains("PathEffect.dashPathEffect(floatArrayOf(14f * u, 40f * u), -swoosh * 54f * u)"))   // travelling swoosh
        assertTrue(aurora.contains("if (size >= 40) {"))                                          // small orbs keep one ring
        assertTrue(aurora.contains("val disc = if (darkTheme) Brand.OrbDisc else Color.White"))   // theme-aware disc
        assertTrue(aurora.contains("val animate = !reduced && !still && state != OrbState.ERROR"))   // reduced motion: still
    }
}
