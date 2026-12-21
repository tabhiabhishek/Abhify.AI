package ai.abhify.android.music

/**
 * 9.2.0-dev.5 (owner-approved 2026-12-16): "volume up / down" by voice or text. It changes only the phone's media volume
 * (the same as pressing the volume keys); Android needs no permission for that. Pure logic here, tested without a phone;
 * [AndroidVolume] supplies the real volume. Nothing is saved, nothing is sent to an AI.
 */
enum class VolumeDir { UP, DOWN, MUTE, UNMUTE, SET }

data class VolumeRequest(val dir: VolumeDir, val percent: Int? = null)

/** The phone's media volume (real: [AndroidVolume]; tests: simulated). Levels are Android's steps (0..max). */
interface VolumePlatform {
    fun level(): Int
    fun max(): Int
    /** Sets the media volume to [level] (0..max) and shows Android's own volume bar. */
    fun set(level: Int)
    fun muted(): Boolean = level() == 0
}

object VolumeIntent {
    private const val V = "(?:the\\s+|my\\s+)?(?:volume|sound|music volume|media volume)"
    private val RULES: List<Pair<Regex, VolumeDir>> = listOf(
        "(?:turn|crank|bring|put)\\s+(?:it\\s+|$V\\s+)?up(?:\\s+$V)?|$V\\s+up|(?:increase|raise|boost)\\s+$V|louder|make\\s+it\\s+louder|awaaz\\s+(?:badhao|tez karo|badha do)" to VolumeDir.UP,
        "(?:turn|bring|put)\\s+(?:it\\s+|$V\\s+)?down(?:\\s+$V)?|$V\\s+down|(?:decrease|lower|reduce)\\s+$V|quieter|softer|make\\s+it\\s+(?:quieter|softer)|awaaz\\s+(?:kam karo|ghatao|kam kar do)" to VolumeDir.DOWN,
        "(?:unmute|un-mute)(?:\\s+$V)?|(?:turn|switch)\\s+(?:the\\s+)?sound\\s+(?:back\\s+)?on" to VolumeDir.UNMUTE,
        "mute(?:\\s+$V|\\s+(?:the\\s+)?(?:music|phone))?|(?:turn|switch)\\s+(?:the\\s+)?sound\\s+off" to VolumeDir.MUTE,
        "(?:$V\\s+(?:to\\s+)?(?:max|maximum|full)|max(?:imum)?\\s+$V|full\\s+$V)" to VolumeDir.SET,
    ).map { (p, d) -> Regex("^(?:$p)[.!?]*$", RegexOption.IGNORE_CASE) to d }
    private val SET_TO = Regex("^(?:set|change|make|put)?\\s*$V\\s+(?:to|at)\\s+(\\d{1,3})\\s*(?:%|percent|per cent)?[.!?]*$", RegexOption.IGNORE_CASE)

    /** The volume request in [utterance] (after the same greeting/politeness stripping as music commands), or null. */
    fun parse(utterance: String, assistant: String = "Abhi"): VolumeRequest? {
        val t = MusicIntent.strip(utterance, assistant)
        if (t.isEmpty() || t.length > 60) return null
        SET_TO.matchEntire(t)?.let { m -> return VolumeRequest(VolumeDir.SET, m.groupValues[1].toInt().coerceIn(0, 100)) }
        for ((re, d) in RULES) if (re.matches(t)) return if (d == VolumeDir.SET) VolumeRequest(VolumeDir.SET, 100) else VolumeRequest(d)
        return null
    }
}

class VolumeController(private val platform: VolumePlatform) {
    /** About a tenth of the range per "up"/"down" (at least one step), so one command is clearly heard. */
    fun step(): Int = maxOf(1, (platform.max() + 5) / 10)
    private fun pct(level: Int) = if (platform.max() <= 0) 0 else Math.round(level * 100f / platform.max())

    /** Unmute brings back this level (kept in memory only). */
    private var beforeMute: Int? = null

    fun handle(r: VolumeRequest): String = runCatching {
        val max = platform.max()
        if (max <= 0) return "This phone doesn't let me change the media volume."
        val now = platform.level()
        val target = when (r.dir) {
            VolumeDir.UP -> (now + step()).coerceAtMost(max)
            VolumeDir.DOWN -> (now - step()).coerceAtLeast(0)
            VolumeDir.MUTE -> { if (now > 0) beforeMute = now; 0 }
            VolumeDir.UNMUTE -> if (now > 0) now else (beforeMute ?: step() * 3).coerceIn(1, max)
            VolumeDir.SET -> Math.round((r.percent ?: 50) * max / 100f).coerceIn(0, max)
        }
        if (r.dir == VolumeDir.UP && now >= max) return "The volume is already at maximum."
        if (r.dir == VolumeDir.DOWN && now <= 0) return "The volume is already off."
        platform.set(target)
        val got = platform.level()
        when {
            r.dir == VolumeDir.MUTE -> if (got == 0) "Muted the media volume." else "I couldn't mute it (Android kept the volume at ${pct(got)}%)."
            got == now && target != now -> "Android didn't change the volume (it may be limited by Do Not Disturb or a connected device)."
            else -> "Volume ${pct(got)}%."
        }
    }.getOrElse { "I couldn't change the volume." }
}
