package dev.deskmat.ui.editor

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Block
import androidx.compose.material.icons.filled.AddPhotoAlternate
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.filled.Search
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextOverflow
import dev.deskmat.R
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.Tile
import dev.deskmat.data.model.WidgetSpec
import dev.deskmat.ui.deck.SquircleIcon
import dev.deskmat.ui.deck.Wallpapers
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/** A ready-made button or widget in the Add sheet. Details (the address, the app…) are filled in next. */
data class TilePreset(
    val name: String,
    val hint: String,
    val label: String,
    val icon: String,
    val bg: String = "",
    val action: JsonObject? = null,
    val widget: WidgetSpec? = null,
    val rowSpan: Int = 1,
    val colSpan: Int = 1,
    val onLabel: String = "",
    val onIcon: String = "",
    val live: JsonObject? = null,
)

private fun act(type: String, vararg kv: Pair<String, String>) = buildJsonObject {
    put("type", type)
    kv.forEach { (k, v) -> put(k, v) }
}

val OwnPresets = listOf(
    TilePreset("Link", "Opens a website or app link", "Link", "mi:link", "#0A84FF", act("open_url", "url" to "https://")),
    TilePreset("App", "Starts a program", "App", "mi:apps", "#5E5CE6", act("launch", "path" to "")),
    TilePreset("File or folder", "Opens it on the PC", "Folder", "mi:folder", "#FF9F0A", act("open_path", "path" to "")),
    TilePreset("Keys", "Presses a keyboard shortcut", "Keys", "mi:keyboard", "#8E8E93",
        buildJsonObject { put("type", "hotkey"); putJsonArray("keys") {} }),
    TilePreset("Text", "Types a message", "Text", "mi:chat", "#30D158", buildJsonObject { put("type", "text"); put("text", "") }),
    TilePreset("Script", "Runs PowerShell, a .bat or a .py file", "Script", "mi:terminal", "#1C1C1E",
        act("script", "shell" to "powershell", "code" to "")),
)

val QuickPresets = listOf(
    TilePreset("Play / pause", "Music and videos", "Play", "mi:play_arrow", "#FF375F", act("media", "op" to "play_pause")),
    TilePreset("Next song", "", "Next", "mi:skip_next", "#FF375F", act("media", "op" to "next")),
    TilePreset("Mute mic", "Follows the real mic state", "Mic", "mi:mic", "#30D158",
        act("toggle", "sense" to "mic_mute"), onLabel = "Muted", onIcon = "mi:mic_off"),
    TilePreset("Lock PC", "", "Lock", "mi:lock", "#8E8E93", act("system", "op" to "lock")),
    TilePreset("Screenshot", "Windows + Shift + S", "Snip", "mi:screenshot", "#64D2FF",
        buildJsonObject { put("type", "hotkey"); putJsonArray("keys") { add(kotlinx.serialization.json.JsonPrimitive("win")); add(kotlinx.serialization.json.JsonPrimitive("shift")); add(kotlinx.serialization.json.JsonPrimitive("s")) } }),
    TilePreset("Focus timer", "Counts down 25 minutes", "Focus", "⏳", "", buildJsonObject { put("type", "timer"); put("seconds", 1500) }),
    TilePreset("Trackpad", "Mouse and keyboard for the PC", "Trackpad", "mi:mouse", "#0A84FF", buildJsonObject { put("type", "trackpad") }),
    TilePreset("Keyboard", "Type on the PC from the phone", "Keyboard", "mi:keyboard", "#F2F2F7",
        buildJsonObject { put("type", "trackpad"); put("keyboard", true) }),
    TilePreset("Settings", "Opens Settings on this phone", "Settings", "mi:settings", "#8E8E93", act("phone_settings")),
    TilePreset("Keyboard light up", "Brighter keyboard backlight", "Kbd light +", "mi:keyboard", "#FF9F0A", act("kbd_light", "op" to "up")),
    TilePreset("Keyboard light down", "Dimmer keyboard backlight", "Kbd light −", "mi:keyboard", "#5E5CE6", act("kbd_light", "op" to "down")),
)

val WidgetPresets = listOf(
    TilePreset("Clock", "The iPhone's clock face", "Clock", "mi:schedule", widget = WidgetSpec(type = "clock", format = "HH:mm"), rowSpan = 2, colSpan = 2),
    TilePreset("PC rings", "CPU, GPU and memory", "PC", "mi:speed", widget = WidgetSpec(type = "rings", metric = "cpu.usage"), rowSpan = 2, colSpan = 2),
    TilePreset("Music", "What the PC plays, with buttons", "Music", "mi:music_note", "",
        act("media", "op" to "play_pause"), rowSpan = 2, colSpan = 4, live = buildJsonObject { put("source", "now_playing") }),
    TilePreset("Focus", "A 25-minute timer", "Focus", "⏳", "", buildJsonObject { put("type", "timer"); put("seconds", 1500) }, rowSpan = 2, colSpan = 2),
    TilePreset("Volume card", "Level in large type, drag to set", "Volume", "mi:volume_up",
        widget = WidgetSpec(type = "slider", control = "volume"), rowSpan = 2, colSpan = 2),
    TilePreset("PC stats", "CPU use", "CPU", "mi:speed", widget = WidgetSpec(type = "gauge", metric = "cpu.usage"), rowSpan = 1, colSpan = 1),
    TilePreset("Graph", "CPU over the last minute", "CPU", "mi:graphic_eq", widget = WidgetSpec(type = "graph", metric = "cpu.usage"), colSpan = 2),
    TilePreset("Volume", "Drag to set it", "Volume", "mi:volume_up", widget = WidgetSpec(type = "slider", control = "volume"), colSpan = 2),
    TilePreset("Clock", "", "", "mi:schedule", widget = WidgetSpec(type = "clock", format = "HH:mm"), colSpan = 2),
)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun AddSheet(vm: EditorViewModel, onDismiss: () -> Unit, onAdded: () -> Unit = {}) {
    val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = sheet) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp)
                .navigationBarsPadding().padding(bottom = 20.dp),
        ) {
            Text("Add to the deck", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            Text("Pick one; apps and websites are ready to use. Drag it anywhere afterwards.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
            var query by remember { mutableStateOf("") }
            Row(
                Modifier.padding(top = 12.dp).fillMaxWidth().height(40.dp).clip(RoundedCornerShape(12.dp))
                    .background(MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f)).padding(horizontal = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Filled.Search, null, tint = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.55f), modifier = Modifier.size(18.dp))
                Box(Modifier.padding(start = 8.dp).weight(1f)) {
                    if (query.isEmpty()) Text("Search apps, websites and widgets", fontSize = 15.sp,
                        color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.45f))
                    BasicTextField(query, { query = it.take(40) }, singleLine = true,
                        textStyle = TextStyle(color = MaterialTheme.colorScheme.onSurface, fontSize = 15.sp),
                        cursorBrush = SolidColor(MaterialTheme.colorScheme.primary), modifier = Modifier.fillMaxWidth())
                }
            }
            val q = query.trim().lowercase()
            fun pick(list: List<TilePreset>) = if (q.isEmpty()) list else list.filter { q in it.name.lowercase() || q in it.hint.lowercase() }
            val add: (TilePreset) -> Unit = { p -> onDismiss(); vm.addPreset(p); onAdded() }
            // Apps and websites: an icon grid, like the iPhone's.
            listOf("Apps on the PC" to pick(AppCatalog), "Websites" to pick(WebCatalog)).forEach { (title, list) ->
                if (list.isEmpty()) return@forEach
                SectionTitle(title)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    list.forEach { p ->
                        Column(
                            Modifier.width(78.dp).clip(RoundedCornerShape(14.dp)).clickable { add(p) }.padding(vertical = 4.dp),
                            horizontalAlignment = Alignment.CenterHorizontally,
                        ) {
                            SquircleIcon(Tile(id = "preview", row = 0, col = 0, icon = p.icon, bg = p.bg), 54.dp)
                            Text(p.name, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.padding(top = 5.dp))
                        }
                    }
                }
            }
            listOf("Widgets" to pick(WidgetPresets), "Quick buttons" to pick(QuickPresets), "Make your own" to pick(OwnPresets)).forEach { (title, list) ->
                if (list.isEmpty()) return@forEach
                SectionTitle(title)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    list.forEach { p ->
                        Surface(
                            onClick = { add(p) },
                            shape = RoundedCornerShape(18.dp),
                            color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.07f),
                            modifier = Modifier.width(196.dp).height(70.dp),
                        ) {
                            Row(Modifier.padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                                SquircleIcon(Tile(id = "preview", row = 0, col = 0, icon = p.icon, bg = p.bg), 44.dp)
                                Column(Modifier.padding(start = 12.dp)) {
                                    Text(p.name, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, maxLines = 1)
                                    if (p.hint.isNotEmpty()) Text(p.hint, fontSize = 11.5.sp, maxLines = 2,
                                        color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WallpaperSheet(vm: EditorViewModel, deck: DeckSettings, onDismiss: () -> Unit) {
    val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch {
            val ok = runCatching { withContext(Dispatchers.IO) { Wallpapers.savePhoto(ctx, uri) } }
            if (ok.isSuccess) vm.updateDeck(null) { it.copy(look = "springboard", wallpaper = "photo") }
            else vm.say(ok.exceptionOrNull()?.message ?: "Could not use that picture")
        }
    }
    val selectedBorder = BorderStroke(3.dp, MaterialTheme.colorScheme.primary)
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = sheet) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 20.dp).navigationBarsPadding().padding(bottom = 20.dp)) {
            Text("Wallpaper", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            Row(
                Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 14.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                @Composable
                fun choice(key: String, name: String, content: @Composable () -> Unit) {
                    val cur = deck.springboard && deck.wallpaper == key
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(
                            Modifier.size(132.dp, 64.dp).clip(RoundedCornerShape(14.dp))
                                .then(if (cur) Modifier.border(selectedBorder, RoundedCornerShape(14.dp)) else Modifier)
                                .clickable {
                                    if (key == "photo") pick.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                                    else vm.updateDeck(null) { it.copy(look = "springboard", wallpaper = key) }
                                },
                            contentAlignment = Alignment.Center,
                        ) { content() }
                        Text(name, fontSize = 12.sp, fontWeight = if (cur) FontWeight.Bold else FontWeight.Medium,
                            modifier = Modifier.padding(top = 6.dp))
                    }
                }
                Wallpapers.presets.forEach { (key, name, _) ->
                    choice(key, name) {
                        Image(painterResource(Wallpapers.res(key) ?: R.drawable.wall_spring), null,
                            contentScale = ContentScale.Crop, modifier = Modifier.size(132.dp, 64.dp))
                    }
                }
                choice("photo", "Your photo") {
                    Box(Modifier.size(132.dp, 64.dp).background(MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f)),
                        contentAlignment = Alignment.Center) { Icon(Icons.Filled.AddPhotoAlternate, null) }
                }
                choice("none", "Plain") {
                    Box(Modifier.size(132.dp, 64.dp).background(Color(0xFF1C1C1E)), contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Block, null, tint = Color.White.copy(alpha = 0.6f))
                    }
                }
            }
            SwitchRow("Show names under icons", deck.showLabels) { b -> vm.updateDeck(null) { it.copy(showLabels = b) } }
            Text("“Your photo” stays on this phone. Plain uses the theme colour from Deck style.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f))
        }
    }
}
