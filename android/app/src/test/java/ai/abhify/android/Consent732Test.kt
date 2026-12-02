package ai.abhify.android

import ai.abhify.android.brain.ConsentPolicy
import ai.abhify.android.brain.ConsentStore
import ai.abhify.android.brain.Disclosure
import ai.abhify.android.voice.VoiceErrors
import ai.abhify.android.voice.VoiceErrors.Start
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 7.3.2 (Android): A4 online speech recognition (every scenario of the brief, no silent fallback), X2 disclosure (multiple online
 * providers, backup destinations, encrypted payload), new consent cells (extend, sensitive, provenance) and the wiring.
 * These are automated JVM tests; none of them is a physical-device result.
 */
class Consent732Test {
    private fun src(rel: String) = File("src/main/java/ai/abhify/android/$rel").readText()

    // ---------------------------------------------------------------- A4 decision table
    @Test fun deviceWithOnDeviceRecognitionStaysOnThePhone() {
        for (g in listOf(true, false, null)) assertEquals(Start.ON_DEVICE, VoiceErrors.startDecision("ON_DEVICE", onDeviceBroken = false, grant = g, readable = true))
    }

    @Test fun deviceWithoutOnDeviceRecognitionNeedsAnExplicitYes() {
        assertEquals(Start.ASK, VoiceErrors.startDecision("PREFER_OFFLINE", false, null, true))
        assertEquals(Start.REFUSE, VoiceErrors.startDecision("PREFER_OFFLINE", false, false, true))   // denied
        assertEquals(Start.STANDARD, VoiceErrors.startDecision("PREFER_OFFLINE", false, true, true))
        assertEquals(VoiceErrors.ONLINE_SPEECH_OFF, VoiceErrors.message(Start.REFUSE, onDeviceFailed = false))
        assertEquals(VoiceErrors.NEEDS_ONLINE_CONSENT, VoiceErrors.message(Start.ASK, onDeviceFailed = false))
    }

    @Test fun revokedOrUnreadablePermissionStopsAndNeverFallsBack() {
        assertEquals(Start.REFUSE, VoiceErrors.startDecision("ON_DEVICE", onDeviceBroken = true, grant = false, readable = true))   // revoked after a failure
        assertEquals(Start.UNREADABLE, VoiceErrors.startDecision("PREFER_OFFLINE", false, true, readable = false))              // unreadable wins over a grant
        assertEquals(Start.UNREADABLE, VoiceErrors.failureDecision(VoiceErrors.SERVER, true, readable = false))
        assertEquals(VoiceErrors.CONSENT_UNREADABLE, VoiceErrors.message(Start.UNREADABLE, false))
    }

    @Test fun recognizerUnavailableNetworkDownOrOnlineFailureIsOnlyAMessage() {
        assertEquals(Start.NO_RECOGNIZER, VoiceErrors.startDecision("NONE", false, true, true))
        // the standard recognizer is the last option: its errors (network, server) are reported, nothing else is tried
        assertTrue(VoiceErrors.message(VoiceErrors.NETWORK).contains("needs the internet"))
        assertEquals(null, VoiceErrors.failureDecision(VoiceErrors.NO_MATCH, true, true))
        val v = src("voice/Voice.kt")
        assertTrue(v.contains("null -> {}                                                    // an ordinary error: reported below"))
    }

    @Test fun providerIsNamedWhereKnown() {
        assertEquals("Google (Android's speech service)", VoiceErrors.providerLabel("com.google.android.tts/com.google.android.apps.speech.tts.googletts.service.GoogleTTSRecognitionService"))
        assertEquals("com.example.asr", VoiceErrors.providerLabel("com.example.asr/.Service"))
        assertTrue(VoiceErrors.providerLabel(null).contains("default speech service"))
    }

    @Test fun speechPermissionIsSeparateFromOnlineAi() {
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("This is separate from online AI."))
        assertTrue(vm.contains("data class PrivacyAsk(") && vm.contains("askOnlineSpeech { startVoice(languageTag, onText) }"))
        assertFalse(ConsentPolicy.memoryGated("voice.recognition.online"))
        assertTrue(ConsentPolicy.allowsIn(mapOf("voice.recognition.online" to true), "voice.recognition.online", memoryOn = false))
        assertFalse(ConsentPolicy.allowsIn(mapOf("voice.recognition.online" to true, "providers.access.online" to false), "providers.access.online", true))
    }

    // ---------------------------------------------------------------- X2 disclosure
    @Test fun everyOnlineProviderIsNamed() {
        assertEquals("the online AI", Disclosure.onlineProviders(emptyList()))
        assertEquals("Groq (llama) with this phone's own key", Disclosure.onlineProviders(listOf("Groq (llama) with this phone's own key")))
        val three = Disclosure.onlineProviders(listOf("Gemini (flash) with this phone's own key", "Groq (llama) with this phone's own key", "your Abhify server (shared access)"))
        assertTrue(three.startsWith("Gemini (flash)") && three.contains("then Groq (llama)") && three.contains("then your Abhify server") && three.contains("fallback providers are on"))
        assertTrue(src("ui/AppViewModel.kt").contains("fun onlineDestinations(): List<String> = ai.abhify.android.ai.RoutePolicy.plan(routeInputs())"))
    }

    @Test fun backupToMultipleDestinationsNamesEachAndBlocksUnknown() {
        val d = listOf(Disclosure.BackupDestination("Google Drive", "me@example.com"), Disclosure.BackupDestination("Fake Cloud", "acct-2"))
        val ask = Disclosure.backup(d, listOf("Personal memory", "Conversations"), 12_345, encrypted = true, granted = null) as Disclosure.BackupDecision.Ask
        assertTrue(ask.title.contains("2 online services"))
        assertTrue(ask.detail.contains("Google Drive (me@example.com)") && ask.detail.contains("Fake Cloud (acct-2)"))
        assertTrue(ask.detail.contains("12,345 bytes") && ask.detail.contains("Personal memory, Conversations") && ask.detail.contains("encrypted"))
        val unknown = Disclosure.backup(d + Disclosure.BackupDestination("Third", null), listOf("Notes and tasks"), 10, true, granted = true)
        assertTrue(unknown is Disclosure.BackupDecision.Blocked && (unknown as Disclosure.BackupDecision.Blocked).reason.contains("can't tell which Third account"))
        assertTrue(Disclosure.backup(d, listOf("x"), 10, encrypted = false, granted = true) is Disclosure.BackupDecision.Blocked)    // never plaintext
        assertTrue(Disclosure.backup(d, listOf("x"), 10, true, granted = false) is Disclosure.BackupDecision.Blocked)               // refused
        assertTrue(Disclosure.backup(d, listOf("x"), 10, true, granted = true, readable = false) is Disclosure.BackupDecision.Blocked)
        assertEquals(Disclosure.BackupDecision.Allowed, Disclosure.backup(d, listOf("x"), 10, true, granted = true))
        assertTrue(Disclosure.backup(emptyList(), listOf("x"), 10, true, true) is Disclosure.BackupDecision.Blocked)
    }

    @Test fun uploadedBackupPayloadIsEncryptedAndDecryptable() {
        val tables = mapOf("memories" to org.json.JSONArray().put(org.json.JSONObject().put("content", "MEMORY-SECRET-5521 Markername Qx")))
        val plain = ai.abhify.android.backup.Backup.encode(tables, listOf("Personal memory"), "7.3.2-test")
        val enc = ai.abhify.android.backup.Backup.encrypt(plain, "correct horse battery")      // the bytes that would be uploaded
        val s = String(enc, Charsets.ISO_8859_1)
        assertFalse(s.contains("MEMORY-SECRET-5521")); assertFalse(s.contains("Markername"))
        val back = ai.abhify.android.backup.Backup.decode(enc, "correct horse battery")
        assertTrue(back.tables.getValue("memories").toString().contains("MEMORY-SECRET-5521"))
    }

    @Test fun driveUploadsAreGatedAtTheQueueAndInTheWorker() {
        val st = src("ui/V34State.kt")
        assertTrue(st.contains("if (!g.consent.allows(\"backup.cloud.online\")) { message.value = \"Backups to Google Drive are off in Settings → Privacy. Nothing was queued.\"; return null }"))
        assertTrue(st.contains("ai.abhify.android.brain.Disclosure.backup("))
        assertTrue(src("drive/DriveWork.kt").contains("if (!g.consent.allows(\"backup.cloud.online\"))"))
    }

    // ---------------------------------------------------------------- new cells in the existing store
    @Test fun extendAndSensitiveSharedCases() {
        val c = ConsentPolicyTest.CASES
        val ex = c.getJSONArray("extend")
        for (i in 0 until ex.length()) { val e = ex.getJSONObject(i)
            val grants = e.getJSONObject("grants").let { j -> j.keys().asSequence().associateWith { k -> j.get(k).let { v -> if (v == org.json.JSONObject.NULL) null else v as Boolean } } }
            val expect = e.getJSONObject("expect").let { j -> j.keys().asSequence().associateWith { k -> j.get(k).let { v -> if (v == org.json.JSONObject.NULL) null else v as Boolean } } }
            val legacy = e.getJSONObject("legacy").let { j -> j.keys().asSequence().associateWith { j.getBoolean(it) } }
            assertEquals(e.getString("name"), expect, ConsentPolicy.extend(e.getString("platform"), grants, e.getBoolean("existing"), legacy))
        }
        val s = c.getJSONArray("sensitive_cases")
        for (i in 0 until s.length()) { val e = s.getJSONObject(i); assertEquals(e.getString("cell"), e.getBoolean("expect"), ConsentPolicy.sensitive(e.getString("cell"))) }
    }

    @Test fun anOlderStoreGainsTheNewCellsAndKeepsChoices() {
        val p = ConsentPolicyTestPrefs()
        p.m["online_ai_allowed"] = true
        p.m[ConsentStore.KEY] = ConsentPolicy.serialize(mapOf("assistant.memories.local" to false, "assistant.chat_history.online" to true), 1)
        val s = ConsentStore(p, { true }, { 5000L })
        assertEquals("extended", s.ensureInitialized(existing = true))
        val g = s.load()!!
        assertEquals(false, g["assistant.memories.local"]); assertEquals(true, g["assistant.chat_history.online"])
        assertEquals(true, g["providers.access.online"]); assertEquals(null, g["voice.recognition.online"]); assertEquals(false, g["backup.cloud.online"])
        assertEquals("added in this version", s.provenance()["voice.recognition.online"]?.first)
        assertEquals("kept", s.ensureInitialized(existing = true))
        s.set("voice.recognition.online", true)
        assertEquals("you", s.provenance()["voice.recognition.online"]?.first)
        assertEquals(listOf("grant" to "voice.recognition.online"), s.recentChanges().map { it.action to it.cell })
    }

    @Test fun onlineAiSwitchIsAConsentCellMirroredForRollback() {
        val p = ConsentPolicyTestPrefs()
        val s = ConsentStore(p, { true })
        s.ensureInitialized(existing = true)
        s.set("providers.access.online", true)
        assertEquals(true, p.m["online_ai_allowed"])
        assertTrue(src("AppGraph.kt").contains("get() = consent.allows(\"providers.access.online\")"))
    }

    @Test fun privacyCenterHasReviewProvenanceAndInfo() {
        val m = src("ui/ManageScreens.kt")
        assertTrue(m.contains("SettingsGroup(\"🔎 Review your permissions\")") && m.contains("store.recentChanges()") && m.contains("Sensitive · "))
        assertTrue(m.contains("Speech recognition now: \${vm.voice.activeMethod}") && m.contains("Nothing is synchronised between your devices automatically."))
    }
}

/** SharedPreferences stand-in shared by the 7.3.2 tests. */
class ConsentPolicyTestPrefs : android.content.SharedPreferences {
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
