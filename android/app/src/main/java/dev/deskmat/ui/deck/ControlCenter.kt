package dev.deskmat.ui.deck

import android.view.HapticFeedbackConstants
import androidx.activity.compose.BackHandler
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.luminance
import kotlinx.coroutines.launch
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.filled.VolumeOff
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.Bedtime
import androidx.compose.material.icons.filled.Bluetooth
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.DesktopWindows
import androidx.compose.material.icons.filled.Headphones
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.MicOff
import androidx.compose.material.icons.filled.Monitor
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.PowerSettingsNew
import androidx.compose.material.icons.filled.RestartAlt
import androidx.compose.material.icons.filled.Screenshot
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material.icons.filled.Speed
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.net.ConnState
import dev.deskmat.domain.DeckNav
import dev.deskmat.ui.DeckViewModel
import kotlinx.coroutines.delay
import kotlinx.serialization.json.put

private val ModuleShape = RoundedCornerShape(26.dp)
private val Blue = Color(0xFF0A84FF)
private val Green = Color(0xFF34C759)
private val Orange = Color(0xFFFF9F0A)
private val Red = Color(0xFFFF453A)

private fun Modifier.module(): Modifier = this
    .clip(ModuleShape)
    .background(Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.19f), Color.White.copy(alpha = 0.11f))))
    .border(0.8.dp, Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.34f), Color.White.copy(alpha = 0.06f))), ModuleShape)

/**
 * Control Center, like the iPhone's, for the PC: tap the deck's top bar or pull it down.
 * Connection, music, sound and screen, power, tools, and the way into editing and Settings.
 */
@Composable
fun ControlCenter(
    vm: DeckViewModel,
    pc: PairedPc,
    conn: ConnState,
    deck: DeckSettings,
    onClose: () -> Unit,
    onEdit: () -> Unit,
    onSettings: (route: String) -> Unit,
) {
    BackHandler(onBack = onClose)
    val view = LocalView.current
    val role by vm.role.collectAsStateWithLifecycle()
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val busy by vm.pcBusy.collectAsStateWithLifecycle()
    val ctl by vm.ctl.collectAsStateWithLifecycle()
    val config by vm.config.collectAsStateWithLifecycle()
    val shownProfileId by vm.shownProfileId.collectAsStateWithLifecycle()
    val connected = conn is ConnState.Connected
    val full = role == "full"
    val canPress = role == "full" || role == "press" || role == "safe"
    val canPad = role == "full" || role == "press"
    var cancelFor by remember { mutableIntStateOf(0) }              // seconds a shutdown can still be cancelled
    var showOutputs by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { view.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY) }
    LaunchedEffect(connected, full) { if (connected && full) vm.refreshPc() }
    DisposableEffect(connected) {
        vm.watchControls(connected)
        onDispose { vm.watchControls(false) }
    }
    LaunchedEffect(cancelFor) {
        if (cancelFor > 0) {
            delay(1_000)
            cancelFor -= 1
        }
    }
    val none = remember { MutableInteractionSource() }
    val c = ctl

    Box(
        Modifier.fillMaxSize()
            .pointerInput(Unit) {
                var pulled = 0f
                detectVerticalDragGestures(onDragStart = { pulled = 0f }, onDragEnd = { if (pulled < -70f) onClose() }) { _, dy -> pulled += dy }
            }
            .clickable(interactionSource = none, indication = null, onClick = onClose),
    ) {
        // The deck's wallpaper, blurred and darkened (the blur needs Android 12; older phones get it darker).
        DeckWallpaper(deck, Modifier.blur(36.dp))
        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.45f)))
        Column(
            Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp, vertical = 16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Column(
                Modifier.widthIn(max = 400.dp).fillMaxWidth().clickable(interactionSource = none, indication = null) {},
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                // ---- the phone's own buttons, top right, apart from the PC's ----
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
                    Text("DeskMat", color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                    Pill(Icons.Filled.Apps, "Arrange", enabled = full) { onEdit() }
                    Spacer(Modifier.width(10.dp))
                    Pill(Icons.Filled.Settings, "Settings") { onSettings("root") }
                }

                // ---- connection | now playing ----
                Row(Modifier.fillMaxWidth().height(168.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                    Column(
                        Modifier.weight(1f).fillMaxHeight().module().padding(14.dp),
                        verticalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            Round(Icons.Filled.Wifi, "Wi-Fi for phones", info?.on("lan_enabled") == true, Blue,
                                enabled = full && connected && busy == null) {
                                val on = info?.on("lan_enabled") == true
                                if (on && conn is ConnState.Connected && conn.host != "127.0.0.1") {
                                    vm.say("This phone is on Wi-Fi. Switch Wi-Fi off in Settings > This PC > Connection.")
                                } else vm.pcSetting("lan_enabled", !on)
                            }
                            Round(Icons.Filled.Bluetooth, "Bluetooth", c?.bluetooth == true, Blue,
                                enabled = canPress && connected && c?.bluetooth != null) {
                                val on = c?.bluetooth == true
                                vm.control("bluetooth", if (on) "Bluetooth is off on the PC" else "Bluetooth is on on the PC",
                                    optimistic = { it.copy(bluetooth = !on) }) { put("on", !on) }
                            }
                        }
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            val micOff = c?.micMuted == true
                            // white while it works, red with a slash when muted: grey read as "off" before
                            Round(if (micOff) Icons.Filled.MicOff else Icons.Filled.Mic, if (micOff) "Microphone muted" else "Microphone",
                                !micOff, Color.White, enabled = canPress && connected && c?.micMuted != null, offColor = Red) {
                                vm.control("mic", optimistic = { it.copy(micMuted = !micOff) })
                            }
                            val muted = c?.muted == true
                            Round(if (muted) Icons.AutoMirrored.Filled.VolumeOff else Icons.AutoMirrored.Filled.VolumeUp,
                                if (muted) "Sound muted" else "Sound", !muted, Color.White, enabled = canPress && connected && c?.muted != null,
                                offColor = Orange) {
                                vm.control("mute", optimistic = { it.copy(muted = !muted) })
                            }
                        }
                    }
                    NowPlaying(vm, c?.np, enabled = canPress && connected, modifier = Modifier.weight(1f).fillMaxHeight())
                }

                // ---- tools | brightness | volume ----
                Row(Modifier.fillMaxWidth().height(168.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                    Column(Modifier.weight(1f).fillMaxHeight(), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        Row(Modifier.weight(1f).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            Square(Icons.Filled.Mouse, "Trackpad", Modifier.weight(1f).fillMaxHeight(), enabled = canPad) { onClose(); vm.openTrackpad() }
                            Square(Icons.Filled.Keyboard, "Keyboard", Modifier.weight(1f).fillMaxHeight(), enabled = canPad) {
                                onClose(); vm.openTrackpad(keyboard = true)
                            }
                        }
                        Row(Modifier.weight(1f).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            Square(Icons.Filled.Screenshot, "Snip", Modifier.weight(1f).fillMaxHeight(), enabled = canPress && connected) {
                                vm.control("tool", "Draw a box on the PC's screen") { put("action", "screenshot") }
                            }
                            Square(Icons.Filled.DesktopWindows, "Desktop", Modifier.weight(1f).fillMaxHeight(), enabled = canPress && connected) {
                                vm.control("tool") { put("action", "desktop") }
                            }
                        }
                    }
                    Row(Modifier.weight(1f).fillMaxHeight(), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                        TallSlider(Icons.Filled.LightMode, "Brightness of the PC screen", c?.brightness,
                            enabled = canPress && connected, modifier = Modifier.weight(1f)) { vm.controlLevel("brightness", it) }
                        TallSlider(if (c?.muted == true) Icons.AutoMirrored.Filled.VolumeOff else Icons.AutoMirrored.Filled.VolumeUp,
                            "Volume of the PC", c?.volume, enabled = canPress && connected,
                            modifier = Modifier.weight(1f)) { vm.controlLevel("volume", it) }
                    }
                }

                // ---- where the sound goes ----
                val outputs = c?.outputs.orEmpty()
                if (outputs.isNotEmpty()) {
                    Column(Modifier.fillMaxWidth().module().animateContentSize()) {
                        val current = outputs.firstOrNull { it.default }
                        Row(
                            Modifier.fillMaxWidth().clickable(enabled = canPress) { showOutputs = !showOutputs }
                                .padding(horizontal = 16.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(Icons.Filled.Headphones, null, tint = Color.White, modifier = Modifier.size(22.dp))
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                Text("Sound plays on", color = Color.White.copy(alpha = 0.65f), fontSize = 12.sp)
                                Text(current?.name ?: "Choose", color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.SemiBold,
                                    maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = Color.White.copy(alpha = 0.6f))
                        }
                        if (showOutputs) outputs.forEach { o ->
                            Row(
                                Modifier.fillMaxWidth().clickable {
                                    showOutputs = false
                                    vm.control("output", "Sound plays on ${o.name}",
                                        optimistic = { s -> s.copy(outputs = s.outputs.map { it.copy(default = it.id == o.id) }) }) { put("device", o.id) }
                                }.padding(start = 50.dp, end = 16.dp, top = 10.dp, bottom = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(o.name, color = Color.White, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                                if (o.default) Icon(Icons.Filled.Check, "Now", tint = Blue, modifier = Modifier.size(20.dp))
                            }
                        }
                    }
                }

                // ---- power ----
                Row(
                    Modifier.fillMaxWidth().module().padding(horizontal = 12.dp, vertical = 12.dp),
                    horizontalArrangement = Arrangement.SpaceEvenly,
                ) {
                    Labeled(Icons.Filled.Lock, "Lock", enabled = canPress && connected) { vm.control("power", "The PC is locked") { put("action", "lock") } }
                    Labeled(Icons.Filled.Monitor, "Screen off", enabled = canPress && connected) { vm.control("power") { put("action", "display_off") } }
                    // hold to confirm (a ring fills): quicker than a pop-up and still no accidents
                    HoldLabeled(Icons.Filled.Bedtime, "Sleep", enabled = canPad && connected,
                        onTap = { vm.say("Hold Sleep to put the PC to sleep") }) { vm.control("power") { put("action", "sleep") } }
                    HoldLabeled(Icons.Filled.RestartAlt, "Restart", enabled = canPad && connected,
                        onTap = { vm.say("Hold Restart to restart the PC") }) {
                        cancelFor = 10
                        vm.control("power") { put("action", "restart") }
                    }
                    HoldLabeled(Icons.Filled.PowerSettingsNew, "Shut down", enabled = canPad && connected, tint = Red,
                        onTap = { vm.say("Hold Shut down to shut the PC down") }) {
                        cancelFor = 10
                        vm.control("power") { put("action", "shutdown") }
                    }
                }
                if (cancelFor > 0) {
                    Box(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Red)
                            .clickable {
                                cancelFor = 0
                                vm.control("power", "Cancelled") { put("action", "cancel_shutdown") }
                            }.padding(14.dp),
                        contentAlignment = Alignment.Center,
                    ) { Text("Cancel ($cancelFor)", color = Color.White, fontSize = 16.sp, fontWeight = FontWeight.SemiBold) }
                }

                // ---- keyboard light (laptops where DeskMat can set it) ----
                c?.kbd?.let { level ->
                    Row(
                        Modifier.fillMaxWidth().height(64.dp).module().padding(horizontal = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(Icons.Filled.Keyboard, null, tint = Color.White, modifier = Modifier.size(24.dp))
                        Text("Keyboard light", color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.padding(start = 12.dp).weight(1f))
                        // Off, 1, 2, 3: tap a level, like the brightness steps on a laptop.
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            (0..3).forEach { n ->
                                val on = n == level
                                Box(
                                    Modifier.size(width = 40.dp, height = 34.dp).clip(RoundedCornerShape(10.dp))
                                        .background(if (on) Color.White else Color.White.copy(alpha = 0.14f))
                                        .clickable(enabled = canPress && connected) {
                                            vm.control("kbd_light", optimistic = { it.copy(kbd = n) }) { put("value", n) }
                                        },
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Text(if (n == 0) "Off" else "$n", color = if (on) Color.Black else Color.White, fontSize = 14.sp,
                                        fontWeight = FontWeight.SemiBold)
                                }
                            }
                        }
                    }
                }

                // ---- more ----
                Row(Modifier.fillMaxWidth().height(64.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                    Wide(Icons.Filled.Speed, "Task Manager", Modifier.weight(1f).fillMaxHeight(), enabled = canPress && connected) {
                        vm.control("tool") { put("action", "taskmgr") }
                    }
                    Wide(Icons.Filled.ContentPaste, "PC clipboard", Modifier.weight(1f).fillMaxHeight(), enabled = canPress && connected) { vm.control("clipboard") }
                }

                // ---- profiles ----
                val profiles = config?.profiles.orEmpty()
                if (profiles.size > 1) {
                    val shown = DeckNav.profile(config, shownProfileId)?.id
                    Row(
                        Modifier.fillMaxWidth().module().horizontalScroll(rememberScrollState()).padding(10.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        profiles.forEach { p ->
                            val on = p.id == shown
                            Box(
                                Modifier.clip(RoundedCornerShape(50)).background(if (on) Color.White else Color.White.copy(alpha = 0.14f))
                                    .clickable { vm.pickProfile(p.id) }.padding(horizontal = 16.dp, vertical = 9.dp),
                            ) {
                                Text(p.name.ifEmpty { p.id }, color = if (on) Color.Black else Color.White, fontSize = 15.sp,
                                    fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal, maxLines = 1)
                            }
                        }
                    }
                }

                // ---- the PC ----
                Row(
                    Modifier.fillMaxWidth().module().clickable { onSettings("about") }.padding(horizontal = 14.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        Modifier.size(42.dp).clip(CircleShape).background(if (connected) Green else Orange),
                        contentAlignment = Alignment.Center,
                    ) { Icon(Icons.Filled.Computer, null, tint = Color.White, modifier = Modifier.size(22.dp)) }
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(info?.name?.ifEmpty { null } ?: pc.name, color = Color.White, fontSize = 16.sp, fontWeight = FontWeight.SemiBold,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(
                            when (conn) {
                                is ConnState.Connected -> if (conn.host == "127.0.0.1") "Connected with a cable" else "Connected over Wi-Fi"
                                is ConnState.Rejected -> "Not paired any more"
                                else -> "Connecting…"
                            },
                            color = Color.White.copy(alpha = 0.72f), fontSize = 13.sp,
                        )
                    }
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = Color.White.copy(alpha = 0.6f))
                }
                Text("Swipe up or tap outside to close", color = Color.White.copy(alpha = 0.5f), fontSize = 12.sp,
                    textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(top = 2.dp))
            }
        }
    }
}

@Composable
private fun NowPlaying(vm: DeckViewModel, np: dev.deskmat.data.model.CtlNowPlaying?, enabled: Boolean, modifier: Modifier) {
    Column(modifier.module().padding(14.dp), verticalArrangement = Arrangement.SpaceBetween) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(46.dp).clip(RoundedCornerShape(10.dp)).background(Color.White.copy(alpha = 0.18f)),
                contentAlignment = Alignment.Center,
            ) {
                val icon = np?.icon
                if (icon != null && icon.startsWith("img:")) TileIcon(icon, 46.dp, Color.White)
                else Icon(Icons.Filled.MusicNote, null, tint = Color.White.copy(alpha = 0.8f), modifier = Modifier.size(24.dp))
            }
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(np?.title?.ifEmpty { null } ?: "Not playing", color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
                    maxLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 17.sp)
                if (!np?.artist.isNullOrEmpty()) {
                    Text(np?.artist ?: "", color = Color.White.copy(alpha = 0.7f), fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
            Plain(Icons.Filled.SkipPrevious, "Previous", 30, enabled) { vm.control("media") { put("action", "prev") } }
            // play/pause on a white disc: the one big target
            Box(
                Modifier.size(46.dp).clip(CircleShape).background(Color.White.copy(alpha = if (enabled) 1f else 0.3f))
                    .clickable(enabled = enabled) {
                        val playing = np?.playing == true
                        vm.control("media", optimistic = { s -> s.copy(np = s.np?.copy(playing = !playing)) }) { put("action", "play_pause") }
                    },
                contentAlignment = Alignment.Center,
            ) {
                Icon(if (np?.playing == true) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (np?.playing == true) "Pause" else "Play",
                    tint = Color(0xFF1C1C1E), modifier = Modifier.size(28.dp))
            }
            Plain(Icons.Filled.SkipNext, "Next", 30, enabled) { vm.control("media") { put("action", "next") } }
        }
    }
}

/** A tall slider like iOS: the filled part grows from the bottom; drag or tap to set it. */
@Composable
private fun TallSlider(icon: ImageVector, label: String, value: Int?, enabled: Boolean, modifier: Modifier, onChange: (Int) -> Unit) {
    val change by rememberUpdatedState(onChange)
    val on by rememberUpdatedState(enabled)
    var dragging by remember { mutableStateOf<Int?>(null) }
    val shown = dragging ?: value ?: 0
    BoxWithConstraints(
        modifier.fillMaxHeight().clip(ModuleShape).background(Color.White.copy(alpha = 0.15f))
            .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown()
                    if (!on) return@awaitEachGesture
                    val h = size.height.toFloat().coerceAtLeast(1f)
                    // Drags move it from where it is (like iOS); a tap puts it where you tapped.
                    var level = ((1f - down.position.y / h) * 100f).coerceIn(0f, 100f)
                    dragging = level.toInt()
                    change(level.toInt())
                    while (true) {
                        val ev = awaitPointerEvent()
                        val p = ev.changes.firstOrNull() ?: break
                        if (!p.pressed) break
                        val dy = p.position.y - p.previousPosition.y
                        level = (level - dy / h * 100f).coerceIn(0f, 100f)
                        p.consume()
                        if (level.toInt() != dragging) {
                            dragging = level.toInt()
                            change(level.toInt())
                        }
                    }
                    dragging = null
                }
            },
    ) {
        val fill = maxHeight * (shown / 100f)
        Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(fill).background(Color.White.copy(alpha = if (enabled) 0.95f else 0.3f)))
        if (dragging != null) {
            Text("$shown%", color = if (shown > 82) Color(0xFF3A3A3C) else Color.White, fontSize = 15.sp, fontWeight = FontWeight.Bold,
                modifier = Modifier.align(Alignment.TopCenter).padding(top = 14.dp))
        }
        Icon(icon, label, tint = if (shown > 18) Color(0xFF3A3A3C) else Color.White,
            modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 14.dp).size(26.dp))
    }
}

/** A round switch: [onColor] when on; [offColor] (if given) when off, else frosted. A white disc gets a dark symbol. */
@Composable
private fun Round(icon: ImageVector, label: String, on: Boolean, onColor: Color, enabled: Boolean = true, offColor: Color? = null,
                  onClick: () -> Unit) {
    val bg = when {
        !enabled -> Color.White.copy(alpha = 0.08f)
        on -> onColor
        offColor != null -> offColor
        else -> Color.White.copy(alpha = 0.22f)
    }
    val ink = if (enabled && bg.luminance() > 0.6f) Color(0xFF1C1C1E) else Color.White.copy(alpha = if (enabled) 1f else 0.4f)
    Box(
        Modifier.size(54.dp).clip(CircleShape).background(bg).clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, label, tint = ink, modifier = Modifier.size(26.dp))
    }
}

@Composable
private fun Plain(icon: ImageVector, label: String, size: Int, enabled: Boolean, onClick: () -> Unit) {
    Icon(icon, label, tint = Color.White.copy(alpha = if (enabled) 1f else 0.4f),
        modifier = Modifier.clip(CircleShape).clickable(enabled = enabled, onClick = onClick).padding(4.dp).size(size.dp))
}

@Composable
private fun Labeled(icon: ImageVector, label: String, enabled: Boolean, tint: Color = Color.White, onClick: () -> Unit) {
    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(62.dp)) {
        Box(
            Modifier.size(48.dp).clip(CircleShape).background(Color.White.copy(alpha = if (enabled) 0.2f else 0.08f))
                .clickable(enabled = enabled, onClick = onClick),
            contentAlignment = Alignment.Center,
        ) { Icon(icon, label, tint = tint.copy(alpha = if (enabled) 1f else 0.4f), modifier = Modifier.size(24.dp)) }
        Text(label, color = Color.White.copy(alpha = if (enabled) 0.85f else 0.4f), fontSize = 11.sp, maxLines = 1,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 5.dp))
    }
}

/** A round frosted button for the top bar. */
@Composable
private fun Pill(icon: ImageVector, label: String, enabled: Boolean = true, onClick: () -> Unit) {
    Box(
        Modifier.size(40.dp).clip(CircleShape).background(Color.White.copy(alpha = if (enabled) 0.18f else 0.08f))
            .border(0.6.dp, Color.White.copy(alpha = 0.2f), CircleShape).clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Icon(icon, label, tint = Color.White.copy(alpha = if (enabled) 1f else 0.4f), modifier = Modifier.size(21.dp)) }
}

/** A wide button: the symbol and its name side by side. */
@Composable
private fun Wide(icon: ImageVector, label: String, modifier: Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    Row(
        modifier.module().clickable(enabled = enabled, onClick = onClick).padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = Color.White.copy(alpha = if (enabled) 1f else 0.4f), modifier = Modifier.size(24.dp))
        Spacer(Modifier.width(12.dp))
        Text(label, color = Color.White.copy(alpha = if (enabled) 0.95f else 0.4f), fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/**
 * A power button that runs only when held: a ring fills round it for about a second, then it runs.
 * A quick tap only says to hold it.
 */
@Composable
private fun HoldLabeled(icon: ImageVector, label: String, enabled: Boolean, tint: Color = Color.White, onTap: () -> Unit, onDone: () -> Unit) {
    val scope = rememberCoroutineScope()
    val view = LocalView.current
    val progress = remember { Animatable(0f) }
    val tap by rememberUpdatedState(onTap)
    val done by rememberUpdatedState(onDone)
    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(62.dp)) {
        Box(
            Modifier.size(48.dp).clip(CircleShape).background(Color.White.copy(alpha = if (enabled) 0.2f else 0.08f))
                .pointerInput(enabled) {
                    if (!enabled) return@pointerInput
                    awaitEachGesture {
                        awaitFirstDown()
                        var fired = false
                        val run = scope.launch {
                            progress.snapTo(0f)
                            progress.animateTo(1f, tween(950, easing = LinearEasing))
                            fired = true
                            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                            done()
                        }
                        waitForUpOrCancellation()
                        if (!fired) {
                            val short = progress.value < 0.2f
                            run.cancel()
                            scope.launch { progress.animateTo(0f, tween(220)) }
                            if (short) tap()
                        } else scope.launch { delay(400); progress.snapTo(0f) }
                    }
                },
            contentAlignment = Alignment.Center,
        ) {
            Canvas(Modifier.size(48.dp)) {
                val w = 3.dp.toPx()
                if (progress.value > 0f) drawArc(tint, -90f, 360f * progress.value, false,
                    topLeft = androidx.compose.ui.geometry.Offset(w / 2, w / 2),
                    size = androidx.compose.ui.geometry.Size(size.width - w, size.height - w),
                    style = androidx.compose.ui.graphics.drawscope.Stroke(w, cap = androidx.compose.ui.graphics.StrokeCap.Round))
            }
            Icon(icon, label, tint = tint.copy(alpha = if (enabled) 1f else 0.4f), modifier = Modifier.size(24.dp))
        }
        Text(label, color = Color.White.copy(alpha = if (enabled) 0.85f else 0.4f), fontSize = 11.sp, maxLines = 1,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 5.dp))
    }
}

@Composable
private fun Square(icon: ImageVector, label: String, modifier: Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    Column(
        modifier.module().clickable(enabled = enabled, onClick = onClick).padding(6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(icon, label, tint = Color.White.copy(alpha = if (enabled) 1f else 0.4f), modifier = Modifier.size(26.dp))
        Text(label, color = Color.White.copy(alpha = if (enabled) 0.9f else 0.4f), fontSize = 11.sp, maxLines = 1,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 5.dp))
    }
}
