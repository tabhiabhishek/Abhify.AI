package ai.abhify.android.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Row
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Timings of the launch reveal (ms). 8.13 (owner: "it goes to Home instantly; let people see the logo and tagline while the
 *  model and the rest load"): the reveal is calmer and lasts at least MIN, then waits for the app to be ready (the phone's
 *  model loaded, when it answers on the phone) up to MAX. A tap always skips it; with "Remove animations" it is a still lockup. */
object SplashTiming {
    const val LOGO_IN = 520L          // the official mark settles (scale 0.92 → 1)
    const val RING_DELAY = 0L
    const val RING = 900L             // the halo's dots gather into the ring
    const val TEXT_DELAY = 380L       // the name is revealed left to right
    const val TEXT_IN = 520L
    const val WORD_FIRST = 900L       // then the tagline, one word every 280 ms
    const val WORD_STEP = 280L
    const val WORD_IN = 360L
    const val HOLD = 300L
    /** The whole reveal; the opening is shown at least this long. */
    const val TOTAL = WORD_FIRST + 3 * WORD_STEP + WORD_IN + HOLD
    const val MIN = TOTAL
    /** Never longer than this, ready or not (the model keeps loading behind Home). */
    const val MAX = 4500L
    const val FADE_OUT = 250
    /** With "Remove animations" on: a still lockup, long enough to read. */
    const val REDUCED = 1200L
    /** 8.13: returning users get a shorter opening (the first launch keeps the complete introduction). */
    const val SHORT_SPEED = 0.45f
    const val MIN_SHORT = 1200L
    const val MAX_SHORT = 3000L
    const val REDUCED_SHORT = 600L

    /** Pure: may the opening end now? */
    fun canEnd(elapsed: Long, ready: Boolean, reduced: Boolean = false, first: Boolean = true): Boolean {
        val max = if (first) MAX else MAX_SHORT
        val min = if (first) (if (reduced) REDUCED else MIN) else (if (reduced) REDUCED_SHORT else MIN_SHORT)
        return elapsed >= max || (ready && elapsed >= min)
    }
}

/** 8.12 the tagline's colours: the logo's blue → green, one stop per word (dark theme, light theme). */
private val WORD_DARK = listOf(Color(0xFF9DBBFF), Color(0xFF8CCBF5), Color(0xFF86DDB8), Color(0xFFA8EC8A))
private val WORD_LIGHT = listOf(Color(0xFF2456E0), Color(0xFF1E63B8), Color(0xFF1B7A6E), Color(0xFF2E7D32))

/**
 * Launch reveal, once per cold start right after Android's system splash (same background and mark, so the two read as one
 * launch). 8.12 direction "from thought to achievement": the halo's dots gather around the official mark, one soft light
 * brightens once, "Abhify.AI" is revealed, and the tagline travels the logo's blue → green gradient word by word.
 * It never waits for Google Drive, a server or the AI model; tapping skips it; with reduced motion it is a static lockup.
 */
@Composable
fun BrandSplash(ready: () -> Boolean = { true }, status: () -> String = { "" }, first: Boolean = true, onDone: () -> Unit) {
    val reduced = reducedMotion()
    val start = if (reduced) 1f else 0f
    val logo = remember { Animatable(start) }
    val ring = remember { Animatable(start) }
    val name = remember { Animatable(start) }
    val words = remember { List(4) { Animatable(start) } }
    LaunchedEffect(Unit) {
        val t0 = System.currentTimeMillis()
        if (reduced) { while (!SplashTiming.canEnd(System.currentTimeMillis() - t0, ready(), reduced = true, first = first)) delay(50); onDone(); return@LaunchedEffect }
        val k = if (first) 1f else SplashTiming.SHORT_SPEED                     // 8.13: returning users: the same reveal, quicker
        fun ms(v: Long) = (v * k).toLong()
        launch { delay(ms(60)); logo.animateTo(1f, tween(ms(SplashTiming.LOGO_IN).toInt(), easing = Motion.Emphasized)) }
        launch { delay(ms(SplashTiming.RING_DELAY)); ring.animateTo(1f, tween(ms(SplashTiming.RING).toInt(), easing = Motion.Emphasized)) }
        launch { delay(ms(SplashTiming.TEXT_DELAY)); name.animateTo(1f, tween(ms(SplashTiming.TEXT_IN).toInt(), easing = Motion.Standard)) }
        words.forEachIndexed { i, w -> launch { delay(ms(SplashTiming.WORD_FIRST + i * SplashTiming.WORD_STEP)); w.animateTo(1f, tween(ms(SplashTiming.WORD_IN).toInt())) } }
        while (!SplashTiming.canEnd(System.currentTimeMillis() - t0, ready(), first = first)) delay(50)   // 8.13: at least MIN, until ready, at most MAX
        onDone()
    }
    val x = LocalExtra.current
    val wordColours = if (x.dark) WORD_DARK else WORD_LIGHT
    val dot = if (x.dark) Color(0xFF7EB7FF) else Color(0xFF6E9BF5)
    BrandBackground(Modifier.clickable(interactionSource = remember { MutableInteractionSource() }, indication = null, onClickLabel = "Skip", onClick = onDone)
        .semantics { contentDescription = "${BrandText.NAME}. ${BrandText.TAGLINE}" }) {
        Box(Modifier.fillMaxSize().safeDrawingPadding().padding(horizontal = 32.dp), contentAlignment = Alignment.Center) {
            Column(Modifier.widthIn(max = 420.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Box(Modifier.size(176.dp), contentAlignment = Alignment.Center) {
                    // one soft light that brightens once, then the halo's dots gather into a ring (no permanent glow)
                    Canvas(Modifier.fillMaxSize()) {
                        val c = Offset(size.width / 2, size.height / 2)
                        val light = if (ring.value < 0.45f) ring.value / 0.45f else 1f - 0.65f * (ring.value - 0.45f) / 0.55f
                        drawCircle(Brush.radialGradient(listOf(Color(0xFF2F6BFF).copy(alpha = 0.30f * light), Color(0xFF7ED957).copy(alpha = 0.08f * light), Color.Transparent),
                            center = c, radius = size.minDimension / 2), radius = size.minDimension / 2, center = c)
                        val r = size.minDimension / 2 * 0.88f * (1.35f - 0.35f * ring.value)
                        val turn = Math.toRadians((-40.0) * (1 - ring.value))
                        val n = 28
                        for (k in 0 until n) {
                            val a = 2 * Math.PI * k / n + turn
                            drawCircle(dot.copy(alpha = 0.9f * ring.value), radius = 1.7.dp.toPx(), center = Offset(c.x + (r * kotlin.math.cos(a)).toFloat(), c.y + (r * kotlin.math.sin(a)).toFloat()))
                        }
                    }
                    Box(Modifier.alpha(logo.value).scale(0.92f + 0.08f * logo.value)) { Logo(104) }
                }
                // the name, revealed left to right (Space Grotesk via displaySmall; ".AI" in the accent colour, as in the app)
                Text(buildAnnotatedString { append("Abhify"); withStyle(SpanStyle(color = MaterialTheme.colorScheme.primary)) { append(".AI") } },
                    style = MaterialTheme.typography.displaySmall, color = MaterialTheme.colorScheme.onBackground, textAlign = TextAlign.Center,
                    modifier = Modifier.drawWithContent { clipRect(right = size.width * name.value) { this@drawWithContent.drawContent() } })
                // the fixed tagline, word by word, each word one colour stop of the logo's gradient
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally), modifier = Modifier.fillMaxWidth()) {
                    BrandText.TAGLINE.split(" ").forEachIndexed { i, w ->
                        Text(w.uppercase(), style = MaterialTheme.typography.labelLarge.copy(letterSpacing = 1.4.sp), color = wordColours[i % 4], textAlign = TextAlign.Center,
                            modifier = Modifier.alpha(words[i % 4].value).offset(y = (6 * (1 - words[i % 4].value)).dp))
                    }
                }
                // 8.13: what is happening meanwhile (e.g. "Loading your AI model…"), quietly, below the tagline
                Text(status(), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted, textAlign = TextAlign.Center,
                    modifier = Modifier.alpha(words[3].value).semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
            }
        }
    }
}
