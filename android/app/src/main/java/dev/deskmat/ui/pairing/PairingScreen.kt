package dev.deskmat.ui.pairing

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.background
import androidx.compose.material.icons.filled.Apps
import androidx.compose.foundation.layout.width
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import dev.deskmat.ui.DeckViewModel

/** [onCancel] is set when pairing another PC from the settings: the deck of the current PC stays. */
@Composable
fun PairingScreen(vm: DeckViewModel, onCancel: (() -> Unit)? = null) {
    val ui by vm.pairingUi.collectAsStateWithLifecycle()
    BackHandler(enabled = onCancel != null) { onCancel?.invoke() }
    val scanLauncher = rememberLauncherForActivityResult(ScanContract()) { result ->
        result.contents?.let(vm::onQrScanned)
    }
    var showManual by rememberSaveable { mutableStateOf(false) }
    var host by rememberSaveable { mutableStateOf("") }
    var port by rememberSaveable { mutableStateOf("8765") }
    var code by rememberSaveable { mutableStateOf("") }

    val p = dev.deskmat.ui.ios.ios()
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(p.bg)
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 20.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Spacer(Modifier.height(18.dp))
        // The app icon, like an iPhone welcome screen.
        androidx.compose.foundation.Image(
            androidx.compose.ui.res.painterResource(dev.deskmat.R.mipmap.ic_launcher_legacy), "DeskMat",
            modifier = Modifier.size(104.dp),
        )
        Text(if (onCancel != null) "Add a PC" else "Welcome to DeskMat", fontSize = 32.sp, fontWeight = FontWeight.Bold,
            color = p.text, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        Text(
            if (onCancel != null) "Pair this phone with another PC." else "Your phone becomes a deck of buttons, a trackpad and a keyboard for your PC.",
            fontSize = 17.sp, color = p.sub, textAlign = androidx.compose.ui.text.style.TextAlign.Center,
            modifier = Modifier.widthIn(max = 440.dp),
        )
        Column(
            Modifier.widthIn(max = 520.dp).fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(p.cell)
                .padding(horizontal = 16.dp, vertical = 6.dp),
        ) {
            Step("1", "Connect this phone to the same Wi-Fi as your PC.")
            Box(Modifier.padding(start = 40.dp).fillMaxWidth().height(0.5.dp).background(p.sep))
            Step("2", "On the PC, open DeskMat (its icon is next to the clock), go to Phones and click Pair a phone.")
            Box(Modifier.padding(start = 40.dp).fillMaxWidth().height(0.5.dp).background(p.sep))
            Step("3", "Scan the code it shows. From then on the phone connects by itself.")
        }

        Spacer(Modifier.height(4.dp))
        Button(
            onClick = {
                scanLauncher.launch(
                    ScanOptions()
                        .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                        .setPrompt("Scan the code in DeskMat on your PC")
                        .setBeepEnabled(false)
                        .setOrientationLocked(false)
                )
            },
            enabled = !ui.busy,
            shape = RoundedCornerShape(14.dp),
            colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = p.blue, contentColor = Color.White),
            modifier = Modifier.widthIn(max = 520.dp).fillMaxWidth().height(54.dp),
        ) { Text("Scan the code", fontSize = 17.sp, fontWeight = FontWeight.SemiBold) }

        TextButton(onClick = { showManual = !showManual }, enabled = !ui.busy) {
            Text(if (showManual) "Hide" else "Enter the code instead", color = p.blue, fontSize = 17.sp)
        }

        if (showManual) {
            Column(
                Modifier.widthIn(max = 520.dp).fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(p.cell).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedTextField(
                    value = host, onValueChange = { host = it }, singleLine = true,
                    label = { Text("PC address (shown under the code)") }, modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = port, onValueChange = { port = it.filter(Char::isDigit).take(5) }, singleLine = true,
                    label = { Text("Port") }, modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                )
                OutlinedTextField(
                    value = code, onValueChange = { code = it.filter(Char::isDigit).take(6) }, singleLine = true,
                    label = { Text("6-digit code from the PC") }, modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                )
                Button(
                    onClick = { vm.pairManually(host, port, code) },
                    enabled = !ui.busy, shape = RoundedCornerShape(12.dp),
                    colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = p.blue, contentColor = Color.White),
                    modifier = Modifier.fillMaxWidth().height(48.dp),
                ) { Text("Pair", fontSize = 17.sp, fontWeight = FontWeight.SemiBold) }
            }
        }

        if (ui.busy) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp, color = p.blue)
                Spacer(Modifier.padding(6.dp))
                Text("Pairing…", color = p.text)
            }
        }
        ui.error?.let {
            Text(it, color = p.red, fontSize = 15.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                modifier = Modifier.widthIn(max = 520.dp))
        }
        Text(
            "No Wi-Fi? A USB cable works too: switch on USB debugging on the phone, plug it in, and pair " +
                "with the address 127.0.0.1.",
            color = p.sub, fontSize = 13.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center,
            modifier = Modifier.widthIn(max = 520.dp),
        )
        if (onCancel != null) {
            TextButton(onClick = onCancel, enabled = !ui.busy) { Text("Back to the deck", color = p.blue, fontSize = 17.sp) }
        }
    }
}

@Composable
private fun Step(n: String, text: String) {
    val p = dev.deskmat.ui.ios.ios()
    Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), verticalAlignment = Alignment.Top) {
        Box(Modifier.size(26.dp).clip(CircleShape).background(p.blue), contentAlignment = Alignment.Center) {
            Text(n, color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.width(14.dp))
        Text(text, color = p.text, fontSize = 16.sp, lineHeight = 21.sp)
    }
}
