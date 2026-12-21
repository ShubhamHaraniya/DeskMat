package dev.deskmat.ui.settings

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.sp
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation

/** Asks for a 4-8 digit PIN. Used both to set the editing PIN and to unlock the editor. */
@Composable
fun PinDialog(title: String, message: String, error: String?, onSubmit: (String) -> Unit, onDismiss: () -> Unit) {
    var pin by remember { mutableStateOf("") }
    dev.deskmat.ui.ios.IosAlert(
        title = title, message = message,
        buttons = listOf(
            dev.deskmat.ui.ios.IosButton("Cancel", onClick = onDismiss),
            dev.deskmat.ui.ios.IosButton("OK", bold = true, enabled = pin.length >= 4, onClick = { onSubmit(pin) }),
        ),
        onDismiss = onDismiss,
    ) {
        Column {
            OutlinedTextField(
                value = pin,
                onValueChange = { pin = it.filter(Char::isDigit).take(8) },
                singleLine = true,
                label = { Text("PIN (4–8 digits)") },
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                isError = error != null,
            )
            if (error != null) Text(error, color = MaterialTheme.colorScheme.error, fontSize = 13.sp)
        }
    }
}
