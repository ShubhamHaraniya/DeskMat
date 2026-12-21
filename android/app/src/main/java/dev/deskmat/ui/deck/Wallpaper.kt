package dev.deskmat.ui.deck

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import dev.deskmat.R
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.ui.theme.LocalDeckColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.withContext
import java.io.File

/** True while the deck is drawn over a wallpaper: names under icons are then white with a shadow. */
val LocalOnWallpaper = staticCompositionLocalOf { false }

/** True while the deck uses the Springboard look (its status bar and spacing follow the prototype). */
val LocalSpringboard = staticCompositionLocalOf { false }

object Wallpapers {
    /** key, name, dark (dark wallpapers make the PC window switch to dark when it matches the wallpaper) */
    val presets = listOf(
        Triple("spring", "Spring", false), Triple("bloom", "Bloom", true), Triple("sunset", "Sunset", false),
        Triple("ocean", "Ocean", true), Triple("mint", "Mint", false), Triple("graphite", "Graphite", true),
        Triple("nebula", "Nebula", true),
    )

    fun res(key: String): Int? = when (key) {
        "spring" -> R.drawable.wall_spring
        "bloom" -> R.drawable.wall_bloom
        "sunset" -> R.drawable.wall_sunset
        "ocean" -> R.drawable.wall_ocean
        "mint" -> R.drawable.wall_mint
        "graphite" -> R.drawable.wall_graphite
        "nebula" -> R.drawable.wall_nebula
        else -> null
    }

    /** Bumped whenever the photo changes, so the deck redraws it. */
    val photoVersion = MutableStateFlow(0)

    fun photoFile(ctx: Context) = File(ctx.filesDir, "wallpaper.jpg")

    /** Copies a picture the person picked into the app, at most 2400 px on its long side. */
    fun savePhoto(ctx: Context, uri: Uri) {
        val r = ctx.contentResolver
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        r.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) error("That isn't a picture")
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= 2400) sample *= 2
        val bmp = r.openInputStream(uri)?.use {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
        } ?: error("Could not read the picture")
        photoFile(ctx).outputStream().use { bmp.compress(Bitmap.CompressFormat.JPEG, 88, it) }
        photoVersion.value++
    }
}

/** The deck's wallpaper, filling its parent. Draws nothing for "none" (the theme colour shows). */
@Composable
fun DeckWallpaper(deck: DeckSettings, modifier: Modifier = Modifier) {
    val colors = LocalDeckColors.current
    Box(modifier.fillMaxSize().background(colors.background)) {
        if (!deck.springboard || deck.wallpaper == "none") return@Box
        val ctx = LocalContext.current
        val res = Wallpapers.res(deck.wallpaper)
        if (res != null) {
            Image(painterResource(res), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        } else if (deck.wallpaper == "photo") {
            val version by Wallpapers.photoVersion.collectAsState()
            val photo by produceState<ImageBitmap?>(null, version) {
                value = withContext(Dispatchers.IO) {
                    Wallpapers.photoFile(ctx).takeIf { it.exists() }?.let { BitmapFactory.decodeFile(it.path)?.asImageBitmap() }
                }
            }
            val p = photo
            if (p != null) Image(p, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            else Image(painterResource(R.drawable.wall_spring), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        } else {
            Image(painterResource(R.drawable.wall_spring), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        }
        // A soft shade at the bottom keeps names readable on bright pictures.
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Color(0x40000000)))))
    }
}

/** Whether names and controls drawn over this deck should be white. */
fun DeckSettings.onWallpaper(): Boolean = springboard && wallpaper != "none"
