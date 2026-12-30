package ai.abhify.android.ui

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale as drawScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

/*
 * 4.6 "Aurora" interaction layer: the AI orb (the assistant's identity), press feedback, feature tiles, the animated
 * bottom navigation and page transitions. Every animation uses the Motion tokens and turns off with reduced motion;
 * infinite animations only exist while their composable is on screen.
 */

/** What the assistant is doing right now: always derived from real app state, never decorative. */
/** 5.3 neural core states. Each one is set only by real activity (never simulated). GENERATING = "Responding". */
enum class OrbState(val label: String) { IDLE("Ready"), LISTENING("Listening"), PROCESSING("Processing what you said"), SEARCHING("Searching your knowledge"),
    THINKING("Thinking"), GENERATING("Responding"), SPEAKING("Speaking"), INTERRUPTED("Interrupted"), OFFLINE("Offline: no AI can answer right now"), ERROR("Needs attention") }

/** The assistant's state from the view model: voice, generation (no text yet = thinking) and the phone model's status. */
fun orbStateOf(vm: AppViewModel): OrbState = when {
    vm.listening.value -> OrbState.LISTENING
    vm.voiceState.interrupted.value -> OrbState.INTERRUPTED                        // 5.4: the user just interrupted speech
    vm.voiceState.processing.value -> OrbState.PROCESSING                          // words received, deciding what to do
    vm.searching.value -> OrbState.SEARCHING                                       // retrieval over your documents/knowledge is running
    vm.generating.value && vm.messages.lastOrNull()?.text.isNullOrEmpty() -> OrbState.THINKING
    vm.generating.value -> OrbState.GENERATING
    vm.speaking.value -> OrbState.SPEAKING                                         // text-to-speech is playing
    vm.voiceState.active.value && vm.voiceError.value != null -> OrbState.ERROR    // 5.6: a real voice failure (mic, recogniser, TTS) shows as such
    vm.engine.value is AppViewModel.Engine.Error && vm.aiMode.value == ai.abhify.android.ai.AiMode.DEVICE -> OrbState.ERROR
    // offline: the network is down and nothing on the phone can answer (Online mode, or no phone model)
    !vm.online.value && (vm.aiMode.value == ai.abhify.android.ai.AiMode.ONLINE || vm.activeModel() == null) -> OrbState.OFFLINE
    else -> OrbState.IDLE
}

/** 9.2 dev.9 (R1): the phone model's real condition, for the status text the orb speaks and Home shows (one source for both). */
enum class PhoneModelCondition { NONE, DOWNLOADING, NOT_STARTED, STARTING, READY, FAILED }

/**
 * 9.2 dev.9 (R1): the words for the orb's state, used for BOTH the visible Home line and the orb's TalkBack label, so the
 * two never disagree. "Ready" only when something can answer; with no phone model (and nothing online to answer) it says
 * "No AI model yet". [nothingCanAnswer] = the route plan has no AI at all. Pure: unit-tested.
 */
fun orbStatusText(state: OrbState, model: PhoneModelCondition, nothingCanAnswer: Boolean, deviceMode: Boolean): String = when {
    state != OrbState.IDLE && state != OrbState.ERROR -> state.label                           // listening, thinking, speaking, offline…
    model == PhoneModelCondition.DOWNLOADING && nothingCanAnswer -> "Downloading an AI model"
    state == OrbState.ERROR && model == PhoneModelCondition.FAILED -> "Needs attention: the phone model couldn't start"
    state == OrbState.ERROR -> state.label
    nothingCanAnswer && (model == PhoneModelCondition.NONE || model == PhoneModelCondition.DOWNLOADING) -> "No AI model yet"
    !deviceMode -> state.label                                                                 // Auto / Online: "Ready" as before
    model == PhoneModelCondition.STARTING -> "Starting the phone model"
    model == PhoneModelCondition.NOT_STARTED -> "Ready · the phone model starts on your first question"
    model == PhoneModelCondition.FAILED -> "Needs attention: the phone model couldn't start"
    else -> state.label
}

/** 9.2 dev.9 (R1): [orbStatusText] from the view model ([downloading] = a model download is running). */
fun orbStatusOf(vm: AppViewModel, state: OrbState = orbStateOf(vm), downloading: Boolean = false): String {
    val cond = when {
        vm.activeModel() == null -> if (downloading) PhoneModelCondition.DOWNLOADING else PhoneModelCondition.NONE
        else -> when (vm.engine.value) {
            is AppViewModel.Engine.Ready -> PhoneModelCondition.READY
            is AppViewModel.Engine.Loading -> PhoneModelCondition.STARTING
            is AppViewModel.Engine.Error -> PhoneModelCondition.FAILED
            else -> PhoneModelCondition.NOT_STARTED
        }
    }
    val nothing = runCatching { ai.abhify.android.ai.RoutePolicy.plan(vm.routeInputs()).first() is ai.abhify.android.ai.Route.Unavailable }.getOrDefault(false)
    return orbStatusText(state, cond, nothing, vm.aiMode.value == ai.abhify.android.ai.AiMode.DEVICE)
}

/**
 * The Abhify.AI orb (8.1): the particle halo around the logo's A-mark, with a soft glow.
 * Idle: slow breathing. Listening: an expanding ring. Thinking: the light swirls fast. Generating: it swirls slowly.
 * Error: coral and still. Reduced motion: still in every state (the state is also in its spoken description).
 */
@Composable
fun AiOrb(state: OrbState, size: Int = 48, modifier: Modifier = Modifier, still: Boolean = false,
          /** 9.2 dev.9 (R1): the spoken status when it is more exact than [OrbState.label] (e.g. "No AI model yet") */ label: String? = null) {
    val reduced = reducedMotion()
    val animate = !reduced && !still && state != OrbState.ERROR && state != OrbState.OFFLINE      // static fallback
    val t = rememberInfiniteTransition(label = "orb")
    val breath by if (animate) t.animateFloat(0f, 1f, infiniteRepeatable(tween(Motion.BREATH, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "breath")
        else remember { androidx.compose.runtime.mutableFloatStateOf(0.5f) }
    val spinMs = when (state) { OrbState.THINKING, OrbState.PROCESSING -> 1400; OrbState.SEARCHING -> 2200; OrbState.GENERATING, OrbState.SPEAKING -> 3200; else -> 9000 }
    val spin by if (animate) t.animateFloat(0f, 360f, infiniteRepeatable(tween(spinMs, easing = LinearEasing)), label = "spin")
        else remember { androidx.compose.runtime.mutableFloatStateOf(0f) }
    // 8.1 logo orb (owner-approved): three rings of data points (logo green, logo blue, light) turning at different speeds
    // around a navy disc with a blue→green rim that carries the logo's A (blue left leg, green right leg) and a light swoosh
    // travelling along its curve. Orbs under 40 dp keep only the inner ring so the A stays sharp. Error is coral, offline
    // grey; both are still. Light theme: a white disc and the deepened logo colours (the logo green fails on white).
    val darkTheme = LocalExtra.current.dark
    val blue = when (state) { OrbState.ERROR -> Color(0xFFFF7A6B); OrbState.OFFLINE -> Color(0xFF6B7280); else -> if (darkTheme) Brand.Synapse else Brand.LogoBlueLight }
    val green = when (state) { OrbState.ERROR -> Color(0xFFFF9A8C); OrbState.OFFLINE -> Color(0xFF9CA3AF); else -> if (darkTheme) Brand.Cyan else Brand.LogoGreenLight }
    val hi = when (state) { OrbState.ERROR, OrbState.OFFLINE -> green; else -> if (darkTheme) Brand.OrbHi else Brand.LogoBlueLight }
    val disc = if (darkTheme) Brand.OrbDisc else Color.White
    val discHi = when (state) {
        OrbState.LISTENING -> if (darkTheme) Color(0xFF1F4A2A) else Color(0xFFEAF7E3)
        OrbState.ERROR -> if (darkTheme) Color(0xFF3B1218) else Color(0xFFFDE8E6)
        OrbState.OFFLINE -> if (darkTheme) Color(0xFF2A2F3D) else Color(0xFFEFF0F3)
        else -> if (darkTheme) Color(0xFF1A2A55) else Color(0xFFEEF3FF)
    }
    val swooshMs = when (state) { OrbState.THINKING, OrbState.PROCESSING -> 1200; OrbState.GENERATING, OrbState.SPEAKING -> 2200; else -> 4000 }
    val swoosh by if (animate) t.animateFloat(0f, 1f, infiniteRepeatable(tween(swooshMs, easing = LinearEasing)), label = "swoosh")
        else remember { androidx.compose.runtime.mutableFloatStateOf(0.3f) }
    Canvas(modifier.size(size.dp).semantics { contentDescription = "Abhify.AI: ${label ?: state.label}" }) {
        val r = this.size.minDimension / 2f
        val c = Offset(this.size.width / 2f, this.size.height / 2f)
        val u = this.size.minDimension / 120f                                            // the orb is drawn on a 120-unit box
        val pulse = 0.97f + 0.07f * breath
        drawCircle(Brush.radialGradient(listOf(blue.copy(alpha = 0.38f), Color.Transparent), c, r), r, c)                // glow
        fun dots(radius: Float, gap: Float, dot: Float, color: Color, angle: Float) = rotate(angle, c) {
            val n = maxOf(8, (2.0 * Math.PI * radius / gap).toInt())
            for (i in 0 until n) {
                val a = 2.0 * Math.PI * i / n
                drawCircle(color, dot / 2f, c + Offset((kotlin.math.cos(a) * radius).toFloat(), (kotlin.math.sin(a) * radius).toFloat()))
            }
        }
        if (size >= 40) {
            dots(54f * u, 14f * u, 2f * u, hi.copy(alpha = 0.7f), spin * 0.35f)                                    // outer ring, slow
            dots(46f * u, 10.5f * u, 2.6f * u, if (state == OrbState.LISTENING) green else blue, -spin * 0.6f)   // middle ring, reverse
        }
        dots(38.5f * u, 8f * u, 3f * u, green, spin)                                                               // inner ring
        drawScale(pulse, c) {
            drawCircle(Brush.radialGradient(listOf(discHi, disc), c + Offset(0f, -6f * u), 36f * u), 30f * u, c)            // disc
            drawCircle(Brush.linearGradient(listOf(green, blue), Offset(c.x - 30f * u, c.y + 30f * u), Offset(c.x + 30f * u, c.y - 30f * u)),
                30f * u, c, style = Stroke(2f * u))                                                                    // rim
            fun p(x: Float, y: Float) = Offset(c.x + (x - 60f) * u, c.y + (y - 60f) * u)
            val round = androidx.compose.ui.graphics.StrokeCap.Round
            drawLine(blue, p(50f, 76f), p(60f, 44f), 7f * u, round)                                                    // A, left leg
            drawLine(green, p(60f, 44f), p(70f, 76f), 7f * u, round)                                                   // A, right leg
            val curve = androidx.compose.ui.graphics.Path().apply {
                moveTo(p(43f, 71f).x, p(43f, 71f).y); quadraticBezierTo(p(60f, 82f).x, p(60f, 82f).y, p(79f, 62f).x, p(79f, 62f).y)
            }
            drawPath(curve, hi, style = Stroke(2.4f * u, cap = round,
                pathEffect = androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(14f * u, 40f * u), -swoosh * 54f * u)))   // swoosh
        }
        if (state == OrbState.SPEAKING || state == OrbState.INTERRUPTED) {           // speaking: a soft outer pulse; interrupted: a still ring
            val k = if (animate && state == OrbState.SPEAKING) breath else 0.4f
            drawCircle(blue.copy(alpha = 0.5f * (1f - k)), r * (0.84f + 0.14f * k), c, style = Stroke(width = 2.dp.toPx()))
        }
        if (state == OrbState.LISTENING) {                                             // listening: a green ripple
            val k = if (animate) breath else 0.5f
            drawCircle(green.copy(alpha = 0.65f * (1f - k)), r * (0.82f + 0.18f * k), c, style = Stroke(width = 2.dp.toPx()))
        }
        if (state == OrbState.SEARCHING) {                                                // a green scan sweeping the halo
            drawArc(green.copy(alpha = 0.85f), spin * 2f, 70f, false, Offset(c.x - r * 0.9f, c.y - r * 0.9f),
                androidx.compose.ui.geometry.Size(r * 1.8f, r * 1.8f), style = Stroke(width = 2.dp.toPx(), cap = androidx.compose.ui.graphics.StrokeCap.Round))
        }
    }
}

/**
 * 8.8 dynamic pages: each page body (PageBody) counts its top-level groups and cards, so they rise in one after another
 * (45 ms apart, at most 6 steps) when the page opens. Draw phase only (graphicsLayer); instant with reduced motion.
 */
class Stagger(val animate: Boolean = true) { var next = 0 }      // 10.4 (P6): animate = false on a page already shown
val LocalStagger = androidx.compose.runtime.compositionLocalOf<Stagger?> { null }

fun Modifier.enterRise(): Modifier = composed {
    val st = LocalStagger.current ?: return@composed this
    val reduced = reducedMotion() || !st.animate                         // 10.4: no replay when returning to a page
    val index = remember { st.next++ }.coerceAtMost(6)
    val a = remember { androidx.compose.animation.core.Animatable(if (reduced) 1f else 0f) }
    LaunchedEffect(Unit) {
        if (a.value < 1f) { kotlinx.coroutines.delay(index * 45L); a.animateTo(1f, Motion.tween(Motion.EMPHASIS, reduced, Motion.Emphasized)) }
    }
    val rise = with(androidx.compose.ui.platform.LocalDensity.current) { 16.dp.toPx() }
    this.graphicsLayer { alpha = a.value; translationY = (1f - a.value) * rise }
}

/** 8.10: the assistant's thinking indicator: three dots rising in turn (brand colour). Static "Thinking…" with reduced motion. */
@Composable
fun ThinkingDots() {
    val x = LocalExtra.current
    if (reducedMotion()) { Text("Thinking…", color = x.muted, style = MaterialTheme.typography.bodyMedium); return }
    val t = androidx.compose.animation.core.rememberInfiniteTransition(label = "thinking")
    val phase by t.animateFloat(0f, 3f, androidx.compose.animation.core.infiniteRepeatable(androidx.compose.animation.core.tween(1200, easing = androidx.compose.animation.core.LinearEasing)), label = "dots")
    val dot = if (x.dark) Brand.Lavender else Color(0xFF2456E0)
    Row(Modifier.height(20.dp).semantics { contentDescription = "Thinking…" }, verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        repeat(3) { i ->
            val d = ((phase - i + 3f) % 3f)                              // 0..3: this dot's turn is 0..1
            val lift = if (d < 1f) kotlin.math.sin(d * Math.PI).toFloat() else 0f
            Box(Modifier.size(7.dp).graphicsLayer { translationY = -lift * 5.dp.toPx(); alpha = 0.45f + 0.55f * lift }.clip(androidx.compose.foundation.shape.CircleShape).background(dot))
        }
    }
}

/** Press feedback for anything clickable: a quick scale to 97 % while held (instant with reduced motion). */
fun Modifier.pressScale(source: MutableInteractionSource): Modifier = composed {
    val pressed by source.collectIsPressedAsState()
    val reduced = reducedMotion()
    val k by animateFloatAsState(if (pressed && !reduced) 0.97f else 1f, Motion.tween(Motion.FAST, reduced), label = "press")
    this.scale(k)
}

/**
 * 6.1 message appear: a new chat message fades in and rises 12dp once (Motion.BASE, standard easing). [animate] is decided
 * by the caller when the item is first composed, so scrolling back to old messages never replays it; off with reduced motion.
 */
fun Modifier.messageAppear(animate: Boolean): Modifier = composed {
    val reduced = reducedMotion()
    val a = remember { androidx.compose.animation.core.Animatable(if (animate && !reduced) 0f else 1f) }
    LaunchedEffect(Unit) { if (a.value < 1f) a.animateTo(1f, Motion.tween(Motion.BASE, reduced)) }
    val rise = with(androidx.compose.ui.platform.LocalDensity.current) { 12.dp.toPx() }
    this.graphicsLayer { alpha = a.value; translationY = (1f - a.value) * rise }
}

/** A rounded gradient icon tile in a feature's colours (white icon). */
@Composable
fun AccentIcon(accent: Accent, glyph: String, size: Int = 40) {
    Box(Modifier.size(size.dp).clip(RoundedCornerShape((size * 0.32f).dp)).background(accent.brush).clearAndSetSemantics { }, contentAlignment = Alignment.Center) {
        GlyphIcon(glyph, (size * 0.52f).toInt(), Color.White)
    }
}

/**
 * A feature tile for Home: gradient icon, title, one honest line from the real data, a soft wash of the feature colour.
 * Presses scale; the whole tile is one button for TalkBack.
 */
@Composable
fun FeatureTile(accent: Accent, glyph: String, title: String, subtitle: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val src = remember { MutableInteractionSource() }
    val x = LocalExtra.current
    Column(modifier.pressScale(src).clip(RoundedCornerShape(Brand.Radius))
        .background(Brush.linearGradient(listOf(accent.g1.copy(alpha = if (x.dark) 0.22f else 0.10f), x.glass, x.glass)))
        .background(Color.Transparent)
        .clickable(src, indication = androidx.compose.material3.ripple(), onClickLabel = title, onClick = onClick)
        .semantics(mergeDescendants = true) { role = Role.Button }
        .padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AccentIcon(accent, glyph, 38)
        Text(title, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(subtitle, style = MaterialTheme.typography.bodySmall, color = x.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

/** The colour identity of each bottom-bar tab (Home uses the brand aurora). */
fun accentOf(t: AppViewModel.Tab): Accent = when (t) {
    AppViewModel.Tab.HOME, AppViewModel.Tab.CHAT -> Accent.CHAT
    AppViewModel.Tab.STUDY -> Accent.STUDY
    AppViewModel.Tab.DOCS, AppViewModel.Tab.NEWS -> Accent.DOCS
    AppViewModel.Tab.CAREER -> Accent.CAREER
    AppViewModel.Tab.KNOWLEDGE -> Accent.KNOWLEDGE
    AppViewModel.Tab.MORE, AppViewModel.Tab.SETTINGS -> Accent.SYSTEM
}

/** 8.10: the same tabs as a vertical rail for wide screens (same pill, colours and animation as the bottom bar). */
@Composable
fun AuroraNavRail(selected: AppViewModel.Tab, items: List<AppViewModel.Tab>, icon: (AppViewModel.Tab) -> Int, onPick: (AppViewModel.Tab) -> Unit) {
    val x = LocalExtra.current
    val reduced = reducedMotion()
    val pillOn = if (x.dark) Brand.Synapse.copy(alpha = 0.24f) else Color(0xFFE3EBFF)
    val iconOn = if (x.dark) Brand.Lavender else Color(0xFF1E4FD0)
    Column(Modifier.fillMaxHeight().width(88.dp).background(if (x.dark) Color(0xFF090A13) else x.glassStrong)
        .drawBehind { drawLine(x.line, Offset(size.width, 0f), Offset(size.width, size.height), 1.dp.toPx()) }
        .padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterVertically), horizontalAlignment = Alignment.CenterHorizontally) {
        items.forEach { t ->
            val on = selected == t
            val pill by animateColorAsState(if (on) pillOn else Color.Transparent, Motion.tween(Motion.BASE, reduced), label = "rpill")
            val tint by animateColorAsState(if (on) iconOn else x.muted, Motion.tween(Motion.BASE, reduced), label = "rtint")
            Column(Modifier.width(76.dp).heightIn(min = 60.dp).clip(RoundedCornerShape(16.dp))
                .clickable(onClickLabel = t.label) { onPick(t) }.semantics { this.selected = on; role = Role.Tab }.padding(vertical = 6.dp),
                horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                Box(Modifier.size(width = 56.dp, height = 32.dp).clip(RoundedCornerShape(16.dp)).background(pill), contentAlignment = Alignment.Center) {
                    androidx.compose.material3.Icon(painterResource(icon(t)), contentDescription = null, tint = tint, modifier = Modifier.size(24.dp))
                }
                Text(t.label, style = MaterialTheme.typography.labelMedium, color = if (on) MaterialTheme.colorScheme.onSurface else x.muted, maxLines = 1,
                    fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium)
            }
        }
    }
}

/**
 * 4.6 bottom navigation: a floating aurora bar. The selected tab grows a pill in its own feature colour (animated colour
 * and width) with a white icon; others stay quiet. Labels always shown; 64 dp tall like Material's bar.
 */
@Composable
fun AuroraNavBar(selected: AppViewModel.Tab, items: List<AppViewModel.Tab>, icon: (AppViewModel.Tab) -> Int, onPick: (AppViewModel.Tab) -> Unit) {
    val x = LocalExtra.current
    val reduced = reducedMotion()
    // 7.0 Synapse: one identity for every tab: a violet-tinted pill with a lavender icon, a hairline on top of the bar
    val pillOn = if (x.dark) Brand.Synapse.copy(alpha = 0.24f) else Color(0xFFE3EBFF)
    val iconOn = if (x.dark) Brand.Lavender else Color(0xFF1E4FD0)
    Row(Modifier.fillMaxWidth().background(if (x.dark) Color(0xFF090A13) else x.glassStrong)
        .drawBehind { drawLine(x.line, Offset(0f, 0f), Offset(size.width, 0f), 1.dp.toPx()) }
        .navigationBarsPadding().padding(horizontal = 6.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.SpaceAround, verticalAlignment = Alignment.CenterVertically) {
        items.forEach { t ->
            val on = selected == t
            val pill by animateColorAsState(if (on) pillOn else Color.Transparent, Motion.tween(Motion.BASE, reduced), label = "pill")
            val tint by animateColorAsState(if (on) iconOn else x.muted, Motion.tween(Motion.BASE, reduced), label = "tint")
            val w by animateFloatAsState(if (on) 60f else 44f, Motion.tween(Motion.BASE, reduced, Motion.Emphasized), label = "w")
            Column(Modifier.weight(1f).heightIn(min = 56.dp).clip(RoundedCornerShape(16.dp))
                .clickable(onClickLabel = t.label) { onPick(t) }.semantics { this.selected = on; role = Role.Tab },
                horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Spacer(Modifier.height(2.dp))
                Box(Modifier.width(w.dp).height(32.dp).clip(RoundedCornerShape(16.dp)).background(pill), contentAlignment = Alignment.Center) {
                    Icon(painterResource(icon(t)), null, tint = tint, modifier = Modifier.size(22.dp))
                }
                Text(t.label, style = MaterialTheme.typography.labelSmall, maxLines = 1, color = if (on) MaterialTheme.colorScheme.onBackground else x.muted,
                    fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium)
            }
        }
    }
}

/** Page change: fade with a short horizontal glide in the direction of travel (just a fade with reduced motion). */
@Composable
fun <T : Enum<T>> PageTransition(target: T, content: @Composable (T) -> Unit) {
    val reduced = reducedMotion()
    AnimatedContent(target, transitionSpec = {
        if (reduced) fadeIn(tween(0)) togetherWith fadeOut(tween(0))
        else {
            val dir = if (targetState.ordinal > initialState.ordinal) 1 else -1
            (fadeIn(tween(Motion.EMPHASIS, easing = Motion.Emphasized)) + slideInHorizontally(tween(Motion.EMPHASIS, easing = Motion.Emphasized)) { it / 12 * dir }) togetherWith
                (fadeOut(tween(Motion.FAST)) + slideOutHorizontally(tween(Motion.FAST)) { -it / 24 * dir })
        }
    }, label = "page") { content(it) }
}

/** A card with a soft wash of a feature colour across the top (section highlight cards). */
@Composable
fun AccentCard(accent: Accent, modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    val x = LocalExtra.current
    val src = remember { MutableInteractionSource() }
    Column(modifier.fillMaxWidth().let { if (onClick != null) it.pressScale(src) else it }.clip(RoundedCornerShape(Brand.Radius))
        .background(Brush.verticalGradient(listOf(accent.g1.copy(alpha = if (x.dark) 0.20f else 0.09f), x.glass)))
        .let { if (onClick != null) it.clickable(src, indication = androidx.compose.material3.ripple(), onClick = onClick) else it }
        .padding(16.dp), verticalArrangement = Arrangement.spacedBy(Dimens.cardGap), content = content)
}

/** A progress ring with an animated sweep (study progress, quiz score). [value] 0..1. */
@Composable
fun ProgressRing(value: Float, accent: Accent, size: Int = 56, label: String) {
    val reduced = reducedMotion()
    val v by animateFloatAsState(value.coerceIn(0f, 1f), Motion.tween(700, reduced, Motion.Emphasized), label = "ring")
    val track = LocalExtra.current.line
    Box(Modifier.size(size.dp).semantics { contentDescription = label }, contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(size.dp)) {
            val st = Stroke(width = 6.dp.toPx(), cap = androidx.compose.ui.graphics.StrokeCap.Round)
            drawArc(track, 0f, 360f, false, style = st, topLeft = Offset(st.width / 2, st.width / 2),
                size = androidx.compose.ui.geometry.Size(this.size.width - st.width, this.size.height - st.width))
            drawArc(accent.brush, -90f, 360f * v, false, style = st, topLeft = Offset(st.width / 2, st.width / 2),
                size = androidx.compose.ui.geometry.Size(this.size.width - st.width, this.size.height - st.width))
        }
        Text("${(v * 100).toInt()}%", style = MaterialTheme.typography.labelLarge, modifier = Modifier.clearAndSetSemantics { })
    }
}

/** One destination in the brand launcher: an existing tab or route (nothing new is created). */
private data class LaunchItem(val glyph: String, val label: String, val accent: Accent, val tab: AppViewModel.Tab? = null, val route: AppViewModel.Route? = null)

/**
 * Unified workspace: tapping the Abhify logo opens every destination, grouped like the desktop launcher
 * (Workspace / AI System / Application). Each entry opens the screen that already exists; opening the sheet itself
 * starts nothing (no model load, no request) and the bottom bar and More stay as they are.
 */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
fun BrandLauncherSheet(vm: AppViewModel, onClose: () -> Unit) {
    val groups = listOf(
        "Workspace" to listOf(LaunchItem("🏠", "Home", Accent.CHAT, tab = AppViewModel.Tab.HOME), LaunchItem("💬", "Chat", Accent.CHAT, tab = AppViewModel.Tab.CHAT),
            LaunchItem("✅", "AI tasks", Accent.CHAT, route = AppViewModel.Route.TASKS), LaunchItem("🗂", "Projects", Accent.KNOWLEDGE, route = AppViewModel.Route.PROJECTS),
            LaunchItem("🎓", "Study", Accent.STUDY, tab = AppViewModel.Tab.STUDY), LaunchItem("💼", "Career", Accent.CAREER, tab = AppViewModel.Tab.CAREER),
            LaunchItem("📰", "News", Accent.DOCS, tab = AppViewModel.Tab.NEWS), LaunchItem("📚", "Documents", Accent.DOCS, tab = AppViewModel.Tab.DOCS),
            LaunchItem("🔖", "Knowledge", Accent.KNOWLEDGE, tab = AppViewModel.Tab.KNOWLEDGE), LaunchItem("🧠", "Memory", Accent.MEMORY, route = AppViewModel.Route.MEMORIES)),
        // 8.2: the 7.4-8.0 pages, which only More listed
        "Plan & Abhi" to listOf(LaunchItem("📊", "Abhi overview", Accent.CHAT, route = AppViewModel.Route.OVERVIEW), LaunchItem("🗓", "Calendar", Accent.STUDY, route = AppViewModel.Route.CALENDAR),
            LaunchItem("⏱", "Focus", Accent.STUDY, route = AppViewModel.Route.FOCUS), LaunchItem("🚩", "Goals & habits", Accent.STUDY, route = AppViewModel.Route.GOALS),
            LaunchItem("📈", "My skills", Accent.STUDY, route = AppViewModel.Route.SKILLS), LaunchItem("🔎", "Research", Accent.DOCS, route = AppViewModel.Route.RESEARCH),
            LaunchItem("🤖", "Agents", Accent.CHAT, route = AppViewModel.Route.AGENTS), LaunchItem("✨", "Abhi actions", Accent.CHAT, route = AppViewModel.Route.ACTIONS), LaunchItem("⏳", "Running now", Accent.CHAT, route = AppViewModel.Route.RUNNING), LaunchItem("🖼", "Text from an image", Accent.DOCS, route = AppViewModel.Route.IMAGE_TEXT), LaunchItem("📝", "Transcripts", Accent.DOCS, route = AppViewModel.Route.TRANSCRIPTS), LaunchItem("📊", "Chart this", Accent.DOCS, route = AppViewModel.Route.CHART)),
        "AI System" to listOf(LaunchItem("📦", "Model Hub", Accent.SYSTEM, route = AppViewModel.Route.MODELS),
            LaunchItem("🔑", "AI providers", Accent.CHAT, route = AppViewModel.Route.PROVIDERS), LaunchItem("🔌", "Integrations", Accent.SYSTEM, route = AppViewModel.Route.INTEGRATIONS)),
        "Application" to listOf(LaunchItem("⚙", "Settings", Accent.SYSTEM, route = AppViewModel.Route.SETTINGS),
            LaunchItem("⋯", "More", Accent.SYSTEM, tab = AppViewModel.Tab.MORE),
            LaunchItem("👤", "Account", Accent.SYSTEM, route = AppViewModel.Route.ACCOUNT), LaunchItem("ⓘ", "About", Accent.CHAT, route = AppViewModel.Route.ABOUT)),
    )
    val currentTab = vm.tab.value
    androidx.compose.material3.ModalBottomSheet(onClose, sheetState = androidx.compose.material3.rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = LocalExtra.current.glassStrong, shape = RoundedCornerShape(topStart = Dimens.dialogRadius, topEnd = Dimens.dialogRadius)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = Dimens.gutter).navigationBarsPadding()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                AiOrb(orbStateOf(vm), 36, still = true, label = orbStatusOf(vm)); Spacer(Modifier.width(10.dp))
                Column { Text("Abhify.AI", style = MaterialTheme.typography.titleMedium)
                    Text(ai.abhify.android.ai.ModelChoices.chipLabel(vm.modelInputs()), style = MaterialTheme.typography.bodySmall, color = LocalExtra.current.muted) }
            }
            groups.forEach { (name, items) ->
                Text(name.uppercase(), style = MaterialTheme.typography.labelMedium, color = LocalExtra.current.muted, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(top = 14.dp, bottom = 6.dp, start = 4.dp))
                items.chunked(2).forEach { row ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        row.forEach { it ->
                            val on = (it.tab != null && it.tab == currentTab && vm.stack.size == 1)
                            Row(Modifier.weight(1f).heightIn(min = Dimens.touch).clip(RoundedCornerShape(14.dp))
                                .background(if (on) it.accent.g1.copy(alpha = 0.22f) else Color.Transparent)
                                .clickable(onClickLabel = it.label) {
                                    onClose()
                                    if (it.tab != null) { vm.home(); vm.tab.value = it.tab } else it.route?.let(vm::go)
                                }.semantics { this.selected = on; role = Role.Button }.padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                AccentIcon(it.accent, it.glyph, 30); Spacer(Modifier.width(10.dp))
                                Text(it.label, style = MaterialTheme.typography.labelLarge, maxLines = 2)
                            }
                        }
                        if (row.size == 1) Spacer(Modifier.weight(1f))
                    }
                    Spacer(Modifier.height(6.dp))
                }
            }
            Spacer(Modifier.height(Dimens.gap))
        }
    }
}

