package dev.deskmat.ui.editor

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.unit.dp
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.ThemeSpec
import dev.deskmat.ui.theme.AmoledColors
import dev.deskmat.ui.theme.dynamicColorAvailable

/** Deck-wide look: theme, sizes, spacing, tile shape and touch behaviour. Changes preview live. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StyleSheet(vm: EditorViewModel, deck: DeckSettings, onDismiss: () -> Unit, onMessage: (String) -> Unit) {
    val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val clipboard = LocalClipboardManager.current
    fun set(key: String?, f: (DeckSettings) -> DeckSettings) = vm.updateDeck(key, f)

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = sheet) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp)
                .navigationBarsPadding().padding(bottom = 24.dp),
        ) {
            Text("Deck style", style = MaterialTheme.typography.titleLarge)

            SectionTitle("Look")
            ChoiceChips(
                listOf("springboard" to "Icons on a wallpaper", "classic" to "Classic coloured tiles"),
                selected = if (deck.springboard) "springboard" else "classic",
            ) { look -> set(null) { it.copy(look = look) } }

            SectionTitle("Theme")
            ChoiceChips(
                listOf("amoled" to "AMOLED black", "dark" to "Dark", "light" to "Light",
                    "dynamic" to "Material You", "custom" to "Custom"),
                selected = deck.theme.mode,
                enabled = { it != "dynamic" || dynamicColorAvailable() },
            ) { mode -> set(null) { it.copy(theme = it.theme.copy(mode = mode)) } }
            if (!dynamicColorAvailable()) {
                Text("Material You needs Android 12 or newer.", style = MaterialTheme.typography.bodySmall)
            }
            if (deck.theme.mode == "custom") {
                val c = deck.theme.custom
                ColorRow("Background", c.background, AmoledColors.background, allowDefault = false) { v ->
                    set(null) { it.copy(theme = it.theme.copy(custom = it.theme.custom.copy(background = v))) }
                }
                ColorRow("Tiles", c.tile, AmoledColors.tile, allowDefault = false) { v ->
                    set(null) { it.copy(theme = it.theme.copy(custom = it.theme.custom.copy(tile = v))) }
                }
                ColorRow("Text and icons", c.text, AmoledColors.text, allowDefault = false) { v ->
                    set(null) { it.copy(theme = it.theme.copy(custom = it.theme.custom.copy(text = v))) }
                }
                ColorRow("Accent", c.accent, AmoledColors.accent, allowDefault = false) { v ->
                    set(null) { it.copy(theme = it.theme.copy(custom = it.theme.custom.copy(accent = v))) }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 6.dp)) {
                OutlinedButton(onClick = {
                    clipboard.setText(AnnotatedString(DeckJson.encodeToString(ThemeSpec.serializer(), deck.theme)))
                    onMessage("Theme copied to the clipboard")
                }) { Text("Export theme") }
                OutlinedButton(onClick = {
                    val text = clipboard.getText()?.text.orEmpty()
                    val theme = runCatching { DeckJson.decodeFromString(ThemeSpec.serializer(), text) }.getOrNull()
                    val valid = theme != null &&
                        theme.mode in setOf("amoled", "dark", "light", "dynamic", "custom") &&
                        listOf(theme.custom.background, theme.custom.tile, theme.custom.text, theme.custom.accent)
                            .all { runCatching { android.graphics.Color.parseColor(it) }.isSuccess }
                    if (valid) {
                        set(null) { it.copy(theme = theme) }
                        onMessage("Theme imported")
                    } else {
                        onMessage("The clipboard does not hold a DeskMat theme")
                    }
                }) { Text("Import theme") }
            }

            SectionTitle("Sizes")
            SliderRow("Icon size", deck.iconScale, 0.1f..0.8f, ::fmtPercent) { v -> set("iconScale") { it.copy(iconScale = v) } }
            SliderRow("Label size", deck.labelScale, 0.06f..0.25f, ::fmtPercent) { v -> set("labelScale") { it.copy(labelScale = v) } }
            SliderRow("Corner radius", deck.tileRadius.toFloat(), 0f..40f, ::fmtDp) { v ->
                set("tileRadius") { it.copy(tileRadius = v.toInt()) }
            }
            SliderRow("Space between tiles", deck.tileSpacing.toFloat(), 0f..24f, ::fmtDp) { v ->
                set("tileSpacing") { it.copy(tileSpacing = v.toInt()) }
            }
            SliderRow("Padding around the grid", deck.pagePadding.toFloat(), 0f..32f, ::fmtDp) { v ->
                set("pagePadding") { it.copy(pagePadding = v.toInt()) }
            }

            SectionTitle("Tile shape")
            val shape = when {
                deck.tileAspect <= 0f -> "fill"
                deck.tileAspect == 1f -> "square"
                else -> "ratio"
            }
            ChoiceChips(listOf("fill" to "Fill the screen", "square" to "Square", "ratio" to "Custom ratio"), shape) { s ->
                set(null) {
                    it.copy(tileAspect = when (s) {
                        "fill" -> 0f
                        "square" -> 1f
                        else -> if (it.tileAspect > 0f && it.tileAspect != 1f) it.tileAspect else 1.5f
                    })
                }
            }
            if (shape == "ratio") {
                SliderRow("Width ÷ height", deck.tileAspect, 0.5f..2.5f, { String.format("%.2f", it) }) { v ->
                    set("tileAspect") { it.copy(tileAspect = (v * 20).toInt() / 20f) }
                }
            }

            SectionTitle("Behaviour")
            SwitchRow("Show labels", deck.showLabels) { b -> set(null) { it.copy(showLabels = b) } }
            SwitchRow("Vibrate on press", deck.haptics, "Can be overridden per phone in Settings") { b ->
                set(null) { it.copy(haptics = b) }
            }
            SwitchRow("Click sound", deck.clickSound, "Uses Android's touch sound setting") { b ->
                set(null) { it.copy(clickSound = b) }
            }
            SwitchRow("Keep screen on", deck.keepScreenOn) { b -> set(null) { it.copy(keepScreenOn = b) } }
            SwitchRow(
                "Trigger on touch-down", deck.fireOnDown,
                "Faster, but swiping between pages starting on a tile also presses it",
            ) { b -> set(null) { it.copy(fireOnDown = b) } }

            Text(
                "Changes preview live. Tap Save to send them to the PC.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
                modifier = Modifier.padding(top = 12.dp),
            )
        }
    }
}
