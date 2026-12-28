package ai.abhify.android.ui

import ai.abhify.android.chat.LibraryDoc
import ai.abhify.android.chat.addDoc
import ai.abhify.android.chat.allDocs
import ai.abhify.android.chat.deleteDoc
import ai.abhify.android.chat.docText
import ai.abhify.android.docs.DocText
import ai.abhify.android.docs.Documents
import ai.abhify.android.media.MediaCore
import ai.abhify.android.media.PhoneSupport
import ai.abhify.android.media.PhoneTranscriber
import ai.abhify.android.media.TranscriptDoc
import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 9.9 dev.3: Transcripts on the phone. Transcripts are Library documents of kind "Transcript" (text and times only, never
 * audio), kept only while "Keep transcripts you save" (media.transcripts.local) is on. Sources:
 * - a subtitle or transcript file (.srt, .vtt, .txt, .md);
 * - on phones that can (D8, revised; [PhoneSupport]): an audio file or a video's sound track, transcribed by the phone's
 *   own on-device recognizer. Otherwise the screen says why and offers the file import.
 * A result is shown first ("not saved yet") and kept only when you press Save.
 */
class TranscriptsState(private val vm: AppViewModel) {
    private val g get() = vm.g
    private val scope get() = vm.viewModelScope
    data class Open(val docId: Long?, val name: String, val transcript: MediaCore.Transcript, val language: String?, val duration: Double)

    val items = mutableStateListOf<LibraryDoc>()
    val open = mutableStateOf<Open?>(null)
    val busy = mutableStateOf<String?>(null)
    val progress = mutableStateOf(0f)
    val message = mutableStateOf<String?>(null)
    val from = mutableStateOf<Double?>(null)          // 9.9 dev.4: opened from search at this time
    private var job: Job? = null

    fun allowed() = g.consent.allows(TranscriptDoc.CELL)
    fun allow() { runCatching { g.consent.set(TranscriptDoc.CELL, true) }.onFailure { message.value = it.message } }

    var language: String
        get() = g.prefs.getString("transcribe_lang", "auto") ?: "auto"
        set(v) { g.prefs.edit().putString("transcribe_lang", v).apply() }

    fun support(): PhoneSupport.Decision {
        val onDevice = runCatching { PhoneTranscriber(g.context).onDeviceAvailable() }.getOrDefault(false)
        return PhoneSupport.decide(Build.VERSION.SDK_INT, onDevice, g.prefs.getString("transcribe_failed_build", null), Build.FINGERPRINT ?: "")
    }

    fun load() = scope.launch {
        val l = withContext(Dispatchers.IO) { g.db.allDocs().filter { it.kind == TranscriptDoc.KIND } }
        items.clear(); items.addAll(l)
    }

    fun show(d: LibraryDoc, at: Double? = null) = scope.launch {
        from.value = at
        val text = withContext(Dispatchers.IO) { g.db.docText(d.id) } ?: return@launch
        val t = TranscriptDoc.read(text)
        open.value = Open(d.id, d.name, t, null, TranscriptDoc.duration(t.segments))
    }

    private fun nameOf(uri: Uri): String = g.context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
        ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: "Transcript"

    /** 9.9 dev.4 (search, behind search.transcripts.local): matching lines of every saved transcript, with their times. */
    fun search(q: String, limit: Int = 6): List<Pair<LibraryDoc, MediaCore.Match>> {
        val out = ArrayList<Pair<LibraryDoc, MediaCore.Match>>()
        for (d in g.db.allDocs().filter { it.kind == TranscriptDoc.KIND }) {
            val t = TranscriptDoc.read(g.db.docText(d.id) ?: continue)
            for (h in MediaCore.search(t.segments, q, limit)) { out += d to (if (t.timed) h else h.copy(time = "")); if (out.size >= limit) return out }
        }
        return out
    }

    fun importFile(uri: Uri) = scope.launch {
        message.value = null; from.value = null
        try {
            val name = nameOf(uri)
            if (name.substringAfterLast('.', "").lowercase() !in TranscriptDoc.IMPORT_EXT) { message.value = "Choose a subtitle or transcript file: .srt, .vtt, .txt or .md."; return@launch }
            val bytes = withContext(Dispatchers.IO) { g.context.contentResolver.openInputStream(uri)?.use { it.readBytes() } } ?: throw IllegalStateException("the file couldn't be opened")
            if (bytes.size > TranscriptDoc.IMPORT_MAX_BYTES) { message.value = "The file is larger than 5 MB."; return@launch }
            val t = TranscriptDoc.read(Documents.text(bytes))
            if (t.segments.isEmpty()) { message.value = "No text was found in this file."; return@launch }
            open.value = Open(null, TranscriptDoc.name(name), t, null, TranscriptDoc.duration(t.segments))
        } catch (e: Exception) { message.value = "Couldn't read the file: ${e.message}" }
    }

    fun transcribe(uri: Uri) {
        if (Build.VERSION.SDK_INT < 33) return
        job?.cancel(); message.value = null
        job = scope.launch {
            val name = runCatching { nameOf(uri) }.getOrDefault("Recording")
            busy.value = "Reading the audio…"; progress.value = 0f
            try {
                val tag = PhoneSupport.languageTag(language, java.util.Locale.getDefault().toLanguageTag())
                val r = PhoneTranscriber(g.context).transcribe(uri, tag) { p ->
                    busy.value = if (p.total > 0) "${p.step} ${p.done} of ${p.total}${if (p.step.startsWith("Reading")) " s" else " parts"}" else p.step
                    progress.value = if (p.total > 0) p.done.toFloat() / p.total else 0f
                }
                if (r.segments.isEmpty()) message.value = "No speech was recognised in this file."
                else open.value = Open(null, TranscriptDoc.name(name), MediaCore.Transcript("phone", true, r.segments), tag, r.duration)
            } catch (e: PhoneTranscriber.Unsupported) {
                if (e.permanent) g.prefs.edit().putString("transcribe_failed_build", Build.FINGERPRINT ?: "").apply()
                message.value = e.message
            } catch (e: CancellationException) { message.value = "Stopped. Nothing was kept."; throw e }
            catch (e: Exception) { message.value = "Couldn't transcribe this file: ${e.message}" }
            finally { busy.value = null }
        }
    }

    fun stop() { job?.cancel() }

    fun save() = scope.launch {
        val o = open.value ?: return@launch
        if (!allowed()) { message.value = "Keeping transcripts is off. Allow it above (or in the Privacy Center → Audio and video)."; return@launch }
        val text = TranscriptDoc.markdown(o.name, o.transcript.segments, o.transcript.timed, o.language, o.duration)
        val id = withContext(Dispatchers.IO) {
            val id = g.db.addDoc(o.name, TranscriptDoc.KIND, text.toByteArray().size.toLong(), text, false)
            runCatching { ai.abhify.android.docs.RagIndex.index(g.db, id) }                       // "Ask your documents" can quote it with times
            id
        }
        open.value = o.copy(docId = id); message.value = "Saved to Transcripts and your Library."; load()
    }

    fun delete(o: Open) = scope.launch {
        val id = o.docId ?: return@launch
        withContext(Dispatchers.IO) { g.db.deleteDoc(id) }
        open.value = null; message.value = "Deleted."; load()
    }

    fun ask(o: Open) {
        vm.attachment.value = DocText(o.name, TranscriptDoc.KIND, TranscriptDoc.markdown(o.name, o.transcript.segments, o.transcript.timed, o.language, o.duration).take(Documents.MAX_CHARS), false)
        vm.tab.value = AppViewModel.Tab.CHAT; vm.home()
    }

    /** Writes the export to the app's cache (shared through FileProvider) and opens the share sheet. */
    fun share(o: Open, fmt: String) = scope.launch {
        try {
            val (ext, type, body) = when (fmt) {
                "srt" -> Triple("srt", "application/x-subrip", MediaCore.toSrt(o.transcript.segments))
                "vtt" -> Triple("vtt", "text/vtt", MediaCore.toVtt(o.transcript.segments))
                else -> Triple("md", "text/markdown", TranscriptDoc.markdown(o.name, o.transcript.segments, o.transcript.timed, o.language, o.duration))
            }
            val f = withContext(Dispatchers.IO) {
                val dir = File(g.context.cacheDir, "exports").apply { mkdirs(); listFiles()?.forEach { it.delete() } }    // only our own previous exports
                File(dir, "${TranscriptDoc.fileBase(o.name)}.$ext").apply { writeText(body) }
            }
            val uri = FileProvider.getUriForFile(g.context, g.context.packageName + ".files", f)
            g.context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType(type).putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), "Share transcript").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (e: Exception) { message.value = "Couldn't prepare the file: ${e.message}" }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TranscriptsScreen(vm: AppViewModel) {
    val s = vm.transcripts
    val ctx = LocalContext.current
    var allowed by remember { mutableStateOf(s.allowed()) }
    val support = remember { s.support() }
    var lang by remember { mutableStateOf(s.language) }
    var query by remember { mutableStateOf("") }
    var pending by remember { mutableStateOf<Uri?>(null) }
    LaunchedEffect(Unit) { s.load() }
    val busy = s.busy.value
    val view = LocalView.current
    DisposableEffect(busy != null) { view.keepScreenOn = busy != null; onDispose { view.keepScreenOn = false } }   // a long job only runs while this screen is open
    val importer = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) s.importFile(uri) }
    val mic = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        val u = pending; pending = null
        if (ok && u != null) s.transcribe(u) else if (!ok) s.message.value = "The phone's speech recognizer needs the microphone permission; nothing is recorded."
    }
    val media = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) s.transcribe(uri)
        else { pending = uri; mic.launch(Manifest.permission.RECORD_AUDIO) }
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        ScreenTitle("Transcripts", { if (s.open.value != null) s.open.value = null else vm.back() })
        PageBody {
            val o = s.open.value
            if (!allowed) SettingsGroup("Keep transcripts?") {
                Text("Transcripts you save stay on this phone (in Transcripts and your Library) as text and times, never audio, until you delete them. You can change this in the Privacy Center (Audio and video).", style = MaterialTheme.typography.bodySmall)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) { Button({ s.allow(); allowed = s.allowed() }) { Text("Allow") } }
            }
            s.message.value?.let { InfoNote(it) }
            if (o == null) {
                Text("Add a subtitle or transcript file (.srt, .vtt, .txt or .md), or transcribe a recording on this phone when it can.", style = MaterialTheme.typography.bodySmall)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Button({ importer.launch(arrayOf("text/*", "application/x-subrip", "application/octet-stream")) }, enabled = busy == null) { Text("Add a subtitle or transcript file…") }
                    if (support.ok) OutlinedButton({ media.launch(arrayOf("audio/*", "video/*")) }, enabled = busy == null) { Text("Transcribe a recording or video…") }
                }
                if (support.ok) {
                    Text("Language spoken", style = MaterialTheme.typography.labelLarge)
                    SectionChips(listOf("Phone language", "English", "Hindi"), listOf("auto", "en", "hi").indexOf(lang).coerceAtLeast(0)) { i -> lang = listOf("auto", "en", "hi")[i]; s.language = lang }
                }
                InfoNote(support.reason + if (support.ok) " Keep this screen open while it works; video: only the sound is transcribed (scenes are found by Abhify on your computer)." else "")
                if (busy != null) {
                    Text(busy, style = MaterialTheme.typography.bodySmall)
                    LinearProgressIndicator({ s.progress.value }, Modifier.fillMaxWidth())
                    OutlinedButton({ s.stop() }) { Text("Stop") }
                }
                if (s.items.isEmpty()) Text("No transcripts yet.", style = MaterialTheme.typography.bodySmall)
                s.items.forEach { d ->
                    Column(Modifier.fillMaxWidth().clickable { s.show(d) }.padding(vertical = 6.dp)) {
                        Text(d.name, style = MaterialTheme.typography.titleSmall)
                        Text("${"%,d".format(d.chars)} characters · ${java.text.DateFormat.getDateInstance().format(java.util.Date(d.createdAt))}", style = MaterialTheme.typography.bodySmall)
                    }
                }
            } else {
                val t = o.transcript
                Text(o.name, style = MaterialTheme.typography.titleMedium)
                Text((if (t.timed) "Length ${MediaCore.clock(o.duration)} · " else "No times in this file · ") + "${t.segments.size} lines" + if (o.docId == null) " · not saved yet" else "", style = MaterialTheme.typography.bodySmall)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (o.docId == null) Button({ s.save() }) { Text("Save") }
                    OutlinedButton({ s.ask(o) }) { Text("Ask about it in chat") }
                    if (t.timed) { OutlinedButton({ s.share(o, "srt") }) { Text(".srt") }; OutlinedButton({ s.share(o, "vtt") }) { Text(".vtt") } }
                    OutlinedButton({ s.share(o, "md") }) { Text(".md") }
                    if (o.docId != null) OutlinedButton({ s.delete(o) }) { Text("Delete") }
                }
                val secs = if (t.timed) MediaCore.sections(t.segments) else emptyList()
                if (secs.size > 1) {
                    Text("Sections", style = MaterialTheme.typography.labelLarge)
                    secs.forEach { sec -> Text("${sec.time}  ${sec.title}", style = MaterialTheme.typography.bodySmall) }
                }
                OutlinedTextField(query, { query = it.take(200) }, label = { Text("Search this transcript") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                val hits = if (query.isBlank()) null else MediaCore.search(t.segments, query)
                if (hits != null) {
                    Text(if (hits.isEmpty()) "No line has all those words." else "${hits.size} match${if (hits.size == 1) "" else "es"}", style = MaterialTheme.typography.bodySmall)
                    hits.forEach { h -> Text((if (t.timed) "${h.time}  " else "") + h.text, style = MaterialTheme.typography.bodyMedium) }
                } else {
                    val at = s.from.value
                    val first = if (at != null && t.timed) (t.segments.indexOfLast { it.start <= at + 0.01 }.coerceAtLeast(0) - 2).coerceAtLeast(0) else 0
                    if (first > 0) FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("From ${MediaCore.clock(t.segments[first].start)}", style = MaterialTheme.typography.labelLarge)
                        OutlinedButton({ s.from.value = null }) { Text("Show from the start") }
                    }
                    t.segments.drop(first).take(SHOW_MAX).forEach { seg -> Text((if (t.timed) "${MediaCore.clock(seg.start)}  " else "") + seg.text, style = MaterialTheme.typography.bodyMedium) }
                }
                if (hits == null && t.segments.size > SHOW_MAX) Text("Showing the first $SHOW_MAX lines; search and export cover all ${t.segments.size}.", style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

private const val SHOW_MAX = 1500
