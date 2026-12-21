package dev.deskmat.ui.settings

import android.content.Context
import android.os.Build
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.AddPhotoAlternate
import androidx.compose.material.icons.filled.BatteryChargingFull
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.Dock
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.GridView
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.PowerSettingsNew
import androidx.compose.material.icons.filled.RemoveCircle
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.Smartphone
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.Vibration
import androidx.compose.material.icons.filled.ViewModule
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.model.Profile
import dev.deskmat.data.net.ConnState
import dev.deskmat.data.net.prettyFingerprint
import dev.deskmat.domain.DeckNav
import dev.deskmat.domain.LayoutOps
import dev.deskmat.ui.DeckViewModel
import dev.deskmat.ui.UiPrefs
import dev.deskmat.ui.deck.Wallpapers
import dev.deskmat.ui.shortcuts.TilePickerList
import dev.deskmat.ui.trackpad.PadPrefs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.put

// ---- iOS-style colours -------------------------------------------------------------------------

private data class Ios(
    val bg: Color, val cell: Color, val text: Color, val sub: Color, val sep: Color,
    val blue: Color, val red: Color, val green: Color, val pressed: Color,
)

private val LightIos = Ios(Color(0xFFF2F2F7), Color.White, Color.Black, Color(0xFF8A8A8E), Color(0xFFD1D1D6),
    Color(0xFF007AFF), Color(0xFFFF3B30), Color(0xFF34C759), Color(0xFFE5E5EA))
private val DarkIos = Ios(Color.Black, Color(0xFF1C1C1E), Color.White, Color(0xFF8D8D93), Color(0xFF38383A),
    Color(0xFF0A84FF), Color(0xFFFF453A), Color(0xFF30D158), Color(0xFF2C2C2E))
private val LocalIos = staticCompositionLocalOf { LightIos }

// The colours of iOS Settings' icon squares.
private val Blue = Color(0xFF0A84FF)
private val Indigo = Color(0xFF5E5CE6)
private val Purple = Color(0xFFBF5AF2)
private val Pink = Color(0xFFFF2D55)
private val Orange = Color(0xFFFF9500)
private val Green = Color(0xFF34C759)
private val Teal = Color(0xFF30B0C7)
private val Gray = Color(0xFF8E8E93)
private val Red = Color(0xFFFF3B30)

private val ROLE_TEXT = mapOf(
    "full" to "Press and edit",
    "press" to "Press only",
    "safe" to "Press, but no programs or scripts",
    "view" to "Look only",
)

/**
 * Settings, laid out like the iPhone's Settings app: everything about the deck, this phone and the
 * PC, in one place. Changes are saved at once (there is no Save button).
 */
@Composable
fun SettingsScreen(
    vm: DeckViewModel,
    pc: PairedPc,
    conn: ConnState,
    prefs: UiPrefs,
    onClose: () -> Unit,
    onEditLayout: (pageIndex: Int) -> Unit,
    onTrackpad: () -> Unit,
    /** The page to open on (e.g. "look"); Back from it goes to the main list. */
    start: String = "root",
) {
    val ios = if (dev.deskmat.ui.ios.ios() == dev.deskmat.ui.ios.IosLight) LightIos else DarkIos
    var stack by remember { mutableStateOf(if (start == "root") listOf("root") else listOf("root", start)) }
    val push: (String) -> Unit = { stack = stack + it }
    val pop: () -> Unit = { if (stack.size > 1) stack = stack.dropLast(1) else onClose() }
    BackHandler(onBack = pop)

    CompositionLocalProvider(LocalIos provides ios) {
        Box(Modifier.fillMaxSize().background(ios.bg).windowInsetsPadding(WindowInsets.safeDrawing)) {
            AnimatedContent(
                targetState = stack,
                contentKey = { it.joinToString("/") },
                transitionSpec = {
                    if (targetState.size >= initialState.size) {
                        (slideInHorizontally(tween(320)) { it } + fadeIn(tween(200))) togetherWith
                            (slideOutHorizontally(tween(320)) { -it / 4 } + fadeOut(tween(250)))
                    } else {
                        (slideInHorizontally(tween(320)) { -it / 4 } + fadeIn(tween(200))) togetherWith
                            (slideOutHorizontally(tween(320)) { it } + fadeOut(tween(250)))
                    }
                },
                label = "settings",
            ) { routes ->
                val route = routes.last()
                val back = if (routes.size > 1) titleOf(routes[routes.size - 2], vm) else "Deck"
                Pages(route, back, vm, pc, conn, prefs, push, pop, onClose, onEditLayout, onTrackpad)
            }
        }
    }
}

private fun titleOf(route: String, vm: DeckViewModel): String = when {
    route == "root" -> "Settings"
    route == "pages" -> "Pages"
    route == "profiles" -> "Profiles"
    route == "phones" -> "Phones"
    route.startsWith("page:") -> vm.config.value?.profiles?.flatMap { it.pages }
        ?.firstOrNull { it.id == route.removePrefix("page:") }?.name?.ifEmpty { "Page" } ?: "Page"
    route.startsWith("profile:") -> vm.config.value?.profiles
        ?.firstOrNull { it.id == route.removePrefix("profile:") }?.name?.ifEmpty { "Profile" } ?: "Profile"
    else -> "Back"
}

@Composable
private fun Pages(
    route: String,
    back: String,
    vm: DeckViewModel,
    pc: PairedPc,
    conn: ConnState,
    prefs: UiPrefs,
    push: (String) -> Unit,
    pop: () -> Unit,
    onClose: () -> Unit,
    onEditLayout: (Int) -> Unit,
    onTrackpad: () -> Unit,
) {
    when {
        route == "root" -> RootPage(vm, pc, conn, prefs, push, onClose, onEditLayout, onTrackpad)
        route == "pages" -> PagesPage(vm, back, pop, push)
        route.startsWith("page:") -> PageDetail(vm, route.removePrefix("page:"), back, pop, onEditLayout)
        route == "profiles" -> ProfilesPage(vm, back, pop, push)
        route.startsWith("profile:") -> ProfileDetail(vm, route.removePrefix("profile:"), back, pop)
        route == "look" -> LookPage(vm, back, pop)
        route == "display" -> DisplayPage(vm, prefs, back, pop)
        route == "trackpad" -> TrackpadPage(vm, back, pop)
        route == "pin" -> PinPage(vm, back, pop)
        route == "quick" -> QuickPage(vm, pc, back, pop)
        route == "connection" -> ConnectionPage(vm, conn, back, pop)
        route == "phones" -> PhonesPage(vm, back, pop, push)
        route.startsWith("phone:") -> PhoneDetail(vm, route.removePrefix("phone:"), back, pop)
        route == "approvals" -> ApprovalsPage(vm, back, pop)
        route == "security" -> SecurityPage(vm, back, pop)
        route == "about" -> AboutPage(vm, pc, conn, back, pop)
        else -> RootPage(vm, pc, conn, prefs, push, onClose, onEditLayout, onTrackpad)
    }
}

// ---- building blocks -----------------------------------------------------------------------------

/** A settings page: a back button, a large title that moves into the bar as you scroll, grouped rows. */
@Composable
private fun Screen(
    title: String,
    back: String,
    onBack: () -> Unit,
    trailing: (@Composable () -> Unit)? = null,
    content: LazyListScope.() -> Unit,
) {
    val ios = LocalIos.current
    val list = rememberLazyListState()
    val small by remember { derivedStateOf { list.firstVisibleItemIndex > 0 || list.firstVisibleItemScrollOffset > 70 } }
    Column(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxWidth().height(46.dp)) {
            Row(
                Modifier.align(Alignment.CenterStart).clip(RoundedCornerShape(10.dp)).clickable(onClick = onBack)
                    .padding(start = 4.dp, end = 10.dp, top = 6.dp, bottom = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, null, tint = ios.blue, modifier = Modifier.size(30.dp))
                Text(back, color = ios.blue, fontSize = 17.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.widthIn(max = 130.dp))
            }
            if (small) {
                Text(title, color = ios.text, fontSize = 17.sp, fontWeight = FontWeight.SemiBold, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.align(Alignment.Center).widthIn(max = 200.dp))
            }
            if (trailing != null) Box(Modifier.align(Alignment.CenterEnd).padding(end = 12.dp)) { trailing() }
        }
        LazyColumn(state = list, contentPadding = PaddingValues(bottom = 48.dp), modifier = Modifier.fillMaxSize()) {
            item("title") {
                Text(title, color = ios.text, fontSize = 34.sp, fontWeight = FontWeight.Bold, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(start = 20.dp, end = 20.dp, top = 2.dp, bottom = 4.dp))
            }
            content()
        }
    }
}

/** A row that is only there sometimes: `if (x) rowOf { Cell(...) } else null`. */
private fun rowOf(content: @Composable () -> Unit): @Composable () -> Unit = content

/** One rounded group of rows, with an optional line above and a note below. */
private fun LazyListScope.group(
    key: String,
    header: String? = null,
    footer: String? = null,
    inset: Dp = 58.dp,
    rows: List<@Composable () -> Unit>,
) {
    if (rows.isEmpty()) return
    item(key) {
        val ios = LocalIos.current
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp).padding(top = if (header != null) 22.dp else 26.dp)) {
            if (header != null) {
                Text(header, color = ios.sub, fontSize = 13.sp, modifier = Modifier.padding(start = 16.dp, bottom = 7.dp))
            }
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(ios.cell)) {
                rows.forEachIndexed { i, row ->
                    if (i > 0) Box(Modifier.padding(start = inset).fillMaxWidth().height(0.5.dp).background(ios.sep))
                    row()
                }
            }
            if (footer != null) {
                Text(footer, color = ios.sub, fontSize = 13.sp, lineHeight = 17.sp,
                    modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 7.dp))
            }
        }
    }
}

@Composable
private fun IconSquare(icon: ImageVector, bg: Color, size: Dp = 29.dp) {
    Box(Modifier.size(size).clip(RoundedCornerShape(size * 0.24f)).background(bg), contentAlignment = Alignment.Center) {
        Icon(icon, null, tint = Color.White, modifier = Modifier.size(size * 0.62f))
    }
}

@Composable
private fun Cell(
    title: String,
    icon: ImageVector? = null,
    iconBg: Color = Blue,
    sub: String? = null,
    value: String? = null,
    chevron: Boolean = false,
    titleColor: Color? = null,
    center: Boolean = false,
    enabled: Boolean = true,
    onClick: (() -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    val ios = LocalIos.current
    Row(
        Modifier.fillMaxWidth().heightIn(min = 46.dp)
            .then(if (onClick != null && enabled) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(horizontal = 16.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (icon != null) {
            IconSquare(icon, iconBg)
            Spacer(Modifier.width(13.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(
                title, color = (titleColor ?: ios.text).copy(alpha = if (enabled) 1f else 0.4f), fontSize = 17.sp,
                textAlign = if (center) TextAlign.Center else TextAlign.Start, modifier = Modifier.fillMaxWidth(),
            )
            if (sub != null) Text(sub, color = ios.sub, fontSize = 13.sp, lineHeight = 16.sp)
        }
        if (value != null) {
            Text(value, color = ios.sub, fontSize = 17.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                textAlign = TextAlign.End, modifier = Modifier.widthIn(max = 170.dp).padding(start = 8.dp))
        }
        if (trailing != null) {
            Spacer(Modifier.width(8.dp))
            trailing()
        }
        if (chevron) Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = ios.sub.copy(alpha = 0.7f),
            modifier = Modifier.size(24.dp))
    }
}

@Composable
private fun IosSwitch(checked: Boolean, enabled: Boolean = true, onChange: (Boolean) -> Unit) {
    val ios = LocalIos.current
    Switch(
        checked = checked, onCheckedChange = onChange, enabled = enabled,
        colors = SwitchDefaults.colors(
            checkedTrackColor = ios.green, checkedThumbColor = Color.White, checkedBorderColor = Color.Transparent,
            uncheckedTrackColor = ios.pressed, uncheckedThumbColor = Color.White, uncheckedBorderColor = Color.Transparent,
        ),
    )
}

@Composable
private fun ToggleCell(title: String, icon: ImageVector?, iconBg: Color, checked: Boolean, sub: String? = null,
                       enabled: Boolean = true, onChange: (Boolean) -> Unit) {
    Cell(title, icon, iconBg, sub = sub, enabled = enabled, onClick = { onChange(!checked) }) {
        IosSwitch(checked, enabled, onChange)
    }
}

@Composable
private fun CheckCell(title: String, checked: Boolean, sub: String? = null, enabled: Boolean = true, onClick: () -> Unit) {
    val ios = LocalIos.current
    Cell(title, sub = sub, enabled = enabled, onClick = onClick) {
        if (checked) Icon(Icons.Filled.Check, "Chosen", tint = ios.blue, modifier = Modifier.size(22.dp))
    }
}

@Composable
private fun Stepper(value: Int, range: IntRange, onChange: (Int) -> Unit) {
    val ios = LocalIos.current
    Row(Modifier.clip(RoundedCornerShape(9.dp)).background(ios.pressed), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(46.dp, 32.dp).clickable(enabled = value > range.first) { onChange(value - 1) }, contentAlignment = Alignment.Center) {
            Text("−", color = ios.text.copy(alpha = if (value > range.first) 1f else 0.3f), fontSize = 20.sp)
        }
        Box(Modifier.size(1.dp, 18.dp).background(ios.sep))
        Box(Modifier.size(46.dp, 32.dp).clickable(enabled = value < range.last) { onChange(value + 1) }, contentAlignment = Alignment.Center) {
            Text("+", color = ios.text.copy(alpha = if (value < range.last) 1f else 0.3f), fontSize = 20.sp)
        }
    }
    Spacer(Modifier.width(2.dp))
    Text("$value", color = ios.sub, fontSize = 17.sp, modifier = Modifier.width(26.dp), textAlign = TextAlign.End)
}

/** Asks for a short text (a name). */
@Composable
private fun AskText(title: String, initial: String, ok: String = "Save", onDone: (String) -> Unit, onDismiss: () -> Unit) {
    var text by remember { mutableStateOf(initial) }
    dev.deskmat.ui.ios.IosAlert(
        title = title,
        buttons = listOf(
            dev.deskmat.ui.ios.IosButton("Cancel", onClick = onDismiss),
            dev.deskmat.ui.ios.IosButton(ok, bold = true, enabled = text.isNotBlank(), onClick = { onDone(text.trim()) }),
        ),
        onDismiss = onDismiss,
    ) {
        OutlinedTextField(value = text, onValueChange = { text = it.take(60) }, singleLine = true, modifier = Modifier.fillMaxWidth())
    }
}

@Composable
private fun Confirm(title: String, message: String, action: String, onYes: () -> Unit, onDismiss: () -> Unit) {
    dev.deskmat.ui.ios.IosAlert(
        title = title, message = message,
        buttons = listOf(
            dev.deskmat.ui.ios.IosButton("Cancel", bold = true, onClick = onDismiss),
            dev.deskmat.ui.ios.IosButton(action, destructive = true, onClick = { onDismiss(); onYes() }),
        ),
        onDismiss = onDismiss,
    )
}

@Composable
private fun Busy() {
    CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp, color = LocalIos.current.sub)
}

private fun connectionText(conn: ConnState, pc: PairedPc): String = when (conn) {
    is ConnState.Connected -> if (conn.host == "127.0.0.1") "Connected with a USB cable" else "Connected over Wi-Fi"
    is ConnState.Connecting -> "Connecting…"
    is ConnState.Searching -> "Looking for ${conn.name} on the Wi-Fi…"
    is ConnState.Waiting -> "Not connected. Trying again…"
    is ConnState.Rejected -> "Not paired any more"
    ConnState.Idle -> "Not connected"
}

private fun appVersion(ctx: Context): String = runCatching {
    @Suppress("DEPRECATION")
    ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: ""
}.getOrDefault("")

// ---- Settings ------------------------------------------------------------------------------------

@Composable
private fun RootPage(
    vm: DeckViewModel,
    pc: PairedPc,
    conn: ConnState,
    prefs: UiPrefs,
    push: (String) -> Unit,
    onClose: () -> Unit,
    onEditLayout: (Int) -> Unit,
    onTrackpad: () -> Unit,
) {
    val ios = LocalIos.current
    val ctx = LocalContext.current
    val role by vm.role.collectAsStateWithLifecycle()
    val config by vm.config.collectAsStateWithLifecycle()
    val shownProfileId by vm.shownProfileId.collectAsStateWithLifecycle()
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val pcs by vm.pcs.collectAsStateWithLifecycle()
    val hasPin by vm.hasEditPin.collectAsStateWithLifecycle()
    val full = role == "full"
    val connected = conn is ConnState.Connected
    LaunchedEffect(connected, full) { if (connected && full) vm.refreshPc() }
    var confirmUnpair by remember { mutableStateOf(false) }
    val profile = DeckNav.profile(config, shownProfileId)
    val pageCount = profile?.pages?.size ?: 0

    Screen("Settings", "Deck", onClose) {
        // The PC, like the Apple ID card at the top of iOS Settings.
        item("pc") {
            Box(Modifier.padding(horizontal = 16.dp).padding(top = 14.dp)) {
                Row(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(ios.cell)
                        .clickable { push("about") }.padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        Modifier.size(58.dp).clip(CircleShape)
                            .background(androidx.compose.ui.graphics.Brush.linearGradient(listOf(Color(0xFF5AC8FA), Color(0xFF007AFF)))),
                        contentAlignment = Alignment.Center,
                    ) { Icon(Icons.Filled.Computer, null, tint = Color.White, modifier = Modifier.size(30.dp)) }
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(info?.name?.ifEmpty { null } ?: pc.name, color = ios.text, fontSize = 21.sp, fontWeight = FontWeight.SemiBold,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(8.dp).clip(CircleShape).background(if (connected) ios.green else Orange))
                            Text("  " + connectionText(conn, pc), color = ios.sub, fontSize = 14.sp, maxLines = 1)
                        }
                    }
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = ios.sub.copy(alpha = 0.7f), modifier = Modifier.size(24.dp))
                }
            }
        }
        group("use", rows = listOfNotNull<@Composable () -> Unit>(
            @Composable {
                Cell("Trackpad and keyboard", Icons.Filled.Mouse, Blue, chevron = true,
                    enabled = role == "full" || role == "press", onClick = { onClose(); onTrackpad() })
            },
            if (full) rowOf { Cell("Arrange buttons", Icons.Filled.Edit, Orange, chevron = true, onClick = { onClose(); onEditLayout(0) }) } else null,
        ))
        group("deck", header = "Deck", rows = listOf(
            @Composable { Cell("Pages", Icons.Filled.ViewModule, Blue, value = "$pageCount", chevron = true, onClick = { push("pages") }) },
            @Composable { Cell("Profiles", Icons.Filled.Person, Indigo, value = profile?.name?.ifEmpty { null } ?: "", chevron = true, onClick = { push("profiles") }) },
            @Composable {
                val look = config?.deck
                Cell("Look and wallpaper", Icons.Filled.Palette, Pink,
                    value = if (look?.springboard != false) "Springboard" else "Classic", chevron = true, onClick = { push("look") })
            },
        ))
        group("phone", header = "This phone", rows = listOf(
            @Composable { Cell("Display and sleep", Icons.Filled.LightMode, Blue, chevron = true, onClick = { push("display") }) },
            @Composable { ToggleCell("Vibrate on press", Icons.Filled.Vibration, Red, prefs.haptics, onChange = vm::setHaptics) },
            @Composable { Cell("Trackpad", Icons.Filled.Mouse, Teal, chevron = true, onClick = { push("trackpad") }) },
            @Composable { Cell("Editing lock", Icons.Filled.Lock, Gray, value = if (hasPin) "On" else "Off", chevron = true, onClick = { push("pin") }) },
            @Composable { ToggleCell("Battery reminders", Icons.Filled.BatteryChargingFull, Green, prefs.chargeReminder, onChange = vm::setChargeReminder) },
            @Composable { Cell("Quick Settings button", Icons.Filled.Tune, Gray, chevron = true, onClick = { push("quick") }) },
        ), footer = "Battery reminders tell you to unplug at 80 % and to charge at 20 %, which keeps the battery healthy on a phone that stays on its stand.")
        if (full) {
            val i = info
            group("pc", header = "This PC", rows = listOfNotNull<@Composable () -> Unit>(
                @Composable {
                    Cell("Connection", Icons.Filled.Wifi, Blue, chevron = true,
                        value = when {
                            i == null -> ""
                            i.on("lan_enabled") -> "Wi-Fi"
                            else -> "USB only"
                        }, onClick = { push("connection") })
                },
                @Composable { Cell("Phones", Icons.Filled.Smartphone, Green, value = i?.phones?.size?.toString() ?: "", chevron = true, onClick = { push("phones") }) },
                if ((i?.approvals?.size ?: 0) > 0) rowOf {
                    Cell("Waiting for your OK", Icons.Filled.Security, Orange, chevron = true, onClick = { push("approvals") }) {
                        Box(Modifier.clip(CircleShape).background(ios.red).padding(horizontal = 8.dp, vertical = 1.dp)) {
                            Text("${i?.approvals?.size}", color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                } else null,
                if (i?.autostart?.supported == true) rowOf {
                    ToggleCell("Start with Windows", Icons.Filled.PowerSettingsNew, Gray, i?.autostart?.enabled == true) { on ->
                        vm.pcSet("autostart", if (on) "DeskMat starts when you sign in to Windows" else "DeskMat no longer starts by itself") { put("enabled", on) }
                    }
                } else null,
                @Composable { Cell("Editing and safety", Icons.Filled.Security, Indigo, chevron = true, onClick = { push("security") }) },
            ), footer = if (!connected) "Connect to the PC to change its settings." else null)
        }
        group("pcs", header = "PCs", inset = 16.dp, rows = pcs.map { p ->
            @Composable {
                CheckCell(p.name, checked = p.key == pc.key, sub = if (p.key == pc.key) "Shown now" else "Tap to switch") {
                    if (p.key != pc.key) { vm.switchPc(p.key); onClose() }
                }
            }
        } + listOf(@Composable { Cell("Pair another PC", titleColor = ios.blue, onClick = { onClose(); vm.startAddingPc() }) }))
        group("unpair", inset = 16.dp, rows = listOf(
            @Composable { Cell("Unpair this phone", titleColor = ios.red, center = true, onClick = { confirmUnpair = true }) },
        ), footer = "DeskMat ${appVersion(ctx)}")
    }
    if (confirmUnpair) {
        Confirm(
            "Unpair from ${pc.name}?",
            if (connected) "The PC forgets this phone too. To connect again, pair with a new code."
            else "The PC isn't connected, so it can't be told. Also remove this phone in DeskMat on the PC (Phones).",
            "Unpair", onYes = { onClose(); vm.unpair() }, onDismiss = { confirmUnpair = false },
        )
    }
}

// ---- Pages ---------------------------------------------------------------------------------------

private fun pageSub(p: Page): String {
    val n = p.tiles.size
    return "${p.rows} × ${p.cols} · $n button${if (n == 1) "" else "s"}"
}

@Composable
private fun PagesPage(vm: DeckViewModel, back: String, pop: () -> Unit, push: (String) -> Unit) {
    val ios = LocalIos.current
    val config by vm.config.collectAsStateWithLifecycle()
    val shownProfileId by vm.shownProfileId.collectAsStateWithLifecycle()
    val saving by vm.savingDeck.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    val profile = DeckNav.profile(config, shownProfileId)
    var editing by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf<Page?>(null) }
    var adding by remember { mutableStateOf<Boolean?>(null) }     // true = folder
    val pages = profile?.pages.orEmpty()
    val full = role == "full"

    fun move(p: Page, delta: Int) {
        val pid = profile?.id ?: return
        vm.savePages(pid) { list ->
            val from = list.indexOfFirst { it.id == p.id }
            // Swap with the next page of the same kind (swiped pages, or folders).
            var to = from + delta
            while (to in list.indices && list[to].folder != p.folder) to += delta
            if (from < 0 || to !in list.indices) return@savePages null
            list.toMutableList().apply { add(to, removeAt(from)) }
        }
    }

    Screen("Pages", back, pop, trailing = {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (saving) Busy()
            if (full) Text(if (editing) "Done" else "Edit", color = ios.blue, fontSize = 17.sp,
                fontWeight = if (editing) FontWeight.SemiBold else FontWeight.Normal,
                modifier = Modifier.padding(start = 10.dp).clickable { editing = !editing })
        }
    }) {
        val swiped = pages.filterNot { it.folder }
        val folders = pages.filter { it.folder }
        fun row(p: Page, n: Int): @Composable () -> Unit = @Composable {
            Cell(
                p.name.ifEmpty { if (p.dock) "Dock" else "Page $n" },
                icon = when {
                    p.dock -> Icons.Filled.Dock
                    p.folder -> Icons.Filled.Folder
                    else -> Icons.Filled.GridView
                },
                iconBg = when {
                    p.dock -> Gray
                    p.folder -> Orange
                    else -> Blue
                },
                sub = pageSub(p),
                chevron = !editing,
                onClick = if (editing) null else ({ push("page:${p.id}") }),
            ) {
                if (editing) {
                    Icon(Icons.Filled.KeyboardArrowUp, "Move up", tint = ios.blue,
                        modifier = Modifier.size(34.dp).clip(CircleShape).clickable { move(p, -1) }.padding(4.dp))
                    Icon(Icons.Filled.KeyboardArrowDown, "Move down", tint = ios.blue,
                        modifier = Modifier.size(34.dp).clip(CircleShape).clickable { move(p, 1) }.padding(4.dp))
                    Icon(Icons.Filled.RemoveCircle, "Delete", tint = ios.red,
                        modifier = Modifier.size(34.dp).clip(CircleShape).clickable { deleting = p }.padding(4.dp))
                }
            }
        }
        group("swiped", header = "Pages you swipe through", rows = swiped.mapIndexed { i, p -> row(p, i + 1) },
            footer = if (editing) "Use the arrows to change the order, or the red button to delete a page." else
                "The deck shows these in this order. Tap one to rename it, change its grid or arrange its buttons.")
        group("folders", header = "Folders and dock", rows = folders.mapIndexed { i, p -> row(p, i + 1) },
            footer = "A folder opens from a button on the deck. The dock shows under every page.")
        if (full) group("add", inset = 16.dp, rows = listOf(
            @Composable { Cell("Add a page", titleColor = ios.blue, onClick = { adding = false }) },
            @Composable { Cell("Add a folder", titleColor = ios.blue, onClick = { adding = true }) },
        ))
        if (profile == null) item("none") {
            Text("The PC hasn't sent the deck yet.", color = ios.sub, modifier = Modifier.padding(24.dp))
        }
    }

    deleting?.let { p ->
        Confirm(
            "Delete “${p.name.ifEmpty { "this page" }}”?",
            if (p.tiles.isEmpty()) "The page is empty." else "Its ${p.tiles.size} buttons are deleted with it.",
            "Delete",
            onYes = {
                val pid = profile?.id
                if (pid != null) {
                    if (!p.folder && pages.count { !it.folder } <= 1) vm.say("The deck needs at least one page")
                    else vm.savePages(pid, "Page deleted") { list -> list.filterNot { it.id == p.id } }
                }
            },
            onDismiss = { deleting = null },
        )
    }
    adding?.let { folder ->
        AskText(if (folder) "New folder" else "New page", if (folder) "Folder" else "Page ${pages.count { !it.folder } + 1}", "Add",
            onDone = { name ->
                adding = null
                val cfg = config ?: return@AskText
                val pid = profile?.id ?: return@AskText
                val like = pages.firstOrNull { !it.folder }
                val id = LayoutOps.newId("p", LayoutOps.allPageIds(cfg))
                val page = Page(id = id, name = name, rows = like?.rows ?: 3, cols = like?.cols ?: 6, folder = folder)
                vm.savePages(pid, if (folder) "Folder added" else "Page added") { list ->
                    val dock = list.indexOfFirst { it.dock }
                    list.toMutableList().apply { if (!folder && dock >= 0) add(dock, page) else add(page) }
                }
            },
            onDismiss = { adding = null })
    }
}

@Composable
private fun PageDetail(vm: DeckViewModel, pageId: String, back: String, pop: () -> Unit, onEditLayout: (Int) -> Unit) {
    val ios = LocalIos.current
    val config by vm.config.collectAsStateWithLifecycle()
    val shownProfileId by vm.shownProfileId.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    val profile = DeckNav.profile(config, shownProfileId)
    val index = profile?.pages?.indexOfFirst { it.id == pageId } ?: -1
    val page = profile?.pages?.getOrNull(index)
    var renaming by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    val full = role == "full"
    if (page == null || profile == null) {
        Screen("Page", back, pop) { item("gone") { Text("This page is gone.", color = ios.sub, modifier = Modifier.padding(24.dp)) } }
        return
    }
    fun update(done: String? = null, f: (Page) -> Page?) =
        vm.savePages(profile.id, done) { list -> list.map { if (it.id == page.id) f(it) ?: return@savePages null else it } }

    Screen(page.name.ifEmpty { "Page" }, back, pop) {
        group("name", rows = listOf(
            @Composable { Cell("Name", value = page.name, chevron = full, enabled = full, onClick = { renaming = true }) },
            @Composable { Cell("Arrange buttons", titleColor = ios.blue, enabled = full, onClick = { onEditLayout(index) }) },
        ), inset = 16.dp)
        if (!page.dock) group("grid", header = "Grid", inset = 16.dp, rows = listOf(
            @Composable {
                Cell("Rows", enabled = full) {
                    Stepper(page.rows, 1..LayoutOps.MAX_GRID) { r ->
                        val g = LayoutOps.setGrid(page, r, page.cols)
                        if (g == null) vm.say("Some buttons would not fit. Move or shrink them first.") else update { g }
                    }
                }
            },
            @Composable {
                Cell("Columns", enabled = full) {
                    Stepper(page.cols, 1..LayoutOps.MAX_GRID) { c ->
                        val g = LayoutOps.setGrid(page, page.rows, c)
                        if (g == null) vm.say("Some buttons would not fit. Move or shrink them first.") else update { g }
                    }
                }
            },
        ), footer = if (DeckNav.needsAutoPortrait(page)) "Held upright, the phone shows these buttons in 4 columns, in the same order." else null)
        if (!page.dock) group("kind", inset = 16.dp, rows = listOf(
            @Composable {
                ToggleCell("Folder", null, Blue, page.folder, sub = "Opened by a button instead of swiping", enabled = full) { on ->
                    if (!on || profile.pages.count { !it.folder } > 1) update { it.copy(folder = on) }
                    else vm.say("The deck needs at least one page you can swipe to")
                }
            },
        ))
        if (full) group("delete", inset = 16.dp, rows = listOf(
            @Composable { Cell("Delete page", titleColor = ios.red, center = true, onClick = { deleting = true }) },
        ))
    }
    if (renaming) {
        AskText("Rename the page", page.name, onDone = { n -> renaming = false; update { it.copy(name = n.take(40)) } },
            onDismiss = { renaming = false })
    }
    if (deleting) {
        Confirm("Delete “${page.name.ifEmpty { "this page" }}”?",
            if (page.tiles.isEmpty()) "The page is empty." else "Its ${page.tiles.size} buttons are deleted with it.", "Delete",
            onYes = {
                if (!page.folder && profile.pages.count { !it.folder } <= 1) vm.say("The deck needs at least one page")
                else { vm.savePages(profile.id, "Page deleted") { list -> list.filterNot { it.id == page.id } }; pop() }
            },
            onDismiss = { deleting = false })
    }
}

// ---- Profiles ------------------------------------------------------------------------------------

@Composable
private fun ProfilesPage(vm: DeckViewModel, back: String, pop: () -> Unit, push: (String) -> Unit) {
    val ios = LocalIos.current
    val config by vm.config.collectAsStateWithLifecycle()
    val shownProfileId by vm.shownProfileId.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    val shown = DeckNav.profile(config, shownProfileId)
    var adding by remember { mutableStateOf(false) }
    Screen("Profiles", back, pop) {
        group("list", footer = "A profile is a set of pages. Tap the circle to show one; a profile can also switch by itself when an app is in front on the PC.",
            rows = config?.profiles.orEmpty().map { p ->
                @Composable {
                    Cell(p.name.ifEmpty { p.id }, Icons.Filled.Person, if (p.id == shown?.id) Indigo else Gray,
                        sub = buildString {
                            append("${p.pages.count { !it.folder }} pages")
                            if (p.id == config?.activeProfile) append(" · opens first")
                            if (p.apps.isNotEmpty()) append(" · ${p.apps.joinToString(", ")}")
                        }, chevron = true, onClick = { push("profile:${p.id}") }) {
                        if (p.id == shown?.id) Icon(Icons.Filled.Check, "Shown", tint = ios.blue, modifier = Modifier.size(22.dp))
                    }
                }
            })
        if (role == "full") group("add", inset = 16.dp, rows = listOf(
            @Composable { Cell("Add a profile", titleColor = ios.blue, onClick = { adding = true }) },
        ))
    }
    if (adding) {
        AskText("New profile", "Profile ${(config?.profiles?.size ?: 0) + 1}", "Add", onDone = { name ->
            adding = false
            vm.saveDeck("Profile added") { cfg ->
                val pid = LayoutOps.newId("prof", cfg.profiles.map { it.id }.toSet())
                val page = Page(id = LayoutOps.newId("p", LayoutOps.allPageIds(cfg)), name = "Main", rows = 3, cols = 6)
                cfg.copy(profiles = cfg.profiles + Profile(id = pid, name = name.take(40), pages = listOf(page)))
            }
        }, onDismiss = { adding = false })
    }
}

@Composable
private fun ProfileDetail(vm: DeckViewModel, profileId: String, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val config by vm.config.collectAsStateWithLifecycle()
    val shownProfileId by vm.shownProfileId.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    val p = config?.profiles?.firstOrNull { it.id == profileId }
    var renaming by remember { mutableStateOf(false) }
    var apps by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    val full = role == "full"
    if (p == null) {
        Screen("Profile", back, pop) { item("gone") { Text("This profile is gone.", color = ios.sub, modifier = Modifier.padding(24.dp)) } }
        return
    }
    fun update(done: String? = null, f: (Profile) -> Profile) = vm.saveDeck(done) { cfg ->
        cfg.copy(profiles = cfg.profiles.map { if (it.id == p.id) f(it) else it })
    }
    val shown = DeckNav.profile(config, shownProfileId)?.id == p.id
    Screen(p.name.ifEmpty { "Profile" }, back, pop) {
        group("main", inset = 16.dp, rows = listOf(
            @Composable { Cell("Name", value = p.name, chevron = full, enabled = full, onClick = { renaming = true }) },
            @Composable { CheckCell("Show on the deck now", shown) { vm.pickProfile(p.id) } },
            @Composable {
                ToggleCell("Opens first", null, Blue, config?.activeProfile == p.id, enabled = full && config?.activeProfile != p.id) {
                    if (it) vm.saveDeck("“${p.name}” opens first now") { cfg -> cfg.copy(activeProfile = p.id) }
                }
            },
        ))
        group("apps", header = "Switch to it by itself", inset = 16.dp, rows = listOf(
            @Composable {
                Cell(if (p.apps.isEmpty()) "No apps" else p.apps.joinToString(", "), sub = "When one of these is in front on the PC",
                    chevron = full, enabled = full, onClick = { apps = true })
            },
        ), footer = "Program names like obs64.exe or spotify.exe, separated by commas.")
        if (full) group("delete", inset = 16.dp, rows = listOf(
            @Composable { Cell("Delete profile", titleColor = ios.red, center = true, onClick = { deleting = true }) },
        ))
    }
    if (renaming) AskText("Rename the profile", p.name, onDone = { n -> renaming = false; update { it.copy(name = n.take(40)) } },
        onDismiss = { renaming = false })
    if (apps) AskText("Apps", p.apps.joinToString(", "), onDone = { t ->
        apps = false
        update { it.copy(apps = t.split(',').map { a -> a.trim().lowercase() }.filter { a -> a.isNotEmpty() }.distinct()) }
    }, onDismiss = { apps = false })
    if (deleting) Confirm("Delete “${p.name}”?", "Its ${p.pages.size} pages and their buttons are deleted with it.", "Delete",
        onYes = {
            if ((config?.profiles?.size ?: 0) <= 1) vm.say("The deck needs at least one profile")
            else {
                vm.saveDeck("Profile deleted") { cfg ->
                    val rest = cfg.profiles.filterNot { it.id == p.id }
                    cfg.copy(profiles = rest, activeProfile = if (cfg.activeProfile == p.id) rest.first().id else cfg.activeProfile)
                }
                pop()
            }
        }, onDismiss = { deleting = false })
}

// ---- Look and wallpaper --------------------------------------------------------------------------

@Composable
private fun LookPage(vm: DeckViewModel, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val config by vm.config.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    val deck = config?.deck ?: return Screen("Look and wallpaper", back, pop) {}
    val full = role == "full"
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch {
            val ok = withContext(Dispatchers.IO) { runCatching { Wallpapers.savePhoto(ctx, uri) }.isSuccess }
            if (ok) vm.saveLook { it.copy(wallpaper = "photo") } else vm.say("That picture couldn't be read")
        }
    }
    var iconSize by remember(deck.iconScale) { mutableFloatStateOf(deck.iconScale) }

    Screen("Look and wallpaper", back, pop) {
        group("style", header = "Style", inset = 16.dp, rows = listOf(
            @Composable { CheckCell("Springboard", deck.springboard, sub = "Glossy icons with names, on a wallpaper", enabled = full) { vm.saveLook { it.copy(look = "springboard") } } },
            @Composable { CheckCell("Classic", !deck.springboard, sub = "Flat coloured buttons", enabled = full) { vm.saveLook { it.copy(look = "classic") } } },
        ))
        if (deck.springboard) item("wall") {
            Column(Modifier.padding(horizontal = 16.dp).padding(top = 22.dp)) {
                Text("Wallpaper", color = ios.sub, fontSize = 13.sp, modifier = Modifier.padding(start = 16.dp, bottom = 7.dp))
                Row(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(ios.cell)
                        .horizontalScroll(rememberScrollState()).padding(12.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Wallpapers.presets.forEach { (key, name, _) ->
                        val res = Wallpapers.res(key)
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Box(
                                Modifier.size(64.dp, 112.dp).clip(RoundedCornerShape(12.dp))
                                    .then(if (deck.wallpaper == key) Modifier.border(3.dp, ios.blue, RoundedCornerShape(12.dp)) else Modifier)
                                    .clickable(enabled = full) { vm.saveLook { it.copy(wallpaper = key) } },
                            ) {
                                if (res != null) Image(painterResource(res), name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                            }
                            Text(name, color = ios.text, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
                        }
                    }
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(
                            Modifier.size(64.dp, 112.dp).clip(RoundedCornerShape(12.dp)).background(ios.pressed)
                                .then(if (deck.wallpaper == "photo") Modifier.border(3.dp, ios.blue, RoundedCornerShape(12.dp)) else Modifier)
                                .clickable(enabled = full) { pick.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
                            contentAlignment = Alignment.Center,
                        ) { Icon(Icons.Filled.AddPhotoAlternate, "Your photo", tint = ios.blue, modifier = Modifier.size(28.dp)) }
                        Text("Photo", color = ios.text, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
                    }
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(
                            Modifier.size(64.dp, 112.dp).clip(RoundedCornerShape(12.dp)).background(Color.Black)
                                .border(if (deck.wallpaper == "none") 3.dp else 1.dp, if (deck.wallpaper == "none") ios.blue else ios.sep, RoundedCornerShape(12.dp))
                                .clickable(enabled = full) { vm.saveLook { it.copy(wallpaper = "none") } },
                        )
                        Text("Plain", color = ios.text, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
                    }
                }
                Text("Your own photo stays on this phone.", color = ios.sub, fontSize = 13.sp,
                    modifier = Modifier.padding(start = 16.dp, top = 7.dp))
            }
        }
        val modes = listOfNotNull("amoled" to "Black", "dark" to "Dark", "light" to "Light",
            if (Build.VERSION.SDK_INT >= 31) "dynamic" to "Colours of this phone" else null)
        group("theme", header = "Colours", inset = 16.dp, rows = modes.map { (m, label) ->
            @Composable { CheckCell(label, deck.theme.mode == m, enabled = full) { vm.saveLook { it.copy(theme = it.theme.copy(mode = m)) } } }
        }, footer = if (deck.springboard && deck.wallpaper != "none") "Used for the editor and plain backgrounds." else null)
        group("buttons", header = "Buttons", inset = 16.dp, rows = listOf(
            @Composable { ToggleCell("Show names", null, Blue, deck.showLabels, enabled = full) { on -> vm.saveLook { it.copy(showLabels = on) } } },
            @Composable {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
                    Text("Icon size", color = ios.text, fontSize = 17.sp)
                    Slider(
                        value = iconSize, valueRange = 0.25f..0.6f, enabled = full,
                        onValueChange = { iconSize = it },
                        onValueChangeFinished = { vm.saveLook { it.copy(iconScale = iconSize) } },
                        colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = ios.blue, inactiveTrackColor = ios.pressed),
                    )
                }
            },
        ))
    }
}

// ---- This phone ----------------------------------------------------------------------------------

@Composable
private fun DisplayPage(vm: DeckViewModel, prefs: UiPrefs, back: String, pop: () -> Unit) {
    Screen("Display and sleep", back, pop) {
        group("screen", inset = 16.dp, rows = listOf(
            @Composable { ToggleCell("Keep the screen on", null, Blue, prefs.keepScreenOn, onChange = vm::setKeepScreenOn) },
            @Composable { ToggleCell("Full screen", null, Blue, prefs.immersive, sub = "Hide the phone's status and navigation bars", onChange = vm::setImmersive) },
        ))
        group("idle", header = "When nobody touches the deck", inset = 16.dp,
            rows = listOf(0 to "Stay as it is", 1 to "After 1 minute", 5 to "After 5 minutes", 15 to "After 15 minutes", 30 to "After 30 minutes").map { (m, label) ->
                @Composable { CheckCell(label, prefs.idleMinutes == m) { vm.setIdle(m, prefs.idleMode) } }
            }, footer = "A screen that shows the same buttons all day can burn in. Any touch wakes it.")
        if (prefs.idleMinutes > 0) group("mode", header = "Then", inset = 16.dp, rows = listOf(
            @Composable { CheckCell("Lock Screen", prefs.idleMode == "lock", sub = "Big clock over the wallpaper") { vm.setIdle(prefs.idleMinutes, "lock") } },
            @Composable { CheckCell("Black, with a clock that moves", prefs.idleMode == "clock") { vm.setIdle(prefs.idleMinutes, "clock") } },
            @Composable { CheckCell("Just dim", prefs.idleMode == "dim") { vm.setIdle(prefs.idleMinutes, "dim") } },
        ))
    }
}

@Composable
private fun TrackpadPage(vm: DeckViewModel, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val ctx = LocalContext.current
    val pad = remember { PadPrefs(ctx) }
    var speed by remember { mutableFloatStateOf(pad.speed) }
    var natural by remember { mutableStateOf(pad.natural) }
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    Screen("Trackpad", back, pop) {
        group("feel", inset = 16.dp, rows = listOf(
            @Composable {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
                    Text("Pointer speed", color = ios.text, fontSize = 17.sp)
                    Slider(value = speed, valueRange = 0.6f..3.2f, onValueChange = { speed = it }, onValueChangeFinished = { pad.speed = speed },
                        colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = ios.blue, inactiveTrackColor = ios.pressed))
                }
            },
            @Composable { ToggleCell("Natural scrolling", null, Blue, natural, sub = "The page follows your fingers") { natural = it; pad.natural = it } },
        ), footer = "Slide one finger to move, tap to click, two fingers to scroll, two-finger tap or hold to right-click, double-tap and slide to drag.")
        if (role == "full" && info != null) group("pc", header = "On the PC", inset = 16.dp, rows = listOf(
            @Composable {
                ToggleCell("Phones may use the trackpad", null, Blue, info?.on("trackpad") == true) {
                    vm.pcSetting("trackpad", it)
                }
            },
        ))
    }
}

@Composable
private fun PinPage(vm: DeckViewModel, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val hasPin by vm.hasEditPin.collectAsStateWithLifecycle()
    var setting by remember { mutableStateOf(false) }
    Screen("Editing lock", back, pop) {
        group("pin", inset = 16.dp, rows = listOfNotNull<@Composable () -> Unit>(
            @Composable { Cell(if (hasPin) "Change the PIN" else "Turn on the PIN", titleColor = ios.blue, onClick = { setting = true }) },
            if (hasPin) rowOf { Cell("Turn off the PIN", titleColor = ios.red, onClick = { vm.setEditPin(null) }) } else null,
        ), footer = "With a PIN, arranging buttons and changing the deck on this phone asks for it first. After 5 wrong tries it stays locked for a while.")
    }
    if (setting) PinDialog("Editing PIN", "Choose a PIN of 4 to 8 digits.", null,
        onSubmit = { vm.setEditPin(it); setting = false }, onDismiss = { setting = false })
}

@Composable
private fun QuickPage(vm: DeckViewModel, pc: PairedPc, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val config by vm.config.collectAsStateWithLifecycle()
    val quick by vm.quickTile.collectAsStateWithLifecycle()
    Screen("Quick Settings button", back, pop) {
        group("now", inset = 16.dp, rows = listOfNotNull<@Composable () -> Unit>(
            @Composable { Cell("Presses", value = quick?.label ?: "Nothing yet") },
            if (quick != null) rowOf { Cell("Clear", titleColor = ios.red, onClick = { vm.setQuickTile(null) }) } else null,
        ), footer = "Add the DeskMat button from the edit list of the phone's quick settings panel. Pick what it presses on ${pc.name}:")
        item("pick") {
            Box(Modifier.padding(horizontal = 16.dp).padding(top = 12.dp).clip(RoundedCornerShape(12.dp)).background(ios.cell).padding(8.dp)) {
                TilePickerList(config, onPick = { vm.setQuickTile(it) })
            }
        }
    }
}

// ---- The PC --------------------------------------------------------------------------------------

@Composable
private fun NeedsPc(vm: DeckViewModel) {
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { vm.refreshPc() }
    if (info == null) {
        Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) { Busy() }
    }
}

@Composable
private fun ConnectionPage(vm: DeckViewModel, conn: ConnState, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val busy by vm.pcBusy.collectAsStateWithLifecycle()
    var confirmWifiOff by remember { mutableStateOf(false) }
    val overWifi = conn is ConnState.Connected && conn.host != "127.0.0.1"
    val i = info
    Screen("Connection", back, pop) {
        item("load") { NeedsPc(vm) }
        if (i != null) {
            group("ways", inset = 16.dp, rows = listOf(
                @Composable {
                    ToggleCell("Wi-Fi", null, Blue, i.on("lan_enabled"), sub = "Phones on the same network connect without a cable", enabled = busy == null) { on ->
                        if (!on && overWifi) confirmWifiOff = true else vm.pcSetting("lan_enabled", on)
                    }
                },
                @Composable {
                    ToggleCell("USB cable", null, Blue, i.on("adb_reverse"), sub = if (i.on("adb_reverse")) "Now: ${i.usb}" else null, enabled = busy == null) {
                        vm.pcSetting("adb_reverse", it)
                    }
                },
            ), footer = "Both are encrypted, and only paired phones get in.")
            if (i.on("lan_enabled") && i.firewall != null) group("fw", header = "Windows Firewall", inset = 16.dp, rows = listOfNotNull<@Composable () -> Unit>(
                @Composable { Cell("Phones on this network", value = if (i.firewall == "ok") "Allowed" else "Not allowed yet") },
                if (i.firewall != "ok") rowOf {
                    Cell("Allow on this network", titleColor = ios.blue, enabled = busy == null, onClick = {
                        vm.pcSet("firewall", "Done. Phones can connect over Wi-Fi.") {}
                    }) { if (busy == "firewall") Busy() }
                } else null,
            ), footer = if (i.firewall != "ok") "Windows asks for permission on the PC. Click Yes there." else null)
        }
    }
    if (confirmWifiOff) Confirm("Switch Wi-Fi off?",
        "This phone is connected over Wi-Fi, so it disconnects now. To connect again, plug it into the PC with a USB cable.",
        "Switch off", onYes = { vm.pcSetting("lan_enabled", false) }, onDismiss = { confirmWifiOff = false })
}

@Composable
private fun PhonesPage(vm: DeckViewModel, back: String, pop: () -> Unit, push: (String) -> Unit) {
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val i = info
    Screen("Phones", back, pop) {
        item("load") { NeedsPc(vm) }
        if (i != null) group("list", footer = "What each phone may do. Tap one to rename it, change that or unpair it.", rows = i.phones.map { p ->
            @Composable {
                Cell(p.name + if (p.me) " (this phone)" else "", Icons.Filled.Smartphone, if (p.online) Green else Gray,
                    sub = (i.roles[p.role] ?: ROLE_TEXT[p.role] ?: p.role) + if (p.online) " · connected" else "",
                    chevron = true, onClick = { push("phone:${p.id}") })
            }
        })
    }
}

@Composable
private fun PhoneDetail(vm: DeckViewModel, id: String, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val p = info?.phones?.firstOrNull { it.id == id }
    var renaming by remember { mutableStateOf(false) }
    var unpairing by remember { mutableStateOf(false) }
    if (p == null) {
        Screen("Phone", back, pop) { item("gone") { Text("This phone isn't paired any more.", color = ios.sub, modifier = Modifier.padding(24.dp)) } }
        return
    }
    Screen(p.name, back, pop) {
        group("name", inset = 16.dp, rows = listOf(
            @Composable { Cell("Name", value = p.name, chevron = true, onClick = { renaming = true }) },
        ))
        group("role", header = "This phone may", inset = 16.dp, rows = listOf("full", "press", "safe", "view").map { r ->
            @Composable {
                CheckCell(info?.roles?.get(r) ?: ROLE_TEXT[r] ?: r, p.role == r, enabled = !p.me) {
                    vm.pcSet("phone") { put("device", p.id); put("role", r) }
                }
            }
        }, footer = if (p.me) "A phone can't take its own rights away." else null)
        if (!p.me) group("unpair", inset = 16.dp, rows = listOf(
            @Composable { Cell("Unpair", titleColor = ios.red, center = true, onClick = { unpairing = true }) },
        ))
    }
    if (renaming) AskText("Rename the phone", p.name, onDone = { n ->
        renaming = false
        vm.pcSet("phone") { put("device", p.id); put("name", n) }
    }, onDismiss = { renaming = false })
    if (unpairing) Confirm("Unpair ${p.name}?", "It can't control the PC any more until it is paired again.", "Unpair",
        onYes = { vm.pcSet("unpair", "${p.name} is unpaired") { put("device", p.id) }; pop() }, onDismiss = { unpairing = false })
}

@Composable
private fun ApprovalsPage(vm: DeckViewModel, back: String, pop: () -> Unit) {
    val ios = LocalIos.current
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    Screen("Waiting for your OK", back, pop) {
        item("load") { NeedsPc(vm) }
        val list = info?.approvals.orEmpty()
        if (info != null && list.isEmpty()) item("none") {
            Text("Nothing is waiting.", color = ios.sub, modifier = Modifier.padding(24.dp))
        }
        list.forEach { a ->
            group("a-${a.id}", header = "${a.deviceName} wants to add", inset = 16.dp,
                rows = a.changes.take(12).map { c -> @Composable { Cell(c) } } + listOf(
                    @Composable { Cell("Allow", titleColor = ios.blue, onClick = { vm.pcSet("approval", "Allowed. Every phone has it now.") { put("edit", a.id); put("approve", true) } }) },
                    @Composable { Cell("Turn down", titleColor = ios.red, onClick = { vm.pcSet("approval", "Turned down") { put("edit", a.id); put("approve", false) } }) },
                ))
        }
    }
}

@Composable
private fun SecurityPage(vm: DeckViewModel, back: String, pop: () -> Unit) {
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val busy by vm.pcBusy.collectAsStateWithLifecycle()
    val i = info
    Screen("Editing and safety", back, pop) {
        item("load") { NeedsPc(vm) }
        if (i != null) {
            group("edit", inset = 16.dp, rows = listOf(
                @Composable { ToggleCell("Phones may change the deck", null, Blue, i.on("phone_edit"), enabled = busy == null) { vm.pcSetting("phone_edit", it) } },
                @Composable {
                    ToggleCell("Ask on the PC first", null, Blue, i.on("approve_phone_edits"), sub = "Before a phone's change can start programs, scripts or typing",
                        enabled = busy == null) { vm.pcSetting("approve_phone_edits", it) }
                },
            ), footer = "Whoever changes the deck decides what its buttons run on the PC. Switch the first one off if other people use the phone.")
            group("more", inset = 16.dp, rows = listOf(
                @Composable { ToggleCell("Trackpad and keyboard", null, Blue, i.on("trackpad"), enabled = busy == null) { vm.pcSetting("trackpad", it) } },
                @Composable { ToggleCell("Look for updates", null, Blue, i.on("update_check"), sub = "Once a day", enabled = busy == null) { vm.pcSetting("update_check", it) } },
            ))
        }
    }
}

@Composable
private fun AboutPage(vm: DeckViewModel, pc: PairedPc, conn: ConnState, back: String, pop: () -> Unit) {
    val ctx = LocalContext.current
    val info by vm.pcInfo.collectAsStateWithLifecycle()
    val role by vm.role.collectAsStateWithLifecycle()
    Screen(pc.name, back, pop) {
        group("about", inset = 16.dp, rows = listOfNotNull<@Composable () -> Unit>(
            @Composable { Cell("Connection", value = connectionText(conn, pc)) },
            (conn as? ConnState.Connected)?.let { c -> @Composable { Cell("Address", value = if (c.host == "127.0.0.1") "USB" else c.host) } },
            @Composable { Cell("This phone may", value = ROLE_TEXT[role] ?: role) },
            info?.version?.takeIf { it.isNotEmpty() }?.let { v -> @Composable { Cell("DeskMat on the PC", value = v) } },
            @Composable { Cell("DeskMat on this phone", value = appVersion(ctx)) },
        ))
        group("fp", header = "Security code of the PC", inset = 16.dp, rows = listOf(
            @Composable { Cell(prettyFingerprint(pc.fingerprint), sub = "The phone checks it on every connection") },
        ))
        group("addr", header = "Addresses this phone tries", inset = 16.dp, rows = pc.hosts.map { h ->
            @Composable { Cell(if (h == "127.0.0.1") "USB cable" else h, icon = if (h == "127.0.0.1") Icons.Filled.Info else Icons.Filled.Wifi, iconBg = Gray) }
        })
    }
}
