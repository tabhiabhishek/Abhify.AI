package ai.abhify.android.storage

/**
 * 9.2 dev.8 (owner 2026-12-16, "storage tips + manual backup"): the plain-language summary at the top of Storage & data.
 * It says where the space goes (usually the AI models, which must stay on the phone to answer offline), which installed
 * chat model isn't in use and what removing it would free, and that the personal data can be backed up, encrypted, to
 * the user's own Google Drive by hand (nothing uploads by itself). Pure and unit-tested; it only describes, it deletes nothing.
 */
object StorageTips {
    data class Model(val id: String, val name: String, val bytes: Long, val inUse: Boolean)

    fun lines(total: Long, models: List<Model>, personalBytes: Long): List<String> {
        val h = StorageCore::human
        val modelBytes = models.sumOf { it.bytes }
        val out = ArrayList<String>()
        if (total > 0 && modelBytes > 0) {
            val pct = (modelBytes * 100 / total).toInt()
            out += if (pct >= 40) "AI models use ${h(modelBytes)} of ${h(total)} ($pct%): most of the space. They have to stay on the phone to answer offline."
                else "AI models use ${h(modelBytes)} of ${h(total)}."
        }
        val unused = models.filter { !it.inUse }.sortedByDescending { it.bytes }
        if (unused.isNotEmpty()) {
            val top = unused.first()
            out += "Not in use: " + unused.joinToString { "${it.name} (${h(it.bytes)})" } + ". Removing ${top.name} frees ${h(top.bytes)}; " +
                "you can download it again in Model Hub. Use Remove under Downloaded models below."
        } else if (models.size == 1) out += "Only the model in use is installed. A smaller model uses less space (and answers faster, less well)."
        out += "Your chats, memories, documents and saved files use ${h(personalBytes)}. Back them up, encrypted, to your own Google Drive at any time " +
            "in Backup & restore: you start it, nothing uploads by itself."
        return out
    }
}
