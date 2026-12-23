package ai.abhify.android.ui

import android.content.Context
import android.net.Uri
import androidx.core.content.FileProvider
import java.io.File

/**
 * 9.9 (D5): "Take a photo" through the phone's own camera app (ACTION_IMAGE_CAPTURE). Abhify declares no CAMERA
 * permission: the camera app writes one photo into Abhify's cache folder camera/ (shared only through the app's
 * FileProvider), Abhify reads its text and deletes it. Old leftovers are removed before each new photo.
 */
object CameraShot {
    const val DIR = "camera"
    const val NO_CAMERA = "No camera app was found on this phone. Choose an image instead."

    fun newFile(ctx: Context): File {
        val dir = File(ctx.cacheDir, DIR).apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }
        return File.createTempFile("photo-", ".jpg", dir)
    }

    fun uri(ctx: Context, f: File): Uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".files", f)
}
