package dev.deskmat.ui.ios

import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog

/** iOS system colours, light or dark like the phone. */
data class IosPalette(
    val bg: Color, val cell: Color, val text: Color, val sub: Color, val sep: Color,
    val blue: Color, val red: Color, val green: Color, val fill: Color, val alert: Color,
)

val IosLight = IosPalette(Color(0xFFF2F2F7), Color.White, Color.Black, Color(0xFF8A8A8E), Color(0xFFD1D1D6),
    Color(0xFF007AFF), Color(0xFFFF3B30), Color(0xFF34C759), Color(0xFFE5E5EA), Color(0xFFF2F2F2))
val IosDark = IosPalette(Color.Black, Color(0xFF1C1C1E), Color.White, Color(0xFF8D8D93), Color(0xFF38383A),
    Color(0xFF0A84FF), Color(0xFFFF453A), Color(0xFF30D158), Color(0xFF2C2C2E), Color(0xFF2C2C2E))

/** Light or dark like the rest of the app (the deck's colours in Settings > Look). */
@Composable
fun ios(): IosPalette = if (androidx.compose.material3.MaterialTheme.colorScheme.background.luminance() > 0.5f) IosLight else IosDark

/** A button of an [IosAlert]. */
data class IosButton(val text: String, val bold: Boolean = false, val destructive: Boolean = false, val enabled: Boolean = true, val onClick: () -> Unit)

/**
 * An alert like iOS: a small rounded card in the middle, centred title and message, and the buttons
 * along the bottom (side by side when there are two).
 */
@Composable
fun IosAlert(
    title: String,
    message: String? = null,
    buttons: List<IosButton>,
    onDismiss: () -> Unit,
    content: (@Composable () -> Unit)? = null,
) {
    val p = ios()
    Dialog(onDismissRequest = onDismiss) {
        Column(
            Modifier.width(280.dp).shadow(24.dp, RoundedCornerShape(16.dp)).clip(RoundedCornerShape(16.dp)).background(p.alert),
        ) {
            Column(Modifier.fillMaxWidth().padding(start = 18.dp, end = 18.dp, top = 20.dp, bottom = 18.dp),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Text(title, color = p.text, fontSize = 17.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
                if (message != null) {
                    Text(message, color = p.text, fontSize = 13.sp, lineHeight = 17.sp, textAlign = TextAlign.Center,
                        modifier = Modifier.padding(top = 4.dp))
                }
                if (content != null) Box(Modifier.fillMaxWidth().padding(top = 12.dp)) { content() }
            }
            Box(Modifier.fillMaxWidth().height(0.5.dp).background(p.sep))
            if (buttons.size == 2) {
                Row(Modifier.fillMaxWidth().height(46.dp)) {
                    AlertButton(buttons[0], Modifier.weight(1f).fillMaxHeight())
                    Box(Modifier.width(0.5.dp).fillMaxHeight().background(p.sep))
                    AlertButton(buttons[1], Modifier.weight(1f).fillMaxHeight())
                }
            } else {
                buttons.forEachIndexed { i, b ->
                    if (i > 0) Box(Modifier.fillMaxWidth().height(0.5.dp).background(p.sep))
                    AlertButton(b, Modifier.fillMaxWidth().height(46.dp))
                }
            }
        }
    }
}

@Composable
private fun AlertButton(b: IosButton, modifier: Modifier) {
    val p = ios()
    Box(modifier.clickable(enabled = b.enabled, onClick = b.onClick), contentAlignment = Alignment.Center) {
        Text(
            b.text, fontSize = 17.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
            fontWeight = if (b.bold) FontWeight.SemiBold else FontWeight.Normal,
            color = (if (b.destructive) p.red else p.blue).copy(alpha = if (b.enabled) 1f else 0.35f),
        )
    }
}

/** The iOS segmented control: a grey capsule with a white pill that slides to the chosen part. */
@Composable
fun <T> IosSegmented(options: List<Pair<T, String>>, selected: T, enabled: (T) -> Boolean = { true }, onSelect: (T) -> Unit) {
    val p = ios()
    if (options.isEmpty()) return
    val index = options.indexOfFirst { it.first == selected }
    BoxWithConstraints(
        Modifier.fillMaxWidth().heightIn(min = 34.dp).clip(RoundedCornerShape(9.dp)).background(p.fill).padding(2.dp),
    ) {
        val part = maxWidth / options.size
        val x by animateDpAsState(part * index.coerceAtLeast(0), spring(dampingRatio = 0.85f, stiffness = 500f), label = "segment")
        if (index >= 0) {
            Box(
                Modifier.offset(x = x).width(part).height(30.dp).shadow(2.dp, RoundedCornerShape(7.dp))
                    .clip(RoundedCornerShape(7.dp)).background(if (p == IosDark) Color(0xFF636366) else Color.White),
            )
        }
        Row(Modifier.fillMaxWidth().height(30.dp)) {
            options.forEach { (value, label) ->
                val on = enabled(value)
                Box(
                    Modifier.weight(1f).fillMaxHeight().clip(RoundedCornerShape(7.dp)).clickable(enabled = on) { onSelect(value) },
                    contentAlignment = Alignment.Center,
                ) {
                    Text(label, color = p.text.copy(alpha = if (on) 1f else 0.35f), fontSize = 13.sp, maxLines = 1,
                        overflow = TextOverflow.Ellipsis, fontWeight = if (value == selected) FontWeight.SemiBold else FontWeight.Medium,
                        modifier = Modifier.padding(horizontal = 4.dp))
                }
            }
        }
    }
}

/** A row of rounded choices for longer lists: the chosen one is filled blue, like iOS filter pills. */
@Composable
fun IosPill(text: String, selected: Boolean, enabled: Boolean = true, onClick: () -> Unit) {
    val p = ios()
    Box(
        Modifier.clip(RoundedCornerShape(50)).background(if (selected) p.blue else p.fill)
            .clickable(enabled = enabled, onClick = onClick).padding(horizontal = 14.dp, vertical = 7.dp),
    ) {
        Text(text, color = (if (selected) Color.White else p.text).copy(alpha = if (enabled) 1f else 0.35f),
            fontSize = 14.sp, fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal, maxLines = 1)
    }
}
