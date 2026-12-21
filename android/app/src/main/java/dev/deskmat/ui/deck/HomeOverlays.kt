package dev.deskmat.ui.deck

import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.PowerSettingsNew
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Timer
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.input.pointer.pointerInput
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.RemoveCircle
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile

private val MenuShape = RoundedCornerShape(16.dp)

/** A dark, frosted card like the iPhone's menus and widgets drawn over a blurred home screen. */
private fun Modifier.frost(shape: RoundedCornerShape = MenuShape): Modifier = this
    .clip(shape)
    .background(Color(0xE62C2C2E))
    .border(0.5.dp, Color.White.copy(alpha = 0.12f), shape)

/**
 * The iPhone's quick-actions menu: long press an icon, the home screen blurs, the icon lifts and
 * a menu shows what you can do with it.
 */
@Composable
fun IconMenu(
    tile: Tile,
    deck: DeckSettings,
    canEdit: Boolean,
    onRun: (() -> Unit)?,
    onEditButton: () -> Unit,
    onEditHome: () -> Unit,
    onRemove: () -> Unit,
    onClose: () -> Unit,
) {
    BackHandler(onBack = onClose)
    val none = remember { MutableInteractionSource() }
    Box(
        Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.35f))
            .clickable(interactionSource = none, indication = null, onClick = onClose),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(24.dp).popIn()) {
            val wide = tile.colSpan > tile.rowSpan
            Box(
                Modifier.then(if (wide) Modifier.width(260.dp).height(130.dp) else Modifier.size(118.dp))
                    .clickable(interactionSource = none, indication = null) {},
            ) { TileFace(tile, deck.copy(showLabels = false)) }
            if (tile.label.isNotEmpty()) {
                Text(tile.label, color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 4.dp))
            }
            Spacer(Modifier.height(14.dp))
            Column(Modifier.width(250.dp).frost()) {
                val rows = buildList<Triple<String, ImageVector, () -> Unit>> {
                    if (onRun != null) add(Triple("Run", Icons.Filled.PlayArrow, onRun))
                    if (canEdit) {
                        add(Triple("Edit Button", Icons.Filled.Edit, onEditButton))
                        add(Triple("Edit Home Screen", Icons.Filled.Apps, onEditHome))
                    }
                }
                rows.forEachIndexed { i, (text, icon, act) ->
                    if (i > 0) Box(Modifier.fillMaxWidth().height(0.5.dp).background(Color.White.copy(alpha = 0.14f)))
                    MenuRow(text, icon, Color.White) { onClose(); act() }
                }
                if (canEdit) {
                    Box(Modifier.fillMaxWidth().height(8.dp).background(Color.Black.copy(alpha = 0.35f)))
                    MenuRow("Remove Button", Icons.Filled.RemoveCircle, Color(0xFFFF453A)) { onClose(); onRemove() }
                }
            }
        }
    }
}

/** Pops in with a little spring, like iOS menus and folders opening. */
@Composable
fun Modifier.popIn(from: Float = 0.86f): Modifier {
    val a = remember { androidx.compose.animation.core.Animatable(0f) }
    LaunchedEffect(Unit) { a.animateTo(1f, androidx.compose.animation.core.spring(dampingRatio = 0.72f, stiffness = 520f)) }
    return this.graphicsLayer {
        val v = a.value
        val sc = from + (1f - from) * v
        scaleX = sc
        scaleY = sc
        alpha = v.coerceIn(0f, 1f)
    }
}

@Composable
private fun MenuRow(text: String, icon: ImageVector, color: Color, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 13.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(text, color = color, fontSize = 17.sp, modifier = Modifier.weight(1f))
        Icon(icon, null, tint = color, modifier = Modifier.size(20.dp))
    }
}

/**
 * A folder opened the iPhone way: the home screen blurs, the folder's name in large type, and its
 * buttons on a rounded frosted panel. Tap outside to close.
 */
@Composable
fun FolderOverlay(folder: Page, layout: Page, onClose: () -> Unit, tileContent: @Composable (Tile) -> Unit) {
    BackHandler(onBack = onClose)
    val none = remember { MutableInteractionSource() }
    BoxWithConstraints(
        Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.25f))
            .clickable(interactionSource = none, indication = null, onClick = onClose),
        contentAlignment = Alignment.Center,
    ) {
        val panelW = (maxWidth - 56.dp).coerceIn(220.dp, 460.dp)
        val ratio = (layout.cols.toFloat() / layout.rows.coerceAtLeast(1)).coerceIn(0.5f, 2.2f)
        val panelH = (panelW / ratio).coerceAtMost(maxHeight - 140.dp)
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.popIn(0.7f)) {
            Text(folder.name.ifEmpty { "Folder" }, color = Color.White, fontSize = 30.sp, fontWeight = FontWeight.Bold,
                modifier = Modifier.padding(bottom = 18.dp))
            Box(
                Modifier.width(panelW).height(panelH).clip(RoundedCornerShape(38.dp))
                    .background(Color.White.copy(alpha = 0.22f)).border(0.5.dp, Color.White.copy(alpha = 0.2f), RoundedCornerShape(38.dp))
                    .clickable(interactionSource = none, indication = null) {}
                    .padding(14.dp),
            ) {
                TileGrid(page = layout, spacing = 0.dp, aspect = 0f, modifier = Modifier.fillMaxSize(), tileContent = tileContent)
            }
        }
    }
}

/** One thing Spotlight can find. */
private data class Hit(val tile: Tile?, val title: String, val where: String, val icon: ImageVector?, val run: () -> Unit)

/**
 * Spotlight: pull down on the home screen (or tap Search above the dock) and type. Finds buttons on
 * every page, folders and the dock included, and a few things DeskMat itself can do.
 */
@Composable
fun Spotlight(
    pages: List<Page>,
    deck: DeckSettings,
    onRun: (Tile) -> Unit,
    onTrackpad: () -> Unit,
    onSettings: () -> Unit,
    onClose: () -> Unit,
    ask: AskUi? = null,
    onAsk: (String) -> Unit = {},
    onAnswer: (Boolean) -> Unit = {},
    speech: PhoneSpeech? = null,
    listenAtStart: Boolean = false,
) {
    BackHandler(onBack = { speech?.stop(); onClose() })
    var query by remember { mutableStateOf("") }
    val askMic = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) speech?.start()
    }
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val talk: () -> Unit = {
        if (speech != null) {
            if (speech.listening) speech.stop()
            else if (androidx.core.content.ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.RECORD_AUDIO) ==
                android.content.pm.PackageManager.PERMISSION_GRANTED) speech.start()
            else askMic.launch(android.Manifest.permission.RECORD_AUDIO)
        }
    }
    if (speech != null) {
        LaunchedEffect(speech) {
            speech.onFinal = { text -> query = text; onAsk(text) }
            if (listenAtStart) talk()
        }
        LaunchedEffect(speech.partial, speech.listening) { if (speech.listening && speech.partial.isNotEmpty()) query = speech.partial }
        androidx.compose.runtime.DisposableEffect(Unit) { onDispose { speech.stop() } }
    }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { if (!listenAtStart) runCatching { focus.requestFocus() } }
    val none = remember { MutableInteractionSource() }
    val all = remember(pages) {
        pages.flatMap { p -> p.tiles.map { t -> t to (if (p.dock) "Dock" else p.name.ifEmpty { "Page" }) } }
            .filter { (t, _) -> t.action != null && t.label.isNotEmpty() }
    }
    val q = query.trim().lowercase()
    val hits = buildList {
        all.filter { (t, _) -> q.isEmpty() || q in t.label.lowercase() }.take(if (q.isEmpty()) 8 else 40)
            .forEach { (t, where) -> add(Hit(t, t.label, where, null) { onRun(t) }) }
        if (q.isNotEmpty() && ("trackpad".contains(q) || "mouse".contains(q) || "keyboard".contains(q))) {
            add(Hit(null, "Trackpad and keyboard", "DeskMat", Icons.Filled.Mouse, onTrackpad))
        }
        if (q.isNotEmpty() && "settings".contains(q)) add(Hit(null, "Settings", "DeskMat", Icons.Filled.Settings, onSettings))
    }
    Box(
        Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.35f))
            .clickable(interactionSource = none, indication = null, onClick = onClose),
    ) {
        Column(
            Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding().padding(horizontal = 16.dp, vertical = 12.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Row(
                Modifier.widthIn(max = 560.dp).fillMaxWidth().height(44.dp).frost(RoundedCornerShape(12.dp))
                    .clickable(interactionSource = none, indication = null) {}.padding(horizontal = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Filled.Search, null, tint = Color.White.copy(alpha = 0.6f), modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Box(Modifier.weight(1f)) {
                    if (query.isEmpty()) Text("Search", color = Color.White.copy(alpha = 0.5f), fontSize = 17.sp)
                    BasicTextField(
                        value = query, onValueChange = { query = it.take(300) }, singleLine = true,
                        textStyle = TextStyle(color = Color.White, fontSize = 17.sp), cursorBrush = SolidColor(Color(0xFF0A84FF)),
                        // The keyboard's Search key asks DeskMat, like pressing the Ask row
                        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(
                            imeAction = androidx.compose.ui.text.input.ImeAction.Search),
                        keyboardActions = androidx.compose.foundation.text.KeyboardActions(
                            onSearch = { if (query.isNotBlank()) onAsk(query.trim()) }),
                        modifier = Modifier.fillMaxWidth().focusRequester(focus),
                    )
                }
                if (speech != null && speech.available()) {
                    Box(
                        Modifier.padding(start = 6.dp).size(30.dp).clip(CircleShape)
                            .background(if (speech.listening) Color(0xFFFF453A) else Color.White.copy(alpha = 0.16f))
                            .clickable(onClick = talk),
                        contentAlignment = Alignment.Center,
                    ) { Icon(Icons.Filled.Mic, if (speech.listening) "Stop listening" else "Talk", tint = Color.White, modifier = Modifier.size(18.dp)) }
                }
                Text("Cancel", color = Color.White, fontSize = 17.sp,
                    modifier = Modifier.padding(start = 10.dp).clickable { speech?.stop(); onClose() })
            }
            speech?.let { sp -> sp.error?.takeIf { !sp.listening } }?.let {
                Text(it, color = Color.White.copy(alpha = 0.7f), fontSize = 13.sp,
                    modifier = Modifier.widthIn(max = 560.dp).fillMaxWidth().padding(start = 6.dp, top = 8.dp))
            }
            if (speech?.listening == true) {
                Text(if (speech.partial.isEmpty()) "Listening\u2026" else "Listening \u00B7 tap the mic when you're done",
                    color = Color.White.copy(alpha = 0.7f), fontSize = 13.sp,
                    modifier = Modifier.widthIn(max = 560.dp).fillMaxWidth().padding(start = 6.dp, top = 8.dp))
            }
            Spacer(Modifier.height(12.dp))
            // ---- the assistant: ask in words, see the answer, confirm what can't be undone ----
            if (ask != null) {
                AskCard(ask, onAnswer, Modifier.widthIn(max = 560.dp).fillMaxWidth()
                    .clickable(interactionSource = none, indication = null) {})
                Spacer(Modifier.height(12.dp))
            }
            if (q.isNotEmpty() && ask?.question != query.trim()) {
                Row(
                    Modifier.widthIn(max = 560.dp).fillMaxWidth().frost(RoundedCornerShape(14.dp))
                        .clickable { onAsk(query.trim()) }.padding(horizontal = 12.dp, vertical = 11.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(Modifier.size(36.dp).clip(RoundedCornerShape(9.dp))
                        .background(androidx.compose.ui.graphics.Brush.linearGradient(listOf(Color(0xFF5E5CE6), Color(0xFFBF5AF2)))),
                        contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.AutoAwesome, null, tint = Color.White, modifier = Modifier.size(20.dp))
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text("Ask DeskMat", color = Color.White, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                        Text("\u201C" + query.trim() + "\u201D", color = Color.White.copy(alpha = 0.6f), fontSize = 13.sp,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                Spacer(Modifier.height(16.dp))
            } else Spacer(Modifier.height(4.dp))
            Text(if (q.isEmpty()) "Suggestions" else if (hits.isEmpty()) "No results" else "Buttons",
                color = Color.White.copy(alpha = 0.75f), fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                modifier = Modifier.widthIn(max = 560.dp).fillMaxWidth().padding(start = 6.dp, bottom = 6.dp))
            if (hits.isNotEmpty()) {
                LazyColumn(
                    Modifier.widthIn(max = 560.dp).fillMaxWidth().heightIn(max = 520.dp).frost()
                        .clickable(interactionSource = none, indication = null) {},
                ) {
                    items(hits, key = { (it.tile?.id ?: it.title) + it.where }) { h ->
                        Row(
                            Modifier.fillMaxWidth().clickable { onClose(); h.run() }.padding(horizontal = 12.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box(Modifier.size(40.dp), contentAlignment = Alignment.Center) {
                                if (h.tile != null) {
                                    TileFace(h.tile.copy(rowSpan = 1, colSpan = 1, widget = null), deck.copy(showLabels = false))
                                } else if (h.icon != null) {
                                    Box(Modifier.size(36.dp).clip(RoundedCornerShape(9.dp)).background(Color(0xFF8E8E93)), contentAlignment = Alignment.Center) {
                                        Icon(h.icon, null, tint = Color.White, modifier = Modifier.size(22.dp))
                                    }
                                }
                            }
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                Text(h.title, color = Color.White, fontSize = 17.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text(h.where, color = Color.White.copy(alpha = 0.55f), fontSize = 13.sp, maxLines = 1)
                            }
                        }
                    }
                }
            }
        }
        if (speech?.listening == true) ListeningGlow(speech.level)
    }
}

private val ACT_TINT = mapOf("volume" to 0xFF0A84FF, "sun" to 0xFFFF9F0A, "kbd" to 0xFFBF5AF2, "open" to 0xFF30D158,
    "search" to 0xFF64D2FF, "play" to 0xFFFF375F, "power" to 0xFFFF453A, "folder" to 0xFFFFD60A, "timer" to 0xFFFFD60A,
    "lock" to 0xFF8E8E93, "spark" to 0xFFBF5AF2)
private val ACT_ICON = mapOf("volume" to Icons.AutoMirrored.Filled.VolumeUp, "sun" to Icons.Filled.LightMode, "kbd" to Icons.Filled.Keyboard,
    "open" to Icons.AutoMirrored.Filled.OpenInNew, "search" to Icons.Filled.Search, "play" to Icons.Filled.PlayArrow,
    "power" to Icons.Filled.PowerSettingsNew, "folder" to Icons.Filled.Folder, "timer" to Icons.Filled.Timer,
    "lock" to Icons.Filled.Lock, "spark" to Icons.Filled.AutoAwesome)

/** One row of what the assistant did, as on the PC's island: icon, words, a level bar, and a tick or a cross. */
@Composable
private fun ActRow(a: dev.deskmat.data.model.AskAct, first: Boolean, last: Boolean) {
    val tint = Color(ACT_TINT[a.icon] ?: 0xFF8E8E93)
    val shape = RoundedCornerShape(if (first) 12.dp else 5.dp, if (first) 12.dp else 5.dp, if (last) 12.dp else 5.dp, if (last) 12.dp else 5.dp)
    Row(Modifier.fillMaxWidth().heightIn(min = 38.dp).clip(shape).background(Color.White.copy(alpha = 0.08f)).padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(24.dp).clip(RoundedCornerShape(7.dp)).background(tint.copy(alpha = 0.18f)), contentAlignment = Alignment.Center) {
            Icon(ACT_ICON[a.icon] ?: Icons.Filled.AutoAwesome, null, tint = tint, modifier = Modifier.size(14.dp))
        }
        Text(a.text, color = Color.White, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f).padding(horizontal = 10.dp))
        a.level?.let { lv ->
            Box(Modifier.width(84.dp).height(5.dp).clip(RoundedCornerShape(3.dp)).background(Color.White.copy(alpha = 0.15f))) {
                Box(Modifier.fillMaxWidth(lv.coerceIn(0, 100) / 100f).height(5.dp).clip(RoundedCornerShape(3.dp)).background(Color.White))
            }
            Spacer(Modifier.width(10.dp))
        }
        Icon(if (a.ok) Icons.Filled.Check else Icons.Filled.Close, null, tint = Color(if (a.ok) 0xFF30D158 else 0xFFFF453A),
            modifier = Modifier.size(16.dp))
    }
}

/** What the assistant is doing for the Search screen: working, or its answer (with a question to confirm). */
data class AskUi(val question: String, val busy: Boolean, val reply: dev.deskmat.data.model.AskReply? = null)

@Composable
private fun AskCard(ask: AskUi, onAnswer: (Boolean) -> Unit, modifier: Modifier) {
    Column(modifier.frost(RoundedCornerShape(16.dp)).padding(14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Filled.AutoAwesome, null, tint = Color(0xFFBF5AF2), modifier = Modifier.size(16.dp))
            Text("  " + ask.question, color = Color.White.copy(alpha = 0.6f), fontSize = 13.sp, maxLines = 1,
                overflow = TextOverflow.Ellipsis)
        }
        Spacer(Modifier.height(8.dp))
        val r = ask.reply
        if (ask.busy || r == null) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                androidx.compose.material3.CircularProgressIndicator(Modifier.size(18.dp), color = Color.White, strokeWidth = 2.dp)
                Text("  Working on it\u2026", color = Color.White, fontSize = 17.sp)
            }
        } else {
            val allOk = r.acts.size >= 3 && r.acts.all { it.ok } && r.cardBody == null && r.say.length > 50
            Text(if (allOk) "All done." else r.say.ifEmpty { if (r.ok) "Done." else "That didn't work." },
                color = Color.White, fontSize = 17.sp, fontWeight = FontWeight.Medium)
            if (r.acts.isNotEmpty() && r.confirmToken == null) {
                Spacer(Modifier.height(10.dp))
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    r.acts.take(6).forEachIndexed { i, a -> ActRow(a, first = i == 0, last = i == minOf(r.acts.size, 6) - 1) }
                }
            }
            if (r.cardBody != null) {
                Spacer(Modifier.height(10.dp))
                Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color.White.copy(alpha = 0.08f)).padding(12.dp)) {
                    r.cardTitle?.let { Text(it, color = Color.White.copy(alpha = 0.45f), fontSize = 11.sp, fontWeight = FontWeight.SemiBold) }
                    Text(r.cardBody, color = Color.White.copy(alpha = 0.88f), fontSize = 14.sp, lineHeight = 20.sp,
                        modifier = Modifier.padding(top = 4.dp).heightIn(max = 260.dp).verticalScroll(rememberScrollState()))
                }
            }
            if (r.confirmToken != null) {
                Spacer(Modifier.height(12.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Box(Modifier.weight(1f).height(42.dp).clip(RoundedCornerShape(12.dp)).background(Color.White.copy(alpha = 0.16f))
                        .clickable { onAnswer(false) }, contentAlignment = Alignment.Center) {
                        Text("Cancel", color = Color.White, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                    }
                    Box(Modifier.weight(1f).height(42.dp).clip(RoundedCornerShape(12.dp)).background(Color(0xFFFF3B30))
                        .clickable { onAnswer(true) }, contentAlignment = Alignment.Center) {
                        Text("Confirm", color = Color.White, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
            } else if (r.byAi) {
                Text("Answered by the AI on your PC", color = Color.White.copy(alpha = 0.45f), fontSize = 12.sp,
                    modifier = Modifier.padding(top = 6.dp))
            }
        }
    }
}

/**
 * Above the dock, like iOS: a small frosted "Search" capsule. While you swipe between pages it shows
 * the page dots instead.
 */
@Composable
fun SearchPill(count: Int, current: Int, swiping: Boolean, onTalk: (() -> Unit)? = null, onSearch: () -> Unit) {
    Box(Modifier.fillMaxWidth().height(34.dp), contentAlignment = Alignment.Center) {
        Row(
            Modifier.height(28.dp).clip(RoundedCornerShape(14.dp)).background(Color.White.copy(alpha = 0.22f))
                .border(0.6.dp, Color.White.copy(alpha = 0.25f), RoundedCornerShape(14.dp))
                .pointerInput(onTalk) {
                    detectTapGestures(onTap = { onSearch() }, onLongPress = { onTalk?.invoke() ?: onSearch() })
                }.padding(horizontal = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (swiping && count > 1) {
                repeat(count) { i ->
                    Box(Modifier.padding(horizontal = 3.dp).size(7.dp).clip(CircleShape)
                        .background(Color.White.copy(alpha = if (i == current) 1f else 0.4f)))
                }
            } else {
                // which page you're on, always (not only while swiping)
                if (count > 1) {
                    repeat(count) { i ->
                        Box(Modifier.padding(horizontal = 2.dp).size(5.dp).clip(CircleShape)
                            .background(Color.White.copy(alpha = if (i == current) 1f else 0.4f)))
                    }
                    Spacer(Modifier.width(8.dp))
                }
                Icon(Icons.Filled.Search, null, tint = Color.White, modifier = Modifier.size(14.dp))
                Text(" Search", color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                if (onTalk != null) {
                    Text("  \u00B7  ", color = Color.White.copy(alpha = 0.5f), fontSize = 13.sp)
                    Icon(Icons.Filled.Mic, "Hold to talk", tint = Color.White, modifier = Modifier.size(14.dp))
                }
            }
        }
    }
}

/** The iPhone's battery: an outline with a fill, and the cap on its right. */
@Composable
fun IosBattery(percent: Int, charging: Boolean, color: Color) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier.size(width = 25.dp, height = 12.dp).clip(RoundedCornerShape(3.5.dp))
                .border(1.dp, color.copy(alpha = 0.45f), RoundedCornerShape(3.5.dp)).padding(1.5.dp),
        ) {
            Box(
                Modifier.fillMaxWidth(percent.coerceIn(4, 100) / 100f).height(9.dp).clip(RoundedCornerShape(2.dp))
                    .background(if (charging) Color(0xFF34C759) else if (percent <= 20) Color(0xFFFF3B30) else color),
            )
        }
        Box(Modifier.padding(start = 1.dp).size(width = 1.5.dp, height = 4.dp).clip(RoundedCornerShape(1.dp)).background(color.copy(alpha = 0.45f)))
    }
}
