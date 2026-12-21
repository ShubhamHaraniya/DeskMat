package dev.deskmat.ui.editor

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * Profiles: pick which one to edit, add / rename / delete, choose the one the deck opens with,
 * and the PC apps that switch the deck to it automatically.
 */
@Composable
fun ProfileDialog(vm: EditorViewModel, s: EditorState, onDismiss: () -> Unit) {
    val profile = s.draft.activeProfileOrFirst() ?: return
    var adding by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }

    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("Delete \"${profile.name.ifEmpty { profile.id }}\"?") },
            text = { Text("All ${profile.pages.size} of its pages are deleted too. You can still undo before saving.") },
            confirmButton = {
                TextButton(onClick = {
                    vm.deleteProfile()
                    confirmDelete = false
                }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancel") } },
        )
        return
    }
    if (adding) {
        var name by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { adding = false },
            title = { Text("New profile") },
            text = {
                OutlinedTextField(name, { name = it.take(40) }, singleLine = true, label = { Text("Name, e.g. Streaming") })
            },
            confirmButton = {
                TextButton(onClick = {
                    vm.addProfile(name)
                    adding = false
                }) { Text("Add") }
            },
            dismissButton = { TextButton(onClick = { adding = false }) { Text("Cancel") } },
        )
        return
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Profiles") },
        text = {
            Column(
                Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text("Editing", style = MaterialTheme.typography.bodySmall)
                ChoiceChips(
                    s.draft.profiles.map { p ->
                        p.id to (p.name.ifEmpty { p.id } + if (p.id == s.homeProfile) " ★" else "")
                    },
                    selected = profile.id,
                ) { vm.switchProfile(it) }
                OutlinedButton(onClick = { adding = true }) { Text("+ New profile") }
                HorizontalDivider()

                // Text fields keep what is typed; give them fresh state per profile.
                key(profile.id) {
                    OutlinedTextField(
                        value = profile.name, onValueChange = vm::renameProfile, singleLine = true,
                        label = { Text("Name") }, modifier = Modifier.fillMaxWidth(),
                    )
                    var apps by remember { mutableStateOf(profile.apps.joinToString("\n")) }
                    OutlinedTextField(
                        value = apps,
                        onValueChange = { text ->
                            apps = text
                            vm.setProfileApps(text.split('\n', ',', ';'))
                        },
                        label = { Text("Switch to it when these PC apps are in front") },
                        placeholder = { Text("obs64.exe\nphotoshop.exe") },
                        modifier = Modifier.fillMaxWidth().heightIn(min = 90.dp),
                    )
                    Text(
                        "One exe name per line (Task Manager → Details shows them). When you switch to " +
                            "another app, the deck goes back to the profile you picked.",
                        fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.7f),
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = vm::makeHome, enabled = profile.id != s.homeProfile) {
                        Text(if (profile.id == s.homeProfile) "★ Opens first" else "Open this first")
                    }
                    TextButton(onClick = { confirmDelete = true }, enabled = s.draft.profiles.size > 1) {
                        Text("Delete", color = MaterialTheme.colorScheme.error)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Done") } },
    )
}
