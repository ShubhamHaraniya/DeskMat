package dev.deskmat.ui.editor

import androidx.compose.foundation.horizontalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.clickable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile
import dev.deskmat.domain.DeckNav
import dev.deskmat.ui.deck.TileFace
import dev.deskmat.ui.theme.LocalDeckColors

/** Bottom sheet for the selected tile: its look, what it does, and what a long press does. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TileInspector(vm: EditorViewModel, page: Page, tile: Tile, deck: DeckSettings, uploading: Boolean) {
    val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var tab by rememberSaveable { mutableStateOf("look") }
    var pickIcon by remember { mutableStateOf(false) }
    var pickOnIcon by remember { mutableStateOf(false) }
    val theme = LocalDeckColors.current
    val id = tile.id

    ModalBottomSheet(onDismissRequest = { vm.select(null) }, sheetState = sheet) {
        key(id) {
            Column(
                Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp)
                    .navigationBarsPadding().padding(bottom = 24.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(64.dp)) { TileFace(tile, deck) }
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(tile.label.ifEmpty { "(no name)" }, style = MaterialTheme.typography.titleLarge)
                        Text("${tile.colSpan}×${tile.rowSpan} · row ${tile.row + 1}, column ${tile.col + 1}",
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Text("Done", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.titleMedium,
                        modifier = Modifier.clip(androidx.compose.foundation.shape.RoundedCornerShape(10.dp))
                            .clickable { vm.select(null) }.padding(horizontal = 8.dp, vertical = 6.dp))
                }
                Spacer(Modifier.size(10.dp))
                dev.deskmat.ui.ios.IosSegmented(
                    listOf("look" to "Button", "action" to "Tap", "hold" to "Hold", "double" to "Double", "live" to "Live"),
                    tab,
                ) { tab = it }

                val draft = vm.state?.draft
                val pluginActions by vm.pluginActions.collectAsState()
                val targets = ActionTargets(
                    plugins = pluginActions,
                    folders = draft?.activeProfileOrFirst()?.pages.orEmpty().filter { it.folder }
                        .map { it.id to it.name.ifEmpty { it.id } },
                    profiles = draft?.profiles.orEmpty().map { it.id to it.name.ifEmpty { it.id } },
                )
                ProvideActionTargets(targets) {
                when (tab) {
                    "look" -> {
                        // what it opens first: the link or app is what people come here to change
                        key(tile.id) {
                            QuickOpens(tile.action, onChange = { a -> vm.updateTile(id, "action") { it.copy(action = a) } },
                                onMore = { tab = "action" })
                        }
                        SectionTitle("Label and icon")
                        OutlinedTextField(
                            value = tile.label, singleLine = true, label = { Text("Label") },
                            onValueChange = { v -> vm.updateTile(id, "label") { it.copy(label = v.take(40)) } },
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                            OutlinedButton(onClick = { pickIcon = true }) { Text("Change icon…") }
                            Spacer(Modifier.width(12.dp))
                            Text(iconDescription(tile.icon), style = MaterialTheme.typography.bodySmall)
                        }
                        SectionTitle("Label position")
                        ChoiceChips(
                            listOf("bottom" to "Below icon", "top" to "Above icon", "hidden" to "Hidden", "only" to "Label only"),
                            tile.labelPos,
                        ) { pos -> vm.updateTile(id) { it.copy(labelPos = pos) } }
                        SwitchRow("Bold label", tile.bold) { b -> vm.updateTile(id) { it.copy(bold = b) } }
                        SwitchRow("Custom icon size", tile.iconScale != null) { on ->
                            vm.updateTile(id) { it.copy(iconScale = if (on) deck.iconScale else null) }
                        }
                        tile.iconScale?.let { scale ->
                            SliderRow("Icon size", scale, 0.1f..0.85f, ::fmtPercent) { v ->
                                vm.updateTile(id, "iconScale") { it.copy(iconScale = v) }
                            }
                        }

                        SectionTitle("Colours")
                        ColorRow("Background", tile.bg, theme.tile) { c -> vm.updateTile(id) { it.copy(bg = c) } }
                        ColorRow("Gradient to (optional)", tile.bg2, theme.tile) { c -> vm.updateTile(id) { it.copy(bg2 = c) } }
                        ColorRow("Text and icon", tile.fg, theme.text) { c -> vm.updateTile(id) { it.copy(fg = c) } }
                        ColorRow("While pressed", tile.pressedBg, theme.tile) { c -> vm.updateTile(id) { it.copy(pressedBg = c) } }
                        ColorRow("Border", tile.border, theme.accent) { c -> vm.updateTile(id) { it.copy(border = c) } }
                        SliderRow("Border width", tile.borderWidth.toFloat(), 0f..8f, ::fmtDp, steps = 7) { v ->
                            vm.updateTile(id, "borderWidth") { it.copy(borderWidth = v.toInt()) }
                        }

                        if (DeckNav.isToggle(tile)) {
                            SectionTitle("While switched on")
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Box(Modifier.size(64.dp)) {
                                    TileFace(
                                        if (DeckNav.hasOnLook(tile)) DeckNav.onFace(tile) else tile, deck,
                                        outline = if (DeckNav.hasOnLook(tile)) null else theme.accent,
                                    )
                                }
                                Spacer(Modifier.width(12.dp))
                                Text(
                                    "Leave these empty to just outline the tile in the accent colour.",
                                    style = MaterialTheme.typography.bodySmall,
                                )
                            }
                            OutlinedTextField(
                                value = tile.onLabel, singleLine = true, label = { Text("Label when on (optional)") },
                                onValueChange = { v -> vm.updateTile(id, "onLabel") { it.copy(onLabel = v.take(40)) } },
                                modifier = Modifier.fillMaxWidth(),
                            )
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                                OutlinedButton(onClick = { pickOnIcon = true }) { Text("Icon when on…") }
                                Spacer(Modifier.width(8.dp))
                                if (tile.onIcon.isNotEmpty()) {
                                    TextButton(onClick = { vm.updateTile(id) { it.copy(onIcon = "") } }) { Text("Use the normal icon") }
                                }
                            }
                            ColorRow("Background when on", tile.onBg, theme.tile) { c -> vm.updateTile(id) { it.copy(onBg = c) } }
                        }

                        SectionTitle("Size")
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.horizontalScroll(rememberScrollState())) {
                            listOf(Triple(1, 1, "Small"), Triple(1, 2, "Wide"), Triple(2, 2, "Big"), Triple(2, 1, "Tall"), Triple(2, 4, "Large"))
                                .filter { (r, c, _) -> r <= page.rows && c <= page.cols }
                                .forEach { (r, c, n) ->
                                    FilterChip(selected = tile.rowSpan == r && tile.colSpan == c, onClick = { vm.resize(id, r, c) }, label = { Text(n) })
                                }
                            if (!page.dock && tile.widget == null) {
                                FilterChip(selected = false, onClick = { vm.toDock(id) }, label = { Text("Put in the dock") })
                            }
                        }
                        Stepper("Width", tile.colSpan, 1, page.cols - tile.col) { vm.resize(id, tile.rowSpan, it) }
                        Stepper("Height", tile.rowSpan, 1, page.rows - tile.row) { vm.resize(id, it, tile.colSpan) }

                        SectionTitle("Tile")
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(onClick = { vm.duplicate(id) }) { Text("Duplicate") }
                            OutlinedButton(onClick = { vm.copy(id) }) { Text("Copy") }
                            TextButton(onClick = { vm.delete(id) }) {
                                Text("Delete", color = MaterialTheme.colorScheme.error)
                            }
                        }
                    }
                    "live" -> {
                        SectionTitle("Live PC data")
                        WidgetEditor(tile.widget) { w -> vm.updateTile(id, "widget") { it.copy(widget = w) } }
                    }
                    "action" -> {
                        SectionTitle("When tapped")
                        SwitchRow(
                            "Ask before running", tile.confirm,
                            hint = "Shows \"Are you sure?\" first: for shutdown, closing apps and the like",
                        ) { b -> vm.updateTile(id) { it.copy(confirm = b) } }
                        Spacer(Modifier.size(6.dp))
                        key(tile.id) { ActionEditor(tile.action) { a -> vm.updateTile(id, "action") { it.copy(action = a) } } }
                    }
                    "double" -> {
                        SectionTitle("When tapped twice quickly")
                        Text(
                            "Optional. With a double-tap action, a single tap waits a moment " +
                                "(about 0.3 s) to see whether a second tap follows.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        Spacer(Modifier.size(6.dp))
                        key(tile.id) { ActionEditor(tile.doubleAction) { a -> vm.updateTile(id, "double") { it.copy(doubleAction = a) } } }
                    }
                    else -> {
                        SectionTitle("When held down (long press)")
                        Text(
                            "Optional. Tiles with a long-press action always trigger on release, " +
                                "so the phone can tell a tap from a hold.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        Spacer(Modifier.size(6.dp))
                        key(tile.id) { ActionEditor(tile.holdAction) { a -> vm.updateTile(id, "hold") { it.copy(holdAction = a) } } }
                    }
                }
                }
            }
        }
    }

    if (pickOnIcon) {
        IconPickerDialog(
            current = tile.onIcon,
            uploading = uploading,
            onPick = { icon ->
                vm.updateTile(id) { it.copy(onIcon = icon) }
                pickOnIcon = false
            },
            onPickImage = { uri -> vm.uploadImage(uri, id, onIcon = true) },
            onDismiss = { pickOnIcon = false },
        )
    }

    if (pickIcon) {
        IconPickerDialog(
            current = tile.icon,
            uploading = uploading,
            onPick = { icon ->
                vm.updateTile(id) { it.copy(icon = icon) }
                pickIcon = false
            },
            onPickImage = { uri -> vm.uploadImage(uri, id) },
            onDismiss = { pickIcon = false },
        )
    }
}

private fun iconDescription(icon: String) = when {
    icon.isEmpty() -> "No icon"
    icon.startsWith("mi:") -> "Icon: ${icon.removePrefix("mi:").replace('_', ' ')}"
    icon.startsWith("img:") -> "Custom image"
    icon.startsWith("si:") -> "Logo: ${icon.removePrefix("si:")}"
    else -> "Emoji / text: $icon"
}
