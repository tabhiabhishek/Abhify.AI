package ai.abhify.android.intel

import org.json.JSONObject

/**
 * 10.0 dev.1/dev.3: the one list of pages (assets/destinations.json, identical on all three platforms) as the phone uses it:
 * the destinations for the intent rules, each page's phone key ("route:X" / "tab:Y") and the label the phone shows.
 */
class Pages(val list: List<IntentCore.Destination>, private val keys: Map<String, String>, private val labels: Map<String, String>) {
    fun key(id: String): String? = keys[id]
    fun label(id: String): String = labels[id] ?: id

    companion object {
        val EMPTY = Pages(emptyList(), emptyMap(), emptyMap())

        fun parse(json: String): Pages {
            val arr = JSONObject(json).getJSONArray("destinations")
            val list = ArrayList<IntentCore.Destination>(); val keys = HashMap<String, String>(); val labels = HashMap<String, String>()
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i); val id = o.getString("id")
                list += IntentCore.Destination(id, o.getString("label"), (0 until o.getJSONArray("words").length()).map { o.getJSONArray("words").getString(it) })
                if (!o.isNull("android")) keys[id] = o.getString("android")
                labels[id] = o.optString("label_android").ifEmpty { o.getString("label") }
            }
            return Pages(list, keys, labels)
        }

        fun load(context: android.content.Context): Pages =
            runCatching { parse(context.assets.open("destinations.json").bufferedReader().use { it.readText() }) }.getOrDefault(EMPTY)
    }
}
