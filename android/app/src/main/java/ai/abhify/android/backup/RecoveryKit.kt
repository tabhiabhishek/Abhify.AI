package ai.abhify.android.backup

import ai.abhify.android.vault.RecoveryKeyTypo
import ai.abhify.android.vault.VaultCrypto
import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit

/**
 * 10.4.0-dev.3 (owner-approved): the Personal Recovery Kit on Android. Design: docs/ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md.
 *
 * Four files in a new folder the user picks with the system folder picker (no permission):
 *   AbhifyAI_Encrypted_Backup.abk   the existing encrypted backup ([Backup.encode] all categories + [Backup.encrypt],
 *                                   PBKDF2-HMAC-SHA256 600,000 rounds, AES-256-GCM), with the kit manifest sealed inside
 *   AbhifyAI_Backup_Manifest.json   plain: what the kit is and the files' SHA-256; no personal content, no counts
 *   AbhifyAI_Recovery_Guide.txt     instructions only; never a key, passphrase, token or personal content
 *   AbhifyAI_Integrity_Report.txt   written after the kit was read back and opened again
 *
 * No second encryption system (D1). The Recovery Key is [VaultCrypto.newRecoveryKey] (SecureRandom, 160 bits), always used
 * in its canonical form (R2); a passphrase needs 12 characters (R8) and has no Key ID (R3). Nothing here logs or sends
 * anything. Pure JVM code: the same tests run without a device.
 */
object RecoveryKit {
    const val KIT_FORMAT = "abhify-recovery-kit"; const val KIT_VERSION = 1; const val PLATFORM = "android"
    const val CONTAINER = "abhify-backup-encrypted-v1"
    const val ABK = "AbhifyAI_Encrypted_Backup.abk"; const val MANIFEST = "AbhifyAI_Backup_Manifest.json"
    const val GUIDE = "AbhifyAI_Recovery_Guide.txt"; const val REPORT = "AbhifyAI_Integrity_Report.txt"
    const val FOLDER_PREFIX = "AbhifyAI_Personal_Recovery_"; const val MIN_KIT_PASSPHRASE = 12
    const val KEY_ID_DOMAIN = "abhify-recovery-key-id|"
    const val PREF_KEY_ID = "recovery_kit_key_id"; const val PREF_LAST = "recovery_kit_last"     // identifiers only, never the key

    // 10.5.0 (B4 step 1, owner decision P3): making a kit holds the whole backup in memory (text, compressed, encrypted);
    // measured in 10.4.0 at about 12 times the data's size. Large data is refused with a plain message before any kit
    // work starts, instead of the app closing. The kit format is unchanged.
    const val MEMORY_FACTOR = 12L
    /** The data's size as backup text, counted row by row (each row's text is dropped at once). */
    fun estimateBytes(tables: Map<String, JSONArray>): Long = tables.values.sumOf { a ->
        var n = 2L; for (i in 0 until a.length()) n += (a.opt(i)?.toString()?.length ?: 4) + 1L; n }
    /** null = enough memory; otherwise the message for the user. [freeHeap] = what the app may still use. */
    fun memoryProblem(dataBytes: Long, freeHeap: Long): String? {
        if (dataBytes * MEMORY_FACTOR <= freeHeap) return null
        val mb = { b: Long -> maxOf(1L, (b + 524_287) / 1_048_576) }
        return "Your data (about ${mb(dataBytes)} MB) is too large to make a kit on this phone: it needs about ${mb(dataBytes * MEMORY_FACTOR)} MB " +
            "of memory and the app can use about ${mb(freeHeap)} MB. Nothing was changed. Closing other apps doesn't change this limit."
    }
    val FILES = listOf(ABK, MANIFEST, GUIDE, REPORT)

    val EXCLUDED = listOf(
        "Online AI provider keys" to "never stored in a kit; enter them again after a restore",
        "Your sign-ins (Abhify account, Google Drive)" to "sign in again",
        "Online-sharing permissions" to "a fresh choice on each phone; a restore can only keep them off",
        "AI models and voices" to "large downloads; download them again",
        "Search indexes" to "rebuilt from your restored documents",
        "Pairing with a computer" to "pair again",
    )
    val MANIFEST_FIELDS = listOf("kit_format", "kit_version", "backup_id", "created", "app", "app_version", "platform", "data_schema",
        "container", "cipher", "kdf", "kdf_rounds", "secret", "key_id", "categories_included", "categories_excluded")

    class KitException(message: String, val code: String) : Exception(message)
    data class Secret(val kdf: String, val keyId: String?)
    data class Kit(val folder: String, val files: Map<String, ByteArray>, val manifest: JSONObject, val keyId: String?)
    data class FileStatus(val name: String, val status: String)
    data class Check(val manifest: JSONObject?, val ok: Boolean, val files: List<FileStatus>)
    data class Opened(val parsed: Backup.Parsed, val inner: JSONObject?, val manifest: JSONObject?, val notes: List<String>, val kdf: String, val manifestMatch: Boolean)

    /** R3: the first 8 hex characters of SHA-256("abhify-recovery-key-id|" + canonical key), upper case. */
    fun keyId(canonical: String): String = Backup.sha256((KEY_ID_DOMAIN + canonical).toByteArray(Charsets.US_ASCII)).substring(0, 8).uppercase()

    /** A new Recovery Key from SecureRandom (VaultCrypto's default source, never a test one), for the screen that shows it once. */
    fun newKey(): Pair<String, String> { val c = VaultCrypto.newRecoveryKey(); return VaultCrypto.displayRecoveryKey(c) to keyId(c) }

    fun secretFrom(kind: String, value: String?): Secret = when (kind) {
        "recovery-key" -> {
            val c = try { VaultCrypto.normalizeRecoveryKey(value ?: "") } catch (e: RecoveryKeyTypo) { throw KitException(e.message ?: "Typo", "key-typo") }
            Secret(c, keyId(c))
        }
        "passphrase" -> {
            val p = value ?: ""
            if (p.length < MIN_KIT_PASSPHRASE) throw KitException("Choose a passphrase of at least $MIN_KIT_PASSPHRASE characters. A Recovery Key is the stronger choice.", "key-short")
            Secret(p, null)
        }
        else -> throw KitException("Choose a Recovery Key or your own passphrase.", "format")
    }

    private fun looksLikeKey(v: String?): Boolean { val s = (v ?: "").uppercase().replace(Regex("[\\s\\-_]"), ""); return s.length == 36 && s.all { it in VaultCrypto.ALPHABET + "OIL" } }

    private fun pick(m: JSONObject?): String = JSONObject().apply { MANIFEST_FIELDS.forEach { k -> if (m != null && m.has(k)) put(k, m.get(k)) } }.let { canonical(it) }
    /** A stable text form for comparing two manifests field by field (key order doesn't matter). */
    private fun canonical(v: Any?): String = when (v) {
        is JSONObject -> v.keys().asSequence().sorted().joinToString(",", "{", "}") { "\"$it\":" + canonical(v.get(it)) }
        is JSONArray -> (0 until v.length()).joinToString(",", "[", "]") { canonical(v.get(it)) }
        is String -> JSONObject.quote(v); JSONObject.NULL, null -> "null"
        is Number -> if (v.toDouble() == v.toLong().toDouble()) v.toLong().toString() else v.toString()
        else -> v.toString()
    }

    private val STAMP = DateTimeFormatter.ofPattern("yyyy-MM-dd_HHmm")
    private fun hex(n: Int) = ByteArray(n).also(SecureRandom()::nextBytes).joinToString("") { "%02x".format(it) }

    /**
     * Builds and checks a whole kit in memory: [tables] are all categories (backupTables), encrypted with the existing
     * [Backup.encrypt]; the result is opened again with the same secret and compared before it is returned.
     */
    fun build(tables: Map<String, JSONArray>, categories: List<String>, appVersion: String, kind: String, secret: String?,
              now: OffsetDateTime = OffsetDateTime.now()): Kit {
        val s = secretFrom(kind, secret)
        val inner = JSONObject().put("kit_format", KIT_FORMAT).put("kit_version", KIT_VERSION).put("backup_id", "rk-" + hex(8))
            .put("created", now.truncatedTo(ChronoUnit.SECONDS).toString()).put("app", "Abhify.AI").put("app_version", appVersion).put("platform", PLATFORM)
            .put("data_schema", Backup.VERSION).put("container", CONTAINER).put("cipher", "AES-256-GCM").put("kdf", "PBKDF2-HMAC-SHA256").put("kdf_rounds", Backup.ITER)
            .put("secret", if (s.keyId != null) "recovery-key" else "passphrase").apply { s.keyId?.let { put("key_id", it) } }
            .put("categories_included", JSONArray(categories))
            .put("categories_excluded", JSONArray(EXCLUDED.map { (n, w) -> JSONObject().put("name", n).put("why", w) }))
        val plain = Backup.encode(tables, categories, appVersion, now.toInstant().toEpochMilli(), kitManifest = inner)
        val abk = Backup.encrypt(plain, s.kdf)                   // opened again below (open): every table checksum and the sealed manifest
        val guide = guideText(inner).toByteArray(Charsets.UTF_8)
        val manifest = JSONObject(inner.toString()).put("files", JSONArray().put(entry(ABK, abk)).put(entry(GUIDE, guide)))
        val manifestBytes = manifest.toString(2).toByteArray(Charsets.UTF_8)
        val checked = open(mapOf(ABK to abk, MANIFEST to manifestBytes, GUIDE to guide), s.kdf, raw = true)
        val report = reportText(manifest, checked, "Created and verified on this phone").toByteArray(Charsets.UTF_8)
        return Kit("$FOLDER_PREFIX${PLATFORM}_${now.format(STAMP)}", linkedMapOf(ABK to abk, MANIFEST to manifestBytes, GUIDE to guide, REPORT to report), manifest, s.keyId)
    }

    private fun entry(name: String, b: ByteArray) = JSONObject().put("name", name).put("bytes", b.size).put("sha256", Backup.sha256(b))

    /** Without the key: the files are there and match the manifest's SHA-256. */
    fun checkFiles(files: Map<String, ByteArray?>): Check {
        val m = files[MANIFEST]?.let { b ->
            val o = runCatching { JSONObject(String(b, Charsets.UTF_8)) }.getOrElse { throw KitException("The kit's manifest is damaged.", "changed") }
            if (o.optString("kit_format") != KIT_FORMAT) throw KitException("This isn't an Abhify.AI Personal Recovery Kit.", "format")
            o
        }
        if (files[ABK] == null) throw KitException("The encrypted backup ($ABK) is missing from the folder.", "missing")
        val out = mutableListOf<FileStatus>(); var ok = true
        val list = m?.optJSONArray("files") ?: JSONArray()
        for (i in 0 until list.length()) {
            val f = list.optJSONObject(i); val name = f?.optString("name") ?: ""
            if (name !in listOf(ABK, GUIDE)) { ok = false; out += FileStatus(name, "unexpected"); continue }
            val b = files[name]
            if (b == null) { out += FileStatus(name, "missing"); continue }
            val good = b.size.toLong() == f!!.optLong("bytes", -1) && Backup.sha256(b) == f.optString("sha256")
            ok = ok && good; out += FileStatus(name, if (good) "ok" else "changed")
        }
        return Check(m, ok, out)
    }

    private fun compat(m: JSONObject?) {
        if (m == null) return
        if (m.optString("platform") != PLATFORM) {
            val where = mapOf("windows" to "Abhify.AI for Windows", "web" to "the Abhify.AI Web app")[m.optString("platform")] ?: m.optString("platform")
            throw KitException("This kit was made for $where. Restore it there.", "platform")
        }
        val kv = m.opt("kit_version"); val ds = m.opt("data_schema")
        if (kv !is Int || kv > KIT_VERSION || (ds is Int && ds > Backup.VERSION)) throw KitException("This kit was made by a newer version of Abhify.AI. Update the app first.", "newer")
    }

    /** Validates without the key, unlocks, and compares the sealed manifest with the plain one. [secret] is what the user
     *  typed (or, with [raw], the exact PBKDF2 input). Nothing is changed. */
    fun open(files: Map<String, ByteArray?>, secret: String?, kind: String? = null, raw: Boolean = false): Opened {
        val chk = checkFiles(files); val m = chk.manifest
        if (!chk.ok) throw KitException("A file in the kit was changed or damaged (${chk.files.filter { it.status != "ok" }.joinToString { it.name }}). Nothing was restored.", "changed")
        compat(m)
        var kdf = secret ?: ""; var kid: String? = null
        if (!raw) {
            val k = m?.optString("secret")?.ifEmpty { null } ?: kind ?: if (looksLikeKey(secret)) "recovery-key" else "passphrase"
            if (k == "recovery-key") secretFrom("recovery-key", secret).let { kdf = it.kdf; kid = it.keyId }
            val want = m?.optString("key_id")?.ifEmpty { null }
            if (kid != null && want != null && kid != want) throw KitException("This Recovery Key (Key ID $kid) belongs to a different kit. This kit needs the key with Key ID $want.", "key-other")
        }
        val parsed = try { Backup.decode(files[ABK]!!, kdf) } catch (e: BackupException) {
            val msg = e.message ?: ""
            throw when {
                msg.startsWith("Wrong passphrase") -> KitException("The Recovery Key or passphrase is wrong, or the backup was changed.", "key-wrong")
                msg.contains("newer") -> KitException(msg, "newer")
                m != null -> KitException("The encrypted backup in this kit was changed or damaged. Nothing was restored.", "changed")
                else -> KitException(msg, "format")
            }
        } catch (e: Exception) { throw KitException("The encrypted backup in this kit was changed or damaged. Nothing was restored.", "changed") }
        if (!parsed.intact) throw KitException("The backup inside the kit failed its integrity check. Nothing was restored.", "changed")
        val inner = parsed.kitManifest
        if (inner != null && inner.optString("platform") != PLATFORM) throw KitException("This kit was made for another platform.", "platform")
        if (m != null && inner == null) throw KitException("The kit's manifest doesn't belong to this backup. Nothing was restored.", "changed")
        if (m != null && inner != null && pick(m) != pick(inner)) throw KitException("The kit's manifest was changed: it doesn't match the copy sealed inside the backup. Nothing was restored.", "changed")
        val notes = mutableListOf<String>()
        if (m == null) notes += "The kit's manifest is missing; the backup itself was checked by its encryption."
        if (files[GUIDE] == null) notes += "The Recovery Guide is missing (it holds instructions only)."
        return Opened(parsed, inner, m, notes, kdf, m != null && inner != null)
    }

    fun guideText(m: JSONObject): String {
        val word = if (m.has("key_id")) "Recovery Key" else "passphrase"
        val keyLine = if (m.has("key_id")) "Key ID of the Recovery Key that opens it: ${m.getString("key_id")} (printed next to your key)"
            else "It opens with the passphrase you chose (there is no Key ID for a passphrase)."
        val inc = m.optJSONArray("categories_included") ?: JSONArray(); val exc = m.optJSONArray("categories_excluded") ?: JSONArray()
        val v = m.optString("app_version")
        return buildString {
            fun l(s: String = "") { append(s).append("\r\n") }
            l("ABHIFY.AI PERSONAL RECOVERY KIT - RECOVERY GUIDE"); l("=================================================="); l()
            l("This file holds instructions only. It contains no key, no passphrase, no password,"); l("no API key, no token and none of your personal content. It is safe to read."); l()
            l("1. WHAT THIS FOLDER IS"); l("----------------------")
            l("This folder is a complete, encrypted backup of Abhify.AI from one Android phone."); l("To restore it you need three things:")
            l("  1. this folder (keep all four files together);"); l("  2. your $word, which you keep somewhere else (paper, a password manager);")
            l("  3. Abhify.AI for Android, version $v or newer."); l()
            l("2. BACKUP DETAILS"); l("-----------------")
            l("App version:            $v"); l("Platform:               Android"); l("Kit format version:     ${m.optInt("kit_version")}  (data version ${m.optInt("data_schema")})")
            l("Created:                ${m.optString("created")}"); l("Backup ID:              ${m.optString("backup_id")}"); l(keyLine); l()
            l("Included:"); for (i in 0 until inc.length()) l("  - ${inc.optString(i)}"); l()
            l("Not included (and why):"); for (i in 0 until exc.length()) exc.optJSONObject(i)?.let { l("  - ${it.optString("name")}: ${it.optString("why")}") }; l()
            l("3. HOW IT IS PROTECTED"); l("----------------------")
            l("$ABK is encrypted with AES-256-GCM. The key that locks it is made from your $word")
            l("(PBKDF2-HMAC-SHA256, ${m.optInt("kdf_rounds")} rounds) and is never stored anywhere: not in this folder,")
            l("not in the app, not online. Any change to the file is detected. Without your $word nobody can"); l("open it - including you."); l()
            l("4. HOW TO RESTORE"); l("-----------------")
            l("  1. Install Abhify.AI for Android (version $v or newer) and open it.")
            l("  2. Open More > Settings & Privacy > Personal Recovery Kit > Restore.")
            l("  3. Choose this folder. Type your $word. The app checks it and shows what the kit holds."); l("     Nothing changes yet.")
            l("  4. Choose whether to keep this phone's settings or use the kit's, then confirm. The app")
            l("     first saves a backup of this phone (locked with the same $word) where you choose.")
            l("  5. Items already on the phone are kept; only missing ones are added. This folder is never changed."); l()
            l("5. AFTER THE RESTORE"); l("--------------------")
            l("  - Enter your online AI provider keys again, if you used any."); l("  - Sign in again (Abhify account, Google Drive) if you used them.")
            l("  - Download your AI model and voices again if they are missing."); l("  - Pair your phone again with your computer, if you used that."); l()
            l("6. COMPATIBILITY"); l("----------------")
            l("  - Android only. A Windows or Web kit restores only there."); l("  - Abhify.AI $v or newer. An older version can't open a newer kit."); l()
            l("7. WARNINGS"); l("-----------")
            l("  - If you lose your $word, this backup can never be opened. There is no reset,"); l("    no back door and no online recovery.")
            l("  - Keep your $word and this folder apart. Anyone who has both can read your data.")
            l("  - Never send your $word to anyone, including anyone who says they are \"support\"."); l()
            l("8. TROUBLESHOOTING"); l("------------------")
            l("  - \"The key is wrong\": check each group of the key. The app catches most typos itself.")
            l("    \"Belongs to a different kit\" means the Key ID doesn't match: find the key printed with"); l("    the Key ID shown above.")
            l("  - \"Changed or damaged\": a file is not the one the app wrote. Use another copy of the kit.")
            l("  - To check a file by hand on a PC, compare its SHA-256 with $MANIFEST:")
            l("      Windows PowerShell:  Get-FileHash \"$ABK\" -Algorithm SHA256"); l("      Windows Command:     certutil -hashfile \"$ABK\" SHA256")
            l("  - $REPORT records the checks made on this kit.")
        }
    }

    fun reportText(m: JSONObject, checked: Opened, what: String): String = buildString {
        fun l(s: String = "") { append(s).append("\r\n") }
        l("ABHIFY.AI PERSONAL RECOVERY KIT - INTEGRITY REPORT"); l("===================================================")
        l("$what on ${OffsetDateTime.now().truncatedTo(ChronoUnit.SECONDS)} by Abhify.AI ${m.optString("app_version")} (Android)."); l("Backup ID: ${m.optString("backup_id")}"); l()
        l("Files:"); val f = m.optJSONArray("files") ?: JSONArray()
        for (i in 0 until f.length()) f.optJSONObject(i)?.let { l("  ${it.optString("name")}: ${it.optLong("bytes")} bytes, SHA-256 ${it.optString("sha256")}") }; l()
        l("Checks made after the kit was written and opened again:"); l("  The encrypted backup opened and its authentication tag matched: yes")
        l("  Every table matched its checksum: ${if (checked.parsed.intact) "yes" else "NO"}")
        l("  The manifest matches the copy sealed inside the backup: ${if (checked.manifestMatch) "yes" else "not available"}"); l()
        l("This report holds no key, passphrase or personal content.")
    }

    /** R4: two different groups from 1-8 (never group 9, which is mostly the typo check), as 0-based indexes, in order. */
    fun groupsToAsk(rnd: SecureRandom = SecureRandom()): Pair<Int, Int> {
        val i = rnd.nextInt(8); var j = rnd.nextInt(7); if (j >= i) j++
        return minOf(i, j) to maxOf(i, j)
    }
}
