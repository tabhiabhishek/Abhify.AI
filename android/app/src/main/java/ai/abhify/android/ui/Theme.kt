package ai.abhify.android.ui

import ai.abhify.android.R
import android.provider.Settings
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.Easing
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.draw.drawBehind
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * 4.6 "Aurora" brand tokens, shared with the desktop/web app (frontend/styles.css :root).
 * A deep-indigo night (dark) or warm lavender-white (light) lit by soft aurora light; electric violet is the brand,
 * and every feature has its own hue (see [Accent]). Names are kept from 4.3 so every screen follows; values are
 * WCAG-checked in ContrastTest.
 */
object Brand {
    // 7.0 "Synapse" names, 8.1 Abhify logo palette (owner-approved): navy layers, logo blue intelligence, logo green live data
    // (shared with frontend/styles.css :root)
    val Bg1 = Color(0xFF060A14)          // deep navy: dark background
    val Bg2 = Color(0xFF16203D)          // raised navy (dialogs, sheets, composer)
    val Surface = Color(0xFF0D1426)      // cards
    val Glass = Color(0xE60D1426)        // cards over the ambient light: 90 % surface, the light shows through slightly
    val GlassStrong = Bg2
    val Line = Color(0xFF263354)         // blue-tinted hairline
    val Text = Color(0xFFEEF3FF)
    val Muted = Color(0xFFAEB9DA)
    val Violet = Color(0xFF2A62F0)       // brand fill (logo blue, deepened): primary buttons, selected chips (white text 5.1:1)
    val Violet2 = Color(0xFF9DBBFF)      // brand-coloured text on navy (>= 4.5:1); use colorScheme.tertiary outside this file
    val Synapse = Color(0xFF2F6BFF)      // 8.1 logo blue: the orb's left leg and rings, gradients (not for small text on light)
    val CyanText = Color(0xFFA8EC8A)     // live-data text (source chips, "checked … ago")
    val Azure = Color(0xFF3B82F6)
    val Mint = Color(0xFF2DD4BF)
    val Coral = Color(0xFFFF7A6B)
    val Lavender = Color(0xFFB8CCFF)     // soft logo blue for text and icons on navy
    val Cyan = Color(0xFF7ED957)         // 8.1 logo green: live data, the orb's right leg and inner ring, waveform
    val LightBg = Color(0xFFF5F7FC)
    val LogoBlueLight = Color(0xFF2456E0)   // logo blue for light backgrounds (white text 6.0:1)
    val LogoGreenLight = Color(0xFF3E9B1F)  // logo green deepened for white (3.5:1; #7ED957 is only 1.8:1 there)
    val OrbDisc = Color(0xFF0B1428)      // the orb's navy disc
    val OrbHi = Color(0xFFCFE0FF)        // the orb's light swoosh and outer ring
    val Green = Color(0xFF34D399)
    val Red = Color(0xFFFF8A8A)
    val Amber = Color(0xFFFBBF24)
    /** The brand gradient (logo blue → logo green), used sparingly: the launch ring, the send buttons. Icons only on it (no text). */
    val Accent = Brush.linearGradient(listOf(Synapse, Cyan))
    /** The deep logo blue: surfaces with white text on them (your chat bubbles); >= 6:1 everywhere. */
    val Deep = Brush.linearGradient(listOf(Color(0xFF2456E0), Color(0xFF1E4FD0), Color(0xFF1A45B8)))
    val Radius = 16.dp                   // cards (7.0 Synapse)
}

/**
 * 4.6 feature identities: each area has one hue, used for its icon tiles, section tabs, progress and highlights.
 * [dark]/[light] are text-safe on each theme's background; [g1]→[g2] is the tile gradient (white icons on top).
 */
enum class Accent(val dark: Color, val light: Color, val g1: Color, val g2: Color) {
    CHAT(Color(0xFF9DBBFF), Color(0xFF2456E0), Color(0xFF2456E0), Color(0xFF2F8F3A)),
    STUDY(Color(0xFF34D3B4), Color(0xFF0F766E), Color(0xFF0F766E), Color(0xFF0D9488)),
    DOCS(Color(0xFF7DB2FF), Color(0xFF1D5FD1), Color(0xFF1D4ED8), Color(0xFF0284C7)),
    CAREER(Color(0xFFFF9A8C), Color(0xFFB23A0B), Color(0xFFE11D48), Color(0xFFEA580C)),
    KNOWLEDGE(Color(0xFFFBBF24), Color(0xFF92400E), Color(0xFFB45309), Color(0xFFD97706)),
    MEMORY(Color(0xFFE99BFF), Color(0xFFA21CAF), Color(0xFFA21CAF), Color(0xFFC026D3)),
    SYSTEM(Color(0xFF9AA6FF), Color(0xFF4338CA), Color(0xFF4338CA), Color(0xFF0284C7));
    val brush get() = Brush.linearGradient(listOf(g1, g2))
}

/** The current theme's text-safe colour for this accent. */
val Accent.text: Color @Composable get() = if (LocalExtra.current.dark) dark else light

/**
 * Spacing and size tokens (4-pt scale): every page and card uses these instead of literal numbers, so all screens share one
 * rhythm. (dp values; text sizes come from MaterialTheme.typography and follow the user's font scale.)
 */
object Dimens {
    val gutter = 16.dp          // page side padding
    val gap = 12.dp             // between cards / sections on a page
    val cardPadding = 16.dp
    val cardGap = 8.dp          // between items inside a card
    val small = 8.dp
    val tiny = 4.dp
    val large = 24.dp
    val maxWidth = 680.dp       // readable line length on tablets / landscape
    val touch = 48.dp           // minimum touch target (Material / WCAG)
    val rowHeight = 56.dp       // navigation rows
    val fieldRadius = 12.dp
    val composerRadius = 20.dp
    val dialogRadius = 24.dp
}

/** 4.5 motion tokens. Every animation uses one of these; reducedMotion() turns them into instant changes. */
object Motion {
    const val FAST = 120          // press, toggles
    const val BASE = 220          // tab switch, chips, expand, navigation indicator
    const val EMPHASIS = 340      // dialogs, sheets, cards entering, page changes
    const val BREATH = 2600       // the AI orb's idle breathing period (only while visible, off with reduced motion)
    val Standard = CubicBezierEasing(0.2f, 0f, 0f, 1f)
    val Emphasized = CubicBezierEasing(0.05f, 0.7f, 0.1f, 1f)
    fun <T> tween(ms: Int, reduced: Boolean, easing: Easing = Standard) = androidx.compose.animation.core.tween<T>(if (reduced) 0 else ms, easing = easing)
}

/** 10.0 dev.5: "Reduce animations" in the app (Settings → Appearance). */
val LocalReduceMotion = androidx.compose.runtime.staticCompositionLocalOf { false }

/**
 * 10.4 (P6): the system's "Remove animations" as read by the activity, again each time the app resumes (so turning it on
 * or off in the phone's settings takes effect on return). null = not provided (previews, tests): read once, as before.
 */
val LocalSystemReduceMotion = androidx.compose.runtime.staticCompositionLocalOf<Boolean?> { null }

/** The system animator duration scale is 0 (Accessibility → Remove animations, or Developer options). */
fun systemAnimationsOff(ctx: android.content.Context): Boolean =
    runCatching { Settings.Global.getFloat(ctx.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f }.getOrDefault(false)

/** True when the user turned animations off (Accessibility → Remove animations, or animator duration scale 0), or in the app. */
@Composable
fun reducedMotion(): Boolean {
    val ctx = LocalContext.current
    if (LocalReduceMotion.current) return true
    LocalSystemReduceMotion.current?.let { return it }                    // 10.4: re-read on every resume by MainActivity
    return remember(ctx) { systemAnimationsOff(ctx) }
}

/** Colours that Material's scheme has no slot for (card surface, hairlines, status, accent, aurora lights). */
data class Extra(val glass: Color, val glassStrong: Color, val line: Color, val muted: Color, val ok: Color, val warn: Color, val bad: Color,
                 val bg: Brush, val userBubble: Brush, val codeBg: Color, val accent: Color, val dark: Boolean = true,
                 val auroraA: Color = Color.Transparent, val auroraB: Color = Color.Transparent, val auroraC: Color = Color.Transparent)

val LocalExtra = staticCompositionLocalOf { darkExtra }

internal val darkExtraPublic get() = darkExtra
internal val lightExtraPublic get() = lightExtra
// text-safe status colours (WCAG AA on the card surfaces of each theme)
private val darkExtra = Extra(Brand.Glass, Brand.GlassStrong, Brand.Line, Brand.Muted, Brand.Green, Brand.Amber, Brand.Red,
    SolidColor(Brand.Bg1), Brand.Deep, Color(0xFF08101E), Brand.Cyan,
    // 8.1: a logo-blue glow top-left and a logo-green glow low right, restrained so surfaces read as premium, not noisy
    auroraA = Brand.Synapse.copy(alpha = 0.16f), auroraB = Brand.Cyan.copy(alpha = 0.07f), auroraC = Brand.Cyan.copy(alpha = 0.05f))

private val lightExtra = Extra(Color(0xF2FFFFFF), Color.White, Color(0xFFE2E7F3), Color(0xFF4F5874), Color(0xFF047857), Color(0xFFA14A06), Color(0xFFB91C1C),
    SolidColor(Brand.LightBg), Brand.Deep, Color(0xFFEDF1FA), Color(0xFF2F7A14), dark = false,
    auroraA = Brand.LogoBlueLight.copy(alpha = 0.12f), auroraB = Brand.LogoGreenLight.copy(alpha = 0.08f), auroraC = Brand.LogoBlueLight.copy(alpha = 0.06f))

// Dark: Material uses primary as a text colour too (text buttons, links, checkboxes), so it is the lighter violet with dark
// text on it; the brand violet fills the primary action buttons (PrimaryButton) with white text.
private val dark: ColorScheme = darkColorScheme(
    primary = Brand.Violet2, onPrimary = Color(0xFF0A1840), primaryContainer = Color(0xFF1C2D66), onPrimaryContainer = Color(0xFFE3EBFF),
    secondary = Brand.Lavender, onSecondary = Color(0xFF0A1840), secondaryContainer = Color(0xFF1C2D66), onSecondaryContainer = Color(0xFFE3EBFF),
    tertiary = Brand.Violet2,
    background = Brand.Bg1, onBackground = Brand.Text, surface = Brand.Bg1, onSurface = Brand.Text,
    surfaceVariant = Brand.Bg2, onSurfaceVariant = Brand.Muted, surfaceContainerLowest = Color(0xFF080D19), surfaceContainerLow = Brand.Surface,
    surfaceContainer = Brand.Surface, surfaceContainerHigh = Brand.Bg2, surfaceContainerHighest = Color(0xFF1E2A4A),
    outline = Color(0xFF3A4A70), outlineVariant = Brand.Line,
    error = Brand.Red, onError = Color(0xFF2A0A0A), errorContainer = Color(0xFF3B1218), onErrorContainer = Color(0xFFFECACA),
)

private val light: ColorScheme = lightColorScheme(
    primary = Color(0xFF2456E0), onPrimary = Color.White, primaryContainer = Color(0xFFE3EBFF), onPrimaryContainer = Color(0xFF0E2A78),
    secondary = Color(0xFF2F7A14), onSecondary = Color.White, secondaryContainer = Color(0xFFE5F5DC), onSecondaryContainer = Color(0xFF173D0A),
    tertiary = Color(0xFF2456E0),
    background = Brand.LightBg, onBackground = Color(0xFF10152B), surface = Brand.LightBg, onSurface = Color(0xFF10152B),
    surfaceVariant = Color(0xFFEDF1FA), onSurfaceVariant = Color(0xFF4F5874), surfaceContainerLowest = Color.White, surfaceContainerLow = Color.White,
    surfaceContainer = Color.White, surfaceContainerHigh = Color.White, surfaceContainerHighest = Color(0xFFEDF1FA),
    outline = Color(0xFFC7CFE4), outlineVariant = Color(0xFFE2E7F3), error = Color(0xFFB91C1C),
)

@OptIn(ExperimentalTextApi::class)
private fun inter(w: Int) = Font(R.font.inter, FontWeight(w), variationSettings = FontVariation.Settings(FontVariation.weight(w)))

@OptIn(ExperimentalTextApi::class)
val Inter = FontFamily(inter(400), inter(500), inter(600), inter(700))

@OptIn(ExperimentalTextApi::class)
private fun grotesk(w: Int) = Font(R.font.space_grotesk, FontWeight(w), variationSettings = FontVariation.Settings(FontVariation.weight(w)))

/** 7.0 Synapse display face: headings, big numbers, the wordmark. */
@OptIn(ExperimentalTextApi::class)
val Grotesk = FontFamily(grotesk(500), grotesk(600), grotesk(700))

@OptIn(ExperimentalTextApi::class)
private fun mono(w: Int) = Font(R.font.jetbrains_mono, FontWeight(w), variationSettings = FontVariation.Settings(FontVariation.weight(w)))

/** 7.0 Synapse data face: anything factual (times, sources, model names, eyebrow labels) and code. */
@OptIn(ExperimentalTextApi::class)
val Mono = FontFamily(mono(400), mono(500), mono(600))

/** Eyebrow label: mono, uppercase by the caller, wide tracking (section labels on cards). */
val EyebrowStyle = TextStyle(fontFamily = Mono, fontSize = 11.sp, lineHeight = 14.sp, letterSpacing = 1.3.sp, fontWeight = FontWeight(500))
/** Metadata: source chips, timestamps, model names. */
val MetaStyle = TextStyle(fontFamily = Mono, fontSize = 12.sp, lineHeight = 16.sp, fontWeight = FontWeight(400))

private val type = Typography().let { t ->
    fun TextStyle.inter(size: Int, weight: Int, line: Int) = copy(fontFamily = Inter, fontSize = size.sp, fontWeight = FontWeight(weight), lineHeight = line.sp)
    fun TextStyle.grotesk(size: Int, weight: Int, line: Int) = copy(fontFamily = Grotesk, fontSize = size.sp, fontWeight = FontWeight(weight), lineHeight = line.sp, letterSpacing = (-0.2).sp)
    Typography(
        // 4.5 scale: display 34 (launch, greeting), page title 22–24, section 18, card title 16, body 16, secondary 14, caption 13
        // 7.0 Synapse: Space Grotesk for display, headlines and titles; Inter for body and labels
        displaySmall = t.displaySmall.grotesk(34, 700, 40), headlineMedium = t.headlineMedium.grotesk(28, 700, 34),
        headlineSmall = t.headlineSmall.grotesk(24, 600, 30), titleLarge = t.titleLarge.grotesk(22, 600, 28),
        titleMedium = t.titleMedium.grotesk(18, 600, 24), titleSmall = t.titleSmall.inter(16, 600, 22),
        bodyLarge = t.bodyLarge.inter(16, 400, 24), bodyMedium = t.bodyMedium.inter(15, 400, 22), bodySmall = t.bodySmall.inter(14, 400, 20),
        labelLarge = t.labelLarge.inter(16, 600, 20), labelMedium = t.labelMedium.inter(14, 500, 18), labelSmall = t.labelSmall.inter(13, 500, 16),
    )
}

/** 8.12 accent colours: (text-safe colour on the dark theme, on the light theme). "blue" is the Abhify default. Same set as the Web app. */
val ACCENTS: Map<String, Pair<Color, Color>> = linkedMapOf(
    "blue" to (Color(0xFF9DBBFF) to Color(0xFF2456E0)), "violet" to (Color(0xFFC9B8FF) to Color(0xFF5B2BD6)),
    "teal" to (Color(0xFF7EE0E6) to Color(0xFF0B6B74)), "green" to (Color(0xFFA8EC8A) to Color(0xFF2E7D32)),
    "amber" to (Color(0xFFFCD38A) to Color(0xFF9A4708)), "rose" to (Color(0xFFFFB3CC) to Color(0xFFAD1457)))

@Composable
fun AbhifyTheme(mode: String, accent: String = "blue", highContrast: Boolean = false, content: @Composable () -> Unit) {
    val isDark = when (mode) { "light" -> false; "system" -> isSystemInDarkTheme(); else -> true }
    val pair = ACCENTS[accent]
    val scheme = (if (isDark) dark else light).let { base ->
        if (pair == null || accent == "blue") base
        else base.copy(primary = if (isDark) pair.first else pair.second, onPrimary = if (isDark) Color(0xFF14102A) else Color.White,
            surfaceTint = if (isDark) pair.first else pair.second)
    }
    val extra0 = (if (isDark) darkExtra else lightExtra).let { e -> if (pair == null || accent == "blue") e else e.copy(accent = if (isDark) pair.first else pair.second) }
    // 10.0 dev.5: high contrast: secondary text and lines as strong as the main text
    val extra = if (highContrast) extra0.copy(muted = scheme.onSurface, line = scheme.onSurface.copy(alpha = 0.8f)) else extra0
    CompositionLocalProvider(LocalExtra provides extra) {
        MaterialTheme(colorScheme = scheme, typography = type,
            shapes = Shapes(small = RoundedCornerShape(Dimens.fieldRadius), medium = RoundedCornerShape(Brand.Radius), large = RoundedCornerShape(20.dp),
                extraLarge = RoundedCornerShape(Dimens.dialogRadius)),
            content = content)
    }
}

/**
 * 4.6 Aurora background: the theme's base colour lit by three soft radial lights (violet top-left, azure top-right,
 * mint/coral low). 8.8: the lights drift slowly, follow the part of the day and glow while the AI works (draw phase only;
 * still when the phone's "Remove animations" is on).
 * It also provides the theme's text colour: RC.3 drew on this Box without a Material Surface, so any Text without
 * an explicit colour fell back to LocalContentColor's default (black) — dark-on-dark text in the dark theme.
 */
/** 8.8 living aurora: how strongly the background glows (0 = calm, 1 = Abhi is thinking or listening). */
val LocalAuraBoost = androidx.compose.runtime.compositionLocalOf { 0f }

/** 8.8 living aurora: the part of the day (0 dawn, 1 day, 2 dusk, 3 night) for the local hour. Pure (tested). */
fun dayPart(hour: Int): Int = when (hour) { in 5..7 -> 0; in 8..16 -> 1; in 17..19 -> 2; else -> 3 }

/** Per part of the day: strength of the blue light, the green light and the third (ribbon) light. */
internal fun auroraMix(part: Int): Triple<Float, Float, Float> = when (part) {
    0 -> Triple(1.15f, 0.9f, 1.3f)      // dawn: brighter blue, a warm ribbon
    1 -> Triple(1.0f, 1.0f, 1.0f)       // day: as before
    2 -> Triple(0.9f, 1.25f, 1.2f)      // dusk: more green
    else -> Triple(0.8f, 1.1f, 0.8f)    // night: deeper and calmer
}

@Composable
fun BrandBackground(modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    val x = LocalExtra.current
    val reduced = reducedMotion()
    // 8.8 living aurora: the lights drift slowly (about a minute per cycle), follow the part of the day and glow while Abhi
    // works. Only the draw phase reads the animated values, so nothing recomposes; "Remove animations" keeps it still.
    var part by remember { androidx.compose.runtime.mutableIntStateOf(dayPart(java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY))) }
    androidx.compose.runtime.LaunchedEffect(Unit) {
        while (true) { kotlinx.coroutines.delay(5 * 60_000L); part = dayPart(java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY)) }
    }
    // The drift is a few pixels per second, so it updates 4 times a second (not every frame): it looks the same and keeps
    // the GPU idle between updates (battery). Compose pauses it while the app is not visible.
    val t = remember { androidx.compose.runtime.mutableFloatStateOf(0f) }
    if (!reduced) androidx.compose.runtime.LaunchedEffect(Unit) {
        val start = System.currentTimeMillis()
        while (true) {
            val c = ((System.currentTimeMillis() - start) % 120_000L) / 60_000f       // 0..2 over two minutes
            t.floatValue = if (c <= 1f) c else 2f - c                                  // there and back
            kotlinx.coroutines.delay(250)
        }
    }
    val boost by androidx.compose.animation.core.animateFloatAsState(LocalAuraBoost.current, androidx.compose.animation.core.tween(if (reduced) 0 else 1200), label = "boost")
    val (ma, mb, mc) = auroraMix(part)
    CompositionLocalProvider(androidx.compose.material3.LocalContentColor provides MaterialTheme.colorScheme.onBackground) {
        Box(modifier.fillMaxSize().background(x.bg).drawBehind {
            val r = size.maxDimension
            val p = t.floatValue
            val w = (Math.sin(p * Math.PI * 2).toFloat() + 1f) / 2f          // 0..1, smooth
            val g = 1f + 0.6f * boost
            fun lit(c: Color, m: Float) = c.copy(alpha = (c.alpha * m * g).coerceIn(0f, 0.6f))
            drawRect(Brush.radialGradient(listOf(lit(x.auroraA, ma), Color.Transparent),
                center = androidx.compose.ui.geometry.Offset(size.width * (0.1f + 0.12f * p), size.height * (0.02f + 0.05f * w)), radius = r * (0.55f + 0.05f * boost)))
            drawRect(Brush.radialGradient(listOf(lit(x.auroraB, mb), Color.Transparent),
                center = androidx.compose.ui.geometry.Offset(size.width * (0.95f - 0.15f * w), size.height * (0.12f + 0.06f * p)), radius = r * 0.5f))
            drawRect(Brush.radialGradient(listOf(lit(x.auroraC, mc), Color.Transparent),
                center = androidx.compose.ui.geometry.Offset(size.width * (0.5f + 0.2f * (w - 0.5f)), size.height * (1.02f - 0.08f * p)), radius = r * (0.6f + 0.08f * boost)))
        }, content = content)
    }
}

/** WCAG 2.x contrast ratio of [fg] drawn over [bg] (alpha composited), for tests and checks. */
fun contrast(fg: Color, bg: Color, base: Color = Brand.Bg1): Double {
    fun over(top: Color, under: Color) = Color(top.red * top.alpha + under.red * (1 - top.alpha), top.green * top.alpha + under.green * (1 - top.alpha),
        top.blue * top.alpha + under.blue * (1 - top.alpha), 1f)
    fun lum(c: Color): Double {
        fun ch(v: Float) = v.toDouble().let { if (it <= 0.03928) it / 12.92 else Math.pow((it + 0.055) / 1.055, 2.4) }
        return 0.2126 * ch(c.red) + 0.7152 * ch(c.green) + 0.0722 * ch(c.blue)
    }
    val b = over(bg, base); val f = over(fg, b)
    val (l1, l2) = lum(f) to lum(b)
    return (maxOf(l1, l2) + 0.05) / (minOf(l1, l2) + 0.05)
}

/** The colour pairs every screen uses, so tests check the real tokens (dark and light). */
object ThemeTokens {
    val darkExtra get() = darkExtraPublic
    val lightExtra get() = lightExtraPublic
}

val glassBorder @Composable get() = BorderStroke(1.dp, LocalExtra.current.line)

/** Monospace text for code (blocks and inline), sized to stay readable on phones. */
val CodeStyle = TextStyle(fontFamily = Mono, fontSize = 14.sp, lineHeight = 20.sp)

/** Syntax colours that stay readable on both code backgrounds (dark: #0A0C1C, light: #EFEDFB). */
data class CodeColors(val keyword: Color, val string: Color, val comment: Color, val number: Color, val function: Color)
val darkCode = CodeColors(Brand.Violet2, Color(0xFF86EFAC), Brand.Muted, Brand.Amber, Color(0xFF7DD3FC))
val lightCode = CodeColors(Color(0xFF2456E0), Color(0xFF166534), Color(0xFF475569), Color(0xFF92400E), Color(0xFF0369A1))
