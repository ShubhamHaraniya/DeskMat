package dev.deskmat.ui.deck

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile
import dev.deskmat.domain.LayoutOps

/** Words that say what an app or website is for, matched against a button's name, app, path or link. */
private val PURPOSE: List<Pair<String, List<String>>> = listOf(
    "Games" to listOf("steam", "epic", "game", "riot", "valorant", "minecraft", "xbox", "battle.net", "ubisoft", "gog", "playnite", "roblox"),
    "Social" to listOf("discord", "whatsapp", "telegram", "signal", "slack", "teams", "skype", "messenger", "instagram", "facebook",
        "twitter", "x.com", "reddit", "linkedin", "snapchat", "threads"),
    "Entertainment" to listOf("spotify", "youtube", "netflix", "vlc", "twitch", "prime video", "primevideo", "hotstar", "music",
        "movie", "plex", "jellyfin", "itunes", "deezer", "soundcloud", "media player", "jiosaavn", "disney"),
    "Creativity" to listOf("obs", "figma", "photoshop", "illustrator", "premiere", "after effects", "davinci", "resolve", "blender",
        "canva", "gimp", "krita", "audacity", "lightroom", "capcut", "streamlabs"),
    "Calls" to listOf("zoom", "meet", "camera", "webcam", "call"),
    "Productivity" to listOf("chrome", "edge", "firefox", "brave", "opera", "notion", "obsidian", "gmail", "outlook", "mail", "drive",
        "docs", "sheets", "word", "excel", "powerpoint", "onenote", "github", "gitlab", "code", "visual studio", "jira", "trello",
        "calendar", "explorer", "files", "dropbox", "onedrive", "chatgpt", "claude"),
)

/**
 * The groups of the App Library, by what a button is for (like iOS: Social, Entertainment, Productivity),
 * from its name and what it opens; buttons that send keys or control the PC go by their kind.
 */
private fun categoryOf(t: Tile): String {
    val type = t.actionType ?: return "Other"
    when (type) {
        "system", "brightness", "kbd_light", "display", "stop_all" -> return "PC Control"
        "media", "volume", "app_volume", "audio_device" -> return "Music and Sound"
        "timer", "stopwatch", "counter", "trackpad", "folder", "back", "profile" -> return "On This Phone"
    }
    val words = buildString {
        append(t.label.lowercase()); append(' ')
        t.action?.values?.forEach { v -> (v as? kotlinx.serialization.json.JsonPrimitive)?.let { append(it.content.lowercase()); append(' ') } }
    }
    if (type == "toggle" && ("mute" in words || "mic" in words)) return "Calls"
    PURPOSE.firstOrNull { (_, keys) -> keys.any { it in words } }?.let { return it.first }
    return if (type in setOf("launch", "window", "open_url", "open_path")) "Productivity" else "Utilities"
}

/** The order of the groups after Suggestions and Recently Added; a group of one goes last. */
private val ORDER = listOf("Productivity", "Entertainment", "Social", "Utilities", "Creativity", "Calls", "Music and Sound",
    "PC Control", "Games", "On This Phone", "Other")

private fun Modifier.card(): Modifier = this
    .clip(RoundedCornerShape(22.dp))
    .background(Color.White.copy(alpha = 0.18f))
    .border(0.5.dp, Color.White.copy(alpha = 0.16f), RoundedCornerShape(22.dp))

/**
 * The iPhone's App Library, after the last page: every button sorted into groups, Recently Used first.
 * Tap a big icon to run it; tap the small ones to open the whole group; search for a list A to Z.
 */
@Composable
fun AppLibrary(
    pages: List<Page>,
    recent: List<String>,
    icon: @Composable (Tile) -> Unit,
    onOpenGroup: (Page) -> Unit,
    modifier: Modifier = Modifier,
) {
    var query by remember { mutableStateOf("") }
    var searching by remember { mutableStateOf(false) }
    // Every button once (as a single icon), wherever it is: pages, folders, the dock.
    val all = remember(pages) {
        pages.flatMap { it.tiles }.filter { it.action != null }.distinctBy { it.id }
            .map { it.copy(rowSpan = 1, colSpan = 1, widget = null) }
    }
    val groups = remember(all, recent) {
        val byId = all.associateBy { it.id }
        // Suggestions: what was used last, topped up with the first buttons. Recently Added: the newest last.
        val suggestions = (recent.mapNotNull { byId[it] } + all).distinctBy { it.id }.take(4)
        val added = all.takeLast(4).reversed()
        val sorted = all.groupBy(::categoryOf).toList().sortedBy { (name, tiles) ->
            (ORDER.indexOf(name).takeIf { it >= 0 } ?: ORDER.size) + if (tiles.size < 2) 100 else 0
        }
        listOf("Suggestions" to suggestions, "Recently Added" to added).filter { it.second.isNotEmpty() } + sorted
    }

    Column(modifier.fillMaxSize().padding(horizontal = 20.dp)) {
        Row(
            Modifier.fillMaxWidth().padding(top = 6.dp, bottom = 14.dp).height(40.dp).clip(RoundedCornerShape(12.dp))
                .background(Color.White.copy(alpha = 0.2f)).clickable { searching = true }.padding(horizontal = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Filled.Search, null, tint = Color.White.copy(alpha = 0.75f), modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            if (!searching) {
                Text("App Library", color = Color.White.copy(alpha = 0.75f), fontSize = 17.sp)
            } else {
                Box(Modifier.weight(1f)) {
                    if (query.isEmpty()) Text("Search", color = Color.White.copy(alpha = 0.55f), fontSize = 17.sp)
                    BasicTextField(query, { query = it.take(40) }, singleLine = true,
                        textStyle = TextStyle(color = Color.White, fontSize = 17.sp), cursorBrush = SolidColor(Color(0xFF0A84FF)),
                        modifier = Modifier.fillMaxWidth())
                }
                Text("Cancel", color = Color.White, fontSize = 15.sp,
                    modifier = Modifier.padding(start = 8.dp).clickable { searching = false; query = "" })
            }
        }

        if (searching) {
            // A to Z, like the App Library's list.
            val q = query.trim().lowercase()
            val list = all.filter { q.isEmpty() || q in it.label.lowercase() }.sortedBy { it.label.lowercase() }
            LazyColumn(Modifier.fillMaxSize()) {
                items(list, key = { it.id }) { t ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(44.dp)) { icon(t) }
                        Spacer(Modifier.width(14.dp))
                        Text(t.label.ifEmpty { "Button" }, color = Color.White, fontSize = 17.sp, maxLines = 1,
                            overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    }
                }
            }
            return@Column
        }

        if (groups.isEmpty()) {
            Text("No buttons yet.", color = Color.White.copy(alpha = 0.7f), modifier = Modifier.padding(top = 24.dp))
            return@Column
        }
        LazyVerticalGrid(
            columns = GridCells.Adaptive(150.dp),
            horizontalArrangement = Arrangement.spacedBy(18.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 28.dp),
            // The last row fades out at the bottom instead of being cut off.
            modifier = Modifier.fillMaxSize()
                .graphicsLayer(compositingStrategy = CompositingStrategy.Offscreen)
                .drawWithContent {
                    drawContent()
                    val fade = 36.dp.toPx() / size.height
                    drawRect(
                        Brush.verticalGradient(0f to Color.Black, (1f - fade).coerceIn(0f, 1f) to Color.Black, 1f to Color.Transparent),
                        blendMode = BlendMode.DstIn,
                    )
                },
        ) {
            items(groups, key = { it.first }) { (name, tiles) ->
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Box(Modifier.widthIn(max = 220.dp).fillMaxWidth().aspectRatio(1f).card().padding(10.dp)) {
                        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            for (r in 0 until 2) Row(Modifier.weight(1f).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                for (c in 0 until 2) {
                                    val i = r * 2 + c
                                    Box(Modifier.weight(1f).fillMaxSize()) {
                                        if (i < 3 || tiles.size <= 4 || name == "Suggestions" || name == "Recently Added") {
                                            tiles.getOrNull(i)?.let { icon(it) }
                                        } else {
                                            // The fourth spot: the rest in small, opens the whole group.
                                            Box(
                                                Modifier.fillMaxSize().clip(RoundedCornerShape(14.dp)).clickable { onOpenGroup(groupPage(name, tiles)) },
                                            ) {
                                                Column(Modifier.fillMaxSize().padding(2.dp)) {
                                                    for (rr in 0 until 2) Row(Modifier.weight(1f).fillMaxWidth()) {
                                                        for (cc in 0 until 2) {
                                                            Box(Modifier.weight(1f).fillMaxSize().padding(2.dp)) {
                                                                tiles.getOrNull(3 + rr * 2 + cc)?.let { t ->
                                                                    Box(Modifier.fillMaxSize().clickable { onOpenGroup(groupPage(name, tiles)) }) {
                                                                        TileFace(t, dev.deskmat.data.model.DeckSettings(showLabels = false))
                                                                    }
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    Text(name, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Medium, maxLines = 1,
                        overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 5.dp, bottom = 8.dp))
                }
            }
        }
    }
}

/** A group shown the way a folder opens: 4 across, in order. */
private fun groupPage(name: String, tiles: List<Tile>): Page {
    val (placed, _) = LayoutOps.flowPack(tiles, 200, 4)
    val rows = (placed.maxOfOrNull { it.row + 1 } ?: 1).coerceAtLeast(3)
    return Page(id = "library-$name", name = name, rows = rows, cols = 4, tiles = placed, folder = true)
}
