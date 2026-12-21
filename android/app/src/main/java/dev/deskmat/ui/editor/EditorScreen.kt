package dev.deskmat.ui.editor

import android.view.HapticFeedbackConstants
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.MoreHoriz
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Surface
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.text.font.FontWeight
import dev.deskmat.ui.deck.SquircleIcon
import dev.deskmat.ui.deck.glass
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.StartOffset
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.OpenInFull
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Wallpaper
import androidx.compose.runtime.CompositionLocalProvider
import dev.deskmat.ui.deck.Badge
import dev.deskmat.ui.deck.DeckWallpaper
import dev.deskmat.ui.deck.LocalOnWallpaper
import dev.deskmat.ui.deck.onWallpaper
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Redo
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import dev.deskmat.ui.deck.LocalVitals
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile
import dev.deskmat.ui.deck.GridGeometry
import dev.deskmat.ui.deck.TileFace
import dev.deskmat.ui.theme.LocalDeckColors
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/**
 * Layout editor. Tap a tile to edit it, tap + to add one, drag to move (the tiles it lands on make
 * room), pull the blue corner to resize, pinch to change the grid. Nothing is sent until Save.
 */
@Composable
fun EditorScreen(vm: EditorViewModel, connected: Boolean) {
    val s = vm.state ?: return
    val profile = s.draft.activeProfileOrFirst() ?: return
    val pages = profile.pages
    val page = pages.getOrNull(s.pageIndex) ?: return
    val deck = s.draft.deck
    // Held upright, a wide page is edited the way the deck shows it then: 4 columns, in order.
    val upright = androidx.compose.ui.platform.LocalConfiguration.current.orientation ==
        android.content.res.Configuration.ORIENTATION_PORTRAIT
    val flow = upright && dev.deskmat.domain.DeckNav.needsAutoPortrait(page)
    val shownPage = if (flow) dev.deskmat.domain.DeckNav.autoPortrait(page) else page
    val colors = LocalDeckColors.current.let { if (deck.onWallpaper()) it.copy(text = Color.White) else it }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    var showAdd by remember { mutableStateOf(false) }
    var showWall by remember { mutableStateOf(false) }
    var showStyle by remember { mutableStateOf(false) }
    var showPage by remember { mutableStateOf(false) }
    var showProfiles by remember { mutableStateOf(false) }
    var confirmDiscard by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) { vm.messages.collect { snackbar.showSnackbar(it) } }
    // Live data while editing: previews of vitals tiles, and the list of metrics the PC offers.
    val vitals = LocalVitals.current
    DisposableEffect(vitals) {
        vitals?.want("editor", true)
        onDispose { vitals?.want("editor", false) }
    }
    BackHandler { if (s.dirty) confirmDiscard = true else vm.exit() }

    var detail by remember { mutableStateOf(false) }
    // "Edit Button" on the home screen: straight to the button's full editor, not the size bar
    androidx.compose.runtime.LaunchedEffect(s.inspect) {
        if (s.inspect) {
            detail = true
            vm.inspected()
        }
    }
    var menu by remember { mutableStateOf(false) }
    val selectedTile = s.selected?.let { id -> page.tiles.firstOrNull { it.id == id } }
    val dockPage = pages.firstOrNull { it.dock }

    Box(Modifier.fillMaxSize()) {
    DeckWallpaper(deck)
    CompositionLocalProvider(LocalOnWallpaper provides deck.onWallpaper(), LocalDeckColors provides colors) {
    Box(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing)) {
        Column(Modifier.fillMaxSize()) {
            // ---- the edit bar, like a phone's home screen in edit mode ----
            Row(
                Modifier.fillMaxWidth().height(44.dp).padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                // Like an iPhone's home screen while editing: + and Edit on the left, Done on the right.
                GlassButton(Icons.Filled.Add, null, "Add a button or widget") { showAdd = true }
                Box {
                    GlassButton(Icons.Filled.ArrowDropDown, "Edit", "Edit menu") { menu = true }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }, shape = RoundedCornerShape(14.dp)) {
                        DropdownMenuItem(text = { Text("Undo") }, enabled = s.canUndo, onClick = { menu = false; vm.undo() })
                        DropdownMenuItem(text = { Text("Redo") }, enabled = s.canRedo, onClick = { menu = false; vm.redo() })
                        HorizontalDivider()
                        if (deck.springboard) DropdownMenuItem(text = { Text("Wallpaper") }, onClick = { menu = false; showWall = true })
                        DropdownMenuItem(text = { Text("This page") }, onClick = { menu = false; showPage = true })
                        DropdownMenuItem(text = { Text("Profile: ${profile.name.ifEmpty { profile.id }}") }, onClick = { menu = false; showProfiles = true })
                        DropdownMenuItem(text = { Text("Look") }, onClick = { menu = false; showStyle = true })
                        HorizontalDivider()
                        DropdownMenuItem(text = { Text("New page") }, onClick = { menu = false; vm.addPage() })
                        DropdownMenuItem(text = { Text("New page of PC vitals") }, onClick = { menu = false; vm.addVitalsPage(vitals?.meta?.value?.keys.orEmpty()) })
                        if (s.hasClipboard) DropdownMenuItem(text = { Text("Paste button") }, onClick = { menu = false; vm.paste() })
                        HorizontalDivider()
                        DropdownMenuItem(text = { Text("Cancel editing", color = Color(0xFFFF3B30)) },
                            onClick = { menu = false; if (s.dirty) confirmDiscard = true else vm.exit() })
                    }
                }
                Text(
                    if (!connected) "Not connected. Keep editing; Done saves once it's back." else "",
                    color = Color(0xFFFFB74D), fontSize = 12.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                    maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
                )
                if (s.canUndo) GlassButton(Icons.AutoMirrored.Filled.Undo, null, "Undo") { vm.undo() }
                Surface(
                    onClick = { vm.save() }, enabled = !s.saving && connected, shape = RoundedCornerShape(16.dp),
                    color = Color.White.copy(alpha = 0.92f), modifier = Modifier.height(32.dp),
                ) {
                    Box(Modifier.padding(horizontal = 18.dp), contentAlignment = Alignment.Center) {
                        if (s.saving) CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
                        else Text("Done", color = Color.Black, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                    }
                }
            }
            if (deck.springboard) {
                // Like an iPhone: no instructions while the icons jiggle.
            } else if (flow) {
                Text("Upright, buttons keep their order in 4 columns. Drag to reorder; turn the phone sideways for the wide layout.",
                    color = colors.text.copy(alpha = 0.75f), fontSize = 11.sp, modifier = Modifier.padding(horizontal = 24.dp))
            } else if (page.portrait != null) {
                Text("This page has its own upright layout, arranged in the DeskMat window on the PC. Here you edit the sideways one.",
                    color = colors.text.copy(alpha = 0.75f), fontSize = 11.sp, modifier = Modifier.padding(horizontal = 24.dp))
            }

            // ---- the grid, with the same spacing as the deck ----
            key(s.pageIndex) {
                EditorGrid(
                    page = shownPage,
                    deck = deck,
                    selected = s.selected,
                    onTapTile = { id -> detail = false; vm.select(id) },
                    onTapEmpty = { r, c -> detail = true; if (flow) vm.addTileAnywhere() else vm.addTileAt(r, c) },
                    onPlace = if (flow) vm::placeUpright else vm::place,
                    onRemove = vm::delete,
                    onPinch = { d -> if (!flow) vm.pinch(d) },
                    onSwipe = { dir ->
                        // Swipe sideways on an empty spot for the next or previous page (folders and the dock stay out).
                        val order = pages.indices.filter { !pages[it].folder && !pages[it].dock }
                        val at = order.indexOf(s.pageIndex)
                        val to = order.getOrNull(if (at < 0) 0 else at + dir)
                        if (to != null) vm.setPage(to)
                    },
                    modifier = Modifier.weight(1f).fillMaxWidth().then(
                        if (deck.springboard) Modifier.padding(horizontal = 24.dp, vertical = 4.dp) else Modifier.padding(deck.pagePadding.dp)),
                )
            }

            // ---- pages as dots: tap to switch, + to add ----
            Row(
                Modifier.fillMaxWidth().height(22.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                pages.forEachIndexed { i, p ->
                    val cur = i == s.pageIndex
                    Box(
                        Modifier.padding(horizontal = 3.dp).clip(CircleShape).clickable { if (cur) showPage = true else vm.setPage(i) }
                            .padding(4.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        when {
                            p.dock -> Text("Dock", color = colors.text.copy(alpha = if (cur) 1f else 0.6f), fontSize = 10.sp, fontWeight = FontWeight.Bold)
                            p.folder -> Icon(Icons.Filled.Folder, p.name, tint = colors.text.copy(alpha = if (cur) 1f else 0.55f), modifier = Modifier.size(12.dp))
                            else -> Box(Modifier.size(width = if (cur) 16.dp else 7.dp, height = 7.dp).clip(CircleShape)
                                .background(colors.text.copy(alpha = if (cur) 0.95f else 0.4f)))
                        }
                    }
                }
                Box(Modifier.padding(horizontal = 3.dp).clip(CircleShape).clickable { vm.addPage() }.padding(4.dp)) {
                    Icon(Icons.Filled.Add, "New page", tint = colors.text.copy(alpha = 0.7f), modifier = Modifier.size(12.dp))
                }
            }

            // ---- the dock (tap it to edit the dock's buttons) ----
            if (deck.springboard && dockPage != null && dockPage.tiles.isNotEmpty() && !page.dock) {
                // The same full-width dock as the home screen; tap it to arrange its buttons.
                androidx.compose.foundation.layout.BoxWithConstraints(
                    Modifier.fillMaxWidth().padding(start = 8.dp, end = 8.dp, top = 2.dp, bottom = 4.dp),
                ) {
                    val dockTiles = dockPage.tiles.sortedBy { it.col }
                    val side = ((maxWidth - 24.dp) / dockTiles.size.coerceAtLeast(4) * 0.9f).coerceIn(44.dp, 80.dp)
                    Row(
                        Modifier.fillMaxWidth().glass(RoundedCornerShape(34.dp)).clickable { vm.setPage(pages.indexOf(dockPage)) }
                            .padding(horizontal = 12.dp, vertical = 6.dp),
                        horizontalArrangement = if (dockTiles.size >= 4) Arrangement.SpaceEvenly
                            else Arrangement.spacedBy(side * 0.45f, Alignment.CenterHorizontally),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        dockTiles.forEach { t -> Box(Modifier.size(side), contentAlignment = Alignment.Center) { SquircleIcon(t, side * 0.8f) } }
                    }
                }
            }
        }

        // ---- the size bar for the button you tapped ----
        if (selectedTile != null && !detail) {
            SizeBar(
                tile = selectedTile, page = page,
                onSize = { r, c -> vm.resize(selectedTile.id, r, c) },
                onDock = if (!page.dock && selectedTile.widget == null && deck.springboard) ({ vm.toDock(selectedTile.id) }) else null,
                onEdit = { detail = true },
                onClose = { vm.select(null) },
                modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 10.dp),
            )
        }
        SnackbarHost(snackbar, Modifier.align(Alignment.TopCenter).padding(top = 48.dp))
    }
    }
    }

    if (showAdd) AddSheet(vm, onDismiss = { showAdd = false }, onAdded = { detail = true })
    if (showWall) WallpaperSheet(vm, deck, onDismiss = { showWall = false })

    if (selectedTile != null && detail) TileInspector(vm, page, selectedTile, deck, s.uploading)
    if (showStyle) StyleSheet(vm, deck, onDismiss = { showStyle = false }) { msg -> scope.launch { snackbar.showSnackbar(msg) } }
    if (showPage) PageDialog(vm, page, s.pageIndex, pages.size, onDismiss = { showPage = false })
    if (showProfiles) ProfileDialog(vm, s, onDismiss = { showProfiles = false })

    if (confirmDiscard) {
        AlertDialog(
            onDismissRequest = { confirmDiscard = false },
            title = { Text("Discard changes?") },
            text = { Text("Your edits have not been saved to the PC.") },
            confirmButton = {
                TextButton(onClick = {
                    confirmDiscard = false
                    vm.exit()
                }) { Text("Discard", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { confirmDiscard = false }) { Text("Keep editing") } },
        )
    }

    s.conflict?.let { msg ->
        AlertDialog(
            onDismissRequest = vm::dismissConflict,
            title = { Text("The deck changed on the PC") },
            text = { Text("$msg.\n\nSomeone edited config.json or saved from another phone while you were editing.") },
            confirmButton = { TextButton(onClick = { vm.save(force = true) }) { Text("Overwrite with mine") } },
            dismissButton = {
                Row {
                    TextButton(onClick = vm::reloadFromPc) { Text("Discard mine") }
                    TextButton(onClick = vm::dismissConflict) { Text("Cancel") }
                }
            },
        )
    }
}

@Composable
private fun EditorGrid(
    page: Page,
    deck: DeckSettings,
    selected: String?,
    onTapTile: (String) -> Unit,
    onTapEmpty: (Int, Int) -> Unit,
    onPlace: (String, Int, Int, Int, Int) -> Unit,
    onRemove: (String) -> Unit,
    onPinch: (Int) -> Unit,
    onSwipe: (Int) -> Unit = {},
    modifier: Modifier = Modifier,
) {
    val colors = LocalDeckColors.current
    val density = LocalDensity.current
    val currentPinch by rememberUpdatedState(onPinch)
    val currentSwipe by rememberUpdatedState(onSwipe)
    // Where a dragged or resized tile would land: row, col, rowSpan, colSpan.
    var ghost by remember { mutableStateOf<IntArray?>(null) }

    BoxWithConstraints(
        modifier.pointerInput(Unit) {
            // Two-finger pinch: zoom in = fewer, bigger cells; zoom out = more cells.
            // Single-finger input is left alone for the tiles' tap and drag handling.
            awaitEachGesture {
                val first = awaitFirstDown(requireUnconsumed = false)
                var zoom = 1f
                var sx = 0f
                var sy = 0f
                var swiped = false
                var fingers = 1
                do {
                    val event = awaitPointerEvent()
                    fingers = maxOf(fingers, event.changes.count { it.pressed })
                    // One finger moving sideways on an empty spot (a tile's own drag consumes its moves): change page.
                    val one = event.changes.firstOrNull { it.id == first.id }
                    if (fingers == 1 && one != null && !one.isConsumed && !swiped) {
                        sx += one.position.x - one.previousPosition.x
                        sy += one.position.y - one.previousPosition.y
                        if (kotlin.math.abs(sx) > 90f * density.density && kotlin.math.abs(sx) > kotlin.math.abs(sy) * 1.6f) {
                            swiped = true
                            currentSwipe(if (sx < 0) 1 else -1)
                        }
                    }
                    if (event.changes.count { it.pressed } >= 2) {
                        zoom *= event.calculateZoom()
                        if (zoom > 1.35f) {
                            currentPinch(-1)
                            zoom = 1f
                        } else if (zoom < 0.74f) {
                            currentPinch(1)
                            zoom = 1f
                        }
                        event.changes.forEach { if (it.positionChanged()) it.consume() }
                    }
                } while (event.changes.any { it.pressed })
            }
        },
    ) {
        val g = with(density) {
            GridGeometry.of(maxWidth.toPx(), maxHeight.toPx(), page.rows, page.cols,
                if (deck.springboard) 0f else deck.tileSpacing.dp.toPx(), if (deck.springboard) 0f else deck.tileAspect)
        }
        val cellShape = RoundedCornerShape(if (deck.springboard) 18.dp else deck.tileRadius.dp)
        fun Float.dp() = with(density) { this@dp.toDp() }

        // Empty cells with a "+".
        for (r in 0 until page.rows) for (c in 0 until page.cols) {
            val covered = page.tiles.any { r in it.row until it.row + it.rowSpan && c in it.col until it.col + it.colSpan }
            if (covered || deck.springboard) continue      // an iPhone shows no empty slots; + at the top adds
            Box(
                Modifier
                    .offset { IntOffset(g.x(c).roundToInt(), g.y(r).roundToInt()) }
                    .size(g.cellW.dp(), g.cellH.dp())
                    .padding(if (deck.springboard) 6.dp else 0.dp)
                    .clip(cellShape)
                    .background(colors.text.copy(alpha = if (deck.springboard) 0.08f else 0f))
                    .border(1.dp, colors.text.copy(alpha = 0.25f), cellShape)
                    .clickable { onTapEmpty(r, c) },
                contentAlignment = Alignment.Center,
            ) { Text("+", color = colors.text.copy(alpha = 0.5f), fontSize = 22.sp) }
        }

        ghost?.let { (r, c, rs, cs) ->
            Box(
                Modifier
                    .offset { IntOffset(g.x(c).roundToInt(), g.y(r).roundToInt()) }
                    .size(g.w(cs).dp(), g.h(rs).dp())
                    .padding(4.dp)
                    .clip(RoundedCornerShape(22.dp))
                    .background(Color.White.copy(alpha = 0.16f))
                    .border(2.dp, Color.White.copy(alpha = 0.8f), RoundedCornerShape(22.dp)),
            )
        }

        page.tiles.forEachIndexed { i, tile ->
            key(tile.id) {
                DraggableTile(
                    tile, deck, g, page, selected == tile.id, i,
                    onTap = onTapTile,
                    onPlace = onPlace,
                    onRemove = onRemove,
                    onGhost = { ghost = it },
                )
            }
        }
    }
}

/**
 * A tile in the editor. Drag it to move it (the tiles it lands on make room); pull the blue
 * corner to make it bigger or smaller; tap it to edit; tap the "-" to remove it.
 */
@Composable
private fun DraggableTile(
    tile: Tile,
    deck: DeckSettings,
    g: GridGeometry,
    page: Page,
    isSelected: Boolean,
    index: Int,
    onTap: (String) -> Unit,
    onPlace: (String, Int, Int, Int, Int) -> Unit,
    onRemove: (String) -> Unit,
    onGhost: (IntArray?) -> Unit,
) {
    val density = LocalDensity.current
    val view = LocalView.current
    var drag by remember { mutableStateOf(Offset.Zero) }
    var dragging by remember { mutableStateOf(false) }
    var grow by remember { mutableStateOf(Offset.Zero) }
    var resizing by remember { mutableStateOf(false) }
    val currentTile by rememberUpdatedState(tile)
    val currentG by rememberUpdatedState(g)
    val currentPage by rememberUpdatedState(page)
    val currentPlace by rememberUpdatedState(onPlace)
    val currentGhost by rememberUpdatedState(onGhost)
    val x = g.x(tile.col)
    val y = g.y(tile.row)
    val w = with(density) { (g.w(tile.colSpan) + if (resizing) grow.x else 0f).coerceAtLeast(g.cellW * 0.6f).toDp() }
    val h = with(density) { (g.h(tile.rowSpan) + if (resizing) grow.y else 0f).coerceAtLeast(g.cellH * 0.6f).toDp() }

    fun dropCell(): IntArray {
        val t = currentTile
        val geo = currentG
        val (row, col) = geo.cellAt(geo.x(t.col) + drag.x + geo.cellW / 2, geo.y(t.row) + drag.y + geo.cellH / 2)
        return intArrayOf(
            row.coerceAtMost(currentPage.rows - t.rowSpan).coerceAtLeast(0),
            col.coerceAtMost(currentPage.cols - t.colSpan).coerceAtLeast(0), t.rowSpan, t.colSpan,
        )
    }

    fun newSize(): IntArray {
        val t = currentTile
        val geo = currentG
        val rs = ((geo.h(t.rowSpan) + grow.y + geo.gap) / (geo.cellH + geo.gap)).roundToInt()
            .coerceIn(1, currentPage.rows - t.row)
        val cs = ((geo.w(t.colSpan) + grow.x + geo.gap) / (geo.cellW + geo.gap)).roundToInt()
            .coerceIn(1, currentPage.cols - t.col)
        return intArrayOf(t.row, t.col, rs, cs)
    }

    // Like a phone's home screen in edit mode, the icons wiggle a little.
    val wiggle = if (deck.springboard && !dragging && !resizing) {
        val t = rememberInfiniteTransition(label = "wiggle")
        t.animateFloat(
            initialValue = -1.1f, targetValue = 1.1f,
            animationSpec = infiniteRepeatable(tween(260 + (index % 3) * 30), RepeatMode.Reverse,
                initialStartOffset = StartOffset((index % 4) * 70)),
            label = "wiggle-angle",
        ).value
    } else 0f

    Box(
        Modifier
            .offset { IntOffset((x + drag.x).roundToInt(), (y + drag.y).roundToInt()) }
            .size(w, h)
            .zIndex(if (dragging || resizing) 2f else if (isSelected) 1f else 0f),
    ) {
        Box(
            Modifier
                .fillMaxSize()
                .graphicsLayer {
                    val s = if (dragging) 1.06f else 1f
                    scaleX = s
                    scaleY = s
                    rotationZ = wiggle
                    alpha = if (dragging) 0.9f else 1f
                }
                .pointerInput(tile.id) {
                    detectDragGestures(
                        onDragStart = {
                            dragging = true
                            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                        },
                        onDragEnd = {
                            val (r, c, rs, cs) = dropCell()
                            drag = Offset.Zero
                            dragging = false
                            currentGhost(null)
                            val t = currentTile
                            if (r != t.row || c != t.col) currentPlace(t.id, r, c, rs, cs)
                        },
                        onDragCancel = {
                            drag = Offset.Zero
                            dragging = false
                            currentGhost(null)
                        },
                        onDrag = { change, amount ->
                            change.consume()
                            drag += amount
                            currentGhost(dropCell())
                        },
                    )
                }
                .pointerInput(tile.id) { detectTapGestures(onTap = { onTap(tile.id) }) },
        ) {
            TileFace(tile, deck, outline = if (isSelected) LocalDeckColors.current.accent else null)
        }
        // "-" removes it
        Badge(
            Icons.Filled.Remove, Color(0xCC3A3A3C), "Remove ${tile.label}",
            Modifier.align(Alignment.TopStart).offset((-4).dp, (-4).dp).clickable { onRemove(tile.id) },
        )
        // the blue corner resizes it (shown on the button you tapped, like a widget's size handles)
        if (isSelected || !deck.springboard) Badge(
            Icons.Filled.OpenInFull, Color(0xFF0A84FF), "Resize ${tile.label}",
            Modifier.align(Alignment.BottomEnd).offset(4.dp, 4.dp).pointerInput(tile.id) {
                detectDragGestures(
                    onDragStart = { resizing = true },
                    onDragEnd = {
                        val (r, c, rs, cs) = newSize()
                        resizing = false
                        grow = Offset.Zero
                        currentGhost(null)
                        val t = currentTile
                        if (rs != t.rowSpan || cs != t.colSpan) currentPlace(t.id, r, c, rs, cs)
                    },
                    onDragCancel = {
                        resizing = false
                        grow = Offset.Zero
                        currentGhost(null)
                    },
                    onDrag = { change, amount ->
                        change.consume()
                        grow += amount
                        currentGhost(newSize())
                    },
                )
            },
        )
    }
}


/** A frosted round or pill button for the edit bar. */
@Composable
private fun GlassButton(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String?, desc: String? = text, onClick: () -> Unit) {
    val colors = LocalDeckColors.current
    Row(
        Modifier.height(30.dp).glass(RoundedCornerShape(15.dp)).clickable(onClick = onClick)
            .padding(start = if (text == null) 7.dp else 9.dp, end = if (text == null) 7.dp else 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, desc, tint = colors.text, modifier = Modifier.size(16.dp))
        if (text != null) Text(" $text", color = colors.text, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
    }
}

/** Size choices for the tapped button, like the prototype's bar: Small, Wide, Big, Tall, Large, Dock, Edit. */
@Composable
private fun SizeBar(
    tile: Tile,
    page: Page,
    onSize: (Int, Int) -> Unit,
    onDock: (() -> Unit)?,
    onEdit: () -> Unit,
    onClose: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val sizes = listOf(Triple(1, 1, "Small"), Triple(1, 2, "Wide"), Triple(2, 2, "Big"), Triple(2, 1, "Tall"), Triple(2, 4, "Large"))
        .filter { (r, c, _) -> r <= page.rows && c <= page.cols }
    Row(
        modifier.shadow(16.dp, RoundedCornerShape(22.dp)).clip(RoundedCornerShape(22.dp)).background(Color(0xE61E1E22))
            .border(0.5.dp, Color.White.copy(alpha = 0.2f), RoundedCornerShape(22.dp)).padding(6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(Modifier.padding(start = 4.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            SquircleIcon(tile, 30.dp)
            Text("  " + tile.label.ifEmpty { "Button" }, color = Color.White, fontSize = 13.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
        }
        if (!page.dock) sizes.forEach { (r, c, n) ->
            val cur = tile.rowSpan == r && tile.colSpan == c
            Row(
                Modifier.height(36.dp).clip(RoundedCornerShape(15.dp)).background(if (cur) Color.White else Color.Transparent)
                    .clickable { onSize(r, c) }.padding(horizontal = 11.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                CellsGlyph(r, c, if (cur) Color(0xFF111111) else Color.White)
                Text(" $n", color = if (cur) Color(0xFF111111) else Color.White.copy(alpha = 0.85f), fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
            }
        }
        if (onDock != null) {
            Row(Modifier.height(36.dp).clip(RoundedCornerShape(15.dp)).clickable(onClick = onDock).padding(horizontal = 11.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Text("Dock", color = Color.White.copy(alpha = 0.85f), fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
            }
        }
        Row(Modifier.height(36.dp).clip(RoundedCornerShape(15.dp)).background(Color(0xFF0A84FF)).clickable(onClick = onEdit)
            .padding(horizontal = 13.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Edit…", color = Color.White, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
        }
        Box(Modifier.size(36.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.14f)).clickable(onClick = onClose),
            contentAlignment = Alignment.Center) {
            Icon(Icons.Filled.Check, "Done", tint = Color.White, modifier = Modifier.size(18.dp))
        }
    }
}

/** A little grid of dots showing a size (rows x columns). */
@Composable
private fun CellsGlyph(rows: Int, cols: Int, color: Color) {
    Column(verticalArrangement = Arrangement.spacedBy(1.5.dp)) {
        repeat(rows.coerceAtMost(2)) {
            Row(horizontalArrangement = Arrangement.spacedBy(1.5.dp)) {
                repeat(cols.coerceAtMost(4)) { Box(Modifier.size(6.dp).clip(RoundedCornerShape(1.5.dp)).background(color)) }
            }
        }
    }
}
