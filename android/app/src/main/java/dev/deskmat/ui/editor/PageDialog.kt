package dev.deskmat.ui.editor

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import dev.deskmat.data.model.Page
import dev.deskmat.domain.LayoutOps

/** Page name, grid size, order, and delete. */
@Composable
fun PageDialog(vm: EditorViewModel, page: Page, index: Int, pageCount: Int, onDismiss: () -> Unit) {
    var confirmDelete by remember { mutableStateOf(false) }
    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("Delete \"${page.name}\"?") },
            text = { Text("Its ${page.tiles.size} tiles are deleted too. You can still undo before saving.") },
            confirmButton = {
                TextButton(onClick = {
                    vm.deletePage()
                    confirmDelete = false
                    onDismiss()
                }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancel") } },
        )
        return
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Page settings") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = page.name, onValueChange = vm::renamePage, singleLine = true,
                    label = { Text("Page name") }, modifier = Modifier.fillMaxWidth(),
                )
                SwitchRow(
                    "Folder page", page.folder,
                    hint = "Hidden from swiping; a tile with the \"Open folder\" action opens it",
                ) { vm.setPageFolder(it) }
                Text("Grid (tip: pinch the grid to change both at once)", style = MaterialTheme.typography.bodySmall)
                Stepper("Rows", page.rows, 1, LayoutOps.MAX_GRID) { vm.setGrid(it, page.cols) }
                Stepper("Columns", page.cols, 1, LayoutOps.MAX_GRID) { vm.setGrid(page.rows, it) }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { vm.movePage(-1) }, enabled = index > 0) { Text("◀ Move") }
                    OutlinedButton(onClick = { vm.movePage(1) }, enabled = index < pageCount - 1) { Text("Move ▶") }
                }
                TextButton(onClick = { confirmDelete = true }, enabled = pageCount > 1) {
                    Text("Delete page", color = MaterialTheme.colorScheme.error)
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Done") } },
    )
}
