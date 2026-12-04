package ai.abhify.android.intel

/**
 * 8.11 weather answers written by the app from live Open-Meteo data, not by the model (on the phone, a small model given
 * the data could still write "check weather.com"). Same rule and output as backend/weather_core.py
 * (backend/tests/data/weather_cases.json). Pure.
 *
 * data: place, observed ("YYYY-MM-DDTHH:MM"), units{temp, wind}, current{temp, feels, code, humidity, wind, precip},
 * daily[{date, min, max, code, rain}], hourly[{time, rain}].
 */
object WeatherCore {
    private val WMO = mapOf(0 to "clear sky", 1 to "mainly clear", 2 to "partly cloudy", 3 to "overcast", 45 to "fog", 48 to "freezing fog",
        51 to "light drizzle", 53 to "drizzle", 55 to "heavy drizzle", 56 to "freezing drizzle", 57 to "freezing drizzle", 61 to "light rain", 63 to "rain",
        65 to "heavy rain", 66 to "freezing rain", 67 to "freezing rain", 71 to "light snow", 73 to "snow", 75 to "heavy snow", 77 to "snow grains",
        80 to "light showers", 81 to "showers", 82 to "heavy showers", 85 to "snow showers", 86 to "heavy snow showers", 95 to "thunderstorm",
        96 to "thunderstorm with hail", 99 to "thunderstorm with heavy hail")
    const val SOURCE = "Weather data by Open-Meteo.com (CC BY 4.0)"
    private val TOMORROW = Regex("\\b(tomorrow|kal)\\b", RegexOption.IGNORE_CASE)
    private val EVENING = Regex("\\b(evening|tonight|night|shaam|sham|raat)\\b", RegexOption.IGNORE_CASE)
    private val RAIN = Regex("\\b(rain|raining|rainy|umbrella|shower|showers|drizzle|storm|baarish|barish)\\b", RegexOption.IGNORE_CASE)

    /** A number as the source gave it, without a trailing .0 (as Python's repr). */
    private fun n(v: Any?): String = when (v) {
        is Int, is Long, is Short, is Byte -> v.toString()
        is Number -> v.toDouble().let { d -> if (d % 1.0 == 0.0) d.toLong().toString() else d.toString() }   // Double, Float, BigDecimal
        else -> v.toString()
    }
    private fun likely(p: Int): String = if (p < 20) "rain is unlikely" else if (p < 50) "rain is possible" else if (p < 80) "rain is likely" else "rain is very likely"
    private fun code(v: Any?): String? = (v as? Number)?.toInt()?.let { WMO[it] }

    @Suppress("UNCHECKED_CAST")
    fun reply(question: String, data: Map<String, Any?>): String {
        val u = data["units"] as? Map<String, Any?> ?: emptyMap()
        val t = u["temp"] as? String ?: "°C"; val w = u["wind"] as? String ?: "km/h"
        val cur = data["current"] as? Map<String, Any?> ?: emptyMap()
        val daily = data["daily"] as? List<Map<String, Any?>> ?: emptyList()
        val hourly = data["hourly"] as? List<Map<String, Any?>> ?: emptyList()
        val tomorrow = TOMORROW.containsMatchIn(question); val evening = EVENING.containsMatchIn(question); val rain = RAIN.containsMatchIn(question)
        val lines = ArrayList<String>()
        val day = if (tomorrow && daily.size > 1) daily[1] else daily.firstOrNull()
        if (!tomorrow) {
            val now = listOfNotNull(cur["temp"]?.let { "${n(it)}$t" }, cur["feels"]?.let { "feels like ${n(it)}$t" }, code(cur["code"]),
                cur["humidity"]?.let { "humidity ${n(it)}%" }, cur["wind"]?.let { "wind ${n(it)} $w" })
            if (now.isNotEmpty()) lines += "**Now:** " + now.joinToString(", ") + "."
        }
        if (day != null) {
            val label = if (tomorrow) "Tomorrow" else "Today"
            val bits = listOfNotNull(if (day["min"] != null && day["max"] != null) "${n(day["min"])}–${n(day["max"])}$t" else null, code(day["code"]),
                day["rain"]?.let { "chance of rain ${n(it)}%" })
            lines += "**$label:** " + bits.joinToString(", ") + "."
        }
        if (evening && day != null) {
            val date = day["date"]?.toString().orEmpty()
            val ev = hourly.filter { h -> val tm = h["time"]?.toString().orEmpty(); h["rain"] != null && tm.startsWith(date) && tm.length >= 13 &&
                tm.substring(11, 13).toIntOrNull()?.let { it in 17..22 } == true }.maxOfOrNull { (it["rain"] as Number).toInt() }
            if (ev != null) lines += "**${if (tomorrow) "Tomorrow evening" else "This evening"} (5–10 pm):** chance of rain up to $ev%, so ${likely(ev)}."
        } else if (rain && day != null && day["rain"] != null) {
            lines += "So ${likely((day["rain"] as Number).toInt())} ${if (tomorrow) "tomorrow" else "today"}."
        }
        if (lines.isEmpty()) return ""
        val obs = data["observed"]?.toString().orEmpty()
        val foot = "_$SOURCE" + (if (obs.length >= 16) ", updated ${obs.substring(11, 16)} local time" else "") + "._"
        return "Weather in **${data["place"] ?: "your city"}**\n\n" + lines.joinToString("\n") + "\n\n" + foot
    }
}
