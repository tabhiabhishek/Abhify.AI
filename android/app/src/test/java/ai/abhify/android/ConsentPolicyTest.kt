package ai.abhify.android

import ai.abhify.android.brain.ConsentPolicy
import ai.abhify.android.brain.ConsentStore
import ai.abhify.android.learn.BrainSource
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 7.3 M1 unified consent (Android): the shared cases (backend/tests/data/consent_cases.json, also passed by the Python and
 * JS ports), the phone's store (first start, revoke, unreadable, audit without content, restore never turns online on) and
 * the wiring in the chat, Study and Tasks.
 */
class ConsentPolicyTest {
    companion object {
        private val dataDir: File by lazy {
            var d: File? = File("").absoluteFile
            while (d != null && !File(d, "backend/tests/data/consent_cases.json").isFile) d = d.parentFile
            File(d!!, "backend/tests/data")
        }
        val CASES: JSONObject by lazy { JSONObject(File(dataDir, "consent_cases.json").readText(Charsets.UTF_8)) }
        private fun grants(o: Any?): Map<String, Boolean?>? = if (o == null || o == JSONObject.NULL) null else (o as JSONObject).let { j ->
            j.keys().asSequence().associateWith { k -> j.get(k).let { v -> if (v == JSONObject.NULL) null else v as Boolean } } }
        private fun bools(o: JSONObject): Map<String, Boolean> = o.keys().asSequence().associateWith { o.getBoolean(it) }
        private fun src(rel: String) = File("src/main/java/ai/abhify/android/$rel").readText()
    }

    /** SharedPreferences stand-in (the store only uses get/put/contains/edit/apply). */
    private class Prefs : android.content.SharedPreferences {
        val m = HashMap<String, Any?>()
        override fun getAll(): MutableMap<String, *> = m
        override fun getString(k: String, d: String?) = (m[k] as String?) ?: d
        override fun getStringSet(k: String, d: MutableSet<String>?) = d
        override fun getInt(k: String, d: Int) = (m[k] as Int?) ?: d
        override fun getLong(k: String, d: Long) = (m[k] as Long?) ?: d
        override fun getFloat(k: String, d: Float) = (m[k] as Float?) ?: d
        override fun getBoolean(k: String, d: Boolean) = (m[k] as Boolean?) ?: d
        override fun contains(k: String) = m.containsKey(k)
        override fun registerOnSharedPreferenceChangeListener(l: android.content.SharedPreferences.OnSharedPreferenceChangeListener?) {}
        override fun unregisterOnSharedPreferenceChangeListener(l: android.content.SharedPreferences.OnSharedPreferenceChangeListener?) {}
        override fun edit(): android.content.SharedPreferences.Editor = object : android.content.SharedPreferences.Editor {
            override fun putString(k: String, v: String?) = apply { m[k] = v }
            override fun putStringSet(k: String, v: MutableSet<String>?) = apply { m[k] = v }
            override fun putInt(k: String, v: Int) = apply { m[k] = v }
            override fun putLong(k: String, v: Long) = apply { m[k] = v }
            override fun putFloat(k: String, v: Float) = apply { m[k] = v }
            override fun putBoolean(k: String, v: Boolean) = apply { m[k] = v }
            override fun remove(k: String) = apply { m.remove(k) }
            override fun clear() = apply { m.clear() }
            override fun commit() = true
            override fun apply() {}
        }
    }

    @Test fun cellTableMatchesTheSharedCases() {
        val c = CASES.getJSONObject("cells")
        assertEquals(c.keys().asSequence().toSet(), ConsentPolicy.CELLS.keys.toSet())
        ConsentPolicy.CELLS.forEach { (k, v) -> assertEquals(k, (0 until c.getJSONArray(k).length()).map { c.getJSONArray(k).getString(it) }, v) }
        assertEquals(ConsentPolicy.offered().toSet(), ConsentPolicy.LABELS.keys.filter { "android" in ConsentPolicy.CELLS.getValue(it) }.toSet())
    }

    @Test fun migrateCases() {
        val a = CASES.getJSONArray("migrate")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            assertEquals(c.getString("name"), grants(c.getJSONObject("grants")),
                ConsentPolicy.migrate(c.getString("platform"), c.getBoolean("existing"), bools(c.getJSONObject("legacy")))) }
    }

    @Test fun allowsCases() {
        val a = CASES.getJSONArray("allows")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            assertEquals(c.getString("name"), c.getBoolean("expect"),
                ConsentPolicy.allowsIn(grants(c.opt("grants")), c.getString("cell"), c.getBoolean("memory_on"), c.getString("platform"))) }
    }

    @Test fun setCases() {
        val a = CASES.getJSONArray("set")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            val r = runCatching { ConsentPolicy.setIn(grants(c.getJSONObject("grants"))!!, c.getString("cell"), c.getBoolean("value"), c.getLong("now"), c.getString("platform")) }
            if (c.optBoolean("expect_error")) { assertTrue(c.getString("name"), r.isFailure); continue }
            val (g, ev) = r.getOrThrow(); val want = c.getJSONObject("expect_event")
            assertEquals(c.getString("name"), grants(c.getJSONObject("expect_grants")), g)
            assertEquals(listOf(want.getLong("t"), want.getString("action"), want.getString("cell")), listOf(ev.t, ev.action, ev.cell))
        }
    }

    @Test fun parseCases() {
        val a = CASES.getJSONArray("parse")
        for (i in 0 until a.length()) { val c = a.getJSONObject(i)
            assertEquals(c.getString("name"), grants(c.opt("expect_grants")), ConsentPolicy.parse(c.getString("text"))) }
    }

    @Test fun newPhoneIsAskedAboutMemoriesAndRevokeAppliesAtOnce() {
        val p = Prefs(); var memOn = true
        val s = ConsentStore(p, { memOn }, { 1000L })
        assertEquals("created", s.ensureInitialized(existing = false))
        assertEquals(listOf("assistant.memories.local", "voice.recognition.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.transcripts.local", "search.transcripts.local", "live.info.online"), s.undecided())     // 7.3.2: online speech asked too; 7.3.4: semantic search opt-in
        assertFalse(s.allows("assistant.memories.local"))
        assertFalse(s.allows("assistant.preferences.online"))                      // nothing personal online on a new phone
        assertFalse(s.allows("assistant.chat_history.online"))
        assertEquals("kept", s.ensureInitialized(existing = true))                 // decided once
        s.set("assistant.memories.local", true); assertTrue(s.allows("assistant.memories.local"))
        memOn = false; assertFalse(s.allows("assistant.memories.local"))            // the memory switch still wins
        memOn = true; s.set("assistant.memories.local", false); assertFalse(s.allows("assistant.memories.local"))
        assertEquals(listOf("migrate" to "new", "grant" to "assistant.memories.local", "revoke" to "assistant.memories.local"),
            s.auditLog().map { it.action to it.cell })
        assertFalse(p.getString(ConsentStore.AUDIT_KEY, "")!!.contains("content"))
    }

    @Test fun upgradedPhoneKeepsItsOnlineSwitches() {
        val p = Prefs(); p.m["online_ai_memories"] = true; p.m["online_history"] = false; p.m["knowledge_online"] = true
        val s = ConsentStore(p, { true })
        s.ensureInitialized(existing = true)
        assertTrue(s.allows("assistant.memories.local")); assertTrue(s.allows("assistant.memories.online"))
        assertFalse(s.allows("assistant.chat_history.online")); assertTrue(s.allows("assistant.documents.online"))
        assertTrue(s.allows("assistant.preferences.online"))                       // 7.2.1 sent the name online
        assertEquals(listOf("voice.recognition.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.transcripts.local", "search.transcripts.local"), s.undecided())   // 7.3.2: always an explicit yes; 7.3.4: semantic search opt-in, also on upgrade
        s.set("assistant.memories.online", false)
        assertEquals(false, p.m["online_ai_memories"])                              // mirrored for a reinstall of 7.2.1
    }

    @Test fun unreadableConsentDeniesEverything() {
        val p = Prefs(); p.m[ConsentStore.KEY] = "{corrupt"
        val s = ConsentStore(p, { true })
        assertFalse(s.ok()); assertFalse(s.allows("assistant.preferences.local")); assertFalse(s.allows("assistant.memories.online"))
        assertTrue(runCatching { s.set("assistant.memories.local", true) }.isFailure)
        s.reset(); assertTrue(s.ok()); assertEquals(listOf("assistant.memories.local", "voice.recognition.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.transcripts.local", "search.transcripts.local", "live.info.online"), s.undecided())
    }

    @Test fun restoreNeverTurnsOnlineSendingOn() {
        val backup = ConsentStore(Prefs(), { true }).let { b -> b.ensureInitialized(true); b.set("assistant.memories.online", true); b.set("assistant.records.local", false)
            (b.load()!!).let { ConsentPolicy.serialize(it, 1) } }
        val p = Prefs(); val s = ConsentStore(p, { true }); s.ensureInitialized(false)
        assertTrue(s.restoreFrom(backup))
        assertFalse(s.allows("assistant.memories.online"))                          // was off here: stays off
        assertFalse(s.allows("assistant.records.local"))                            // on-phone choices come back
        assertTrue(s.allows("assistant.memories.local"))
        assertFalse(s.restoreFrom("{bad"))
    }

    @Test fun missingConsentMirrors721() {
        val p = Prefs(); p.m["online_history"] = true
        val s = ConsentStore(p, { true })
        assertTrue(s.allows("assistant.memories.local")); assertTrue(s.allows("assistant.chat_history.online")); assertFalse(s.allows("assistant.memories.online"))
    }

    @Test fun studyContextNeedsStudyGrants() = kotlinx.coroutines.runBlocking {
        var allowMem = true; var allowProj = true
        val brain = object : BrainSource {
            override fun memories() = listOf(BrainSource.Memory(1, "Become an LLM engineer GOAL-5531", true))
            override fun projects() = listOf(BrainSource.Project("p1", "Thesis", "RAG STUDY-PROJ-1180"))
            override fun allows(cell: String) = (cell == "study.memories.local" && allowMem) || (cell == "study.projects.local" && allowProj)
        }
        val dir = java.nio.file.Files.createTempDirectory("abhify-73").toFile()
        val svc = ai.abhify.android.learn.StudyService(File(dir, "study.json"), { File("src/main/assets/study_tracks.json").readText() },
            { File("src/main/assets/skills_taxonomy.json").readText() }, ai.abhify.android.learn.StudyAi { _, _, _ -> "" },
            { java.time.LocalDate.parse("2026-12-01") }, { 1_795_000_000_000L }, kotlin.random.Random(7), java.time.ZoneOffset.UTC, brain, onSaved = {})
        val c = svc.createCourse("aiml"); svc.setBrain(c.id, true, listOf(1L), listOf("p1"))
        suspend fun ctx() = svc.brainContext(svc.courseDetail(c.id).course).first
        assertTrue(ctx().contains("GOAL-5531") && ctx().contains("STUDY-PROJ-1180"))
        allowMem = false
        assertFalse(ctx().contains("GOAL-5531")); assertTrue(ctx().contains("STUDY-PROJ-1180"))
        allowProj = false
        assertEquals("", ctx())
        assertEquals(listOf(1L), svc.courseDetail(c.id).course.brain!!.memories)          // ticks kept
    }

    @Test fun chatStudyTasksAndBackupAreWired() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("g.consent.allows(\"assistant.memories.local\")"))
        assertTrue(vm.contains("val allowDocs = g.consent.allows(\"assistant.documents.local\")"))
        assertTrue(vm.contains("allowRecords || it.external || it == ai.abhify.android.intel.Realtime.Category.SYSTEM"))
        assertTrue(vm.contains("if (g.consent.allows(\"assistant.preferences.online\")) g.userName else \"\""))
        assertTrue(vm.contains("if (g.consent.allows(\"assistant.preferences.local\")) g.userName else \"\""))
        assertFalse(vm.contains("g.prefs.getBoolean(\"online_history\""))
        assertFalse(vm.contains("g.prefs.getBoolean(\"knowledge_online\""))
        assertTrue(src("ui/TaskState.kt").contains("g.consent.allows(\"tasks.documents.local\")"))
        assertTrue(src("learn/StudyAndroid.kt").contains("override fun allows(cell: String) = g.consent.allows(cell)"))
        assertTrue(src("backup/Backup.kt").contains("\"consent_v1\""))
        assertTrue(src("ui/V34State.kt").contains("g.consent.restoreFrom("))
        assertTrue(src("AppGraph.kt").contains("consent.ensureInitialized(prefs.getBoolean(\"onboarded\", false))"))
    }
}
