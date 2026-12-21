package dev.deskmat.ui.icons

import android.content.Context
import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp
import dev.deskmat.data.model.DeckJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * Brand logos ("si:spotify", from Simple Icons, CC0) and 3D emoji (Microsoft Fluent Emoji, MIT)
 * for the Springboard look. Both ship in the app's assets.
 */
object IconArt {
    data class Brand(val slug: String, val title: String, val hex: String, val d: String)

    @Volatile private var brandMap: Map<String, Brand>? = null
    @Volatile private var emojiKeys: Set<String>? = null
    private val vectors = HashMap<String, ImageVector>()
    private val bitmaps = LruCache<String, ImageBitmap>(96)

    fun brands(ctx: Context): Map<String, Brand> = brandMap ?: synchronized(this) {
        brandMap ?: runCatching {
            val text = ctx.assets.open("brands.json").bufferedReader().use { it.readText() }
            val root = DeckJson.parseToJsonElement(text).jsonObject
            root.entries.associate { (slug, v) ->
                val o = v as JsonObject
                slug to Brand(slug, o["title"]!!.jsonPrimitive.content, o["hex"]!!.jsonPrimitive.content, o["d"]!!.jsonPrimitive.content)
            }.toSortedMap(compareBy { it })
        }.getOrDefault(emptyMap()).also { brandMap = it }
    }

    fun brand(ctx: Context, icon: String): Brand? =
        if (icon.startsWith("si:")) brands(ctx)[icon.removePrefix("si:")] else null

    /** The logo as a one-colour vector (tint it when drawing). */
    fun brandVector(ctx: Context, slug: String): ImageVector? {
        synchronized(vectors) { vectors[slug]?.let { return it } }
        val b = brands(ctx)[slug] ?: return null
        val v = runCatching {
            ImageVector.Builder(name = slug, defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)
                .addPath(pathData = addPathNodes(b.d), fill = SolidColor(Color.Black))
                .build()
        }.getOrNull() ?: return null
        synchronized(vectors) { vectors[slug] = v }
        return v
    }

    private fun keys(ctx: Context): Set<String> = emojiKeys ?: synchronized(this) {
        emojiKeys ?: runCatching {
            ctx.assets.list("e3d").orEmpty().map { it.removePrefix("e3d_").removeSuffix(".webp") }.toSet()
        }.getOrDefault(emptySet()).also { emojiKeys = it }
    }

    /** The 3D emoji's key (code points in hex without FE0F, joined by "_"), or null if there is none. */
    fun emojiKey(ctx: Context, text: String): String? {
        if (text.isEmpty() || text.length > 12 || text.contains(':')) return null
        val k = text.codePoints().toArray().filter { it != 0xFE0F }.joinToString("_") { Integer.toHexString(it) }
        return k.takeIf { it in keys(ctx) }
    }

    fun emojiList(ctx: Context): List<String> = keys(ctx).sorted().map { k ->
        String(k.split('_').map { Integer.parseInt(it, 16) }.toIntArray(), 0, k.split('_').size)
    }

    fun emoji3d(ctx: Context, key: String): ImageBitmap? {
        bitmaps.get(key)?.let { return it }
        val bmp = runCatching { ctx.assets.open("e3d/e3d_$key.webp").use { BitmapFactory.decodeStream(it) } }.getOrNull() ?: return null
        return bmp.asImageBitmap().also { bitmaps.put(key, it) }
    }
}
