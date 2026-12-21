package dev.deskmat.ui.trackpad

import android.content.Context
import android.view.HapticFeedbackConstants
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.KeyboardHide
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material3.Icon
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.net.ConnState
import dev.deskmat.data.net.DeckConnection
import dev.deskmat.ui.DeckViewModel
import dev.deskmat.ui.deck.DeckWallpaper
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.min

/** Pointer speed and scroll direction, kept on this phone. */
internal class PadPrefs(ctx: Context) {
    private val sp = ctx.getSharedPreferences("trackpad", Context.MODE_PRIVATE)
    var speed: Float
        get() = sp.getFloat("speed", 1.6f)
        set(v) = sp.edit().putFloat("speed", v).apply()
    var natural: Boolean
        get() = sp.getBoolean("natural", true)
        set(v) = sp.edit().putBoolean("natural", v).apply()
}

/**
 * The phone as a trackpad and keyboard for the PC.
 *  - one finger: move the pointer (faster swipes go further)
 *  - tap: left click; two-finger tap or press and hold: right click
 *  - two fingers: scroll (keeps going a little after a flick)
 *  - double-tap and drag: drag (select text, move windows)
 *  - the buttons below: left and right button, held as long as you hold them
 */
@Composable
fun TrackpadScreen(vm: DeckViewModel, onClose: () -> Unit) {
    BackHandler(onBack = onClose)
    val conn by vm.connState.collectAsStateWithLifecycle()
    val config by vm.config.collectAsStateWithLifecycle()
    val deck = config?.deck ?: DeckSettings()
    val link = vm.input
    val ctx = LocalContext.current
    val prefs = remember { PadPrefs(ctx) }
    var speed by remember { mutableFloatStateOf(prefs.speed) }
    var natural by remember { mutableStateOf(prefs.natural) }
    var showTune by remember { mutableStateOf(false) }
    var typing by remember { mutableStateOf(vm.trackpadKeyboard) }
    val connected = conn is ConnState.Connected

    // The deck underneath gets no touches while the trackpad is open.
    Box(Modifier.fillMaxSize().pointerInput(Unit) { awaitEachGesture { awaitFirstDown(requireUnconsumed = false) } }) {
        DeckWallpaper(deck)
        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.35f)))
        Column(
            Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .imePadding()
                .padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            // ---- top bar ----
            Row(Modifier.fillMaxWidth().height(44.dp), verticalAlignment = Alignment.CenterVertically) {
                RoundButton(Icons.Filled.Close, "Close the trackpad", onClose)
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text("Trackpad", color = Color.White, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                    Text(
                        when (val c = conn) {
                            is ConnState.Connected -> c.server
                            is ConnState.Rejected -> "Not paired"
                            else -> "Connecting…"
                        },
                        color = if (connected) Color.White.copy(alpha = 0.7f) else Color(0xFFFFB74D), fontSize = 12.sp,
                    )
                }
                RoundButton(Icons.Filled.Tune, "Pointer speed", { showTune = !showTune }, on = showTune)
                Spacer(Modifier.width(8.dp))
                RoundButton(if (typing) Icons.Filled.KeyboardHide else Icons.Filled.Keyboard,
                    if (typing) "Hide the keyboard" else "Type on the PC", { typing = !typing }, on = typing)
            }

            if (showTune) {
                Column(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(Color.White.copy(alpha = 0.16f))
                        .border(0.5.dp, Color.White.copy(alpha = 0.3f), RoundedCornerShape(20.dp)).padding(horizontal = 16.dp, vertical = 10.dp),
                ) {
                    Text("Pointer speed", color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    Slider(
                        value = speed, valueRange = 0.6f..3.2f,
                        onValueChange = { speed = it }, onValueChangeFinished = { prefs.speed = speed },
                        colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = Color.White,
                            inactiveTrackColor = Color.White.copy(alpha = 0.25f)),
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("Natural scrolling", color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                            Text("The page follows your fingers, like on a phone", color = Color.White.copy(alpha = 0.65f), fontSize = 12.sp)
                        }
                        Switch(natural, { natural = it; prefs.natural = it },
                            colors = SwitchDefaults.colors(checkedTrackColor = Color(0xFF34C759)))
                    }
                }
            }

            // ---- the pad ----
            Pad(
                link = link, connected = connected, speed = speed, natural = natural,
                modifier = Modifier.weight(1f).fillMaxWidth(),
            )

            if (typing) KeyRow(link)

            // ---- buttons ----
            Row(Modifier.fillMaxWidth().height(64.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                HoldButton("Left", link, "left", Modifier.weight(1f))
                HoldButton("Right", link, "right", Modifier.weight(1f))
            }
        }
        if (typing) HiddenKeyboard(link, onDone = { typing = false })
    }
}

@Composable
private fun Pad(link: DeckConnection, connected: Boolean, speed: Float, natural: Boolean, modifier: Modifier) {
    val density = LocalDensity.current.density
    val view = LocalView.current
    val scope = rememberCoroutineScope()
    val speedNow by rememberUpdatedState(speed)
    val naturalNow by rememberUpdatedState(natural)
    var hint by remember { mutableStateOf(true) }
    val shape = RoundedCornerShape(28.dp)
    Box(
        modifier
            .clip(shape)
            .background(Color.White.copy(alpha = 0.14f))
            .border(0.5.dp, Color.White.copy(alpha = 0.32f), shape)
            .pointerInput(Unit) {
                var lastTapUp = 0L
                var lastTapAt = Offset.Zero
                var glide: Job? = null
                val slop = viewConfiguration.touchSlop
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    glide?.cancel()
                    hint = false
                    val t0 = down.uptimeMillis
                    // A second touch right after a tap, close to it: hold the button down and drag.
                    val dragging = t0 - lastTapUp < 300 && (down.position - lastTapAt).getDistance() < 80 * density
                    if (dragging) link.mouseButton("down")
                    var fingers = 1
                    var most = 1
                    var last = down.position
                    var lastT = t0
                    var travel = 0f
                    var started = false
                    var held = false
                    var scrolling = false
                    var vy = 0f
                    var vx = 0f
                    var upT = t0
                    while (true) {
                        val wait = if (!started && !held && !dragging && most == 1) 550 - (lastT - t0) else Long.MAX_VALUE
                        val ev = if (wait == Long.MAX_VALUE) awaitPointerEvent()
                        else withTimeoutOrNull(wait.coerceAtLeast(1)) { awaitPointerEvent() }
                        if (ev == null) {                       // held still: right click
                            held = true
                            link.mouseButton("click", "right")
                            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                            continue
                        }
                        val now = ev.changes.maxOf { it.uptimeMillis }
                        val pressed = ev.changes.filter { it.pressed }
                        ev.changes.forEach { it.consume() }
                        if (pressed.isEmpty()) {
                            upT = now
                            break
                        }
                        val at = Offset(pressed.sumOf { it.position.x.toDouble() }.toFloat() / pressed.size,
                            pressed.sumOf { it.position.y.toDouble() }.toFloat() / pressed.size)
                        if (pressed.size != fingers) {              // a finger came or went: no jump
                            fingers = pressed.size
                            most = maxOf(most, fingers)
                            last = at
                            lastT = now
                            continue
                        }
                        val d = at - last
                        val dt = (now - lastT).coerceAtLeast(1).toFloat()
                        last = at
                        lastT = now
                        travel += d.getDistance()
                        if (!started && travel > slop) started = true
                        if (!started || held) continue
                        val dxDp = d.x / density
                        val dyDp = d.y / density
                        if (fingers >= 2) {
                            scrolling = true
                            val dir = if (naturalNow) 1f else -1f
                            val wy = dyDp * 3.2f * dir
                            val wx = -dxDp * 3.2f * dir
                            vy = vy * 0.6f + (wy / dt) * 0.4f
                            vx = vx * 0.6f + (wx / dt) * 0.4f
                            link.pointer(0f, 0f, wy, wx)
                        } else if (!scrolling) {
                            // Faster swipes go further, like a laptop trackpad.
                            val v = hypot(dxDp, dyDp) / dt
                            val gain = speedNow * (1f + min(2.4f, maxOf(0f, v - 0.25f) * 1.6f))
                            link.pointer(dxDp * gain, dyDp * gain)
                        }
                    }
                    when {
                        dragging -> link.mouseButton("up")
                        scrolling -> if (abs(vy) > 0.08f || abs(vx) > 0.08f) {
                            // Keeps scrolling a little after a flick, slowing down.
                            var gy = vy
                            var gx = vx
                            glide = scope.launch {
                                while (isActive && (abs(gy) > 0.02f || abs(gx) > 0.02f)) {
                                    delay(16)
                                    link.pointer(0f, 0f, gy * 16f, gx * 16f)
                                    gy *= 0.92f
                                    gx *= 0.92f
                                }
                            }
                        }
                        !started && !held && upT - t0 < 350 -> {
                            if (most >= 2) {
                                link.mouseButton("click", "right")
                            } else {
                                link.mouseButton("click")
                                lastTapUp = upT
                                lastTapAt = down.position
                            }
                            view.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                        }
                    }
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        if (!connected) {
            Text("Waiting for the PC…", color = Color.White.copy(alpha = 0.8f), fontSize = 15.sp)
        } else if (hint) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Icon(Icons.Filled.Mouse, null, tint = Color.White.copy(alpha = 0.55f), modifier = Modifier.size(40.dp))
                listOf(
                    "Slide one finger to move",
                    "Tap to click · two fingers to scroll",
                    "Two-finger tap or hold to right-click",
                    "Double-tap and slide to drag",
                ).forEach { Text(it, color = Color.White.copy(alpha = 0.6f), fontSize = 13.sp) }
            }
        }
    }
}

@Composable
private fun HoldButton(label: String, link: DeckConnection, button: String, modifier: Modifier) {
    val view = LocalView.current
    var down by remember { mutableStateOf(false) }
    val shape = RoundedCornerShape(22.dp)
    Box(
        modifier
            .fillMaxSize()
            .clip(shape)
            .background(Color.White.copy(alpha = if (down) 0.34f else 0.16f))
            .border(0.5.dp, Color.White.copy(alpha = 0.32f), shape)
            .pointerInput(button) {
                detectTapGestures(onPress = {
                    down = true
                    link.mouseButton("down", button)
                    view.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                    tryAwaitRelease()
                    link.mouseButton("up", button)
                    down = false
                })
            },
        contentAlignment = Alignment.Center,
    ) { Text(label, color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.Medium) }
}

/** Keys a phone keyboard doesn't have. */
@Composable
private fun KeyRow(link: DeckConnection) {
    // label to key, or keys joined by "+" for a shortcut
    val keys = listOf(
        "Esc" to "esc", "Tab" to "tab", "←" to "left", "↑" to "up", "↓" to "down", "→" to "right",
        "Del" to "delete", "Win" to "lwin", "Copy" to "ctrl+c", "Paste" to "ctrl+v", "Undo" to "ctrl+z",
        "All" to "ctrl+a", "Alt+Tab" to "alt+tab",
    )
    val view = LocalView.current
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        keys.forEach { (label, spec) ->
            Box(
                Modifier.height(40.dp).clip(RoundedCornerShape(12.dp)).background(Color.White.copy(alpha = 0.18f))
                    .clickable {
                        if ('+' in spec) link.combo(spec.split('+')) else link.key(spec)
                        view.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                    }
                    .padding(horizontal = 14.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(label, color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.Medium)
            }
        }
    }
}

private const val PAD_TEXT = "  "

/**
 * An invisible text field that holds the phone keyboard open. Whatever the keyboard changes in it is
 * sent on: new letters are typed on the PC, removed ones become Backspace (also when the keyboard
 * corrects a word). It is emptied again now and then so Backspace always has something to remove.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun HiddenKeyboard(link: DeckConnection, onDone: () -> Unit) {
    val focus = remember { FocusRequester() }
    val keyboard = LocalSoftwareKeyboardController.current
    var value by remember { mutableStateOf(TextFieldValue(PAD_TEXT, TextRange(PAD_TEXT.length))) }
    LaunchedEffect(Unit) {
        focus.requestFocus()
        keyboard?.show()
    }
    DisposableEffect(Unit) { onDispose { keyboard?.hide() } }
    BasicTextField(
        value = value,
        onValueChange = { new ->
            val old = value.text
            if (new.text != old) {
                var p = 0
                while (p < old.length && p < new.text.length && old[p] == new.text[p]) p++
                repeat(old.length - p) { link.key("backspace") }
                link.typeText(new.text.substring(p))
            }
            value = if (new.composition == null && (new.text.length < 2 || new.text.length > 64 || '\n' in new.text))
                TextFieldValue(PAD_TEXT, TextRange(PAD_TEXT.length)) else new
        },
        textStyle = TextStyle(color = Color.Transparent, fontSize = 1.sp),
        keyboardOptions = KeyboardOptions(
            capitalization = KeyboardCapitalization.None,
            autoCorrectEnabled = false,
            keyboardType = KeyboardType.Text,
            imeAction = ImeAction.None,
        ),
        modifier = Modifier.size(1.dp).alpha(0f).focusRequester(focus),
    )
    // Closing the keyboard with the phone's back gesture ends typing too.
    var wasOpen by remember { mutableStateOf(false) }
    val imeOpen = WindowInsets.isImeVisible
    LaunchedEffect(imeOpen) {
        if (imeOpen) wasOpen = true else if (wasOpen) onDone()
    }
}

@Composable
private fun RoundButton(icon: ImageVector, description: String, onClick: () -> Unit, on: Boolean = false) {
    Icon(
        icon, description, tint = if (on) Color.Black else Color.White,
        modifier = Modifier.clip(CircleShape).background(if (on) Color.White else Color.White.copy(alpha = 0.18f))
            .clickable(onClick = onClick).padding(10.dp).size(20.dp),
    )
}
