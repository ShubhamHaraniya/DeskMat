package dev.deskmat.ui.editor

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.deskmat.data.model.WidgetSpec
import dev.deskmat.data.vitals.MetricMeta
import dev.deskmat.data.vitals.VitalsFormat
import dev.deskmat.domain.VitalsPreset
import dev.deskmat.ui.deck.LocalVitals
import dev.deskmat.ui.theme.LocalDeckColors
import java.util.Locale

/** Turns a tile into a live gauge / bar / graph / number, a clock or a slider, and picks what it shows. */
@Composable
fun WidgetEditor(widget: WidgetSpec?, onChange: (WidgetSpec?) -> Unit) {
    val store = LocalVitals.current
    val metas = store?.meta?.collectAsState()?.value.orEmpty()
    val frame = store?.frame?.collectAsState()?.value
    var picking by remember { mutableStateOf(false) }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        ChoiceChips(
            listOf("" to "Off", "gauge" to "Gauge", "bar" to "Bar", "graph" to "Graph", "value" to "Number",
                "slider" to "Slider", "clock" to "Clock"),
            selected = widget?.type ?: "",
        ) { type ->
            when {
                type.isEmpty() -> onChange(null)
                type == "slider" -> onChange((widget ?: WidgetSpec()).copy(type = type, control = widget?.control ?: "volume"))
                type == "clock" -> onChange((widget ?: WidgetSpec()).copy(type = type, format = widget?.format ?: "HH:mm"))
                widget == null || widget.type == "slider" || widget.type == "clock" -> {
                    val metric = if (metas.isEmpty() || "cpu.usage" in metas) "cpu.usage" else metas.keys.first()
                    val (warn, crit) = if (type == "graph") null to null else VitalsPreset.thresholds(metric)
                    onChange(WidgetSpec(type = type, metric = metric, warn = warn, crit = crit))
                }
                else -> onChange(widget.copy(type = type))
            }
        }
        if (widget == null) {
            Text(
                "Show live PC data (CPU, GPU, RAM, temperatures, network…) on this tile instead of its icon. " +
                    "The tile can still have a tap action. A slider sets volume or brightness; a clock shows the time.",
                style = MaterialTheme.typography.bodySmall,
            )
            return@Column
        }
        if (widget.type == "clock") {
            SectionTitle("Format")
            ChoiceChips(
                listOf("HH:mm" to "14:05", "HH:mm:ss" to "14:05:09", "h:mm a" to "2:05 PM", "EEE d MMM" to "Mon 3 Feb"),
                selected = widget.format ?: "HH:mm",
            ) { onChange(widget.copy(format = it)) }
            Text("Shows this phone's time; it needs no PC.", style = MaterialTheme.typography.bodySmall)
            return@Column
        }
        if (widget.type == "slider") {
            SectionTitle("Controls")
            ChoiceChips(
                listOf("volume" to "PC volume", "mic" to "Microphone", "app_volume" to "One app", "brightness" to "Screen brightness"),
                selected = widget.control ?: "volume",
            ) { onChange(widget.copy(control = it)) }
            if (widget.control == "app_volume") {
                OutlinedTextField(
                    value = widget.app.orEmpty(),
                    onValueChange = { onChange(widget.copy(app = it.trim().take(80))) },
                    singleLine = true,
                    label = { Text("App, like spotify.exe") },
                    isError = widget.app.isNullOrBlank(),
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            if (widget.control == "brightness") {
                Text("Brightness works on laptop screens and on monitors that allow it (DDC/CI).",
                    style = MaterialTheme.typography.bodySmall)
            }
            ColorRow("Colour", widget.color, LocalDeckColors.current.accent) { onChange(widget.copy(color = it)) }
            Text("Drag along the tile to set it. The tile shows the PC's current level.", style = MaterialTheme.typography.bodySmall)
            return@Column
        }

        val meta = metas[widget.metric]
        SectionTitle("Shows")
        Row(verticalAlignment = Alignment.CenterVertically) {
            OutlinedButton(onClick = { picking = true }) { Text(meta?.label ?: widget.metric) }
            Spacer(Modifier.width(12.dp))
            val v = frame?.values?.get(widget.metric)
            Text(
                if (v != null) "now ${VitalsFormat.format(v, meta?.unit ?: "", widget.metric)}"
                else if (metas.isEmpty()) "not connected" else "no value",
                style = MaterialTheme.typography.bodySmall,
            )
        }
        if (metas.isNotEmpty() && meta == null) {
            Text("This PC does not report \"${widget.metric}\" right now.", color = MaterialTheme.colorScheme.error,
                style = MaterialTheme.typography.bodySmall)
        }
        if (widget.metric == "cpu.temp" || widget.metric == "cpu.power" || widget.metric == "cpu.clock") {
            Text("CPU temperature, power and clock need LibreHardwareMonitor running on the PC (see README).",
                style = MaterialTheme.typography.bodySmall)
        }

        SectionTitle("Colours")
        ColorRow("Normal colour", widget.color, LocalDeckColors.current.accent) { onChange(widget.copy(color = it)) }
        Text(
            "Amber at the warning level, red at the critical level. Set critical below warning " +
                "when low values are bad (battery, free space).",
            style = MaterialTheme.typography.bodySmall,
        )
        // Fields restart from the new values when another metric is picked.
        key(widget.metric) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FloatField("Warning", widget.warn, Modifier.weight(1f)) { onChange(widget.copy(warn = it)) }
                FloatField("Critical", widget.crit, Modifier.weight(1f)) { onChange(widget.copy(crit = it)) }
            }

            SectionTitle("Scale")
            val natural = meta?.max?.takeIf { it > 0f }
            FloatField(
                "Full scale (empty = ${natural?.let { VitalsFormat.format(it, meta?.unit ?: "") } ?: "automatic"})",
                widget.max,
                Modifier.fillMaxWidth(),
            ) { onChange(widget.copy(max = it?.takeIf { v -> v > 0f })) }
        }
        if (widget.type == "graph") {
            SliderRow("Time shown", widget.span.toFloat(), 10f..120f, { "${it.toInt()} s" }) {
                onChange(widget.copy(span = it.toInt()))
            }
        }
    }

    if (picking) {
        MetricPicker(metas, widget?.metric.orEmpty(), onDismiss = { picking = false }) { key ->
            picking = false
            val w = widget ?: return@MetricPicker
            val (warn, crit) = if (w.type == "graph") null to null else VitalsPreset.thresholds(key)
            onChange(w.copy(metric = key, warn = warn, crit = crit, max = null))
        }
    }
}

@Composable
private fun MetricPicker(metas: Map<String, MetricMeta>, current: String, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    var custom by remember { mutableStateOf(current) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("What to show") },
        text = {
            if (metas.isEmpty()) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Connect to the PC to see everything it can measure. You can also type a metric key:")
                    OutlinedTextField(custom, { custom = it.trim() }, singleLine = true, label = { Text("e.g. cpu.usage") })
                }
            } else {
                // Per-core loads make the list long; they go last.
                val sorted = metas.values.sortedBy { if (it.key.startsWith("cpu.core.")) 1 else 0 }
                val rows = sorted.mapIndexed { i, m ->
                    val header = when {
                        m.key.startsWith("cpu.core.") -> if (i > 0 && sorted[i - 1].key.startsWith("cpu.core.")) null else "CPU cores"
                        i == 0 || sorted[i - 1].group != m.group -> m.group
                        else -> null
                    }
                    header to m
                }
                LazyColumn(Modifier.heightIn(max = 460.dp)) {
                    items(rows, key = { it.second.key }) { (header, m) ->
                        Column {
                            if (!header.isNullOrEmpty()) {
                                Text(header, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.primary,
                                    fontSize = 13.sp, modifier = Modifier.padding(top = 10.dp, bottom = 2.dp))
                            }
                            Row(
                                Modifier.fillMaxWidth().clickable { onPick(m.key) }.padding(vertical = 8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(m.label, Modifier.weight(1f),
                                    fontWeight = if (m.key == current) FontWeight.Bold else FontWeight.Normal)
                                Text(m.key, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f))
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            if (metas.isEmpty()) TextButton(onClick = { onPick(custom) }, enabled = custom.isNotBlank()) { Text("Use") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

/** Number field that allows empty (= null). Keeps the user's typing while it doesn't parse. */
@Composable
private fun FloatField(label: String, value: Float?, modifier: Modifier, onChange: (Float?) -> Unit) {
    var text by remember { mutableStateOf(value?.let(::plain) ?: "") }
    OutlinedTextField(
        value = text,
        onValueChange = { s ->
            text = s.filter { it.isDigit() || it == '.' || it == '-' }.take(12)
            if (text.isEmpty()) onChange(null) else text.toFloatOrNull()?.let(onChange)
        },
        singleLine = true,
        label = { Text(label) },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        modifier = modifier,
    )
}

private fun plain(v: Float): String =
    if (v == v.toLong().toFloat()) v.toLong().toString() else String.format(Locale.ROOT, "%s", v)
