package dev.deskmat.domain

import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Profile
import dev.deskmat.data.model.Tile
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/** Actions the phone carries out itself instead of sending them to the PC. */
sealed interface PhoneAction {
    data class OpenFolder(val pageId: String) : PhoneAction
    data object Back : PhoneAction
    data class SwitchProfile(val profileId: String) : PhoneAction
    data object Trackpad : PhoneAction
    /** The trackpad with the keyboard up ({"type":"trackpad","keyboard":true}). */
    data object Keyboard : PhoneAction
    /** This phone's Settings app ({"type":"phone_settings"}). */
    data object Settings : PhoneAction
}

/** Pure navigation rules for the deck screen (unit-tested). */
object DeckNav {
    /** Action types the phone handles itself; they never go to the PC. */
    val PHONE_TYPES = setOf("folder", "back", "profile", "trackpad", "phone_settings") + PhoneTiles.TYPES

    /** The profile to show: [id] if it exists, else the config's active profile, else the first. */
    fun profile(cfg: DeckConfig?, id: String?): Profile? {
        cfg ?: return null
        return cfg.profiles.firstOrNull { it.id == id } ?: cfg.activeProfileOrFirst()
    }

    /** Pages you can swipe between: all except folders (or all, if every page is a folder). */
    fun swipePages(profile: Profile?): List<Page> {
        val pages = profile?.pages.orEmpty()
        return pages.filterNot { it.folder }.ifEmpty { pages }
    }

    /** The action a gesture runs: the hold / double-tap action when the tile has one, else the tap action. */
    fun actionFor(tile: Tile, trigger: String): JsonObject? = when (trigger) {
        "hold" -> tile.holdAction
        "double" -> tile.doubleAction
        else -> null
    } ?: tile.action

    fun phoneAction(action: JsonObject?): PhoneAction? {
        action ?: return null
        fun str(key: String) = (action[key] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
        return when (str("type")) {
            "folder" -> str("page")?.let { PhoneAction.OpenFolder(it) }
            "back" -> PhoneAction.Back
            "trackpad" -> if ((action["keyboard"] as? JsonPrimitive)?.contentOrNull == "true") PhoneAction.Keyboard else PhoneAction.Trackpad
            "phone_settings" -> PhoneAction.Settings
            "profile" -> str("profile")?.let { PhoneAction.SwitchProfile(it) }
            else -> null
        }
    }

    fun isToggle(tile: Tile) = tile.actionType == "toggle"

    /** A timer, stopwatch or counter tile: held down, it resets (unless it has a hold action of its own). */
    fun isPhoneTile(tile: Tile) = PhoneTiles.typeOf(tile.action) != null

    fun isSlider(tile: Tile) = tile.widget?.type == "slider"

    /** Tiles that show something but have nothing to press. */
    fun isDisplayOnly(tile: Tile) = tile.widget != null && tile.action == null && tile.holdAction == null &&
        tile.doubleAction == null

    /**
     * The tiles of [page] as shown with the phone upright: the page's portrait layout when it has one
     * (tiles it doesn't place are left out), else the page itself.
     */
    fun portraitView(page: Page): Page {
        val po = page.portrait ?: return autoPortrait(page)
        val rows = po.rows.coerceIn(1, LayoutOps.MAX_GRID)
        val cols = po.cols.coerceIn(1, LayoutOps.MAX_GRID)
        val tiles = page.tiles.mapNotNull { t ->
            val spot = po.place[t.id]?.takeIf { it.size == 4 } ?: return@mapNotNull null
            val (r, c, rs, cs) = spot
            if (r < 0 || c < 0 || rs < 1 || cs < 1 || r + rs > rows || c + cs > cols) return@mapNotNull null
            t.copy(row = r, col = c, rowSpan = rs, colSpan = cs)
        }
        return page.copy(rows = rows, cols = cols, tiles = tiles)
    }

    /** Columns of the automatic upright layout, like a phone's home screen. */
    const val UPRIGHT_COLS = 4

    /** Whether a page without its own upright layout is rearranged when the phone is held upright. */
    fun needsAutoPortrait(page: Page): Boolean = page.portrait == null && !page.dock && page.cols > UPRIGHT_COLS

    /**
     * A sideways page rearranged for a phone held upright: the buttons keep their order (row by row)
     * and flow into 4 columns, at least 6 rows high so the icons stay roughly square.
     */
    fun autoPortrait(page: Page): Page {
        if (!needsAutoPortrait(page)) return page
        val (placed, _) = LayoutOps.flowPack(LayoutOps.readingOrder(page.tiles), 200, UPRIGHT_COLS)
        val rows = maxOf(6, placed.maxOfOrNull { it.row + it.rowSpan } ?: 0)
        return page.copy(rows = rows, cols = UPRIGHT_COLS, tiles = placed)
    }

    /** Drops portrait spots of tiles that no longer exist (deleted in the phone's editor). */
    fun prunePortrait(page: Page): Page {
        val po = page.portrait ?: return page
        val ids = page.tiles.mapTo(HashSet()) { it.id }
        return if (po.place.keys.all { it in ids }) page else page.copy(portrait = po.copy(place = po.place.filterKeys { it in ids }))
    }

    fun hasOnLook(tile: Tile) = tile.onLabel.isNotEmpty() || tile.onIcon.isNotEmpty() || tile.onBg.isNotEmpty()

    /** How a toggle tile looks while on. */
    fun onFace(tile: Tile): Tile = tile.copy(
        label = tile.onLabel.ifEmpty { tile.label },
        icon = tile.onIcon.ifEmpty { tile.icon },
        bg = tile.onBg.ifEmpty { tile.bg },
        bg2 = if (tile.onBg.isNotEmpty()) "" else tile.bg2,
    )

    /**
     * Which profile follows a change of the PC's foreground app: the app's profile when one
     * lists it, else the profile the user picked by hand.
     */
    fun afterAutoChange(autoId: String?, manualId: String?, cfg: DeckConfig?): String? =
        if (autoId != null && cfg?.profiles?.any { it.id == autoId } == true) autoId else manualId
}
