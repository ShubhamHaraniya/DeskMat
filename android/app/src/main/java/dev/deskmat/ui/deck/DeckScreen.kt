package dev.deskmat.ui.deck

import android.content.res.Configuration
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.filled.BatteryChargingFull
import androidx.compose.material.icons.filled.BatteryFull
import androidx.compose.material.icons.filled.LinkOff
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material.icons.filled.Usb
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.runtime.produceState
import kotlinx.serialization.json.put
import kotlinx.coroutines.delay
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.AutoMode
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.TextButton
import androidx.compose.runtime.key
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.draw.blur
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.text.font.FontWeight
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Profile
import dev.deskmat.data.model.Tile
import dev.deskmat.domain.DeckNav
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.net.ConnState
import dev.deskmat.ui.DeckViewModel
import dev.deskmat.ui.trackpad.TrackpadScreen
import dev.deskmat.ui.settings.SettingsScreen
import dev.deskmat.ui.theme.DeckColors
import kotlinx.coroutines.flow.collectLatest
import dev.deskmat.ui.theme.LocalDeckColors

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun DeckScreen(
    vm: DeckViewModel,
    pc: PairedPc,
    onEdit: (pageIndex: Int) -> Unit,
    /** Opens the editor on that page with that button picked. */
    onEditTile: (pageIndex: Int, tileId: String) -> Unit = { p, _ -> onEdit(p) },
) {
    val role by vm.role.collectAsStateWithLifecycle()
    // Set in the PC window under Phones; the PC refuses edits from other phones anyway.
    @Suppress("NAME_SHADOWING")
    val onEdit: (Int) -> Unit = { page ->
        if (role == "full") onEdit(page) else vm.say("This phone may not edit the deck (see Phones in the DeskMat window on the PC)")
    }
    val config by vm.config.collectAsStateWithLifecycle()
    val conn by vm.connState.collectAsStateWithLifecycle()
    val prefs by vm.prefs.collectAsStateWithLifecycle()
    val errorTiles by vm.errorTiles.collectAsStateWithLifecycle()
    val tileStates by vm.tileStates.collectAsStateWithLifecycle()
    val shownProfileId by vm.shownProfileId.collectAsStateWithLifecycle()
    val autoProfile by vm.autoProfile.collectAsStateWithLifecycle()
    val openFolder by vm.openFolder.collectAsStateWithLifecycle()
    val live by vm.live.collectAsStateWithLifecycle()
    val phoneTiles by vm.phoneTiles.collectAsStateWithLifecycle()
    val configError by vm.configError.collectAsStateWithLifecycle()
    // Held upright, a page with a portrait layout uses it.
    val upright = LocalConfiguration.current.orientation == Configuration.ORIENTATION_PORTRAIT
    val layoutFor: (Page) -> Page = { if (upright) DeckNav.portraitView(it) else it }
    val themeColors = LocalDeckColors.current
    val deckLook = config?.deck ?: DeckSettings()
    // Over a wallpaper the bar, the dots and the messages are white.
    val colors = if (deckLook.onWallpaper()) themeColors.copy(text = Color.White) else themeColors
    val snackbar = remember { SnackbarHostState() }
    val padOpen by vm.trackpad.collectAsStateWithLifecycle()
    val openPad: (() -> Unit)? = if (role == "view" || role == "safe") null else ({ vm.openTrackpad() })
    var showSettings by rememberSaveable { mutableStateOf(false) }
    var settingsStart by remember { mutableStateOf("root") }
    var showControl by remember { mutableStateOf(false) }
    var menuTile by remember { mutableStateOf<Tile?>(null) }
    var libraryGroup by remember { mutableStateOf<Page?>(null) }
    val recent by vm.recent.collectAsStateWithLifecycle()
    var showSearch by remember { mutableStateOf(false) }
    var searchByVoice by remember { mutableStateOf(false) }
    val speechContext = androidx.compose.ui.platform.LocalContext.current
    val speech = remember { PhoneSpeech(speechContext) }
    var removing by remember { mutableStateOf<Tile?>(null) }
    // The page on screen, for "Arrange" in Control Center.
    var shownIndex by remember { mutableStateOf(0) }
    val openSettings: (String) -> Unit = { route -> settingsStart = route; showControl = false; showSettings = true }
    LaunchedEffect(Unit) { vm.settingsRequests.collect { openSettings("root") } }
    val appCtx = androidx.compose.ui.platform.LocalContext.current
    LaunchedEffect(deckLook.springboard) {
        // Once: where the buttons went.
        val sp = appCtx.getSharedPreferences("ui", android.content.Context.MODE_PRIVATE)
        if (deckLook.springboard && !sp.getBoolean("ccHint", false)) {
            sp.edit().putBoolean("ccHint", true).apply()
            delay(1_500)
            vm.say("Tap the top bar or pull it down for Control Center: trackpad, editing and Settings")
        }
    }
    var confirmTile by remember { mutableStateOf<Tile?>(null) }

    LaunchedEffect(Unit) {
        // The newest message replaces the one on screen, so quick presses don't queue up.
        vm.messages.collectLatest { snackbar.showSnackbar(it) }
    }

    val deck = config?.deck ?: DeckSettings()
    val profile = DeckNav.profile(config, shownProfileId)
    val allPages = profile?.pages.orEmpty()
    val pages = DeckNav.swipePages(profile)
    val folder = openFolder?.let { id -> allPages.firstOrNull { it.id == id } }
    val connected = conn is ConnState.Connected
    val profileBar = ProfileBar(
        profiles = config?.profiles.orEmpty(),
        current = profile,
        auto = autoProfile.id != null && autoProfile.id == profile?.id,
        onPick = vm::pickProfile,
    )

    BackHandler(enabled = folder != null) { vm.closeFolder() }

    // Taps on tiles marked "confirm" ask first; everything else goes straight through.
    val onTrigger: (Tile, String) -> Unit = { tile, trigger ->
        if (trigger == "press" && tile.confirm) confirmTile = tile else vm.trigger(tile, trigger)
    }
    val tileContent: @Composable (Tile) -> Unit = { tile ->
        TileView(
            tile = tile,
            deck = deck,
            connected = connected,
            haptics = prefs.haptics,
            error = tile.id in errorTiles,
            onTrigger = onTrigger,
            on = DeckNav.isToggle(tile) && tileStates[tile.id] == true,
            over = live[tile.id],
            phone = phoneTiles[tile.id],
            onSlide = { v -> vm.slide(tile, v) },
            onMenu = if (deck.springboard) ({ t -> menuTile = t }) else null,
        )
    }

    // The Springboard look spaces the grid like the prototype: the icons and cards bring their own room.
    val gridSpacing = if (deck.springboard) 0.dp else deck.tileSpacing.dp
    val gridAspect = if (deck.springboard) 0f else deck.tileAspect
    val gridPadding = if (deck.springboard) Modifier.padding(horizontal = 24.dp, vertical = 4.dp) else Modifier.padding(deck.pagePadding.dp)
    // The dock shows icons only.
    val dockDeck = deck.copy(showLabels = false)
    val dockContent: @Composable (Tile) -> Unit = { tile ->
        TileView(
            tile = tile, deck = dockDeck, connected = connected, haptics = prefs.haptics, error = tile.id in errorTiles,
            onTrigger = onTrigger, on = DeckNav.isToggle(tile) && tileStates[tile.id] == true, over = live[tile.id],
            phone = phoneTiles[tile.id], onSlide = { v -> vm.slide(tile, v) },
            onMenu = if (deck.springboard) ({ t -> menuTile = t }) else null,
        )
    }
    // While a menu, folder or search is open, the home screen behind it blurs (Android 12 and newer).
    val overlay = menuTile != null || showSearch || libraryGroup != null || (deck.springboard && folder != null)
    val pageOf: (Tile) -> Int = { t -> allPages.indexOfFirst { p -> p.tiles.any { it.id == t.id } }.coerceAtLeast(0) }

    Box(Modifier.fillMaxSize()) {
    DeckWallpaper(deck)
    val askUi by vm.ask.collectAsStateWithLifecycle()
    val folderPages = remember(allPages) { allPages.associateBy { it.id } }
    // What the PC plays, from any "now playing" button or card on the deck (they all get the same).
    val musicTileId = remember(allPages) {
        allPages.flatMap { it.tiles }.firstOrNull {
            (it.live?.get("source") as? kotlinx.serialization.json.JsonPrimitive)?.content == "now_playing"
        }?.id
    }
    val musicFace = musicTileId?.let { live[it] }
    CompositionLocalProvider(LocalOnWallpaper provides deck.onWallpaper(), LocalSpringboard provides deck.springboard,
        LocalTrackpad provides openPad, LocalControl provides { showControl = true }, LocalFolderPages provides folderPages) {
    Box(
        Modifier
            .fillMaxSize()
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .blur(if (overlay) 22.dp else 0.dp),
    ) {
        if (pages.isEmpty()) {
            Column(Modifier.fillMaxSize()) {
                StatusBar(conn, pc, "", colors, profileBar, onEdit = { onEdit(0) }, onSettings = { openSettings("root") })
                Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                    Text(
                        if (connected) "The PC sent an empty deck." else "Waiting for your PC…",
                        color = colors.text.copy(alpha = 0.6f),
                    )
                }
            }
        } else if (folder != null && !deck.springboard) {
            LiveVitals(folder)
            Column(Modifier.fillMaxSize()) {
                StatusBar(
                    conn, pc, folder.name, colors, profileBar,
                    onEdit = { onEdit(allPages.indexOf(folder).coerceAtLeast(0)) },
                    onSettings = { openSettings("root") },
                    onBack = vm::closeFolder,
                )
                ConfigProblem(configError, colors)
                TileGrid(
                    page = layoutFor(folder),
                    spacing = gridSpacing,
                    aspect = gridAspect,
                    modifier = Modifier.weight(1f).fillMaxWidth().then(gridPadding),
                    tileContent = tileContent,
                )
            }
        } else {
            // A new profile starts on its first page.
            key(profile?.id) {
                // In the Springboard look the App Library comes after the last page, like on an iPhone.
                val pageCount by rememberUpdatedState(pages.size + if (deck.springboard) 1 else 0)
                val pagerState = rememberPagerState(pageCount = { pageCount })
                val current = pages.getOrNull(pagerState.currentPage) ?: pages.first()
                LiveVitals(current)
                SideEffect { shownIndex = allPages.indexOf(current).coerceAtLeast(0) }

                Column(Modifier.fillMaxSize()) {
                    StatusBar(
                        conn, pc, current.name, colors, profileBar,
                        onEdit = { onEdit(allPages.indexOf(current).coerceAtLeast(0)) },
                        onSettings = { openSettings("root") },
                    )
                    ConfigProblem(configError, colors)
                    HorizontalPager(
                        state = pagerState,
                        key = { idx -> pages.getOrNull(idx)?.id ?: idx },
                        modifier = Modifier.weight(1f).fillMaxWidth(),
                    ) { idx ->
                        if (deck.springboard && idx == pages.size) {
                            AppLibrary(pages = allPages, recent = recent, icon = dockContent, onOpenGroup = { libraryGroup = it })
                            return@HorizontalPager
                        }
                        val page = pages.getOrNull(idx) ?: return@HorizontalPager
                        TileGrid(
                            page = layoutFor(page),
                            spacing = gridSpacing,
                            aspect = gridAspect,
                            modifier = Modifier.fillMaxSize()
                                .then(if (deck.springboard) Modifier
                                    // Like an iPhone: hold an empty spot to arrange, pull down to search.
                                    .pointerInput(page.id) { detectTapGestures(onLongPress = { onEdit(allPages.indexOf(page).coerceAtLeast(0)) }) }
                                    .pointerInput(page.id, "search") {
                                        var pulled = 0f
                                        detectVerticalDragGestures(onDragStart = { pulled = 0f }, onDragEnd = { if (pulled > 90f) showSearch = true }) { _, dy -> pulled += dy }
                                    } else Modifier)
                                .then(gridPadding),
                            tileContent = tileContent,
                        )
                    }
                    // Like an iPhone: the App Library has its own search at the top, so no pill under it.
                    if (deck.springboard && (pagerState.currentPage < pages.size || pagerState.isScrollInProgress))
                        SearchPill(pages.size + 1, pagerState.currentPage, pagerState.isScrollInProgress,
                            onTalk = if (speech.available()) ({ searchByVoice = true; showSearch = true }) else null) {
                            searchByVoice = false
                            showSearch = true
                        }
                    else if (deck.springboard) Spacer(Modifier.height(34.dp))
                    else if (pages.size > 1) PageDots(pages.size, pagerState.currentPage, colors)
                    val dockPage = allPages.firstOrNull { it.dock }
                    if (deck.springboard && dockPage != null && dockPage.tiles.isNotEmpty()) DockBar(dockPage, dockContent)
                }
            }
        }

        (conn as? ConnState.Rejected)?.let { rejected ->
            RejectedOverlay(rejected.reason, onPairAgain = vm::pairAgain)
        }
    }
    // The music island under the camera while the PC plays something; over the pages, so opening it moves nothing.
    if (deck.springboard && !overlay && pages.isNotEmpty()) {
        Box(Modifier.fillMaxWidth().windowInsetsPadding(WindowInsets.safeDrawing), contentAlignment = Alignment.TopCenter) {
            MusicIsland(musicFace, onMedia = { op -> vm.control("media") { put("action", op) } })
        }
    }
    // iPhone-style layers over the blurred home screen.
    if (deck.springboard && folder != null) {
        LiveVitals(folder)
        FolderOverlay(folder, layoutFor(folder), onClose = vm::closeFolder, tileContent = tileContent)
    }
    libraryGroup?.let { g -> FolderOverlay(g, g, onClose = { libraryGroup = null }, tileContent = tileContent) }
    if (showSearch) {
        Spotlight(
            pages = allPages, deck = deck,
            onRun = { t -> onTrigger(t, "press") },
            onTrackpad = { vm.openTrackpad() },
            onSettings = { openSettings("root") },
            onClose = { showSearch = false; searchByVoice = false; vm.clearAsk() },
            ask = askUi,
            onAsk = { text -> vm.ask(text) },
            onAnswer = { yes -> vm.answerAsk(yes) },
            speech = speech,
            listenAtStart = searchByVoice,
        )
    }
    menuTile?.let { t ->
        IconMenu(
            tile = t, deck = deck, canEdit = role == "full",
            onRun = if (t.action != null) ({ onTrigger(t, "press") }) else null,
            onEditButton = { if (role == "full") onEditTile(pageOf(t), t.id) },
            onEditHome = { onEdit(pageOf(t)) },
            onRemove = { removing = t },
            onClose = { menuTile = null },
        )
    }
    }

    // Full-screen layers over the deck, then the messages above everything.
    // The trackpad slides up from the bottom, Settings in from the right, like iOS apps opening.
    androidx.compose.animation.AnimatedVisibility(
        visible = padOpen,
        enter = androidx.compose.animation.slideInVertically(androidx.compose.animation.core.tween(260)) { it / 3 } +
            androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(200)),
        exit = androidx.compose.animation.slideOutVertically(androidx.compose.animation.core.tween(200)) { it / 3 } +
            androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(160)),
    ) { TrackpadScreen(vm, onClose = vm::closeTrackpad) }
    androidx.compose.animation.AnimatedVisibility(
        visible = showControl,
        enter = androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(180)) +
            androidx.compose.animation.scaleIn(androidx.compose.animation.core.tween(220), initialScale = 0.94f),
        exit = androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(160)) +
            androidx.compose.animation.scaleOut(androidx.compose.animation.core.tween(160), targetScale = 0.96f),
    ) {
        ControlCenter(
            vm = vm, pc = pc, conn = conn, deck = deck,
            onClose = { showControl = false },
            onEdit = { showControl = false; onEdit(shownIndex) },
            onSettings = openSettings,
        )
    }
    androidx.compose.animation.AnimatedVisibility(
        visible = showSettings,
        enter = androidx.compose.animation.slideInHorizontally(androidx.compose.animation.core.tween(280)) { it } +
            androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(200)),
        exit = androidx.compose.animation.slideOutHorizontally(androidx.compose.animation.core.tween(240)) { it } +
            androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(200)),
    ) {
        SettingsScreen(
            vm = vm, pc = pc, conn = conn, prefs = prefs, start = settingsStart,
            onClose = { showSettings = false; settingsStart = "root" },
            onEditLayout = { index ->
                showSettings = false
                onEdit(index)
            },
            onTrackpad = { vm.openTrackpad() },
        )
    }
    SnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter).windowInsetsPadding(WindowInsets.safeDrawing).padding(12.dp))
    }

    removing?.let { t ->
        dev.deskmat.ui.ios.IosAlert(
            title = "Remove “${t.label.ifEmpty { "this button" }}”?",
            message = "It is removed from the deck on the PC and on every phone.",
            buttons = listOf(
                dev.deskmat.ui.ios.IosButton("Cancel", bold = true, onClick = { removing = null }),
                dev.deskmat.ui.ios.IosButton("Remove", destructive = true, onClick = {
                    removing = null
                    val pid = profile?.id
                    if (pid != null) vm.savePages(pid, "Removed") { list ->
                        list.map { p -> if (p.tiles.any { it.id == t.id }) p.copy(tiles = p.tiles.filterNot { it.id == t.id }) else p }
                    }
                }),
            ),
            onDismiss = { removing = null },
        )
    }

    confirmTile?.let { tile ->
        dev.deskmat.ui.ios.IosAlert(
            title = tile.label.ifEmpty { "Run this?" },
            message = "This runs on ${pc.name}.",
            buttons = listOf(
                dev.deskmat.ui.ios.IosButton("Cancel", onClick = { confirmTile = null }),
                dev.deskmat.ui.ios.IosButton("Run", bold = true, onClick = {
                    confirmTile = null
                    vm.trigger(tile, "press")
                }),
            ),
            onDismiss = { confirmTile = null },
        )
    }

}

/** Asks the PC for live vitals only while the page on screen shows some. */
@Composable
private fun LiveVitals(page: Page) {
    val vitals = LocalVitals.current
    // Clocks and sliders need no vitals.
    val liveTiles = page.tiles.any { it.widget != null && it.widget.type != "clock" && it.widget.type != "slider" }
    DisposableEffect(vitals, liveTiles) {
        vitals?.want("deck", liveTiles)
        onDispose { vitals?.want("deck", false) }
    }
}

private class ProfileBar(
    val profiles: List<Profile>,
    val current: Profile?,
    /** The current profile was chosen by the app in front on the PC. */
    val auto: Boolean,
    val onPick: (String) -> Unit,
)

/** The profile's name; tap it to switch when there are several. */
@Composable
private fun ProfileChip(bar: ProfileBar, colors: DeckColors) {
    val current = bar.current ?: return
    if (bar.profiles.size < 2) return
    var open by remember { mutableStateOf(false) }
    Box {
        Row(
            Modifier.clip(CircleShape)
                .background(colors.text.copy(alpha = 0.10f))
                .clickable { open = true }
                .padding(horizontal = 10.dp, vertical = 3.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (bar.auto) {
                Icon(Icons.Filled.AutoMode, "Picked by the app in front on the PC",
                    tint = colors.accent, modifier = Modifier.size(13.dp))
                Spacer(Modifier.width(4.dp))
            }
            Text(current.name.ifEmpty { current.id }, color = colors.text.copy(alpha = 0.8f), fontSize = 12.sp, maxLines = 1)
            Icon(Icons.Filled.ArrowDropDown, null, tint = colors.text.copy(alpha = 0.6f), modifier = Modifier.size(16.dp))
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            bar.profiles.forEach { p ->
                DropdownMenuItem(
                    text = {
                        Text(
                            p.name.ifEmpty { p.id },
                            fontWeight = if (p.id == current.id) FontWeight.Bold else FontWeight.Normal,
                        )
                    },
                    onClick = {
                        open = false
                        bar.onPick(p.id)
                    },
                )
            }
        }
    }
}

@Composable
private fun StatusBar(
    conn: ConnState,
    pc: PairedPc,
    pageName: String,
    colors: DeckColors,
    profileBar: ProfileBar,
    onEdit: () -> Unit,
    onSettings: () -> Unit,
    onBack: (() -> Unit)? = null,
) {
    val (dot, text) = when (conn) {
        is ConnState.Connected -> Color(0xFF66BB6A) to
            "${conn.server} · ${if (conn.host == "127.0.0.1") "USB" else "Wi-Fi"}"
        is ConnState.Connecting -> Color(0xFFFFB74D) to "Connecting to ${pc.name}…"
        is ConnState.Searching -> Color(0xFFFFB74D) to "Looking for ${conn.name} on the Wi-Fi…"
        is ConnState.Waiting -> Color(0xFFFFB74D) to "Reconnecting… (${conn.reason})"
        is ConnState.Rejected -> Color(0xFFEF5350) to "Not paired"
        ConnState.Idle -> Color(0xFF9E9E9E) to "Idle"
    }
    if (LocalSpringboard.current) {
        SpringStatusBar(conn, pc, colors, profileBar, onEdit, onSettings, onBack, pageName)
        return
    }
    val dim = colors.text.copy(alpha = 0.85f)
    Row(
        Modifier.fillMaxWidth().height(38.dp).padding(horizontal = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (onBack != null) {
            Row(
                Modifier.clip(CircleShape).clickable(onClick = onBack).padding(end = 8.dp, top = 2.dp, bottom = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, "Close folder", tint = colors.text, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(4.dp))
                Text(pageName.ifEmpty { "Folder" }, color = colors.text, fontSize = 13.sp, maxLines = 1,
                    fontWeight = FontWeight.Medium)
            }
            Spacer(Modifier.weight(1f))
        } else {
            Box(Modifier.size(8.dp).clip(CircleShape).background(dot))
            Spacer(Modifier.width(8.dp))
            Text(text, color = dim, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 1,
                overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            ProfileChip(profileBar, colors)
            Spacer(Modifier.width(8.dp))
            Text(pageName, color = dim, fontSize = 12.sp, maxLines = 1)
        }
        Spacer(Modifier.width(8.dp))
        LocalTrackpad.current?.let { openPad ->
            Icon(Icons.Filled.Mouse, "Trackpad", tint = colors.text,
                modifier = Modifier.clip(CircleShape).background(colors.text.copy(alpha = 0.16f)).clickable(onClick = openPad)
                    .padding(6.dp).size(16.dp))
            Spacer(Modifier.width(6.dp))
        }
        Icon(Icons.Filled.Edit, "Edit layout", tint = colors.text,
            modifier = Modifier.clip(CircleShape).background(colors.text.copy(alpha = 0.16f)).clickable(onClick = onEdit)
                .padding(6.dp).size(16.dp))
        Spacer(Modifier.width(6.dp))
        Icon(Icons.Filled.Settings, "Settings", tint = colors.text,
            modifier = Modifier.clip(CircleShape).background(colors.text.copy(alpha = 0.16f)).clickable(onClick = onSettings)
                .padding(6.dp).size(16.dp))
    }
}

/** The prototype's status bar: the time on the left; the PC, the battery, edit and settings on the right. */
@Composable
private fun SpringStatusBar(
    conn: ConnState,
    pc: PairedPc,
    colors: DeckColors,
    profileBar: ProfileBar,
    onEdit: () -> Unit,
    onSettings: () -> Unit,
    onBack: (() -> Unit)?,
    pageName: String,
) {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val now by produceState(System.currentTimeMillis()) {
        while (true) {
            value = System.currentTimeMillis()
            delay(10_000L - value % 10_000L)
        }
    }
    val battery = remember(now / 60_000) { dev.deskmat.data.device.PhoneBits.battery(ctx) }
    val time = remember(now / 10_000) { java.text.SimpleDateFormat("HH:mm", java.util.Locale.getDefault()).format(java.util.Date(now)) }
    val (state, name) = when (conn) {
        is ConnState.Connected -> (if (conn.host == "127.0.0.1") Icons.Filled.Usb else Icons.Filled.Wifi) to conn.server
        is ConnState.Rejected -> Icons.Filled.LinkOff to "Not paired"
        else -> Icons.Filled.Sync to "Connecting to ${pc.name}…"
    }
    val ok = conn is ConnState.Connected
    // Like an iPhone: no buttons up here. Tap the bar or pull it down for Control Center.
    val openControl = LocalControl.current
    Row(
        Modifier.fillMaxWidth().height(36.dp)
            .pointerInput(Unit) {
                var pulled = 0f
                detectVerticalDragGestures(onDragStart = { pulled = 0f }, onDragEnd = { if (pulled > 40f) openControl() }) { _, dy -> pulled += dy }
            }
            .clickable(onClick = openControl)
            .padding(horizontal = 24.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (onBack != null) {
            Row(
                Modifier.clip(CircleShape).clickable(onClick = onBack).padding(end = 10.dp, top = 2.dp, bottom = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, "Close folder", tint = colors.text, modifier = Modifier.size(18.dp))
                Text(" " + pageName.ifEmpty { "Folder" }, color = colors.text, fontSize = 13.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
            }
        } else {
            Text(time, color = colors.text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 6.dp))
        }
        Spacer(Modifier.weight(1f))
        // Like an iPhone: only the connection and the battery up here (the PC's name is in Control Center).
        Icon(state, name, tint = if (ok) colors.text else Color(0xFFFFB74D), modifier = Modifier.size(17.dp))
        if (battery != null) {
            Spacer(Modifier.width(8.dp))
            IosBattery(battery.percent, battery.charging, colors.text)
        }
        Spacer(Modifier.width(6.dp))
    }
}

/** Opens Control Center. */
private val LocalControl = staticCompositionLocalOf<() -> Unit> { {} }

/** Opens the trackpad; null when this phone may not use it. */
private val LocalTrackpad = staticCompositionLocalOf<(() -> Unit)?> { null }

/** A deck from the PC that this app could not read: the old deck stays, with this line above it. */
@Composable
private fun ConfigProblem(text: String?, colors: DeckColors) {
    text ?: return
    Text(
        text,
        color = Color(0xFFEF5350),
        fontSize = 12.sp,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
        modifier = Modifier.fillMaxWidth().background(colors.text.copy(alpha = 0.06f)).padding(horizontal = 12.dp, vertical = 4.dp),
    )
}

/** The dock: a frosted bar of icons under every page, like a phone's home screen. */
@Composable
private fun DockBar(page: Page, content: @Composable (Tile) -> Unit) {
    androidx.compose.foundation.layout.BoxWithConstraints(
        Modifier.fillMaxWidth().padding(start = 8.dp, end = 8.dp, top = 2.dp, bottom = 4.dp), contentAlignment = Alignment.Center,
    ) {
        // Like the iPhone's dock: as wide as the screen, the icons spread evenly, the same size as on the pages.
        val tiles = page.tiles.sortedBy { it.col }
        val slots = tiles.size.coerceAtLeast(4)
        val side = ((maxWidth - 24.dp) / slots * 0.9f).coerceIn(44.dp, 80.dp)
        Row(
            Modifier.fillMaxWidth().glass(RoundedCornerShape(34.dp)).padding(horizontal = 12.dp, vertical = 6.dp),
            horizontalArrangement = if (tiles.size >= 4) Arrangement.SpaceEvenly else Arrangement.spacedBy(side * 0.45f, Alignment.CenterHorizontally),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            tiles.forEach { t -> key(t.id) { Box(Modifier.size(side)) { content(t) } } }
        }
    }
}

@Composable
private fun PageDots(count: Int, current: Int, colors: DeckColors) {
    Row(
        Modifier.fillMaxWidth().height(16.dp),
        horizontalArrangement = Arrangement.Center,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        repeat(count) { i ->
            Box(
                Modifier
                    .padding(horizontal = 3.dp)
                    .size(width = if (i == current) 16.dp else 7.dp, height = 7.dp)
                    .clip(CircleShape)
                    .background(colors.text.copy(alpha = if (i == current) 0.95f else 0.38f)),
            )
        }
    }
}

@Composable
private fun RejectedOverlay(reason: String, onPairAgain: () -> Unit) {
    Box(
        Modifier.fillMaxSize().background(Color(0xE6000000)).clickable(enabled = true, onClick = {}),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(32.dp)) {
            Text(reason, color = Color.White, textAlign = TextAlign.Center, style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(16.dp))
            Button(onClick = onPairAgain) { Text("Pair again") }
        }
    }
}
