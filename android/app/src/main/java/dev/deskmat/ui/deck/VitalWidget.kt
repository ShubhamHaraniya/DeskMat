package dev.deskmat.ui.deck

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import dev.deskmat.data.model.Tile
import dev.deskmat.data.model.WidgetSpec
import dev.deskmat.data.vitals.VitalsFormat
import dev.deskmat.data.vitals.VitalsFrame
import dev.deskmat.data.vitals.VitalsStore
import dev.deskmat.ui.theme.LocalDeckColors
import dev.deskmat.ui.theme.parseHexColor
import kotlinx.coroutines.delay
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.drawText
import kotlinx.coroutines.flow.MutableStateFlow
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.roundToInt

val LocalVitals = staticCompositionLocalOf<VitalsStore?> { null }

private val WarnColor = Color(0xFFFFB74D)
private val CritColor = Color(0xFFEF5350)
private val EmptyFrame = MutableStateFlow(VitalsFrame(0, emptyMap()))
private val EmptyMeta = MutableStateFlow(emptyMap<String, dev.deskmat.data.vitals.MetricMeta>())

/**
 * Live PC data drawn inside a tile: gauge, bar, graph or plain value; or a clock, or a slider.
 * [sliderValue] is a slider's position from the PC (0..100); [onSlide] makes the slider draggable.
 */
@Composable
fun VitalWidget(
    tile: Tile,
    spec: WidgetSpec,
    fg: Color,
    side: Dp,
    labelSize: TextUnit,
    showLabel: Boolean,
    sliderValue: Int? = null,
    onSlide: ((Int) -> Unit)? = null,
) {
    when (spec.type) {
        "clock" -> return ClockWidget(tile, spec, fg, side, labelSize, showLabel)
        "slider" -> return SliderWidget(tile, spec, fg, side, labelSize, showLabel, sliderValue, onSlide)
    }
    val store = LocalVitals.current
    val frame by (store?.frame ?: EmptyFrame).collectAsState()
    val metas by (store?.meta ?: EmptyMeta).collectAsState()
    val meta = metas[spec.metric]
    val value = frame.values[spec.metric]
    val unit = meta?.unit ?: ""
    val span = spec.span.coerceIn(10, VitalsStore.HISTORY)
    val history = if (spec.type == "graph") {
        remember(frame.seq, spec.metric, span) { store?.history(spec.metric, span) ?: FloatArray(0) }
    } else {
        null
    }
    val max = VitalsFormat.scaleMax(spec.max, meta?.max, value, history)
    val normal = parseHexColor(spec.color, LocalDeckColors.current.accent)
    val color = when (VitalsFormat.level(value, spec.warn, spec.crit)) {
        VitalsFormat.CRIT -> CritColor
        VitalsFormat.WARN -> WarnColor
        else -> normal
    }
    val text = value?.let { VitalsFormat.format(it, unit, spec.metric) } ?: "—"
    val label = if (showLabel) tile.label.ifEmpty { meta?.label ?: spec.metric } else ""
    val fraction = if (value == null) 0f else (value / max).coerceIn(0f, 1f)
    val density = LocalDensity.current
    val big = with(density) { (side * 0.22f).toSp() }
    val track = fg.copy(alpha = 0.15f)

    when (spec.type) {
        "bar" -> Column(
            Modifier.fillMaxSize().padding(horizontal = side * 0.1f),
            verticalArrangement = Arrangement.Center,
        ) {
            Row(verticalAlignment = Alignment.Bottom) {
                if (label.isNotEmpty()) {
                    Text(label, color = fg, fontSize = labelSize, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f))
                }
                Text(text, color = fg, fontSize = labelSize, fontWeight = FontWeight.Bold, maxLines = 1)
            }
            Spacer(Modifier.height(side * 0.06f))
            Canvas(Modifier.fillMaxWidth().height(side * 0.14f)) {
                val r = CornerRadius(size.height / 2, size.height / 2)
                drawRoundRect(track, cornerRadius = r)
                if (fraction > 0f) {
                    drawRoundRect(color, size = Size(maxOf(size.width * fraction, size.height), size.height), cornerRadius = r)
                }
            }
        }

        "graph" -> Box(Modifier.fillMaxSize()) {
            Canvas(Modifier.fillMaxSize().padding(top = side * 0.32f, bottom = side * 0.06f)) {
                val h = history ?: return@Canvas
                if (h.size < 2) return@Canvas
                val step = size.width / (span - 1).coerceAtLeast(1)
                val x0 = size.width - step * (h.size - 1)   // newest sample at the right edge
                val line = Path()
                val fill = Path()
                var started = false
                var lastX = x0
                h.forEachIndexed { i, v ->
                    if (v.isNaN()) return@forEachIndexed
                    val x = x0 + step * i
                    val y = size.height * (1f - (v / max).coerceIn(0f, 1f))
                    if (!started) {
                        line.moveTo(x, y)
                        fill.moveTo(x, size.height)
                        fill.lineTo(x, y)
                        started = true
                    } else {
                        line.lineTo(x, y)
                        fill.lineTo(x, y)
                    }
                    lastX = x
                }
                if (!started) return@Canvas
                fill.lineTo(lastX, size.height)
                fill.close()
                drawPath(fill, Brush.verticalGradient(listOf(color.copy(alpha = 0.45f), color.copy(alpha = 0.02f))))
                drawPath(line, color, style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round))
            }
            Row(
                Modifier.fillMaxWidth().padding(horizontal = side * 0.08f, vertical = side * 0.06f),
                verticalAlignment = Alignment.Top,
            ) {
                Text(label, color = fg.copy(alpha = 0.8f), fontSize = labelSize, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                Text(text, color = fg, fontSize = labelSize * 1.25f, fontWeight = FontWeight.Bold, maxLines = 1)
            }
        }

        "value" -> Column(
            Modifier.fillMaxSize().padding(4.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            Text(text, color = if (color == normal) fg else color, fontSize = big * 1.1f,
                fontWeight = FontWeight.Bold, maxLines = 1)
            if (label.isNotEmpty()) {
                Text(label, color = fg.copy(alpha = 0.75f), fontSize = labelSize, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
            }
        }

        else -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { // gauge
            Canvas(Modifier.fillMaxSize().padding(side * 0.1f)) {
                val stroke = side.toPx() * 0.085f
                val d = minOf(size.width, size.height) - stroke
                val topLeft = Offset((size.width - d) / 2, (size.height - d) / 2)
                val arc = Size(d, d)
                drawArc(track, 135f, 270f, false, topLeft, arc, style = Stroke(stroke, cap = StrokeCap.Round))
                if (fraction > 0f) {
                    drawArc(color, 135f, 270f * fraction, false, topLeft, arc, style = Stroke(stroke, cap = StrokeCap.Round))
                }
            }
            Text(text, color = fg, fontSize = big, fontWeight = FontWeight.Bold, maxLines = 1)
            if (label.isNotEmpty()) {
                Text(label, color = fg.copy(alpha = 0.75f), fontSize = labelSize * 0.9f, maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = side * 0.05f))
            }
        }
    }
}


/** The formats the clock widget knows (the PC window offers the same). */
val CLOCK_FORMATS = listOf("HH:mm", "HH:mm:ss", "h:mm a", "EEE d MMM")

@Composable
private fun ClockWidget(tile: Tile, spec: WidgetSpec, fg: Color, side: Dp, labelSize: TextUnit, showLabel: Boolean) {
    val pattern = spec.format?.takeIf { it in CLOCK_FORMATS } ?: "HH:mm"
    val format = remember(pattern) { SimpleDateFormat(pattern, Locale.ENGLISH) }
    val seconds = "ss" in pattern
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(seconds) {
        while (true) {
            now = System.currentTimeMillis()
            val step = if (seconds) 1_000L else 60_000L
            delay(step - now % step + 20)
        }
    }
    val text = remember(now, format) { format.format(Date(now)) }
    BoxWithConstraints(Modifier.fillMaxSize().padding(4.dp), contentAlignment = Alignment.Center) {
        // In the Springboard look a squarish clock is the iPhone's analogue Clock widget.
        if (LocalSpringboard.current && maxWidth / maxHeight in 0.6f..1.6f) {
            AnalogClock(Modifier.fillMaxSize())
            return@BoxWithConstraints
        }
        val density = LocalDensity.current
        val size = with(density) { minOf(maxHeight * 0.42f, maxWidth / (text.length * 0.62f).coerceAtLeast(1f)).toSp() }
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
            Text(text, color = fg, fontSize = size, fontWeight = FontWeight.Bold, maxLines = 1)
            if (showLabel && tile.label.isNotEmpty()) {
                Text(tile.label, color = fg.copy(alpha = 0.75f), fontSize = labelSize, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

private val CONTROL_NAMES = mapOf("volume" to "Volume", "mic" to "Microphone", "app_volume" to "App volume",
    "brightness" to "Brightness")

/**
 * A slider for volume, microphone, one app's volume or screen brightness on the PC. Drag along the
 * tile (across a wide tile, up a tall one). Positions go to the PC at most every 60 ms while dragging,
 * and once more on release.
 */
@Composable
private fun SliderWidget(
    tile: Tile,
    spec: WidgetSpec,
    fg: Color,
    side: Dp,
    labelSize: TextUnit,
    showLabel: Boolean,
    value: Int?,
    onSlide: ((Int) -> Unit)?,
) {
    val color = parseHexColor(spec.color, LocalDeckColors.current.accent)
    var dragging by remember { mutableStateOf<Int?>(null) }
    val shown = dragging ?: value
    val name = if (showLabel) tile.label.ifEmpty { CONTROL_NAMES[spec.control] ?: "" } else ""
    val send by rememberUpdatedState(onSlide)
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val wide = maxWidth >= maxHeight
        val gestures = if (onSlide == null) Modifier else Modifier.pointerInput(wide) {
            var lastSent = 0L
            var lastValue = -1
            fun at(x: Float, y: Float): Int {
                val f = if (wide) x / size.width else 1f - y / size.height
                return (f.coerceIn(0f, 1f) * 100).roundToInt()
            }
            fun push(v: Int, force: Boolean) {
                val now = System.currentTimeMillis()
                if (v != lastValue && (force || now - lastSent >= 60)) {
                    send?.invoke(v)
                    lastSent = now
                    lastValue = v
                }
            }
            awaitEachGesture {
                val down = awaitFirstDown()
                var v = at(down.position.x, down.position.y)
                dragging = v
                push(v, force = false)
                while (true) {
                    val event = awaitPointerEvent()
                    val change = event.changes.firstOrNull { it.id == down.id } ?: break
                    if (!change.pressed) break
                    change.consume()
                    v = at(change.position.x, change.position.y)
                    dragging = v
                    push(v, force = false)
                }
                push(v, force = true)
                dragging = null
            }
        }
        val part = (shown ?: 0) / 100f
        val track = fg.copy(alpha = 0.15f)
        Column(
            Modifier.fillMaxSize().then(gestures).padding(side * 0.08f),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(name, color = fg.copy(alpha = 0.85f), fontSize = labelSize, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                Text(shown?.let { "$it%" } ?: "—", color = fg, fontSize = labelSize, fontWeight = FontWeight.Bold, maxLines = 1)
            }
            Spacer(Modifier.height(side * 0.06f))
            val barModifier = if (wide) Modifier.fillMaxWidth().height(side * 0.16f) else Modifier.weight(1f).width(side * 0.22f)
            Canvas(barModifier) {
                val r = CornerRadius(minOf(size.width, size.height) / 2, minOf(size.width, size.height) / 2)
                drawRoundRect(track, cornerRadius = r)
                if (part > 0f) {
                    if (wide) {
                        drawRoundRect(color, size = Size(maxOf(size.width * part, size.height), size.height), cornerRadius = r)
                    } else {
                        val h = maxOf(size.height * part, size.width)
                        drawRoundRect(color, topLeft = Offset(0f, size.height - h), size = Size(size.width, h), cornerRadius = r)
                    }
                }
            }
        }
    }
}


/** The iPhone's Clock widget: a white face, numbers, black hands and an orange second hand. */
@Composable
fun AnalogClock(modifier: Modifier = Modifier, dark: Boolean = false) {
    val ink = if (dark) Color.White else Color(0xFF1C1C1E)
    val faint = if (dark) Color(0xFF5A5A60) else Color(0xFFB0B0B5)
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            now = System.currentTimeMillis()
            delay(1_000L - now % 1_000L + 5)
        }
    }
    val cal = remember(now) { java.util.Calendar.getInstance().apply { timeInMillis = now } }
    val sec = cal.get(java.util.Calendar.SECOND)
    val min = cal.get(java.util.Calendar.MINUTE) + sec / 60f
    val hour = (cal.get(java.util.Calendar.HOUR) + min / 60f)
    val measurer = androidx.compose.ui.text.rememberTextMeasurer()
    androidx.compose.foundation.Canvas(modifier) {
        val r = size.minDimension / 2f
        val c = center
        drawCircle(if (dark) Color(0xFF1C1C1E) else Color.White, r, c)
        for (i in 0 until 60) {
            val a = Math.toRadians(i * 6.0 - 90.0)
            val long = i % 5 == 0
            val outer = r * 0.94f
            val inner = r * (if (long) 0.86f else 0.9f)
            drawLine(
                if (long) ink else faint,
                androidx.compose.ui.geometry.Offset(c.x + inner * kotlin.math.cos(a).toFloat(), c.y + inner * kotlin.math.sin(a).toFloat()),
                androidx.compose.ui.geometry.Offset(c.x + outer * kotlin.math.cos(a).toFloat(), c.y + outer * kotlin.math.sin(a).toFloat()),
                strokeWidth = if (long) r * 0.025f else r * 0.012f,
            )
        }
        val style = androidx.compose.ui.text.TextStyle(color = ink, fontSize = (r * 0.17f / density).sp, fontWeight = FontWeight.SemiBold)
        for (n in 1..12) {
            val a = Math.toRadians(n * 30.0 - 90.0)
            val layout = measurer.measure(n.toString(), style)
            val d = r * 0.7f
            drawText(layout, topLeft = androidx.compose.ui.geometry.Offset(
                c.x + d * kotlin.math.cos(a).toFloat() - layout.size.width / 2f,
                c.y + d * kotlin.math.sin(a).toFloat() - layout.size.height / 2f))
        }
        fun hand(turns: Float, length: Float, width: Float, color: Color, back: Float = 0f) {
            val a = Math.toRadians(turns * 360.0 - 90.0)
            val dx = kotlin.math.cos(a).toFloat()
            val dy = kotlin.math.sin(a).toFloat()
            drawLine(color, androidx.compose.ui.geometry.Offset(c.x - dx * back, c.y - dy * back),
                androidx.compose.ui.geometry.Offset(c.x + dx * length, c.y + dy * length),
                strokeWidth = width, cap = androidx.compose.ui.graphics.StrokeCap.Round)
        }
        hand(hour / 12f, r * 0.5f, r * 0.07f, ink)
        hand(min / 60f, r * 0.78f, r * 0.05f, ink)
        hand(sec / 60f, r * 0.84f, r * 0.018f, Color(0xFFFF9500), back = r * 0.16f)
        drawCircle(Color(0xFFFF9500), r * 0.045f, c)
        drawCircle(if (dark) Color(0xFF1C1C1E) else Color.White, r * 0.018f, c)
    }
}
