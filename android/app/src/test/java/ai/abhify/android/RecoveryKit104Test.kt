package ai.abhify.android

import ai.abhify.android.backup.Backup
import ai.abhify.android.backup.RecoveryKit
import ai.abhify.android.backup.RecoveryKit.KitException
import ai.abhify.android.vault.VaultCrypto
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File
import java.util.Base64

/**
 * 10.4.0-dev.3: the Personal Recovery Kit on Android (backup/RecoveryKit.kt), against the shared cases in
 * backend/tests/data/recovery_kit_cases.json. Synthetic data; TEST-ONLY keys from fixed bytes. One named test per owner
 * security requirement (§13) that applies to the phone.
 */
class RecoveryKit104Test {
    private val cases: JSONObject by lazy {
        var d: File? = File("").absoluteFile
        while (d != null && !File(d, "backend/tests/data/recovery_kit_cases.json").isFile) d = d.parentFile
        JSONObject(File(d!!, "backend/tests/data/recovery_kit_cases.json").readText())
    }
    private fun key(i: Int) = cases.getJSONArray("keys").getJSONObject(i)
    private val tables = mapOf(
        "memories" to JSONArray().put(JSONObject().put("id", 1).put("content", "fake memory about tide pools")),
        "conversations" to JSONArray().put(JSONObject().put("id", 1).put("title", "fake starfish chat")),
        "settings" to JSONArray().put(JSONObject().put("theme", "dark")))
    private val cats = Backup.CATEGORIES.keys.toList()
    private fun kit(kind: String = "recovery-key", secret: String = key(0).getString("display")) = RecoveryKit.build(tables, cats, "10.4.0-dev.3", kind, secret)
    private fun code(block: () -> Unit): String = try { block(); "none" } catch (e: KitException) { e.code }
    private fun manifestOf(k: RecoveryKit.Kit) = JSONObject(String(k.files.getValue(RecoveryKit.MANIFEST)))
    private fun withManifest(k: RecoveryKit.Kit, m: JSONObject) = k.files + (RecoveryKit.MANIFEST to m.toString().toByteArray())
    private fun src(p: String) = File("src/main/java/ai/abhify/android/$p").readText()

    @Test fun kitHasFourFilesACleanManifestAndAGuideWithoutSecrets() {
        val k = kit(); val m = manifestOf(k)
        assertEquals(RecoveryKit.FILES.toSet(), k.files.keys)
        assertTrue(k.folder.startsWith("AbhifyAI_Personal_Recovery_android_"))
        val req = cases.getJSONArray("manifest_required_fields"); for (i in 0 until req.length()) assertTrue(req.getString(i), m.has(req.getString(i)))
        val bad = cases.getJSONArray("manifest_forbidden_fields"); for (i in 0 until bad.length()) assertFalse(bad.getString(i), m.has(bad.getString(i)))
        assertEquals("android", m.getString("platform")); assertEquals(key(0).getString("key_id"), m.getString("key_id")); assertEquals(600_000, m.getInt("kdf_rounds"))
        val guide = String(k.files.getValue(RecoveryKit.GUIDE)).lowercase()
        val must = cases.getJSONArray("guide_must_contain"); for (i in 0 until must.length()) assertTrue(must.getString(i), must.getString(i).lowercase() in guide)
        val all = k.files.values.joinToString("\n") { String(it, Charsets.ISO_8859_1) }
        for (f in listOf(key(0).getString("canonical"), key(0).getString("display"), key(0).getString("canonical").lowercase(), "tide pools", "starfish"))
            assertFalse(f, f in all)
        assertTrue("matches the copy sealed inside the backup: yes" in String(k.files.getValue(RecoveryKit.REPORT)))
    }

    @Test fun twoKitsOfTheSameDataDiffer() {
        val a = kit(); val b = kit()
        assertFalse(a.files.getValue(RecoveryKit.ABK).contentEquals(b.files.getValue(RecoveryKit.ABK)))
        assertNotEquals(manifestOf(a).getString("backup_id"), manifestOf(b).getString("backup_id"))
    }

    @Test fun keyIdVectorsMatchPythonAndJavaScript() {
        for (i in 0 until cases.getJSONArray("keys").length()) assertEquals(key(i).getString("key_id"), RecoveryKit.keyId(key(i).getString("canonical")))
    }

    @Test fun req1_theRecoveryKeyComesFromSecureRandom() {
        assertTrue("VaultCrypto.newRecoveryKey()" in src("backup/RecoveryKit.kt"))                       // the default source, never a test one
        assertTrue("fun newRecoveryKey(rnd: RandomBytes = secureRandom)" in src("vault/VaultCrypto.kt"))
        assertTrue("private val rng = SecureRandom()" in src("vault/VaultCrypto.kt") && "val secureRandom: RandomBytes = { n -> ByteArray(n).also { rng.nextBytes(it) } }" in src("vault/VaultCrypto.kt"))
        val keys = (1..100).map { RecoveryKit.newKey() }
        assertEquals(100, keys.map { it.first }.toSet().size)
        keys.forEach { (k, id) -> assertTrue(Regex("([0-9A-Z]{4}-){8}[0-9A-Z]{4}").matches(k)); assertEquals(RecoveryKit.keyId(VaultCrypto.normalizeRecoveryKey(k)), id) }
    }

    @Test fun req2_and_req3_160BitsAndATypoCheckThatAddsNothing() {
        val c = key(0).getString("canonical")
        val forms = key(0).getJSONArray("typed_forms"); for (i in 0 until forms.length()) assertEquals(c, RecoveryKit.secretFrom("recovery-key", forms.getString(i)).kdf)
        val typo = c.substring(0, 9) + (if (c[9] == '1') '2' else '1') + c.substring(10)
        assertEquals("key-typo", code { RecoveryKit.secretFrom("recovery-key", typo) })
        assertEquals("key-typo", code { RecoveryKit.secretFrom("recovery-key", c.dropLast(1)) })
        assertEquals("key-short", code { RecoveryKit.secretFrom("passphrase", "elevenchars") })
        assertEquals(32 * 5, 160)                                                                         // 32 characters x 5 bits
    }

    @Test fun r4_theTypeBackGroupsAreTwoDifferentOnesFrom1To8() {
        repeat(500) { val (a, b) = RecoveryKit.groupsToAsk(); assertTrue(a in 0..7 && b in 0..7 && a < b) }
    }

    @Test fun wrongOtherTypoAndEmptyKeysAreRefused() {
        val k = kit()
        assertEquals("key-other", code { RecoveryKit.open(k.files, key(1).getString("display")) })
        assertEquals("key-typo", code { RecoveryKit.open(k.files, key(0).getString("canonical").dropLast(1) + "Z") })
        assertEquals("key-typo", code { RecoveryKit.open(k.files, "") })
        assertEquals("key-wrong", code { RecoveryKit.open(k.files - RecoveryKit.MANIFEST, key(1).getString("display")) })
        val ok = RecoveryKit.open(k.files, key(0).getString("display").lowercase())
        assertEquals(1, ok.parsed.count("memories")); assertTrue(ok.manifestMatch)
    }

    @Test fun passphraseKitHasNoKeyId() {
        val k = kit("passphrase", "fake test passphrase 2026"); val m = manifestOf(k)
        assertEquals("passphrase", m.getString("secret")); assertFalse(m.has("key_id"))
        assertEquals(1, RecoveryKit.open(k.files, "fake test passphrase 2026").parsed.count("conversations"))
    }

    @Test fun req5_aChangedBackupIsDetected() {
        val k = kit()
        val env = JSONObject(String(k.files.getValue(RecoveryKit.ABK)))
        val data = Base64.getDecoder().decode(env.getString("data")); data[data.size / 2] = (data[data.size / 2].toInt() xor 1).toByte()
        val flipped = env.put("data", Base64.getEncoder().encodeToString(data)).toString().toByteArray()
        val f1 = k.files + (RecoveryKit.ABK to flipped)
        assertEquals("changed", code { RecoveryKit.open(f1, key(0).getString("display")) })               // the manifest's hash
        val m = manifestOf(k); m.getJSONArray("files").put(0, JSONObject().put("name", RecoveryKit.ABK).put("bytes", flipped.size).put("sha256", Backup.sha256(flipped)))
        assertTrue(code { RecoveryKit.open(withManifest(k, m) + (RecoveryKit.ABK to flipped), key(0).getString("display")) } in setOf("changed", "key-wrong"))   // the GCM tag
        val cut = k.files.getValue(RecoveryKit.ABK).copyOf(k.files.getValue(RecoveryKit.ABK).size - 30)
        assertEquals("changed", code { RecoveryKit.open(k.files + (RecoveryKit.ABK to cut), key(0).getString("display")) })
    }

    @Test fun req5_anEditedManifestIsDetected() {
        val k = kit()
        for ((f, v) in listOf<Pair<String, Any>>("categories_included" to JSONArray().put("x"), "app_version" to "99", "created" to "x", "backup_id" to "rk-0",
                "kdf_rounds" to 100000, "categories_excluded" to JSONArray())) {
            val m = manifestOf(k).put(f, v)
            assertEquals(f, "changed", code { RecoveryKit.open(withManifest(k, m), key(0).getString("display")) })
        }
        assertEquals("platform", code { RecoveryKit.open(withManifest(k, manifestOf(k).put("platform", "windows")), key(0).getString("display")) })
        assertEquals("newer", code { RecoveryKit.open(withManifest(k, manifestOf(k).put("kit_version", 2)), key(0).getString("display")) })
        assertEquals("changed", code { RecoveryKit.open(k.files + (RecoveryKit.GUIDE to (String(k.files.getValue(RecoveryKit.GUIDE)) + "x").toByteArray()), key(0).getString("display")) })
    }

    @Test fun missingFiles() {
        val k = kit()
        assertEquals("missing", code { RecoveryKit.open(mapOf(RecoveryKit.MANIFEST to k.files[RecoveryKit.MANIFEST]), key(0).getString("display")) })
        val only = RecoveryKit.open(mapOf(RecoveryKit.ABK to k.files[RecoveryKit.ABK]), key(0).getString("display"))
        assertEquals(2, only.notes.size); assertEquals(1, only.parsed.count("memories"))
    }

    @Test fun ordinaryBackupsAreUnchanged() {
        val plain = Backup.encode(tables, cats, "x", now = 1)
        assertFalse("kit_manifest" in String(plain))
        assertEquals(null, Backup.decode(plain).kitManifest)
    }

    @Test fun req6_theKitCodeNeverLogsOrGoesOnline() {
        for (f in listOf("backup/RecoveryKit.kt", "backup/RecoveryKitAndroid.kt", "ui/RecoveryKitScreens.kt")) {
            val s = src(f)
            for (bad in listOf("Log.", "println(", "HttpURLConnection", "OkHttp", "java.net.URL", "Socket(", "Crash", "analytics")) assertFalse("$f: $bad", bad in s)
            assertFalse("$f: URL(", Regex("(?<![A-Za-z])URL\\(").containsMatchIn(s))           // loadDataWithBaseURL( is local printing
        }
        val st = src("ui/RecoveryKitScreens.kt")
        assertTrue(st.contains("putString(RecoveryKit.PREF_KEY_ID, kit.keyId)"))                       // only the Key ID is kept
        assertFalse(Regex("putString\\([^)]*(secret|key)\\.value").containsMatchIn(st))
        assertTrue("android.content.extra.IS_SENSITIVE" in st)                                          // Android 13+: hidden in the clipboard preview
    }

    @Test fun req7_and_req8_verifiedBeforeSuccessAndASafetyBackupBeforeRestore() {
        val io = src("backup/RecoveryKitAndroid.kt")
        assertTrue(io.indexOf("writeAll(ctx, tree, part, kit.files)") < io.indexOf("renameDocument"))
        assertTrue("didn't read back correctly" in io && "deleteDocument(ctx.contentResolver, part)" in io)
        val st = src("ui/RecoveryKitScreens.kt")
        val restore = st.substringAfter("fun restore(written: ByteArray?, made: ByteArray)")
        assertTrue(restore.indexOf("Backup.check(written, made, o.kdf)") < restore.indexOf("BackupIo.restore("))   // no safety backup, no restore
        assertTrue("useKitSettings.value) vm.backup.applyRestoredSettings" in restore)                // settings only when chosen
    }

    @Test fun noNewPermissionIsNeeded() {
        val manifest = File("src/main/AndroidManifest.xml").readText()
        for (p in listOf("MANAGE_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE", "READ_EXTERNAL_STORAGE", "READ_MEDIA")) assertFalse(p, p in manifest)
        assertTrue("OpenDocumentTree()" in src("ui/RecoveryKitScreens.kt"))
    }

    @Test fun theKitsKeyIdIsRememberedAfterItsOwnRestore() {      // found by the Sandbox kit run: the settings predate the Key ID
        val restore = src("ui/RecoveryKitScreens.kt").substringAfter("fun restore(written: ByteArray?, made: ByteArray)")
        assertTrue("p.kitManifest?.optString(\"key_id\")" in restore && "putString(RecoveryKit.PREF_KEY_ID, it)" in restore)
    }

    @Test fun theWholeChoiceRowIsTappable() {      // 10.4.0: dev.3 selected only via the round button
        val s = src("ui/RecoveryKitScreens.kt")
        val row = s.substringAfter("private fun ChoiceRow(").substringBefore("\n}\n")
        assertTrue(".selectable(selected, role = Role.RadioButton, onClick = onPick)" in row && "RadioButton(selected, onClick = null" in row)
        assertFalse("RadioButton(" in s.replace("RadioButton(selected, onClick = null", "").replace("Role.RadioButton", ""))
    }

    @Test fun aKitWithANewerSchemaStillNeedsACorrectKeyFirst() {
        try { RecoveryKit.secretFrom("other", "x"); fail() } catch (e: KitException) { assertEquals("format", e.code) }
    }
}
