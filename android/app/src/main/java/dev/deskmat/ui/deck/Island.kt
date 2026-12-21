package dev.deskmat.ui.deck

import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.basicMarquee
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.deskmat.data.model.LiveFace
import dev.deskmat.ui.icons.IconArt
import kotlinx.coroutines.delay

/** DeskMat's four colours: the logo's bars and the PC island's keys. */
val DeskMatKeys = listOf(Color(0xFF0A84FF), Color(0xFF30D158), Color(0xFFFF453A), Color(0xFFFFD60A))

/**
 * The music island at the top, like the iPhone's Dynamic Island: a black pill under the camera with the
 * cover spinning slowly on the left and DeskMat's four coloured bars on the right while the PC plays.
 * Tap it to open a card with the song on its own blurred cover and the buttons; it closes by itself after
 * a few seconds, or with another tap.
 */
@Composable
fun MusicIsland(face: LiveFace?, onMedia: (String) -> Unit, modifier: Modifier = Modifier) {
    face ?: return
    val title = face.label?.takeIf { it.isNotBlank() && it != "Nothing playing" } ?: return
    val playing = face.on == true
    var expanded by remember { mutableStateOf(false) }
    var touched by remember { mutableIntStateOf(0) }
    LaunchedEffect(expanded, touched) {
        if (expanded) {
            delay(7_000)
            expanded = false
        }
    }
    val art = liveImage(face.icon?.takeIf { it.startsWith("img:") })
    val ctx = LocalContext.current
    val app = face.app?.takeIf { it.isNotBlank() }
    val brand = remember(app) { app?.let { appBrand(ctx, it) } }
    val none = remember { MutableInteractionSource() }
    val shape = RoundedCornerShape(if (expanded) 34.dp else 20.dp)

    Box(
        modifier
            .padding(top = 3.dp)
            .shadow(if (expanded) 24.dp else 0.dp, shape)
            .clip(shape)
            .background(Color.Black)
            .border(0.6.dp, Color.White.copy(alpha = if (expanded) 0.10f else 0.07f), shape)
            .clickable(interactionSource = none, indication = null) { expanded = !expanded }
            .animateContentSize(spring(dampingRatio = 0.8f, stiffness = 380f)),
    ) {
        if (!expanded) {
            // The pill: the cover on the left, the bars on the right; the camera sits in the middle.
            Row(
                Modifier.height(32.dp).width(184.dp).padding(start = 5.dp, end = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Disc(art, 23.dp, playing)
                Spacer(Modifier.weight(1f))
                Bars(playing, height = 14.dp, bar = 3.dp)
            }
        } else {
            Box(Modifier.widthIn(min = 300.dp, max = 372.dp)) {
                // the cover itself, blurred, behind the card (Android 12 and newer; older phones get black)
                if (art != null) {
                    Image(art, null, contentScale = ContentScale.Crop,
                        modifier = Modifier.matchParentSize().scale(1.4f).blur(40.dp).graphicsLayer { alpha = 0.85f })
                }
                Box(Modifier.matchParentSize().background(
                    Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.45f), Color.Black.copy(alpha = 0.78f)))))
                Column(Modifier.fillMaxWidth().padding(start = 18.dp, end = 18.dp, top = 18.dp, bottom = 14.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Cover(art, 62.dp)
                        Spacer(Modifier.width(14.dp))
                        Column(Modifier.weight(1f)) {
                            if (app != null) Row(verticalAlignment = Alignment.CenterVertically) {
                                brand?.let { b -> IconArt.brandVector(ctx, b.slug)?.let {
                                    Icon(it, null, tint = Color.White.copy(alpha = 0.7f), modifier = Modifier.size(11.dp))
                                    Spacer(Modifier.width(5.dp))
                                } }
                                Text(app.uppercase(), color = Color.White.copy(alpha = 0.6f), fontSize = 10.5.sp,
                                    fontWeight = FontWeight.SemiBold, letterSpacing = 0.8.sp, maxLines = 1)
                            }
                            // long titles glide by instead of being cut off
                            Text(title, color = Color.White, fontSize = 17.sp, fontWeight = FontWeight.SemiBold, maxLines = 1,
                                modifier = Modifier.basicMarquee(initialDelayMillis = 1_200))
                            face.sub?.takeIf { it.isNotBlank() }?.let {
                                Text(it, color = Color.White.copy(alpha = 0.65f), fontSize = 13.sp, maxLines = 1,
                                    overflow = TextOverflow.Ellipsis)
                            }
                        }
                        Spacer(Modifier.width(10.dp))
                        Bars(playing, height = 20.dp, bar = 3.5.dp)
                    }
                    Spacer(Modifier.height(16.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
                        IslandButton(Icons.Filled.SkipPrevious, "Previous", 30.dp) { touched++; onMedia("prev") }
                        // play/pause: a white disc, the one big target
                        Box(
                            Modifier.size(56.dp).clip(CircleShape).background(Color.White)
                                .clickable { touched++; onMedia("play_pause") },
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(if (playing) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (playing) "Pause" else "Play",
                                tint = Color.Black, modifier = Modifier.size(32.dp))
                        }
                        IslandButton(Icons.Filled.SkipNext, "Next", 30.dp) { touched++; onMedia("next") }
                    }
                }
            }
        }
    }
}

/** The small cover in the pill: round, turning slowly while it plays, with a thin light ring. */
@Composable
private fun Disc(art: ImageBitmap?, size: Dp, playing: Boolean) {
    val spin = rememberInfiniteTransition(label = "disc")
    val turn by spin.animateFloat(0f, 360f, infiniteRepeatable(tween(9_000, easing = LinearEasing)), label = "turn")
    val mod = Modifier.size(size).graphicsLayer { rotationZ = if (playing) turn else 0f }.clip(CircleShape)
    Box(Modifier.size(size).border(1.dp, Color.White.copy(alpha = 0.18f), CircleShape), contentAlignment = Alignment.Center) {
        if (art != null) Image(art, null, contentScale = ContentScale.Crop, modifier = mod)
        else Box(mod.background(Brush.linearGradient(DeskMatKeys.take(2))), contentAlignment = Alignment.Center) {
            Icon(Icons.Filled.MusicNote, null, tint = Color.White, modifier = Modifier.size(size * 0.6f))
        }
    }
}

@Composable
private fun Cover(art: ImageBitmap?, size: Dp) {
    val shape = RoundedCornerShape(size * 0.22f)
    if (art != null) {
        Image(art, null, contentScale = ContentScale.Crop, modifier = Modifier.size(size).shadow(10.dp, shape).clip(shape))
    } else {
        Box(Modifier.size(size).clip(shape).background(Brush.linearGradient(DeskMatKeys.take(2))), contentAlignment = Alignment.Center) {
            Icon(Icons.Filled.MusicNote, null, tint = Color.White, modifier = Modifier.size(size * 0.55f))
        }
    }
}

/** DeskMat's four coloured bars: they bounce while it plays and rest as dots when paused. */
@Composable
private fun Bars(playing: Boolean, height: Dp, bar: Dp, modifier: Modifier = Modifier) {
    val t = rememberInfiniteTransition(label = "bars")
    val speeds = listOf(430, 560, 370, 510)
    Row(modifier.height(height), horizontalArrangement = Arrangement.spacedBy(bar * 0.85f), verticalAlignment = Alignment.CenterVertically) {
        speeds.forEachIndexed { i, ms ->
            val h by t.animateFloat(0.3f, 1f, infiniteRepeatable(tween(ms), RepeatMode.Reverse), label = "bar$i")
            val k = if (playing) h else 0f
            Box(Modifier.width(bar).height(bar + (height - bar) * k).clip(CircleShape).background(DeskMatKeys[i]))
        }
    }
}

@Composable
private fun IslandButton(icon: androidx.compose.ui.graphics.vector.ImageVector, desc: String, size: Dp, onClick: () -> Unit) {
    Icon(icon, desc, tint = Color.White, modifier = Modifier.clip(CircleShape).clickable(onClick = onClick).padding(8.dp).size(size))
}
