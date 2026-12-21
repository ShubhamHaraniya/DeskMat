package dev.deskmat.ui.deck

import android.view.HapticFeedbackConstants
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.style.TextOverflow
import kotlinx.coroutines.launch
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.random.Random

/**
 * Covers an idle deck. "dim" darkens it; "clock" shows a black screen with a small clock that moves
 * every minute, so no pixel stays lit in one place (OLED burn-in). Any touch wakes the deck (the
 * activity swallows that touch).
 */
@Composable
fun IdleOverlay(mode: String, deck: dev.deskmat.data.model.DeckSettings? = null, lock: LockActions = LockActions()) {
    if (mode == "lock") {
        LockScreen(deck ?: dev.deskmat.data.model.DeckSettings(), lock)
        return
    }
    if (mode == "dim") {
        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.78f)))
        return
    }
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            now = System.currentTimeMillis()
            delay(60_000 - now % 60_000 + 50)
        }
    }
    val time = remember(now) { SimpleDateFormat("HH:mm", Locale.ENGLISH).format(Date(now)) }
    val date = remember(now) { SimpleDateFormat("EEE d MMM", Locale.ENGLISH).format(Date(now)) }
    BoxWithConstraints(Modifier.fillMaxSize().background(Color.Black)) {
        val minute = now / 60_000
        val spot = remember(minute) { Random(minute).let { it.nextFloat() to it.nextFloat() } }
        val spanX = (maxWidth - 180.dp).coerceAtLeast(0.dp)
        val spanY = (maxHeight - 110.dp).coerceAtLeast(0.dp)
        val x = spanX * spot.first
        val y = spanY * spot.second
        Column(Modifier.offset(x, y), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(time, color = Color(0xFF8A8A8A), fontSize = 48.sp, fontWeight = FontWeight.Light)
            Text(date, color = Color(0xFF5A5A5A), fontSize = 14.sp)
            Text("Touch to wake", color = Color(0xFF3A3A3A), fontSize = 11.sp)
        }
    }
}

/** What the Lock Screen can do; empty defaults keep a preview harmless. */
data class LockActions(
    val music: dev.deskmat.data.model.LiveFace? = null,
    val pcName: String = "",
    val onWake: () -> Unit = {},
    val onMedia: (String) -> Unit = {},
    val onTrackpad: (() -> Unit)? = null,
    val onLockPc: (() -> Unit)? = null,
)

/**
 * Like the iPhone's Lock Screen (and the mock-up): the date and a large clock over the wallpaper, the PC's
 * rings under it, what the PC plays near the bottom, Trackpad and Lock PC in the corners. Swipe up (or tap)
 * to open; the screen follows the finger. The clock shifts a little every minute against burn-in.
 */
@Composable
private fun LockScreen(deck: dev.deskmat.data.model.DeckSettings, lock: LockActions) {
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            now = System.currentTimeMillis()
            delay(60_000 - now % 60_000 + 50)
        }
    }
    val vitals = LocalVitals.current
    androidx.compose.runtime.DisposableEffect(vitals) {
        vitals?.want("lock", true)
        onDispose { vitals?.want("lock", false) }
    }
    val frame by (vitals?.frame ?: NoFrame).collectAsState()
    val time = remember(now) { SimpleDateFormat("H:mm", Locale.ENGLISH).format(Date(now)) }
    val date = remember(now) { SimpleDateFormat("EEEE d MMMM", Locale.ENGLISH).format(Date(now)) }
    val minute = now / 60_000
    val shift = remember(minute) { Random(minute).let { (it.nextFloat() - 0.5f) to (it.nextFloat() - 0.5f) } }
    val scope = rememberCoroutineScope()
    val lift = remember { Animatable(0f) }
    val view = LocalView.current
    val wake = lock.onWake

    BoxWithConstraints(Modifier.fillMaxSize().background(Color.Black)) {
        val height = constraints.maxHeight.toFloat()
        Box(
            Modifier.fillMaxSize()
                .graphicsLayer { translationY = -lift.value; alpha = 1f - (lift.value / height).coerceIn(0f, 1f) * 0.6f }
                .pointerInput(Unit) {
                    detectVerticalDragGestures(
                        onDragEnd = {
                            scope.launch {
                                if (lift.value > height * 0.18f) {
                                    view.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                                    lift.animateTo(height, tween(220))
                                    wake()
                                } else lift.animateTo(0f, spring(dampingRatio = 0.7f))
                            }
                        },
                    ) { change, dy ->
                        change.consume()
                        scope.launch { lift.snapTo((lift.value - dy).coerceAtLeast(0f)) }
                    }
                }
                .pointerInput(Unit) { detectTapGestures(onTap = { wake() }) },
        ) {
            DeckWallpaper(deck.copy(look = "springboard", wallpaper = if (deck.wallpaper == "none") "graphite" else deck.wallpaper))
            Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.32f)))
            Column(
                Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).padding(top = 44.dp)
                    .offset(x = (shift.first * 16).dp, y = (shift.second * 14).dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Text(date, color = Color.White.copy(alpha = 0.92f), fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
                Text(time, color = Color.White.copy(alpha = 0.96f), fontSize = 104.sp, fontWeight = FontWeight.Bold,
                    letterSpacing = (-3).sp, lineHeight = 110.sp)
                // The PC at a glance: three small rings, like the iPhone's Lock Screen widgets.
                Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                    listOf(Triple("cpu.usage", "CPU", Color(0xFFFF375F)), Triple("gpu.usage", "GPU", Color(0xFFA3F700)),
                        Triple("ram.usage", "RAM", Color(0xFF30D8FF))).forEach { (key, name, color) ->
                        LockRing(frame.values[key], name, color)
                    }
                }
            }
            Column(
                Modifier.align(Alignment.BottomCenter).fillMaxWidth().windowInsetsPadding(WindowInsets.safeDrawing)
                    .padding(horizontal = 14.dp, vertical = 10.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                lock.music?.takeIf { !it.label.isNullOrBlank() && it.label != "Nothing playing" }?.let { m ->
                    LockMusic(m, lock.pcName, lock.onMedia)
                    Spacer(Modifier.height(18.dp))
                }
                Row(Modifier.fillMaxWidth().padding(horizontal = 26.dp), verticalAlignment = Alignment.CenterVertically) {
                    lock.onTrackpad?.let { go -> LockCorner(Icons.Filled.Mouse, "Trackpad") { go() } }
                    Spacer(Modifier.weight(1f))
                    lock.onLockPc?.let { go ->
                        LockCorner(Icons.Filled.Lock, "Lock the PC") {
                            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                            go()
                        }
                    }
                }
                Text("Swipe up to open", color = Color.White.copy(alpha = 0.8f), fontSize = 15.sp, modifier = Modifier.padding(top = 14.dp))
                Box(Modifier.padding(top = 10.dp).size(width = 134.dp, height = 5.dp)
                    .clip(RoundedCornerShape(3.dp)).background(Color.White.copy(alpha = 0.85f)))
            }
        }
    }
}

@Composable
private fun LockRing(value: Float?, name: String, color: Color) {
    Box(
        Modifier.size(58.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.16f)),
        contentAlignment = Alignment.Center,
    ) {
        androidx.compose.foundation.Canvas(Modifier.size(50.dp)) {
            val w = size.minDimension * 0.1f
            val inset = w / 2
            val box = androidx.compose.ui.geometry.Size(size.width - w, size.height - w)
            drawArc(Color.White.copy(alpha = 0.25f), 0f, 360f, false, androidx.compose.ui.geometry.Offset(inset, inset), box,
                style = androidx.compose.ui.graphics.drawscope.Stroke(w))
            drawArc(color, -90f, 360f * ((value ?: 0f) / 100f).coerceIn(0f, 1f), false,
                androidx.compose.ui.geometry.Offset(inset, inset), box,
                style = androidx.compose.ui.graphics.drawscope.Stroke(w, cap = androidx.compose.ui.graphics.StrokeCap.Round))
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(value?.let { "${it.toInt()}" } ?: "–", color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.Bold, lineHeight = 16.sp)
            Text(name, color = Color.White.copy(alpha = 0.8f), fontSize = 8.sp, fontWeight = FontWeight.SemiBold, lineHeight = 9.sp)
        }
    }
}

@Composable
private fun LockMusic(m: dev.deskmat.data.model.LiveFace, pcName: String, onMedia: (String) -> Unit) {
    val art = liveImage(m.icon?.takeIf { it.startsWith("img:") })
    val shape = RoundedCornerShape(26.dp)
    Row(
        Modifier.fillMaxWidth().clip(shape).background(Color.White.copy(alpha = 0.2f))
            .border(0.5.dp, Color.White.copy(alpha = 0.25f), shape).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (art != null) {
            androidx.compose.foundation.Image(art, null, contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = Modifier.size(50.dp).clip(RoundedCornerShape(12.dp)))
        } else {
            Box(Modifier.size(50.dp).clip(RoundedCornerShape(12.dp)).background(Color(0xFF2C2C2E)), contentAlignment = Alignment.Center) {
                Icon(Icons.Filled.MusicNote, null, tint = Color.White, modifier = Modifier.size(26.dp))
            }
        }
        Column(Modifier.weight(1f).padding(start = 12.dp)) {
            Text(m.label.orEmpty(), color = Color.White, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, maxLines = 1,
                overflow = TextOverflow.Ellipsis)
            val sub = listOfNotNull(m.sub?.takeIf { it.isNotBlank() }, pcName.takeIf { it.isNotBlank() }).joinToString(" · ")
            if (sub.isNotEmpty()) Text(sub, color = Color.White.copy(alpha = 0.7f), fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Icon(if (m.on == true) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (m.on == true) "Pause" else "Play",
            tint = Color.White, modifier = Modifier.clip(CircleShape).clickable { onMedia("play_pause") }.padding(8.dp).size(30.dp))
    }
}

@Composable
private fun LockCorner(icon: androidx.compose.ui.graphics.vector.ImageVector, desc: String, onClick: () -> Unit) {
    Box(
        Modifier.size(50.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.35f)).clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Icon(icon, desc, tint = Color.White, modifier = Modifier.size(24.dp)) }
}
