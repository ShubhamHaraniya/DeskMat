package dev.deskmat.ui.deck

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.basicMarquee
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material.icons.automirrored.filled.VolumeDown
import androidx.compose.material.icons.automirrored.filled.VolumeOff
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.MicOff
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.min
import androidx.compose.ui.unit.sp
import dev.deskmat.data.model.LiveFace
import dev.deskmat.data.model.Tile
import dev.deskmat.data.store.IconCache
import dev.deskmat.data.vitals.VitalsFrame
import dev.deskmat.ui.icons.IconArt
import dev.deskmat.ui.theme.parseHexColor
import kotlinx.coroutines.flow.MutableStateFlow

/*
 * The cards from the Springboard prototype: now playing (cover art, song, the three buttons),
 * PC rings (CPU, GPU and memory, like the Fitness app), a focus timer and a volume bar.
 */

internal val NoFrame = MutableStateFlow(VitalsFrame(0, emptyMap()))

@Composable
internal fun liveImage(icon: String?): ImageBitmap? {
    val cache = LocalIconCache.current
    val name = icon?.let { IconCache.imageName(it) } ?: return null
    val version = cache?.version?.collectAsState()?.value ?: 0
    return remember(name, version) { cache?.load(name) }
}

/** A tile with live now-playing data, two or more cells wide: the prototype's music card. */
@Composable
fun NowPlayingCard(tile: Tile, over: LiveFace?, pad: Dp, shape: RoundedCornerShape, onControl: ((String) -> Unit)?) {
    val ctx = LocalContext.current
    val brand = remember(tile.icon) { IconArt.brand(ctx, tile.icon) }
    val art = liveImage(over?.icon?.takeIf { it.startsWith("img:") })
    val playing = over?.on == true
    val tint = parseHexColor(brand?.hex, Color(0xFF5E5CE6))
    BoxWithConstraints(Modifier.padding(pad).fillMaxSize().shadow(10.dp, shape).clip(shape)) {
        val boxH = maxHeight
        val compact = boxH < 135.dp
        if (art != null) {
            Image(art, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize().scale(1.25f).blur(28.dp))
        } else {
            Box(Modifier.fillMaxSize().background(Brush.linearGradient(listOf(tint, Color(0xFF1C1C1E)))))
        }
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.18f), Color.Black.copy(alpha = 0.42f)))))
        val cover = min(boxH * if (compact) 0.66f else 0.42f, 68.dp)
        val controls: @Composable () -> Unit = {
            CardButton(Icons.Filled.SkipPrevious, "Previous song", 26.dp) { onControl?.invoke("prev") }
            CardButton(if (playing) Icons.Filled.Pause else Icons.Filled.PlayArrow, "Play or pause", 34.dp) { onControl?.invoke("press") }
            CardButton(Icons.Filled.SkipNext, "Next song", 26.dp) { onControl?.invoke("next") }
        }
        Column(Modifier.fillMaxSize().padding(14.dp), verticalArrangement = Arrangement.SpaceBetween) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (art != null) {
                    Image(art, null, contentScale = ContentScale.Crop,
                        modifier = Modifier.size(cover).shadow(8.dp, RoundedCornerShape(12.dp)).clip(RoundedCornerShape(12.dp)))
                } else {
                    SquircleIcon(tile, cover)
                }
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    if (!compact) Row(verticalAlignment = Alignment.CenterVertically) {
                        // The app the sound really comes from (Chrome for a YouTube video), not the button's logo.
                        val from = over?.app?.takeIf { it.isNotBlank() }
                        val fromBrand = from?.let { appBrand(ctx, it) } ?: if (from == null) brand else null
                        fromBrand?.let { b -> IconArt.brandVector(ctx, b.slug)?.let { Icon(it, null, tint = Color.White, modifier = Modifier.size(13.dp)) } }
                        Text(" " + (from ?: brand?.title ?: "Now playing"), color = Color.White.copy(alpha = 0.85f), fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                    }
                    // a long title glides by instead of being cut off
                    Text(over?.label?.takeIf { it.isNotBlank() } ?: "Nothing playing", color = Color.White, fontSize = 17.sp,
                        fontWeight = FontWeight.SemiBold, maxLines = 1, modifier = Modifier.basicMarquee(initialDelayMillis = 1500))
                    val sub = over?.sub?.takeIf { it.isNotBlank() }
                    if (sub != null) Text(sub, color = Color.White.copy(alpha = 0.75f), fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                if (compact) Row(verticalAlignment = Alignment.CenterVertically) { controls() }
            }
            if (!compact) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceAround, verticalAlignment = Alignment.CenterVertically) { controls() }
            }
        }
    }
}

@Composable
private fun CardButton(icon: androidx.compose.ui.graphics.vector.ImageVector, desc: String, size: Dp, onClick: () -> Unit) {
    Icon(icon, desc, tint = Color.White, modifier = Modifier.clip(CircleShape).clickable(onClick = onClick).padding(6.dp).size(size))
}

/** The logo of a player app by its name, when the icon set has it. */
fun appBrand(ctx: android.content.Context, app: String): IconArt.Brand? {
    val slug = when (app.lowercase()) {
        "chrome" -> "googlechrome"; "edge" -> "microsoftedge"; "media player" -> null; "films & tv" -> null
        else -> app.lowercase().replace(" ", "")
    } ?: return null
    return IconArt.brand(ctx, "si:$slug")
}

/** PC rings: CPU, GPU and memory use as three rings. */
@Composable
fun RingsCard(pad: Dp, shape: RoundedCornerShape) {
    val store = LocalVitals.current
    val frame by (store?.frame ?: NoFrame).collectAsState()
    val rings = listOf(Triple("cpu.usage", "CPU", Color(0xFFFF375F)), Triple("gpu.usage", "GPU", Color(0xFFA3F700)),
        Triple("ram.usage", "RAM", Color(0xFF30D8FF)))
    // No elevation shadow: under a see-through card it shows through as a dark box.
    BoxWithConstraints(Modifier.padding(pad).fillMaxSize().clip(shape)
        .background(Brush.verticalGradient(listOf(Color(0xFF2A2A30).copy(alpha = 0.80f), Color(0xFF0E0E12).copy(alpha = 0.88f))))
        .border(0.8.dp, Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.22f), Color.White.copy(alpha = 0.05f))), shape)) {
        val boxH = maxHeight
        val boxW = maxWidth
        if (boxH > boxW * 0.7f) {
            // Square, like the iPhone's Fitness widget: the rings in the middle, a key under them.
            Column(Modifier.fillMaxSize().padding(10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                    Canvas(Modifier.size(min(boxW * 0.66f, boxH * 0.62f))) {
                        val w = size.minDimension * 0.11f
                        rings.forEachIndexed { i, (key, _, color) ->
                            val inset = w / 2 + i * w * 1.22f
                            val box = Size(size.width - inset * 2, size.height - inset * 2)
                            val v = ((frame.values[key] ?: 0f) / 100f).coerceIn(0f, 1f)
                            drawArc(color.copy(alpha = 0.22f), 0f, 360f, false, Offset(inset, inset), box, style = Stroke(w))
                            drawArc(color, -90f, 360f * v, false, Offset(inset, inset), box, style = Stroke(w, cap = StrokeCap.Round))
                        }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(7.dp), verticalAlignment = Alignment.CenterVertically) {
                    rings.forEach { (_, name, color) ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(6.dp).clip(CircleShape).background(color))
                            Text(" $name", color = Color.White, fontSize = 10.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                        }
                    }
                }
            }
            return@BoxWithConstraints
        }
        val d = min(boxH * 0.82f, boxW * 0.48f)
        Row(Modifier.fillMaxSize().padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Canvas(Modifier.size(d)) {
                val w = size.minDimension * 0.09f
                rings.forEachIndexed { i, (key, _, color) ->
                    val inset = w / 2 + i * w * 1.25f
                    val box = Size(size.width - inset * 2, size.height - inset * 2)
                    val v = ((frame.values[key] ?: 0f) / 100f).coerceIn(0f, 1f)
                    drawArc(color.copy(alpha = 0.22f), 0f, 360f, false, Offset(inset, inset), box, style = Stroke(w))
                    drawArc(color, -90f, 360f * v, false, Offset(inset, inset), box, style = Stroke(w, cap = StrokeCap.Round))
                }
            }
            Spacer(Modifier.width(14.dp))
            if (boxW > 250.dp) {
                // Wide: each reading in large type, spread over the card (no empty half).
                Row(Modifier.weight(1f), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
                    rings.forEach { (key, name, color) ->
                        Column {
                            Text(name, color = color, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.8.sp, maxLines = 1)
                            Row(verticalAlignment = Alignment.Bottom) {
                                Text(frame.values[key]?.toInt()?.toString() ?: "–", color = Color.White,
                                    fontSize = (boxH.value * 0.24f).coerceIn(18f, 30f).sp, fontWeight = FontWeight.Bold, maxLines = 1)
                                Text("%", color = Color.White.copy(alpha = 0.55f), fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                                    modifier = Modifier.padding(bottom = 4.dp, start = 1.dp))
                            }
                        }
                    }
                }
            } else Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                rings.forEach { (key, name, color) ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(7.dp).clip(CircleShape).background(color))
                        Text("  $name ", color = Color(0xFFC7C7CC), fontSize = 11.5.sp)
                        Text(frame.values[key]?.let { "${it.toInt()}%" } ?: "–", color = Color.White, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
            }
        }
    }
}

/** A phone timer two or more cells wide: a white card with the time. */
@Composable
fun FocusCard(tile: Tile, time: String, running: Boolean, pad: Dp, shape: RoundedCornerShape) {
    val ctx = LocalContext.current
    val icon = tile.icon.ifEmpty { "⏳" }
    val img = remember(icon) { IconArt.emojiKey(ctx, icon)?.let { IconArt.emoji3d(ctx, it) } }
    if (tile.rowSpan >= 2 && tile.colSpan >= 2) {
        // Square: an orange card like the mock-up's Focus widget.
        BoxWithConstraints(
            Modifier.padding(pad).fillMaxSize().shadow(10.dp, shape).clip(shape)
                .background(Brush.linearGradient(listOf(Color(0xFFFFA62B), Color(0xFFFF6A00)))),
        ) {
            val boxH = maxHeight
            Column(Modifier.fillMaxSize().padding(14.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(tile.label.ifEmpty { "Timer" }, color = Color.White.copy(alpha = 0.9f), fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold, maxLines = 1, modifier = Modifier.weight(1f))
                    Box(Modifier.size(30.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.3f)), contentAlignment = Alignment.Center) {
                        Icon(if (running) Icons.Filled.Pause else Icons.Filled.PlayArrow, null, tint = Color.White, modifier = Modifier.size(20.dp))
                    }
                }
                Spacer(Modifier.weight(1f))
                Text(time, color = Color.White, fontSize = (boxH.value * 0.27f).coerceIn(22f, 46f).sp, fontWeight = FontWeight.Bold,
                    maxLines = 1, letterSpacing = (-1).sp)
                Text(if (running) "Tap to pause" else "Tap to start", color = Color.White.copy(alpha = 0.85f), fontSize = 12.sp, maxLines = 1)
            }
        }
        return
    }
    BoxWithConstraints(
        Modifier.padding(pad).fillMaxSize().shadow(10.dp, shape).clip(shape)
            .background(Brush.verticalGradient(listOf(Color.White, Color(0xFFF0F0F5))))
            .then(if (running) Modifier.border(3.dp, Color(0xFF30D158), shape) else Modifier),
    ) {
        val boxH = maxHeight
        Row(Modifier.fillMaxSize().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            val s = min(boxH * 0.5f, 44.dp)
            if (img != null) Image(img, null, modifier = Modifier.size(s)) else TileIcon(icon, s, Color(0xFF1C1C1E))
            Spacer(Modifier.width(12.dp))
            Column {
                Text(time, color = Color(0xFF1C1C1E), fontSize = (boxH.value * 0.34f).coerceIn(16f, 30f).sp, fontWeight = FontWeight.Bold, maxLines = 1)
                if (tile.label.isNotEmpty()) Text(tile.label, color = Color(0xFF6E6E73), fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
            }
        }
    }
}

/** A slider two or more cells wide: a frosted bar with a white fill. Drag or tap to set it. */
@Composable
fun VolumeBar(tile: Tile, value: Int?, pad: Dp, shape: RoundedCornerShape, onSlide: ((Int) -> Unit)?) {
    var local by remember { mutableFloatStateOf(-1f) }
    val shown = if (local >= 0f) local else (value ?: 0).toFloat()
    // the same flat symbols as the control panel (a 3D emoji clashed with everything around it)
    val symbol = when (tile.widget?.control) {
        "mic" -> if (shown <= 0f) Icons.Filled.MicOff else Icons.Filled.Mic
        "brightness" -> Icons.Filled.LightMode
        "app_volume" -> Icons.Filled.Tune
        else -> when {
            shown <= 0f -> Icons.AutoMirrored.Filled.VolumeOff
            shown < 40f -> Icons.AutoMirrored.Filled.VolumeDown
            else -> Icons.AutoMirrored.Filled.VolumeUp
        }
    }
    val drag = Modifier
        .pointerInput(onSlide) {
            if (onSlide == null) return@pointerInput
            detectTapGestures { p -> onSlide((p.x / size.width * 100).toInt().coerceIn(0, 100)) }
        }
        .pointerInput(onSlide) {
            if (onSlide == null) return@pointerInput
            detectHorizontalDragGestures(
                onDragEnd = { if (local >= 0f) onSlide(local.toInt()); local = -1f },
                onDragCancel = { local = -1f },
            ) { change, _ ->
                change.consume()
                local = (change.position.x / size.width * 100).coerceIn(0f, 100f)
                onSlide(local.toInt())
            }
        }
    if (tile.rowSpan >= 2 && tile.colSpan >= 2) {
        // Square, like the mock-up: what it sets, the level in large type, a bar to drag at the bottom.
        val title = tile.label.ifEmpty {
            when (tile.widget?.control) { "mic" -> "Microphone"; "brightness" -> "Brightness"; "app_volume" -> "App volume"; else -> "PC volume" }
        }
        BoxWithConstraints(Modifier.padding(pad).fillMaxSize().glass(shape)) {
            val boxH = maxHeight
            Column(Modifier.fillMaxSize().padding(14.dp)) {
                Text(title, color = Color.White.copy(alpha = 0.85f), fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                Text("${shown.toInt()}%", color = Color.White, fontSize = (boxH.value * 0.2f).coerceIn(20f, 34f).sp, fontWeight = FontWeight.Bold, maxLines = 1)
                Spacer(Modifier.weight(1f))
                Box(Modifier.fillMaxWidth().height(min(boxH * 0.26f, 40.dp)).clip(RoundedCornerShape(12.dp))
                    .background(Color.White.copy(alpha = 0.25f)).then(drag)) {
                    Box(Modifier.fillMaxHeight().fillMaxWidth((shown / 100f).coerceIn(0f, 1f)).background(Color.White))
                    Icon(symbol, null, tint = Color(0xFF3A3A3C), modifier = Modifier.align(Alignment.CenterStart).padding(start = 10.dp).size(18.dp))
                }
            }
        }
        return
    }
    BoxWithConstraints(Modifier.padding(pad).fillMaxSize().glass(shape)) {
        val boxH = maxHeight
        val boxW = maxWidth
        Row(Modifier.fillMaxSize().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            val s = min(boxH * 0.42f, 28.dp)
            Icon(symbol, null, tint = Color.White, modifier = Modifier.size(s))
            Spacer(Modifier.width(12.dp))
            BoxWithConstraints(
                Modifier.weight(1f).height(min(boxH * 0.40f, 30.dp)).clip(CircleShape).background(Color.Black.copy(alpha = 0.22f))
                    .border(0.6.dp, Color.White.copy(alpha = 0.18f), CircleShape)
                    .pointerInput(onSlide) {
                        if (onSlide == null) return@pointerInput
                        detectTapGestures { p -> onSlide((p.x / size.width * 100).toInt().coerceIn(0, 100)) }
                    }
                    .pointerInput(onSlide) {
                        if (onSlide == null) return@pointerInput
                        detectHorizontalDragGestures(
                            onDragEnd = { if (local >= 0f) onSlide(local.toInt()); local = -1f },
                            onDragCancel = { local = -1f },
                        ) { change, _ ->
                            change.consume()
                            local = (change.position.x / size.width * 100).coerceIn(0f, 100f)
                            onSlide(local.toInt())
                        }
                    },
            ) {
                Box(Modifier.fillMaxHeight().fillMaxWidth((shown / 100f).coerceIn(0f, 1f)).clip(CircleShape).background(Color.White))
            }
            if (boxW > 220.dp) {
                Spacer(Modifier.width(12.dp))
                Text("${shown.toInt()}%", color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.width(42.dp), textAlign = androidx.compose.ui.text.style.TextAlign.End)
            }
        }
    }
}

/**
 * The Clock widget: a dark card with the clock face. Wider than high, the face sits on the left and the
 * day and date fill the rest (a lone white face wasted most of a wide card).
 */
@Composable
fun ClockCard(pad: Dp, shape: RoundedCornerShape) {
    BoxWithConstraints(
        Modifier.padding(pad).fillMaxSize().shadow(10.dp, shape).clip(shape)
            .background(Brush.verticalGradient(listOf(Color(0xFF2A2A30), Color(0xFF111114)))),
        contentAlignment = Alignment.Center,
    ) {
        val boxW = maxWidth
        val boxH = maxHeight
        if (boxW < boxH * 1.4f) {
            AnalogClock(Modifier.fillMaxSize().padding(10.dp), dark = true)
            return@BoxWithConstraints
        }
        var today by remember { androidx.compose.runtime.mutableLongStateOf(System.currentTimeMillis()) }
        androidx.compose.runtime.LaunchedEffect(Unit) {
            while (true) { kotlinx.coroutines.delay(60_000); today = System.currentTimeMillis() }
        }
        val day = remember(today) { java.text.SimpleDateFormat("EEEE", java.util.Locale.getDefault()).format(java.util.Date(today)) }
        val date = remember(today) { java.text.SimpleDateFormat("d", java.util.Locale.getDefault()).format(java.util.Date(today)) }
        val month = remember(today) { java.text.SimpleDateFormat("MMMM yyyy", java.util.Locale.getDefault()).format(java.util.Date(today)) }
        Row(Modifier.fillMaxSize().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            AnalogClock(Modifier.size(boxH - 28.dp), dark = true)
            Spacer(Modifier.width(18.dp))
            Column(Modifier.weight(1f)) {
                Text(day.uppercase(), color = Color(0xFFFF9500), fontSize = 13.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp, maxLines = 1)
                Text(date, color = Color.White, fontSize = (boxH.value * 0.36f).coerceIn(30f, 64f).sp, fontWeight = FontWeight.Bold,
                    maxLines = 1, letterSpacing = (-1).sp)
                Text(month, color = Color.White.copy(alpha = 0.6f), fontSize = 14.sp, fontWeight = FontWeight.Medium, maxLines = 1)
            }
        }
    }
}
