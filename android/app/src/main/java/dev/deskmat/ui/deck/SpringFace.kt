package dev.deskmat.ui.deck

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shadow
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.coerceAtLeast
import androidx.compose.ui.unit.coerceAtMost
import androidx.compose.ui.unit.min
import androidx.compose.ui.unit.sp
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.LiveFace
import dev.deskmat.data.model.Tile
import dev.deskmat.data.store.IconCache
import dev.deskmat.ui.icons.IconArt
import dev.deskmat.ui.theme.LocalDeckColors
import dev.deskmat.ui.theme.parseHexColor

/*
 * The Springboard look: every button is a glossy rounded-square icon with its name under it,
 * like an app on a phone's home screen. A button two cells wide becomes a frosted bar with the
 * icon and the name side by side; one at least two cells each way becomes a big icon. Widgets
 * sit on frosted cards.
 */

/** iOS-like icon corners: about 23 % of the side. */
val SquircleShape = RoundedCornerShape(percent = 23)

private val IconPalette = listOf(
    0xFF0A84FF, 0xFF30D158, 0xFFFF9F0A, 0xFFFF375F, 0xFFBF5AF2, 0xFF5E5CE6, 0xFF64D2FF, 0xFFFF453A, 0xFF32ADE6, 0xFFAC8E68,
).map { Color(it) }

private fun lighten(c: Color, t: Float) = Color(c.red + (1 - c.red) * t, c.green + (1 - c.green) * t, c.blue + (1 - c.blue) * t, c.alpha)
private fun darken(c: Color, t: Float) = Color(c.red * (1 - t), c.green * (1 - t), c.blue * (1 - t), c.alpha)

/** A Material icon without a colour of its own gets one from the palette, the same one every time. */
private fun paletteFor(key: String): Color = IconPalette[(key.hashCode() and 0x7fffffff) % IconPalette.size]

private val emojiOnWhite = Brush.verticalGradient(listOf(Color.White, Color(0xFFE9E9EF)))

/** The icon's background and the colour drawn on it. */
private fun iconPaint(tile: Tile, accent: Color, brand: IconArt.Brand?): Pair<Brush, Color> {
    val icon = tile.icon
    // Emoji (3D or not) sit on white, like apps on a phone's home screen.
    if (icon.isNotEmpty() && !icon.contains(':')) return emojiOnWhite to Color(0xFF1C1C1E)
    val bgHex = tile.bg.ifBlank { brand?.hex.orEmpty() }
    if (bgHex.isNotBlank()) {
        val bg = parseHexColor(bgHex, accent)
        val bg2 = if (tile.bg2.isBlank()) darken(bg, 0.18f) else parseHexColor(tile.bg2, bg)
        val fg = if (tile.fg.isNotBlank()) parseHexColor(tile.fg, Color.White)
        else if (bg.luminance() > 0.6f) Color(0xFF1C1C1E) else Color.White
        return Brush.verticalGradient(listOf(lighten(bg, 0.22f), bg, bg2)) to fg
    }
    return if (icon.startsWith("mi:")) {
        val c = paletteFor(icon)
        Brush.verticalGradient(listOf(lighten(c, 0.25f), c, darken(c, 0.15f))) to
            (if (tile.fg.isNotBlank()) parseHexColor(tile.fg, Color.White) else Color.White)
    } else {
        emojiOnWhite to (if (tile.fg.isNotBlank()) parseHexColor(tile.fg, Color(0xFF1C1C1E)) else Color(0xFF1C1C1E))
    }
}

/**
 * Brands the icon set has no logo for (Simple Icons dropped them): their own colour and lettering, so
 * a "LinkedIn" button looks like LinkedIn and not like a plain link.
 */
private val Monograms = mapOf(
    "linkedin" to ("in" to Color(0xFF0A66C2)),
    "microsoft teams" to ("T" to Color(0xFF5B5FC7)),
    "teams" to ("T" to Color(0xFF5B5FC7)),
    "outlook" to ("O" to Color(0xFF0F6CBD)),
    "excel" to ("X" to Color(0xFF107C41)),
    "word" to ("W" to Color(0xFF185ABD)),
    "powerpoint" to ("P" to Color(0xFFC43E1C)),
)

/** The glossy rounded-square icon. [ring] = a coloured ring (switched on, or an error). */
@Composable
fun SquircleIcon(tile: Tile, size: Dp, ring: Color? = null, pressed: Boolean = false, text: String? = null, flat: Boolean = false) {
    val accent = LocalDeckColors.current.accent
    val ctx = LocalContext.current
    val brand = remember(tile.icon) { IconArt.brand(ctx, tile.icon) }
    val mono = remember(tile.label, tile.icon, brand) {
        if (brand != null || tile.icon.startsWith("img:") || text != null) null else Monograms[tile.label.trim().lowercase()]
    }
    val (brush, fg) = remember(tile.bg, tile.bg2, tile.fg, tile.icon, accent, mono) {
        if (mono != null) Brush.verticalGradient(listOf(lighten(mono.second, 0.18f), mono.second, darken(mono.second, 0.18f))) to Color.White
        else iconPaint(tile, accent, brand)
    }
    val e3d = remember(tile.icon) { IconArt.emojiKey(ctx, tile.icon)?.let { IconArt.emoji3d(ctx, it) } }
    val ringMod = if (ring != null) Modifier.border(3.dp, ring, SquircleShape) else Modifier
    Box(
        Modifier
            .size(size)
            .then(if (flat) Modifier else Modifier.shadow(if (ring != null) 14.dp else 6.dp, SquircleShape, ambientColor = ring ?: Color.Black, spotColor = ring ?: Color.Black))
            .clip(SquircleShape)
            .background(brush)
            .then(ringMod),
        contentAlignment = Alignment.Center,
    ) {
        when {
            mono != null -> {
                val fs = with(LocalDensity.current) { (size * if (mono.first.length > 1) 0.46f else 0.5f).toSp() }
                Text(mono.first, color = fg, fontSize = fs, fontWeight = FontWeight.Black, maxLines = 1, letterSpacing = (-0.5).sp)
            }
            text != null -> {
                val fs = with(LocalDensity.current) { (size * if (text.length > 5) 0.22f else 0.3f).toSp() }
                Text(text, color = fg, fontSize = fs, fontWeight = FontWeight.Bold, maxLines = 1)
            }
            tile.icon.startsWith("img:") -> UploadedImage(tile.icon, size * 0.72f)
            brand != null -> IconArt.brandVector(ctx, brand.slug)?.let { Icon(it, null, tint = fg, modifier = Modifier.size(size * 0.56f)) }
            e3d != null -> Image(e3d, null, modifier = Modifier.size(size * 0.74f))
            tile.icon.startsWith("mi:") -> TileIcon(tile.icon, size * 0.56f, fg)
            tile.icon.isNotEmpty() -> TileIcon(tile.icon, size * 0.66f, fg)
            else -> {
                val fs = with(LocalDensity.current) { (size * 0.42f).toSp() }
                Text(tile.label.take(1).uppercase().ifEmpty { "•" }, color = fg, fontSize = fs, fontWeight = FontWeight.Bold)
            }
        }
        // gloss: a soft light on the top half
        if (!flat) Box(
            Modifier.fillMaxSize().background(
                Brush.verticalGradient(0f to Color.White.copy(alpha = 0.30f), 0.48f to Color.White.copy(alpha = 0.04f), 0.52f to Color.Transparent),
            ),
        )
        if (pressed) Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.18f)))
    }
}

@Composable
private fun UploadedImage(icon: String, size: Dp) {
    val cache = LocalIconCache.current
    val name = IconCache.imageName(icon)
    val version = cache?.version?.collectAsState()?.value ?: 0
    val bitmap = remember(name, version) { name?.let { cache?.load(it) } }
    if (bitmap != null) Image(bitmap, null, contentScale = ContentScale.Fit, modifier = Modifier.size(size))
    else Text("…", color = Color(0xFF8E8E93))
}

/**
 * Frosted card behind widgets and wide buttons: a light from the top and a hairline edge that fades
 * downwards, like glass. Only a solid card gets an elevation shadow: under a see-through card the
 * shadow shows through it as a dark box.
 */
fun Modifier.glass(shape: RoundedCornerShape, tint: Color? = null, ring: Color? = null): Modifier {
    val solid = tint != null && tint.alpha >= 0.95f
    val fill = if (tint != null) Brush.verticalGradient(listOf(lighten(tint, 0.06f), tint))
    else Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.27f), Color.White.copy(alpha = 0.15f)))
    val edge = if (ring != null) Modifier.border(3.dp, ring, shape)
    else Modifier.border(0.8.dp, Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.50f), Color.White.copy(alpha = 0.10f))), shape)
    return this
        .then(if (solid) Modifier.shadow(10.dp, shape, ambientColor = ring ?: Color.Black, spotColor = ring ?: Color.Black) else Modifier)
        .clip(shape)
        .background(fill)
        .then(edge)
}

@Composable
private fun nameStyle(size: TextUnit, onWallpaper: Boolean, text: Color): TextStyle =
    if (onWallpaper) TextStyle(color = Color.White, fontSize = size, fontWeight = FontWeight.Medium,
        shadow = Shadow(Color.Black.copy(alpha = 0.55f), Offset(0f, 1f), 6f))
    else TextStyle(color = text, fontSize = size, fontWeight = FontWeight.Medium)

/** The folder pages of the shown profile, by id: a folder button draws its contents in small. */
val LocalFolderPages = androidx.compose.runtime.staticCompositionLocalOf<Map<String, dev.deskmat.data.model.Page>> { emptyMap() }

/**
 * An iPhone folder: a frosted rounded square with up to 9 of its buttons in small, 3 across,
 * filled from the top left. Everything stays inside the square.
 */
@Composable
fun FolderIcon(tiles: List<Tile>, size: Dp, pressed: Boolean = false, ring: Color? = null) {
    val pad = size * 0.13f
    val gap = size * 0.055f
    val mini = (size - pad * 2 - gap * 2) / 3
    val shown = remember(tiles) {
        tiles.filter { it.action != null || it.icon.isNotEmpty() }
            .sortedWith(compareBy({ it.row }, { it.col })).take(9)
    }
    Box(
        Modifier
            .size(size)
            .clip(SquircleShape)
            .background(Color.White.copy(alpha = if (pressed) 0.12f else 0.22f))
            .border(if (ring != null) 3.dp else 0.5.dp, ring ?: Color.White.copy(alpha = 0.22f), SquircleShape)
            .padding(pad),
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(gap)) {
            for (r in 0 until 3) Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
                for (c in 0 until 3) {
                    val t = shown.getOrNull(r * 3 + c)
                    if (t != null) SquircleIcon(t.copy(widget = null, rowSpan = 1, colSpan = 1), mini, flat = true)
                    else Spacer(Modifier.size(mini))
                }
            }
        }
    }
}

/** The pages a folder button opens, or null for any other button. */
@Composable
fun folderTilesOf(tile: Tile): List<Tile>? {
    if (tile.actionType != "folder") return null
    val id = (tile.action?.get("page") as? kotlinx.serialization.json.JsonPrimitive)?.content ?: return null
    return LocalFolderPages.current[id]?.tiles
}

/**
 * A tile in the Springboard look. Takes the same inputs as [TileFace] (which calls it).
 */
@Composable
fun SpringFace(
    tile: Tile,
    deck: DeckSettings,
    modifier: Modifier,
    pressed: Boolean,
    outline: Color?,
    over: LiveFace?,
    big: String?,
    onSlide: ((Int) -> Unit)?,
    onControl: ((String) -> Unit)? = null,
) {
    val colors = LocalDeckColors.current
    val onWall = LocalOnWallpaper.current
    BoxWithConstraints(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        val w = maxWidth
        val h = maxHeight
        val side = min(w, h)
        val showName = deck.showLabels && tile.label.isNotEmpty() && tile.labelPos != "hidden" && side >= 40.dp
        val nameSize = (side.value * 0.115f).coerceIn(10f, 15f).sp
        val cardShape = RoundedCornerShape((side.value * 0.2f).coerceIn(14f, 26f).dp)
        val pad = (side.value * 0.05f).coerceIn(3f, 7f).dp

        // ---- the prototype's cards ------------------------------------------------------------------
        // Two by two or bigger they carry their name under them, like iPhone widgets.
        val square = tile.rowSpan >= 2 && tile.colSpan >= 2
        val cardName = deck.showLabels && tile.labelPos != "hidden" && tile.label.isNotEmpty() && square && h >= 120.dp
        val named: @Composable (@Composable () -> Unit) -> Unit = { card ->
            if (!cardName) card() else Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.weight(1f).fillMaxWidth()) { card() }
                Text(tile.label, style = nameStyle(nameSize, onWall, colors.text), maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.padding(top = 2.dp, bottom = 2.dp))
            }
        }
        val source = (tile.live?.get("source") as? kotlinx.serialization.json.JsonPrimitive)?.content
        if (source == "now_playing" && tile.colSpan >= 2 && tile.colSpan >= tile.rowSpan && h >= 70.dp) {
            named { NowPlayingCard(tile, over, pad, cardShape, onControl) }
            return@BoxWithConstraints
        }
        if (tile.widget?.type == "rings") {
            named { RingsCard(pad, cardShape) }
            return@BoxWithConstraints
        }
        if (tile.widget?.type == "clock" && square) {
            named { ClockCard(pad, cardShape) }
            return@BoxWithConstraints
        }
        if (tile.widget?.type == "slider" && (tile.colSpan > tile.rowSpan || square)) {
            named { VolumeBar(tile, over?.value, pad, cardShape, onSlide) }
            return@BoxWithConstraints
        }
        if (big != null && (tile.colSpan > tile.rowSpan || square)) {
            named { FocusCard(tile, big, outline != null, pad, cardShape) }
            return@BoxWithConstraints
        }

        // ---- widgets: a frosted card -----------------------------------------------------------
        val widget = tile.widget
        if (widget != null) {
            val tint = if (tile.bg.isNotBlank()) parseHexColor(tile.bg, colors.tile).copy(alpha = 0.92f)
            else if (onWall) null else colors.tile
            val fg = parseHexColor(tile.fg, if (onWall || tile.bg.isNotBlank()) Color.White else colors.text)
            Box(Modifier.padding(pad).fillMaxSize().glass(cardShape, tint, outline), contentAlignment = Alignment.Center) {
                val inner = side - pad * 2
                VitalWidget(
                    tile, widget, fg, inner, (inner.value * 0.12f).coerceIn(9f, 15f).sp,
                    showLabel = deck.showLabels && tile.labelPos != "hidden" && side >= 40.dp,
                    sliderValue = over?.value,
                    onSlide = onSlide,
                )
            }
            return@BoxWithConstraints
        }

        // wider (in cells) than high: a frosted bar with the icon and the name side by side
        val wide = tile.colSpan > tile.rowSpan
        val onlyName = tile.labelPos == "only" && tile.label.isNotEmpty()

        // ---- wide buttons and name-only buttons: a frosted bar ----------------------------------
        if (wide || onlyName) {
            val tint = outline?.copy(alpha = 0.45f) ?: if (onWall) null else colors.tile
            val fg = if (onWall) Color.White else colors.text
            Row(
                Modifier.padding(pad).fillMaxSize().glass(cardShape, tint, outline).padding(horizontal = pad * 2),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (!onlyName) {
                    if (big != null) {
                        Text(big, color = fg, fontSize = (h.value * 0.34f).coerceIn(14f, 44f).sp, fontWeight = FontWeight.Bold, maxLines = 1)
                    } else {
                        SquircleIcon(tile, (h - pad * 4).coerceAtMost(72.dp), pressed = pressed)
                    }
                    Spacer(Modifier.width(pad * 2))
                }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.Center,
                    horizontalAlignment = if (onlyName) Alignment.CenterHorizontally else Alignment.Start) {
                    if (tile.label.isNotEmpty() && (showName || onlyName)) {
                        Text(tile.label, color = fg, fontSize = (nameSize.value * 1.15f).sp, fontWeight = FontWeight.SemiBold,
                            maxLines = 2, overflow = TextOverflow.Ellipsis, textAlign = if (onlyName) TextAlign.Center else TextAlign.Start)
                    }
                    val sub = over?.sub?.takeIf { it.isNotBlank() }
                    if (sub != null) Text(sub, color = fg.copy(alpha = 0.75f), fontSize = (nameSize.value * 0.92f).sp, maxLines = 1,
                        overflow = TextOverflow.Ellipsis)
                }
            }
            return@BoxWithConstraints
        }

        // ---- an icon with its name under it -------------------------------------------------------
        val nameH = if (showName) (nameSize.value * 1.45f).dp + 5.dp else 0.dp
        val iconSize = min(w * 0.80f, (h - nameH) * 0.88f).coerceAtMost(if (side > 150.dp) 220.dp else 84.dp).coerceAtLeast(24.dp)
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
            if (showName && tile.labelPos == "top") {
                Text(tile.label, style = nameStyle(nameSize, onWall, colors.text), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(5.dp))
            }
            val inFolder = folderTilesOf(tile)
            if (inFolder != null && big == null && !tile.icon.startsWith("img:")) FolderIcon(inFolder, iconSize, pressed, outline)
            else SquircleIcon(tile, iconSize, ring = outline, pressed = pressed, text = big)
            if (showName && tile.labelPos != "top") {
                Spacer(Modifier.height(5.dp))
                val shown = over?.sub?.takeIf { it.isNotBlank() && side >= 90.dp }?.let { "${tile.label} · $it" } ?: tile.label
                Text(shown, style = nameStyle(nameSize, onWall, colors.text), maxLines = 1, overflow = TextOverflow.Ellipsis,
                    textAlign = TextAlign.Center, modifier = Modifier.padding(horizontal = 2.dp))
            }
        }
    }
}

/** For the editor's "-" and resize badges. */
@Composable
fun Badge(icon: androidx.compose.ui.graphics.vector.ImageVector, bg: Color, desc: String, modifier: Modifier = Modifier) {
    Box(
        modifier.size(24.dp).shadow(4.dp, RoundedCornerShape(50)).clip(RoundedCornerShape(50)).background(bg)
            .border(1.5.dp, Color.White.copy(alpha = 0.85f), RoundedCornerShape(50)),
        contentAlignment = Alignment.Center,
    ) { Icon(icon, desc, tint = Color.White, modifier = Modifier.size(15.dp)) }
}
