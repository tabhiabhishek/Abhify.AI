package ai.abhify.android.agent

import ai.abhify.android.hub.HubCore
import ai.abhify.android.hub.HubStore
import org.json.JSONObject
import java.io.File
import java.util.TimeZone
import java.util.UUID

/** What an Abhi action may touch on this phone: the features' own stores (goals/habits, calendar/focus, to-dos, memories). */
interface ActionOps {
    fun goalCreate(title: String, targetDate: String?): String
    fun goalDelete(id: String): Boolean
    fun habits(): List<Map<String, Any?>>
    fun habitCreate(title: String): String
    fun habitDelete(id: String): Boolean
    fun habitToggle(id: String, day: String)
    fun focusStart(minutes: Int, label: String): String
    fun focusCurrentId(): String?
    fun focusCancel()
    /** Imports a one-event calendar through the existing .ics import; returns the new event's id. */
    fun calendarImport(ics: String, key: String, uid: String): String?
    fun calendarDelete(id: String): Boolean
    fun taskCreate(title: String, due: String?): String
    fun taskDelete(id: String): Boolean
    fun memoryEnabled(): Boolean
    fun memorySave(text: String): String
    fun memoryDelete(id: String): Boolean
}

/**
 * 7.8 on this phone: "Abhi actions" (proposal -> preview -> confirm -> audit -> undo). Switches and the activity log are in
 * filesDir/actions.json (app-files part of backups; no database change). The log never holds content: action, status, time
 * and the id of what was created. Rules in [ActionsCore] (shared with Windows and the Web app). Nothing is proposed without
 * the permission actions.propose.local AND the action type's own switch; both are checked again on "Do it".
 * 8.0 (extends the above): multi-step plans ([plan]: each allowed step an ordinary pending proposal, approved and undone on
 * its own) and AI-suggested actions ([suggest]: only with the extra permission actions.suggest.local, only for messages that
 * start like a request and match no phrase or plan; the phone's own model answers and [OsCore.fromModel] validates strictly).
 */
class ActionsStore(private val dir: File, private val ops: ActionOps, private val permission: () -> Boolean,
                   private val now: () -> Long = System::currentTimeMillis,
                   private val offsetMin: () -> Int = { TimeZone.getDefault().getOffset(System.currentTimeMillis()) / 60_000 },
                   private val suggestPermission: () -> Boolean = { false }) {
    companion object {
        const val PLATFORM = "android"
        const val PENDING_TTL_MS = 15 * 60_000L
    }
    private val file get() = File(dir, "actions.json")
    private val pending = LinkedHashMap<String, Map<String, Any?>>()
    private fun rid(p: String) = p + UUID.randomUUID().toString().replace("-", "").take(10)
    fun todayDay(): Long = HubCore.today(now(), offsetMin())

    @Suppress("UNCHECKED_CAST")
    @Synchronized private fun data(): MutableMap<String, Any?> {
        val base = ActionsCore.defaultSettings().toMutableMap().apply { put("log", emptyList<Any>()) }
        val f = file; if (!f.isFile) return base
        val o = runCatching { HubStore.fromJson(JSONObject(f.readText())) as Map<String, Any?> }.getOrElse { f.renameTo(File(dir, "actions.corrupt-${now()}.json")); return base }
        return base.apply {
            put("enabled", (ActionsCore.defaultSettings()["enabled"] as Map<String, Any?>) + ((o["enabled"] as? Map<String, Any?>).orEmpty()))
            put("log", (o["log"] as? List<*>).orEmpty().filterIsInstance<Map<String, Any?>>())
        }
    }
    @Synchronized private fun save(d: Map<String, Any?>) {
        val t = File(dir, "actions.json.tmp"); t.writeText((HubStore.toJson(d) as JSONObject).toString())
        if (!t.renameTo(file)) { file.delete(); t.renameTo(file) }
    }
    @Suppress("UNCHECKED_CAST") private fun log(d: Map<String, Any?>) = d["log"] as List<Map<String, Any?>>

    data class Settings(val permission: Boolean, val enabled: Map<String, Boolean>, val suggest: Boolean = false)
    @Suppress("UNCHECKED_CAST")
    fun settings(): Settings { val en = data()["enabled"] as Map<String, Any?>
        return Settings(permission(), ActionsCore.ACTIONS.filter { PLATFORM in it.value.platforms }.keys.associateWith { en[it] == true }, suggestPermission()) }

    @Suppress("UNCHECKED_CAST")
    @Synchronized fun setEnabled(action: String, on: Boolean) {
        require(ActionsCore.ACTIONS[action]?.platforms?.contains(PLATFORM) == true) { "Unknown action." }
        val d = data(); d["enabled"] = (d["enabled"] as Map<String, Any?>) + (action to on); save(d)
    }

    fun enabled(): List<String> = ActionsCore.enabledActions(data(), PLATFORM, permission())

    /** The one proposal your words ask for (nothing done yet), or null. "blocked" explains a proposal that can't be done. */
    @Synchronized fun propose(text: String): Map<String, Any?>? {
        val p = ActionsCore.parse(text, todayDay(), PLATFORM, enabled()) ?: return null
        return register(p)
    }

    /** 8.0: the multi-step plan your words ask for, or null. Allowed steps get their own id; switched-off types are shown without. */
    @Suppress("UNCHECKED_CAST")
    @Synchronized fun plan(text: String): Map<String, Any?>? {
        val pl = OsCore.plan(text, todayDay(), PLATFORM, enabled()) ?: return null
        val steps = (pl["steps"] as List<Map<String, Any?>>).map { st ->
            val base = linkedMapOf("action" to st["action"], "params" to st["params"], "preview" to st["preview"], "risk" to st["risk"])
            if (st["allowed"] == true) register(base) + ("allowed" to true) else base + mapOf("id" to null, "allowed" to false)
        }
        return pl + ("steps" to steps)
    }

    /** 8.0: should [text] be offered to the phone's model at all? (Both permissions, a switched-on type, request-like, no phrase/plan.) */
    fun wantsSuggestion(text: String): Boolean {
        val en = enabled(); val t = todayDay()
        return en.isNotEmpty() && suggestPermission() && OsCore.looksLikeRequest(text) && OsCore.SUGGESTABLE.any { it in en } &&
            ActionsCore.parse(text, t, PLATFORM, en) == null && OsCore.plan(text, t, PLATFORM, en) == null
    }

    /** 8.0: one action the phone's own model suggests (an ordinary pending proposal), or null. [model] gets the prompt and
     *  returns its reply; it runs outside this store's lock. A failing model means no suggestion; the chat answers as usual. */
    suspend fun suggest(text: String, model: suspend (String) -> String): Map<String, Any?>? {
        if (!wantsSuggestion(text)) return null
        val en = enabled(); val t = todayDay()
        val reply = runCatching { model(OsCore.suggestPrompt(text, t, OsCore.SUGGESTABLE.filter { it in en })) }.getOrNull() ?: return null
        val p = OsCore.fromModel(reply, text, t, PLATFORM, en) ?: return null
        return synchronized(this) { register(p) }
    }

    /** Resolves a habit name (habit.check) and keeps the proposal pending for 15 minutes (phrases, plans, AI suggestions). */
    private fun register(p0: Map<String, Any?>): Map<String, Any?> {
        val p = p0.toMutableMap()
        @Suppress("UNCHECKED_CAST") var q = p["params"] as Map<String, Any?>
        if (p["action"] == "habit.check") {
            val habits = ops.habits(); val r = ActionsCore.resolveHabit(q["title"] as String, habits)
            val hid = r["id"] as String? ?: return p + mapOf("id" to null, "blocked" to ("No single habit matches." +
                ((r["candidates"] as List<*>).takeIf { it.isNotEmpty() }?.let { " Did you mean: ${it.joinToString(", ")}?" } ?: "")))
            val h = habits.first { it["id"] == hid }
            if (q["day"] in (h["checkins"] as? List<*>).orEmpty()) return p + mapOf("id" to null, "blocked" to "\"${h["title"]}\" is already checked off for today.")
            q = q + mapOf("habit_id" to hid, "title" to h["title"]); p["params"] = q; p["preview"] = ActionsCore.preview("habit.check", q)
        }
        val now = now(); pending.entries.removeAll { now - (it.value["at"] as Long) > PENDING_TTL_MS }
        val id = rid("p-"); pending[id] = p + ("at" to now)
        while (pending.size > 50) pending.remove(pending.keys.first())
        return p + ("id" to id)
    }

    @Synchronized private fun append(action: String, status: String, ref: String? = null): Map<String, Any?> {
        val d = data(); val e = ActionsCore.logEntry(rid("a-"), action, status, now(), ref)
        d["log"] = ActionsCore.append(log(d), e); save(d); return e
    }

    @Suppress("UNCHECKED_CAST")
    private fun run(p: Map<String, Any?>): String {
        val q = p["params"] as Map<String, Any?>
        return when (p["action"]) {
            "goal.create" -> ops.goalCreate(q["title"] as String, q["target_date"] as String?)
            "habit.create" -> ops.habitCreate(q["title"] as String)
            "habit.check" -> { val hid = q["habit_id"] as String; val day = q["day"] as String
                val h = ops.habits().firstOrNull { it["id"] == hid } ?: throw IllegalStateException("That habit no longer exists.")
                check(day !in (h["checkins"] as? List<*>).orEmpty()) { "Already checked off for today." }
                ops.habitToggle(hid, day); "$hid|$day" }
            "focus.start" -> ops.focusStart((q["minutes"] as Number).toInt(), q["label"] as? String ?: "")
            "calendar.add" -> { val uid = rid("abhi-action-")
                ops.calendarImport(ActionsCore.icsOf(q, uid), "uid:$uid", uid) ?: throw IllegalStateException("The event couldn't be added.") }
            "task.create" -> ops.taskCreate(q["title"] as String, q["due"] as String?)
            "memory.save" -> { check(ops.memoryEnabled()) { "Memory is turned off (Settings → Memory)." }; ops.memorySave(q["text"] as String) }
            else -> throw IllegalArgumentException("Unknown action.")
        }
    }

    /** "Do it": only with approved = true, only while the permission and the switch are still on. */
    fun apply(id: String, approved: Boolean): Map<String, Any?> {
        require(approved) { "Press Do it to confirm." }
        val p = synchronized(this) { pending.remove(id) }
        check(p != null && now() - (p["at"] as Long) <= PENDING_TTL_MS) { "This proposal expired. Ask again." }
        val action = p!!["action"] as String
        check(action in enabled()) { "This action type isn't allowed any more (Privacy Center or Abhi actions settings)." }
        val ref = runCatching { run(p) }.getOrElse { append(action, "failed"); throw it }
        return mapOf("done" to true, "entry" to append(action, "done", ref), "preview" to p["preview"])
    }

    /** 9.7: one item you approved, word for word, in an Agent workflow. Owner decision: the workflow yes is the permission,
     *  so the action switches aren't checked; done through the same code and logged with Undo, like any action. */
    fun runForAgent(action: String, params: Map<String, Any?>): Map<String, Any?> {
        require(ActionsCore.ACTIONS[action]?.platforms?.contains("android") == true) { "That isn't available on this phone." }
        val ref = runCatching { run(mapOf("action" to action, "params" to params)) }.getOrElse { append(action, "failed"); throw it }
        return append(action, "done", ref)
    }

    fun decline(id: String): Map<String, Any?> {
        val p = synchronized(this) { pending.remove(id) } ?: throw IllegalStateException("This proposal expired.")
        return mapOf("entry" to append(p["action"] as String, "declined"))
    }

    private fun reverse(e: Map<String, Any?>) {
        val ref = e["ref"] as String
        when (e["action"]) {
            "goal.create" -> check(ops.goalDelete(ref)) { "The goal was already deleted." }
            "habit.create" -> check(ops.habitDelete(ref)) { "The habit was already deleted." }
            "habit.check" -> { val (hid, day) = ref.split("|", limit = 2)
                val h = ops.habits().firstOrNull { it["id"] == hid }
                check(h != null && day in (h["checkins"] as? List<*>).orEmpty()) { "That check-in is already gone." }
                ops.habitToggle(hid, day) }
            "focus.start" -> { check(ops.focusCurrentId() == ref) { "That focus session has already ended; finished sessions stay in your history." }; ops.focusCancel() }
            "calendar.add" -> check(ops.calendarDelete(ref)) { "The event was already deleted." }
            "task.create" -> check(ops.taskDelete(ref)) { "The to-do was already deleted." }
            "memory.save" -> check(ops.memoryDelete(ref)) { "The memory was already deleted." }
            else -> throw IllegalArgumentException("Unknown action.")
        }
    }

    @Synchronized fun undo(entryId: String) {
        val e = log(data()).firstOrNull { it["id"] == entryId } ?: throw IllegalArgumentException("Not in the activity log")
        check(ActionsCore.canUndo(e, now())) { "This can't be undone (only done actions from the last 7 days)." }
        reverse(e)
        val d = data(); d["log"] = ActionsCore.mark(log(d), entryId, "undone"); save(d)
    }

    data class Row(val id: String, val action: String, val label: String, val status: String, val at: Long, val canUndo: Boolean)
    fun log(): List<Row> { val now = now()
        return log(data()).reversed().map { Row(it["id"] as String, it["action"] as String, ActionsCore.ACTIONS[it["action"]]?.label ?: it["action"] as String,
            it["status"] as String, (it["at"] as Number).toLong(), ActionsCore.canUndo(it, now)) } }

    @Synchronized fun clearLog() { val d = data(); d["log"] = emptyList<Any>(); save(d) }
}
