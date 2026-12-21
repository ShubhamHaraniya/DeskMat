package dev.deskmat.data.store

import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import java.io.File

/**
 * Local copies of custom tile images ("img:<name>" icons). The PC keeps the originals; the
 * phone downloads any it is missing when a config arrives. [version] ticks whenever a new
 * image lands, so tiles waiting for it redraw.
 */
class IconCache(dir: File) {
    private val folder = File(dir, "icons").apply { mkdirs() }
    private val memory = LruCache<String, ImageBitmap>(96)
    private val _version = MutableStateFlow(0)
    val version: StateFlow<Int> = _version

    fun has(name: String): Boolean = isValidName(name) && File(folder, name).isFile

    fun save(name: String, bytes: ByteArray) {
        if (!isValidName(name)) return
        val tmp = File(folder, "$name.tmp")
        tmp.writeBytes(bytes)
        tmp.renameTo(File(folder, name))
        memory.remove(name)
        _version.update { it + 1 }
    }

    fun load(name: String): ImageBitmap? {
        if (!isValidName(name)) return null
        memory.get(name)?.let { return it }
        val file = File(folder, name)
        if (!file.isFile) return null
        val bmp = BitmapFactory.decodeFile(file.path)?.asImageBitmap() ?: return null
        memory.put(name, bmp)
        return bmp
    }

    companion object {
        private val NAME = Regex("^[0-9a-f]{20}\\.png$")
        fun isValidName(name: String) = NAME.matches(name)

        /** "img:abc...png" -> "abc...png", or null when the icon is not an image. */
        fun imageName(icon: String): String? =
            if (icon.startsWith("img:")) icon.removePrefix("img:").takeIf(::isValidName) else null
    }
}
