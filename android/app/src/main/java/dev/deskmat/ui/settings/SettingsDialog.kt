package dev.deskmat.ui.settings

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.net.ConnState
import dev.deskmat.data.net.prettyFingerprint
import dev.deskmat.ui.DeckViewModel
import dev.deskmat.ui.UiPrefs
import dev.deskmat.ui.editor.ChoiceChips
import dev.deskmat.ui.shortcuts.TilePickerList

/** What each permission (set in the PC window under Phones) means, as the phone shows it. */
private val ROLE_TEXT = mapOf(
    "full" to "Press and edit",
    "press" to "Press buttons only (no editing)",
    "safe" to "Press buttons, but not ones that start programs, scripts or typing",
    "view" to "Look only",
)

@Composable
fun SettingsDialog(
    vm: DeckViewModel,
    pc: PairedPc,
    conn: ConnState,
    prefs: UiPrefs,
    onEditLayout: () -> Unit,
    onDismiss: () -> Unit,
) {
    var confirmUnpair by remember { mutableStateOf(false) }
    var settingPin by remember { mutableStateOf(false) }
    var pickingQuickTile by remember { mutableStateOf(false) }
    val hasPin by vm.hasEditPin.collectAsStateWithLifecycle()
    val pcs by vm.pcs.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    val quickTile by vm.quickTile.collectAsStateWithLifecycle()
    val config by vm.config.collectAsStateWithLifecycle()

    if (settingPin) {
        PinDialog(
            title = "Set editing PIN",
            message = "The PIN is asked before the layout editor opens on this phone. " +
                "After 5 wrong tries the editor stays locked for a while.",
            error = null,
            onSubmit = {
                vm.setEditPin(it)
                settingPin = false
            },
            onDismiss = { settingPin = false },
        )
        return
    }

    if (pickingQuickTile) {
        AlertDialog(
            onDismissRequest = { pickingQuickTile = false },
            title = { Text("Quick Settings button") },
            text = {
                Column {
                    Text("Pick the button it presses on ${pc.name}.", style = MaterialTheme.typography.bodySmall)
                    TilePickerList(config, onPick = {
                        vm.setQuickTile(it)
                        pickingQuickTile = false
                    })
                }
            },
            confirmButton = { TextButton(onClick = { pickingQuickTile = false }) { Text("Cancel") } },
        )
        return
    }

    if (confirmUnpair) {
        val connected = conn is ConnState.Connected
        AlertDialog(
            onDismissRequest = { confirmUnpair = false },
            title = { Text("Unpair from ${pc.name}?") },
            text = {
                Text(
                    if (connected) "The PC forgets this phone too. To connect again you need a new pairing code."
                    else "The PC is not connected, so it can't be told: also remove this phone in the DeskMat " +
                        "window on the PC (Phones). To connect again you need a new pairing code.",
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    confirmUnpair = false
                    onDismiss()
                    vm.unpair()
                }) { Text("Unpair") }
            },
            dismissButton = { TextButton(onClick = { confirmUnpair = false }) { Text("Cancel") } },
        )
        return
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Settings") },
        text = {
            Column(
                Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Button(onClick = onEditLayout, modifier = Modifier.fillMaxWidth(), enabled = role == "full") {
                    Text("Edit layout")
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(if (hasPin) "Editing is locked with a PIN" else "Editing is not locked", Modifier.weight(1f))
                    if (hasPin) {
                        TextButton(onClick = { vm.setEditPin(null) }) { Text("Remove") }
                    } else {
                        TextButton(onClick = { settingPin = true }) { Text("Set PIN") }
                    }
                }

                HorizontalDivider()
                Section("PCs")
                pcs.forEach { p ->
                    val current = p.key == pc.key
                    Row(
                        Modifier.fillMaxWidth().clickable(enabled = !current) {
                            vm.switchPc(p.key)
                            onDismiss()
                        }.padding(vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(p.name, fontWeight = if (current) FontWeight.Bold else FontWeight.Normal)
                            Text(
                                if (current) "Shown now" else "Tap to switch",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        if (current) Icon(Icons.Filled.CheckCircle, null, tint = MaterialTheme.colorScheme.primary)
                    }
                }
                TextButton(onClick = {
                    onDismiss()
                    vm.startAddingPc()
                }) { Text("Pair another PC") }

                HorizontalDivider()
                Info("Connection", when (conn) {
                    is ConnState.Connected -> "Connected via ${conn.host}:${pc.port}"
                    is ConnState.Connecting -> "Connecting to ${conn.host}…"
                    is ConnState.Searching -> "Looking for ${conn.name} on the Wi-Fi…"
                    is ConnState.Waiting -> "Retrying: ${conn.reason}"
                    is ConnState.Rejected -> conn.reason
                    ConnState.Idle -> "Idle"
                })
                Info("This phone may", ROLE_TEXT[role] ?: role)
                Info("Addresses", pc.hosts.joinToString(", "))
                Info("PC fingerprint", prettyFingerprint(pc.fingerprint))

                HorizontalDivider()
                Toggle("Vibrate on press", prefs.haptics, vm::setHaptics)
                Toggle("Keep screen on", prefs.keepScreenOn, vm::setKeepScreenOn)
                Toggle("Full screen (hide system bars)", prefs.immersive, vm::setImmersive)

                Section("When nobody touches the deck")
                ChoiceChips(
                    listOf(0 to "Never", 1 to "1 min", 5 to "5 min", 15 to "15 min", 30 to "30 min"),
                    prefs.idleMinutes,
                ) { vm.setIdle(it, prefs.idleMode) }
                if (prefs.idleMinutes > 0) {
                    ChoiceChips(listOf("clock" to "Black, moving clock", "dim" to "Just dim"), prefs.idleMode) {
                        vm.setIdle(prefs.idleMinutes, it)
                    }
                    Hint("A screen that shows the same buttons all day can burn in (OLED). Any touch wakes it.")
                }
                Toggle("Battery reminders (unplug at 80 %, charge at 20 %)", prefs.chargeReminder, vm::setChargeReminder)
                Hint("A phone that sits on its charger all the time wears its battery and can make it swell.")

                Section("Quick Settings button")
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        quickTile?.let { "Presses \"${it.label}\"" } ?: "Not set",
                        Modifier.weight(1f),
                    )
                    TextButton(onClick = { pickingQuickTile = true }) { Text("Choose") }
                    if (quickTile != null) TextButton(onClick = { vm.setQuickTile(null) }) { Text("Clear") }
                }
                Hint("Add the DeskMat button from the edit list of your quick settings panel. Home-screen " +
                    "widgets are added from the launcher's widget list.")

                HorizontalDivider()
                TextButton(onClick = { confirmUnpair = true }) {
                    Text("Unpair from ${pc.name}", color = MaterialTheme.colorScheme.error)
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Done") } },
    )
}

@Composable
private fun Section(text: String) {
    Text(text, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary)
}

@Composable
private fun Hint(text: String) {
    Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun Info(label: String, value: String) {
    Column {
        Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
        Text(value, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun Toggle(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(checked = checked, onCheckedChange = onChange)
    }
}
