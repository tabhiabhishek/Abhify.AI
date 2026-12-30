package ai.abhify.android.ui

import ai.abhify.android.backup.AndroidRows
import ai.abhify.android.backup.Backup
import ai.abhify.android.backup.BackupIo
import ai.abhify.android.backup.RecoveryKit
import ai.abhify.android.backup.RecoveryKitIo
import ai.abhify.android.backup.Storage
import ai.abhify.android.chat.unindexedDocs
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.net.Uri
import android.os.PersistableBundle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.OffsetDateTime

/**
 * 10.4.0-dev.3 (owner-approved): Settings & Privacy > Personal Recovery Kit. The key is shown once, typed back (two
 * groups), never stored and never logged; it is forgotten when the kit is made or this screen closes. Nothing here goes
 * online. Restore: the existing additive restore in one transaction, after an encrypted safety backup of this phone (same
 * key) saved where the user chooses; this phone's settings are kept unless the user chooses the kit's.
 */
class RecoveryKitState(private val vm: AppViewModel) {
    private val g = vm.g
    private val scope get() = vm.viewModelScope
    val flow = mutableStateOf<String?>(null)          // create | restore | info | verify | guide
    val step = mutableStateOf("home")
    val kind = mutableStateOf("new-key")
    val key = mutableStateOf<String?>(null)          // the displayed key, only while it is being shown and confirmed
    val keyId = mutableStateOf<String?>(null)
    val ask = mutableStateOf(0 to 1)
    val secret = mutableStateOf<String?>(null)       // what the user typed, until the kit is made or opened
    val busy = mutableStateOf<String?>(null)
    val error = mutableStateOf<String?>(null)
    val done = mutableStateOf<String?>(null)
    val files = mutableStateOf<Map<String, ByteArray?>?>(null)
    val check = mutableStateOf<RecoveryKit.Check?>(null)
    val opened = mutableStateOf<RecoveryKit.Opened?>(null)
    val plan = mutableStateOf<List<BackupIo.Plan>>(emptyList())
    val useKitSettings = mutableStateOf(false)
    val safety = mutableStateOf<ByteArray?>(null)
    val guide = mutableStateOf<String?>(null)
    val verified = mutableStateOf<String?>(null)

    fun rememberedKeyId(): String? = g.prefs.getString(RecoveryKit.PREF_KEY_ID, null)
    fun last(): JSONObject? = g.prefs.getString(RecoveryKit.PREF_LAST, null)?.let { runCatching { JSONObject(it) }.getOrNull() }

    fun reset() {
        flow.value = null; step.value = "home"; kind.value = "new-key"; key.value = null; keyId.value = null; secret.value = null
        busy.value = null; error.value = null; done.value = null; files.value = null; check.value = null; opened.value = null
        plan.value = emptyList(); useKitSettings.value = false; safety.value = null; guide.value = null; verified.value = null
    }
    fun start(f: String) { reset(); flow.value = f; step.value = if (f == "create") "secret" else "pick" }

    fun chooseKind() {
        error.value = null
        when (kind.value) {
            "new-key" -> { val (k, id) = RecoveryKit.newKey(); key.value = k; keyId.value = id; step.value = "show" }
            "recovery-key" -> step.value = "existing"
            else -> step.value = "pass"
        }
    }
    fun wroteItDown() { ask.value = RecoveryKit.groupsToAsk(); step.value = "confirm" }
    fun confirmGroups(a: String, b: String) {
        val gs = key.value?.split("-") ?: return
        if (a.trim().uppercase() != gs[ask.value.first] || b.trim().uppercase() != gs[ask.value.second]) { error.value = "Those groups don't match the key. Look again, or show the key again."; return }
        error.value = null; secret.value = key.value; step.value = "where"
    }
    fun useSecret(kindNow: String, value: String, again: String? = null) {
        error.value = null
        if (again != null && again != value) { error.value = "The two passphrases don't match."; return }
        try { RecoveryKit.secretFrom(kindNow, value) } catch (e: RecoveryKit.KitException) { error.value = e.message; return }
        kind.value = kindNow; secret.value = value; step.value = "where"
    }

    /** Builds the kit (all categories), writes it into a new folder inside [tree], reads it back. */
    fun create(ctx: Context, tree: Uri) = scope.launch {
        val s = secret.value ?: return@launch
        val k = if (kind.value == "passphrase") "passphrase" else "recovery-key"
        busy.value = "Making and checking your kit…"; error.value = null
        try {
            val id = RecoveryKit.secretFrom(k, s).keyId
            val known = rememberedKeyId()
            if (id != null && known != null && id != known && kind.value != "new-key")
                throw RecoveryKit.KitException("This Recovery Key (Key ID $id) isn't the one of your last kit (Key ID $known). Choose \"Create a new Recovery Key\" to use a new one; older kits still need their own key.", "key-change")
            val (name, kit) = withContext(Dispatchers.IO) {
                val cats = Backup.CATEGORIES.keys.toList()
                val tables = ai.abhify.android.backup.backupTables(g, cats, g.prefs.all.filterKeys { it in Backup.SETTINGS_WHITELIST })
                val rt = Runtime.getRuntime()                                  // 10.5.0 (P3): refuse large data plainly, before any kit work
                RecoveryKit.memoryProblem(RecoveryKit.estimateBytes(tables), rt.maxMemory() - (rt.totalMemory() - rt.freeMemory()))
                    ?.let { throw RecoveryKit.KitException(it, "too-large") }
                val kit = RecoveryKit.build(tables, cats, ai.abhify.android.BuildConfig.VERSION_NAME, k, s)
                RecoveryKitIo.write(ctx, tree, kit) to kit
            }
            val bytes = kit.files.values.sumOf { it.size.toLong() }
            g.prefs.edit().apply {
                if (kit.keyId != null) putString(RecoveryKit.PREF_KEY_ID, kit.keyId)            // the Key ID only, never the key
                putString(RecoveryKit.PREF_LAST, JSONObject().put("created", kit.manifest.optString("created")).put("folder", name).put("bytes", bytes)
                    .put("backup_id", kit.manifest.optString("backup_id")).put("secret", kit.manifest.optString("secret"))
                    .put("verified_at", OffsetDateTime.now().toString()).toString())
            }.apply()
            key.value = null; secret.value = null
            done.value = "Your Personal Recovery Kit is ready: folder $name (${Storage.human(bytes)})" + (kit.keyId?.let { ", Key ID $it" } ?: "") +
                ". It was read back and opened again before this message. Keep the kit and your ${if (k == "passphrase") "passphrase" else "Recovery Key"} in different places."
            step.value = "done"
        } catch (e: RecoveryKit.KitException) { error.value = e.message; if (e.code == "key-change") { kind.value = "new-key"; step.value = "secret" } }
        catch (e: Exception) { error.value = "The kit wasn't made: ${e.message}. Nothing was left behind." }
        finally { busy.value = null }
    }

    /** The kit folder the user picked: its files are read and checked without the key. */
    fun picked(ctx: Context, tree: Uri) = scope.launch {
        error.value = null; busy.value = "Reading the kit…"
        try {
            val f = withContext(Dispatchers.IO) { RecoveryKitIo.read(ctx, tree) }
            val c = RecoveryKit.checkFiles(f)
            files.value = f; check.value = c
            when (flow.value) {
                "info" -> step.value = "info"
                "verify" -> { verified.value = if (c.ok) "The kit's files are complete and unchanged. Enter the key to check that it opens." else "A file in the kit was changed, damaged or is missing. Don't rely on this kit."; step.value = "verify" }
                "guide" -> { val m = c.manifest ?: throw RecoveryKit.KitException("The kit's manifest is missing, so its guide can't be made again.", "missing"); guide.value = RecoveryKit.guideText(m); step.value = "guide" }
                else -> step.value = "unlock"
            }
        } catch (e: RecoveryKit.KitException) { error.value = e.message } catch (e: Exception) { error.value = "That folder can't be read: ${e.message}" }
        finally { busy.value = null }
    }

    fun unlock(typed: String) = scope.launch {
        val f = files.value ?: return@launch
        error.value = null; busy.value = "Opening the kit…"
        try {
            val o = withContext(Dispatchers.Default) { RecoveryKit.open(f, typed) }
            if (flow.value == "verify") { verified.value = "The kit is complete and opens with your key." + if (o.manifestMatch) " The manifest matches the sealed copy." else ""; return@launch }
            opened.value = o
            plan.value = withContext(Dispatchers.IO) { BackupIo.preview(AndroidRows(g.db.readableDatabase), o.parsed) }
            step.value = "preview"
        } catch (e: RecoveryKit.KitException) { error.value = e.message } finally { busy.value = null }
    }

    /** The encrypted safety backup of this phone, made with the same key as the kit (written where the user chooses). */
    suspend fun safetyBytes(): ByteArray = withContext(Dispatchers.IO) {
        val o = opened.value ?: error("no kit")
        val cats = Backup.CATEGORIES.keys.toList()
        val tables = ai.abhify.android.backup.backupTables(g, cats, g.prefs.all.filterKeys { it in Backup.SETTINGS_WHITELIST })
        Backup.encrypt(Backup.encode(tables, cats, ai.abhify.android.BuildConfig.VERSION_NAME), o.kdf)
    }

    /** After the safety backup was saved and read back ([written]): the additive restore, in one transaction. */
    fun restore(written: ByteArray?, made: ByteArray) = scope.launch {
        val o = opened.value ?: return@launch
        val problem = Backup.check(written, made, o.kdf)
        if (problem != null) { error.value = "The safety backup didn't check out ($problem), so nothing was restored."; return@launch }
        busy.value = "Restoring…"; error.value = null
        try {
            val p = o.parsed
            val tables = p.tables.keys.toSet()
            val r = withContext(Dispatchers.IO) { BackupIo.restore(AndroidRows(g.db.writableDatabase), p, tables) }
            val files = withContext(Dispatchers.IO) { ai.abhify.android.backup.restoreAppFiles(g, p) }
            if (useKitSettings.value) vm.backup.applyRestoredSettings(r.settings)
            p.kitManifest?.optString("key_id")?.takeIf { it.isNotBlank() }?.let {          // the sealed manifest: this kit's Key ID
                g.prefs.edit().putString(RecoveryKit.PREF_KEY_ID, it).apply()                // survives its own restore (never the key)
            }
            val integrity = withContext(Dispatchers.IO) { g.db.readableDatabase.rawQuery("PRAGMA integrity_check", null).use { c -> if (c.moveToFirst()) c.getString(0) else "?" } }
            val expected = plan.value.associate { it.table to it.total }
            val mismatch = r.inserted.keys.filter { t -> (r.inserted[t] ?: 0) + (r.skipped[t] ?: 0) != (expected[t] ?: 0) }
            done.value = "Restored: " + r.inserted.filterValues { it > 0 }.entries.joinToString { "${it.value} ${it.key}" }.ifEmpty { "nothing new" } +
                ". Already on this phone (kept): ${r.skipped.values.sum()}." + (files?.let { " $it." } ?: "") +
                (if (useKitSettings.value) " The kit's settings were applied." else " This phone's settings were kept.") +
                " Database check: $integrity." + (if (mismatch.isNotEmpty()) " Some items couldn't be added (${mismatch.joinToString()}): they need items that aren't in the kit." else "") +
                " Your kit wasn't changed. Restart the app to load everything."
            opened.value = null; secret.value = null; step.value = "done"; g.localChanged()
            withContext(Dispatchers.IO) { g.db.unindexedDocs().forEach { runCatching { ai.abhify.android.docs.RagIndex.index(g.db, it) } } }
            vm.memory.load(); vm.loadHistory()
        } catch (e: Exception) { error.value = "The restore stopped and nothing was changed: ${e.message}" }
        finally { busy.value = null }
    }
}

private fun copySensitive(ctx: Context, text: String) {
    val clip = ClipData.newPlainText("Recovery Key", text)
    clip.description.extras = PersistableBundle().apply { putBoolean("android.content.extra.IS_SENSITIVE", true) }   // Android 13+: hidden in the clipboard preview
    ctx.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(clip)
}

private var printView: android.webkit.WebView? = null
/** Prints [text] with the system print dialog (a page with only this text). No permission. */
private fun printText(ctx: Context, title: String, text: String) {
    val wv = android.webkit.WebView(ctx); printView = wv
    wv.webViewClient = object : android.webkit.WebViewClient() {
        override fun onPageFinished(view: android.webkit.WebView, url: String?) {
            ctx.getSystemService(android.print.PrintManager::class.java)?.print(title, view.createPrintDocumentAdapter(title), null)
        }
    }
    val esc = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    wv.loadDataWithBaseURL(null, "<pre style='font:16pt monospace;white-space:pre-wrap'>$esc</pre>", "text/html", "utf-8", null)
}

@Composable private fun Note(t: String) = Text(t, style = MaterialTheme.typography.bodyMedium, color = LocalExtra.current.muted)

@Composable
fun RecoveryKitScreen(vm: AppViewModel) {
    val s = vm.recoveryKit
    val ctx = LocalContext.current; val scope = rememberCoroutineScope()
    DisposableEffect(Unit) { onDispose { s.reset() } }                    // the key is forgotten when the screen closes
    val treeForCreate = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri -> if (uri != null) s.create(ctx, uri) }
    val treeForKit = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri -> if (uri != null) s.picked(ctx, uri) }
    var safetyMade by remember { mutableStateOf<ByteArray?>(null) }
    val safetySaver = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { uri ->
        val made = safetyMade; safetyMade = null
        if (uri != null && made != null) scope.launch {
            val written = runCatching { withContext(Dispatchers.IO) {
                ctx.contentResolver.openOutputStream(uri, "wt")?.use { it.write(made) }; ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() } } }.getOrNull()
            s.restore(written, made)
        } else if (uri == null) s.error.value = "No place was chosen for the safety backup, so nothing was restored."
    }
    val guideSaver = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) { uri ->
        val t = s.guide.value
        if (uri != null && t != null) scope.launch { runCatching { withContext(Dispatchers.IO) { ctx.contentResolver.openOutputStream(uri, "wt")?.use { it.write(t.toByteArray()) } } }
            .onSuccess { vm.studio.message.value = "Recovery Guide saved." }.onFailure { s.error.value = "Couldn't save: ${it.message}" } }
    }

    Screen(vm, "Personal Recovery Kit") {
        s.error.value?.let { Glass { Text("⚠ $it", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.semantics { contentDescription = "Problem: $it" }) } }
        s.busy.value?.let { Glass { Row(verticalAlignment = Alignment.CenterVertically) { CircularProgressIndicator(Modifier.size(24.dp)); Spacer(Modifier.width(12.dp)); Text(it) } } }
        when (s.step.value) {
            "home" -> Home(s)
            "secret" -> Glass {
                Text("What unlocks the kit?", style = MaterialTheme.typography.titleMedium)
                val has = s.rememberedKeyId() != null
                Choice(s, "new-key", "Create a new Recovery Key (recommended)", "36 letters and digits made by this app: the strongest choice.")
                if (has) Choice(s, "recovery-key", "Use my existing Recovery Key", "The key of your last kit (Key ID ${s.rememberedKeyId()}). You type it in.")
                Choice(s, "passphrase", "Use my own passphrase", "At least 12 characters. Easier to remember, but weaker than a Recovery Key.")
                if (has && s.kind.value == "new-key") Note("⚠ Your older kits still need their own key. Keep that key too.")
                Text("If you lose it, the kit can never be opened. There is no reset and no online recovery.", fontWeight = FontWeight.SemiBold)
                Button(s::chooseKind) { Text("Next") }
            }
            "show" -> Glass {
                val k = s.key.value ?: ""
                Text("Your new Recovery Key", style = MaterialTheme.typography.titleMedium)
                Note("Write it down, print it, or save it in a password manager. Keep it apart from the kit. Abhify.AI can't show it again.")
                Text(k.replace("-", "  "), fontFamily = FontFamily.Monospace, fontSize = 20.sp, letterSpacing = 1.sp,
                    modifier = Modifier.semantics { contentDescription = "Recovery Key, 9 groups: " + k.split("-").joinToString(", ") })
                Note("Key ID: ${s.keyId.value} (printed with the key; it matches the kit).")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton({ copySensitive(ctx, k); vm.studio.message.value = "Copied. Paste it into your password manager, then copy something else." },
                        Modifier.semantics { contentDescription = "Copy the Recovery Key" }) { Text("Copy") }
                    OutlinedButton({ printText(ctx, "Abhify.AI Recovery Key", "Abhify.AI Recovery Key\n\n$k\n\nKey ID: ${s.keyId.value}\n\nThis key unlocks your Abhify.AI Personal Recovery Kit with the same Key ID.\nKeep it apart from the kit. Anyone with both can read your data.\nIf you lose it, the kit can never be opened.") },
                        Modifier.semantics { contentDescription = "Print the Recovery Key" }) { Text("Print") }
                }
                var wrote by remember { mutableStateOf(false) }
                Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(wrote, { wrote = it }); Text("I have written down or saved my Recovery Key") }
                Button(s::wroteItDown, enabled = wrote) { Text("Next") }
            }
            "confirm" -> Glass {
                Text("Type two groups back", style = MaterialTheme.typography.titleMedium); Note("This checks that you have the key. Look at what you wrote down.")
                var a by remember { mutableStateOf("") }; var b by remember { mutableStateOf("") }
                KeyField("Group ${s.ask.value.first + 1}", a) { a = it.take(4) }; KeyField("Group ${s.ask.value.second + 1}", b) { b = it.take(4) }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton({ s.step.value = "show" }) { Text("Show the key again") }
                    Button({ s.confirmGroups(a, b) }) { Text("Next") }
                }
            }
            "existing" -> Glass {
                Text("Your existing Recovery Key", style = MaterialTheme.typography.titleMedium); Note("Type the key of your last kit (Key ID ${s.rememberedKeyId() ?: ""}).")
                var t by remember { mutableStateOf("") }
                KeyField("Recovery Key", t) { t = it }
                Button({ s.useSecret("recovery-key", t); t = "" }) { Text("Next") }
            }
            "pass" -> Glass {
                Text("Your own passphrase", style = MaterialTheme.typography.titleMedium); Note("At least 12 characters. A few unrelated words are easier to remember and harder to guess.")
                var p1 by remember { mutableStateOf("") }; var p2 by remember { mutableStateOf("") }
                PassField("Passphrase", p1) { p1 = it }; PassField("Type it again", p2) { p2 = it }
                Note(if (p1.length < 12) "${12 - p1.length} more characters needed." else if (p1.length >= 20 || p1.trim().split(Regex("\\s+")).size >= 4) "Good length." else "OK. Longer is stronger.")
                Button({ s.useSecret("passphrase", p1, p2); p1 = ""; p2 = "" }) { Text("Next") }
            }
            "where" -> Glass {
                Text("Where should the kit go?", style = MaterialTheme.typography.titleMedium)
                Note("Choose a folder on a USB drive, an SD card or another place you control. The app makes a new folder there and never changes anything else. No permission is needed.")
                Button({ treeForCreate.launch(null) }, enabled = s.busy.value == null) { Text("Choose a folder and make the kit") }
            }
            "pick" -> Glass {
                Text("Choose the kit", style = MaterialTheme.typography.titleMedium)
                Note("Choose the kit folder (it starts with ${RecoveryKit.FOLDER_PREFIX}).")
                Button({ treeForKit.launch(null) }, enabled = s.busy.value == null) { Text("Choose the kit folder") }
            }
            "info" -> Glass { InfoLines(s.check.value?.manifest); Note("Read from the kit's plain files. No key was needed and nothing was opened."); Button({ vm.back() }) { Text("Done") } }
            "verify" -> Glass {
                InfoLines(s.check.value?.manifest)
                s.check.value?.files?.forEach { Text("${if (it.status == "ok") "✓" else "⚠"} ${it.name}: ${it.status}") }
                s.verified.value?.let { Text(it, fontWeight = FontWeight.SemiBold) }
                if (s.check.value?.ok == true && s.verified.value?.startsWith("The kit is complete") != true) {
                    var t by remember { mutableStateOf("") }
                    SecretField(s, t) { t = it }
                    Button({ s.unlock(t); t = "" }, enabled = s.busy.value == null) { Text("Check with the key") }
                }
            }
            "guide" -> Glass {
                Text("Recovery Guide", style = MaterialTheme.typography.titleMedium); Note("Instructions only: it contains no key, no passphrase and none of your personal content.")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button({ guideSaver.launch(RecoveryKit.GUIDE) }) { Text("Save the guide") }
                    OutlinedButton({ printText(ctx, "Abhify.AI Recovery Guide", s.guide.value ?: "") }) { Text("Print the guide") }
                }
            }
            "unlock" -> Glass {
                Text("Unlock the kit", style = MaterialTheme.typography.titleMedium); InfoLines(s.check.value?.manifest)
                Note("Type the key. It is checked for typos here first; nothing changes until you confirm.")
                var t by remember { mutableStateOf("") }
                SecretField(s, t) { t = it }
                Button({ s.unlock(t); t = "" }, enabled = s.busy.value == null) { Text("Open the kit") }
            }
            "preview" -> Glass {
                val o = s.opened.value
                Text("What the kit holds", style = MaterialTheme.typography.titleMedium)
                o?.let { Note("Made ${it.inner?.optString("created") ?: when_(it.parsed.createdAt)} by Abhify.AI ${it.parsed.appVersion}. ✓ Every table checked" + if (it.manifestMatch) "; the manifest matches the sealed copy." else ".") }
                s.plan.value.filter { it.total > 0 }.forEach { p -> Text("${p.table}: ${p.new} new, ${p.existing} already here (kept)", style = MaterialTheme.typography.bodyMedium) }
                o?.notes?.forEach { Note("ℹ $it") }
                Note("Items already on this phone are kept; only missing ones are added. Nothing is replaced. Not restored: online provider keys, sign-ins, online-sharing permissions, AI models.")
                Text("Settings", fontWeight = FontWeight.SemiBold)
                ChoiceRow(!s.useKitSettings.value, { s.useKitSettings.value = false }) { Text("Keep this phone's settings") }
                ChoiceRow(s.useKitSettings.value, { s.useKitSettings.value = true }) { Text("Use the kit's settings") }
                Note("First a safety backup of this phone is saved where you choose, locked with the same key. Without it nothing is restored.")
                var ok by remember { mutableStateOf(false) }
                Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(ok, { ok = it }); Text("I understand. Save the safety backup, then restore.") }
                Button({ scope.launch {
                    runCatching { s.safetyBytes() }.onSuccess { safetyMade = it; safetySaver.launch("AbhifyAI_Safety_Backup_before_restore_${OffsetDateTime.now().toLocalDate()}.abk") }
                        .onFailure { s.error.value = "The safety backup couldn't be made, so nothing was restored: ${it.message}" }
                } }, enabled = ok && s.busy.value == null) { Text("Save safety backup and restore") }
            }
            "done" -> Glass { Text(s.done.value ?: "", style = MaterialTheme.typography.bodyLarge); Button({ s.reset() }) { Text("Done") } }
        }
    }
}

@Composable private fun Home(s: RecoveryKitState) {
    Glass {
        Text("A folder you keep on a USB drive, SD card or another place you choose. It brings your data back on a new phone or after reinstalling, with only your Recovery Key. Nothing goes online.",
            style = MaterialTheme.typography.bodyMedium)
        val l = s.last()
        Note(if (l == null) "No Personal Recovery Kit made on this phone yet." else "Last kit: ${l.optString("created")} · ${l.optString("folder")} · ${Storage.human(l.optLong("bytes"))}" +
            (s.rememberedKeyId()?.takeIf { l.optString("secret") == "recovery-key" }?.let { " · Key ID $it" } ?: "") + "\nVerified ${l.optString("verified_at").take(16).replace('T', ' ')}")
    }
    Glass {
        Text("Three different things", style = MaterialTheme.typography.titleSmall)
        Note("• The backup file (.abk): your data, locked. Useless without the key.")
        Note("• Your Recovery Key: the only way to unlock it. Write it down, print it or save it in a password manager. Keep it apart from the backup. Abhify.AI can't show it again or recover it.")
        Note("• The Recovery Guide (.txt): instructions. Safe to read; it contains no secrets.")
    }
    Button({ s.start("create") }, Modifier.fillMaxWidth()) { Text("Create Personal Backup") }
    OutlinedButton({ s.start("restore") }, Modifier.fillMaxWidth()) { Text("Restore Personal Backup") }
    OutlinedButton({ s.start("info") }, Modifier.fillMaxWidth()) { Text("View Backup Information") }
    OutlinedButton({ s.start("verify") }, Modifier.fillMaxWidth()) { Text("Verify Backup Integrity") }
    OutlinedButton({ s.start("guide") }, Modifier.fillMaxWidth()) { Text("Export Recovery Guide") }
}

@Composable private fun Choice(s: RecoveryKitState, v: String, title: String, hint: String) =
    ChoiceRow(s.kind.value == v, { s.kind.value = v }, top = true) {
        Column(Modifier.padding(top = 12.dp)) { Text(title, fontWeight = FontWeight.SemiBold); Note(hint) }
    }

/** 10.4.0: the whole row (text included) selects the choice, not only the round button; TalkBack reads it as one radio button. */
@Composable private fun ChoiceRow(selected: Boolean, onPick: () -> Unit, top: Boolean = false, content: @Composable () -> Unit) {
    Row(verticalAlignment = if (top) Alignment.Top else Alignment.CenterVertically,
        modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).selectable(selected, role = Role.RadioButton, onClick = onPick)) {
        RadioButton(selected, onClick = null, modifier = Modifier.padding(12.dp))   // 24 dp + 2x12 = the old 48 dp size, so the text lines up as before
        content()
    }
}

@Composable private fun KeyField(label: String, value: String, onChange: (String) -> Unit) = OutlinedTextField(value, onChange, label = { Text(label) }, singleLine = true,
    textStyle = LocalTextStyle.current.copy(fontFamily = FontFamily.Monospace), modifier = Modifier.fillMaxWidth(),
    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, autoCorrectEnabled = false, keyboardType = KeyboardType.Password))

@Composable private fun PassField(label: String, value: String, onChange: (String) -> Unit) = OutlinedTextField(value, onChange, label = { Text(label) }, singleLine = true,
    visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, autoCorrectEnabled = false))

@Composable private fun SecretField(s: RecoveryKitState, value: String, onChange: (String) -> Unit) =
    if (s.check.value?.manifest?.optString("secret") == "passphrase") PassField("Passphrase", value, onChange) else KeyField("Recovery Key", value, onChange)

@Composable private fun InfoLines(m: JSONObject?) {
    if (m == null) { Note("⚠ The manifest is missing from this folder."); return }
    Text("Made: ${m.optString("created")} · Abhify.AI ${m.optString("app_version")} (${m.optString("platform")})", style = MaterialTheme.typography.bodyMedium)
    Text("Backup ID: ${m.optString("backup_id")}", style = MaterialTheme.typography.bodyMedium)
    Text(if (m.optString("secret") == "passphrase") "Opens with: your own passphrase" else "Opens with: the Recovery Key with Key ID ${m.optString("key_id")}", style = MaterialTheme.typography.bodyMedium)
    val inc = m.optJSONArray("categories_included"); if (inc != null) Note("Included: " + (0 until inc.length()).joinToString { inc.optString(it) })
    val exc = m.optJSONArray("categories_excluded"); if (exc != null) Note("Not included: " + (0 until exc.length()).joinToString { exc.optJSONObject(it)?.optString("name") ?: "" })
}
