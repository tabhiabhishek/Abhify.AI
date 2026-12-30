package ai.abhify.android.backup

import android.content.Context
import android.net.Uri
import android.provider.DocumentsContract

/**
 * 10.4.0-dev.3: writing and reading a Personal Recovery Kit through the folder the user picked with the system picker
 * (ACTION_OPEN_DOCUMENT_TREE). No permission, no library: platform DocumentsContract calls only. The kit is written into
 * "<name>.part", every file is read back and compared byte for byte, and only then the folder gets its real name; on any
 * failure the .part folder is removed. An existing folder is never written into or reused.
 */
object RecoveryKitIo {
    private fun root(tree: Uri): Uri = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))

    /** name -> document Uri of the children of [dir] (a document inside [tree]). */
    fun children(ctx: Context, tree: Uri, dir: Uri): Map<String, Uri> {
        val q = DocumentsContract.buildChildDocumentsUriUsingTree(tree, DocumentsContract.getDocumentId(dir))
        val out = LinkedHashMap<String, Uri>()
        ctx.contentResolver.query(q, arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)?.use { c ->
            while (c.moveToNext()) out[c.getString(1)] = DocumentsContract.buildDocumentUriUsingTree(tree, c.getString(0))
        }
        return out
    }

    private fun mime(name: String) = when { name.endsWith(".json") -> "application/json"; name.endsWith(".txt") -> "text/plain"; else -> "application/octet-stream" }

    private fun writeAll(ctx: Context, tree: Uri, dir: Uri, files: Map<String, ByteArray>) {
        for ((name, bytes) in files) {
            val doc = DocumentsContract.createDocument(ctx.contentResolver, dir, mime(name), name) ?: error("couldn't create $name")
            ctx.contentResolver.openOutputStream(doc, "wt")?.use { it.write(bytes) } ?: error("couldn't write $name")
        }
        val back = children(ctx, tree, dir)
        for ((name, bytes) in files) {
            val got = back[name]?.let { u -> ctx.contentResolver.openInputStream(u)?.use { it.readBytes() } }
            if (got == null || !got.contentEquals(bytes)) throw RecoveryKit.KitException("The kit didn't read back correctly from that folder, so it wasn't kept.", "changed")
        }
    }

    /** Writes [kit] into a new folder inside [tree]. Returns the folder's name. */
    fun write(ctx: Context, tree: Uri, kit: RecoveryKit.Kit): String {
        val r = root(tree)
        val taken = children(ctx, tree, r).keys
        var name = kit.folder; var n = 2
        while (name in taken || "$name.part" in taken) name = "${kit.folder}_${n++}"
        val part = DocumentsContract.createDocument(ctx.contentResolver, r, DocumentsContract.Document.MIME_TYPE_DIR, "$name.part")
            ?: throw RecoveryKit.KitException("The kit couldn't be written there. Choose another folder.", "destination")
        try {
            writeAll(ctx, tree, part, kit.files)
            val renamed = runCatching { DocumentsContract.renameDocument(ctx.contentResolver, part, name) }.getOrNull()
            if (renamed == null) {                                             // this storage can't rename: copy, check, remove the .part
                val fin = DocumentsContract.createDocument(ctx.contentResolver, r, DocumentsContract.Document.MIME_TYPE_DIR, name)
                    ?: throw RecoveryKit.KitException("The kit couldn't be written there. Choose another folder.", "destination")
                try { writeAll(ctx, tree, fin, kit.files) } catch (e: Exception) { runCatching { DocumentsContract.deleteDocument(ctx.contentResolver, fin) }; throw e }
                runCatching { DocumentsContract.deleteDocument(ctx.contentResolver, part) }
            }
            return name
        } catch (e: Exception) {
            runCatching { DocumentsContract.deleteDocument(ctx.contentResolver, part) }          // never a complete-looking kit after a failure
            throw e
        }
    }

    /** The kit files in the folder the user picked (the kit folder itself, or a folder holding exactly one kit). */
    fun read(ctx: Context, tree: Uri): Map<String, ByteArray?> {
        val r = root(tree)
        var kids = children(ctx, tree, r)
        if (RecoveryKit.ABK !in kids) {
            val kits = kids.filterKeys { it.startsWith(RecoveryKit.FOLDER_PREFIX) && !it.endsWith(".part") }
            if (kits.size == 1) kids = children(ctx, tree, kits.values.first())
        }
        return RecoveryKit.FILES.associateWith { n -> kids[n]?.let { u -> ctx.contentResolver.openInputStream(u)?.use { it.readBytes() } } }
    }
}
