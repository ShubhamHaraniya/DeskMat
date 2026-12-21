package dev.deskmat.ui.editor

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.deskmat.ui.theme.parseHexColor
import java.util.Locale

@Composable
fun SectionTitle(text: String) {
    Text(
        text, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp),
    )
}

@Composable
fun SliderRow(
    label: String,
    value: Float,
    range: ClosedFloatingPointRange<Float>,
    format: (Float) -> String,
    steps: Int = 0,
    onChange: (Float) -> Unit,
) {
    Column(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(label, Modifier.weight(1f))
            Text(format(value), color = MaterialTheme.colorScheme.primary)
        }
        Slider(value = value.coerceIn(range.start, range.endInclusive), onValueChange = onChange,
            valueRange = range, steps = steps)
    }
}

@Composable
fun SwitchRow(label: String, checked: Boolean, hint: String? = null, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(label)
            if (hint != null) Text(hint, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
        }
        Switch(checked = checked, onCheckedChange = onChange)
    }
}

/** "Width  [-] 2 [+]" */
@Composable
fun Stepper(label: String, value: Int, min: Int, max: Int, onChange: (Int) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.width(72.dp))
        FilledTonalIconButton(onClick = { onChange(value - 1) }, enabled = value > min) { Text("−", fontSize = 20.sp) }
        Text("$value", Modifier.width(36.dp), fontSize = 18.sp, fontWeight = FontWeight.Bold,
            textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        FilledTonalIconButton(onClick = { onChange(value + 1) }, enabled = value < max) { Text("+", fontSize = 20.sp) }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun <T> ChoiceChips(options: List<Pair<T, String>>, selected: T, enabled: (T) -> Boolean = { true }, onSelect: (T) -> Unit) {
    // A few short choices: the iOS segmented control. More: rounded pills that wrap.
    if (options.size in 2..4 && options.sumOf { it.second.length } <= 34) {
        dev.deskmat.ui.ios.IosSegmented(options, selected, enabled, onSelect)
        return
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        options.forEach { (value, label) ->
            dev.deskmat.ui.ios.IosPill(label, value == selected, enabled(value)) { onSelect(value) }
        }
    }
}

/** A labelled colour swatch; tapping opens [ColorPickerDialog]. "" means "theme default". */
@Composable
fun ColorRow(label: String, hex: String, themeDefault: Color, allowDefault: Boolean = true, onChange: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable { open = true }.padding(vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label, Modifier.weight(1f))
        Text(if (hex.isBlank()) "Theme" else hex.uppercase(Locale.ROOT), fontSize = 13.sp,
            color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.7f))
        Spacer(Modifier.width(8.dp))
        Swatch(parseHexColor(hex, themeDefault), selected = false, size = 28)
    }
    if (open) {
        ColorPickerDialog(hex, allowDefault, onDismiss = { open = false }) {
            onChange(it)
            open = false
        }
    }
}

@Composable
private fun Swatch(color: Color, selected: Boolean, size: Int, onClick: (() -> Unit)? = null) {
    Box(
        Modifier
            .size(size.dp)
            .clip(CircleShape)
            .background(color)
            .border(if (selected) 3.dp else 1.dp, if (selected) MaterialTheme.colorScheme.primary else Color(0x55FFFFFF), CircleShape)
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier),
    )
}

val PALETTE = listOf(
    "#000000", "#212121", "#424242", "#757575", "#BDBDBD", "#FFFFFF",
    "#B71C1C", "#E53935", "#FF7043", "#FB8C00", "#FDD835", "#C0CA33",
    "#43A047", "#00897B", "#00ACC1", "#1E88E5", "#3949AB", "#5E35B1",
    "#8E24AA", "#D81B60", "#6D4C41", "#37474F", "#1DB954", "#5865F2",
)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ColorPickerDialog(initial: String, allowDefault: Boolean, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    var hex by remember { mutableStateOf(initial) }
    val valid = hex.isBlank() || runCatching { android.graphics.Color.parseColor(hex.trim()) }.isSuccess
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Choose a colour") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    PALETTE.forEach { c ->
                        Swatch(parseHexColor(c, Color.Black), selected = c.equals(hex, ignoreCase = true), size = 34) {
                            hex = c
                        }
                    }
                }
                OutlinedTextField(
                    value = hex, onValueChange = { hex = it.trim().take(9) }, singleLine = true,
                    label = { Text("Hex, e.g. #1E88E5 or #801E88E5") }, isError = !valid,
                )
                if (allowDefault) {
                    TextButton(onClick = { onPick("") }) { Text("Use theme colour") }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onPick(hex.trim()) }, enabled = valid) { Text("OK") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

internal fun fmtPercent(v: Float) = "${(v * 100).toInt()}%"
internal fun fmtDp(v: Float) = "${v.toInt()} dp"
