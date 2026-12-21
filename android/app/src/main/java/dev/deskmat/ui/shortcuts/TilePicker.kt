package dev.deskmat.ui.shortcuts

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.Tile
import dev.deskmat.domain.DeckNav
import dev.deskmat.domain.PhoneTiles

/** A deck tile that can be pressed from outside the app, with where it is. */
data class PickableTile(val tile: Tile, val where: String)

object Shortcuts {
    /**
     * Tiles a home-screen widget or the Quick Settings button may press: ones the PC runs. Left out:
     * tiles that ask "Are you sure?" first (a shutdown must not be one tap from the lock screen), and
     * actions that need the app open (folders, timers, the clipboard).
     */
    fun eligible(tile: Tile): Boolean {
        val action = tile.action ?: return false
        if (tile.confirm || DeckNav.phoneAction(action) != null || PhoneTiles.typeOf(action) != null) return false
        return tile.actionType != "clipboard"
    }

    fun pickable(cfg: DeckConfig?): List<PickableTile> = cfg?.profiles.orEmpty().flatMap { profile ->
        profile.pages.flatMap { page ->
            page.tiles.filter(::eligible).map { t ->
                val where = listOf(profile.name.ifEmpty { profile.id }, page.name.ifEmpty { page.id })
                    .let { if (cfg!!.profiles.size > 1) it.joinToString(" · ") else it.last() }
                PickableTile(t, where)
            }
        }
    }

    fun find(cfg: DeckConfig?, tileId: String): Tile? =
        cfg?.profiles.orEmpty().asSequence().flatMap { it.pages.asSequence() }.flatMap { it.tiles.asSequence() }
            .firstOrNull { it.id == tileId }
}

@Composable
fun TilePickerList(cfg: DeckConfig?, onPick: (Tile) -> Unit, modifier: Modifier = Modifier) {
    val tiles = Shortcuts.pickable(cfg)
    if (tiles.isEmpty()) {
        Text(
            "No buttons to choose. Connect to the PC once so this phone has the deck, and pick a button that " +
                "runs something on the PC (buttons that ask \"Are you sure?\" are left out).",
            modifier = modifier.padding(8.dp),
        )
        return
    }
    LazyColumn(modifier.heightIn(max = 420.dp)) {
        items(tiles) { p ->
            Column(
                Modifier.fillMaxWidth().clickable { onPick(p.tile) }.padding(vertical = 10.dp, horizontal = 4.dp),
            ) {
                Text(p.tile.label.ifEmpty { p.tile.actionType ?: p.tile.id }, style = MaterialTheme.typography.bodyLarge)
                Text(p.where, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}
