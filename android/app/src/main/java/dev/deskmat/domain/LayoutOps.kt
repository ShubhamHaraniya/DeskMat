package dev.deskmat.domain

import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile
import kotlin.random.Random

/**
 * Pure layout rules for the editor. Every function returns a new Page (or null when the
 * change is not possible), so the editor can keep old versions for undo/redo.
 */
object LayoutOps {
    const val MAX_GRID = 12

    fun inBounds(page: Page, t: Tile): Boolean =
        t.row >= 0 && t.col >= 0 && t.rowSpan >= 1 && t.colSpan >= 1 &&
            t.row + t.rowSpan <= page.rows && t.col + t.colSpan <= page.cols

    private fun cells(t: Tile): Sequence<Pair<Int, Int>> = sequence {
        for (r in t.row until t.row + t.rowSpan) for (c in t.col until t.col + t.colSpan) yield(r to c)
    }

    /** All tiles in bounds and no two tiles share a cell. */
    fun isValid(page: Page): Boolean {
        val used = HashSet<Pair<Int, Int>>()
        for (t in page.tiles) {
            if (!inBounds(page, t)) return false
            for (cell in cells(t)) if (!used.add(cell)) return false
        }
        return true
    }

    fun tileAt(page: Page, row: Int, col: Int): Tile? =
        page.tiles.firstOrNull { row in it.row until it.row + it.rowSpan && col in it.col until it.col + it.colSpan }

    private fun replace(page: Page, vararg updated: Tile): Page {
        val byId = updated.associateBy { it.id }
        return page.copy(tiles = page.tiles.map { byId[it.id] ?: it })
    }

    /**
     * Drag-and-drop: moves the tile so its top-left corner lands on (row, col). If another
     * tile is there, the two swap places when both still fit.
     */
    fun moveOrSwap(page: Page, tileId: String, row: Int, col: Int): Page? {
        val a = page.tiles.firstOrNull { it.id == tileId } ?: return null
        if (a.row == row && a.col == col) return page
        val moved = replace(page, a.copy(row = row, col = col))
        if (isValid(moved)) return moved
        val b = tileAt(page, row, col)?.takeIf { it.id != a.id } ?: return null
        val swapped = replace(page, a.copy(row = b.row, col = b.col), b.copy(row = a.row, col = a.col))
        return swapped.takeIf(::isValid)
    }

    /** The result of [place]: the page, and the tiles that no longer fit on it. */
    data class Placed(val page: Page, val spilled: List<Tile>)

    /**
     * Puts the tile at (row, col) with the given size. Tiles it covers move to the nearest free
     * spot; those that find none are taken off the page and returned in [Placed.spilled], for the
     * caller to put on the next page. Null when the tile itself does not fit the grid.
     */
    fun place(page: Page, tileId: String, row: Int, col: Int, rowSpan: Int, colSpan: Int): Placed? {
        val a = page.tiles.firstOrNull { it.id == tileId } ?: return null
        val moved = a.copy(row = row, col = col, rowSpan = rowSpan, colSpan = colSpan)
        if (!inBounds(page, moved)) return null
        val used = Array(page.rows) { BooleanArray(page.cols) }
        fun mark(t: Tile) { for ((r, c) in cells(t)) used[r][c] = true }
        fun fits(r0: Int, c0: Int, rs: Int, cs: Int): Boolean {
            if (r0 < 0 || c0 < 0 || r0 + rs > page.rows || c0 + cs > page.cols) return false
            for (r in r0 until r0 + rs) for (c in c0 until c0 + cs) if (used[r][c]) return false
            return true
        }
        fun overlaps(t: Tile) = t.row < moved.row + moved.rowSpan && moved.row < t.row + t.rowSpan &&
            t.col < moved.col + moved.colSpan && moved.col < t.col + t.colSpan
        mark(moved)
        val out = LinkedHashMap<String, Tile>()
        val covered = ArrayList<Tile>()
        for (t in page.tiles) {
            if (t.id == tileId) continue
            if (overlaps(t)) covered += t else { mark(t); out[t.id] = t }
        }
        val spilled = ArrayList<Tile>()
        for (t in covered.sortedWith(compareByDescending<Tile> { it.rowSpan * it.colSpan }.thenBy { it.row }.thenBy { it.col })) {
            var best: Pair<Int, Int>? = null
            var bestD = Float.MAX_VALUE
            for (r in 0..page.rows - t.rowSpan) for (c in 0..page.cols - t.colSpan) {
                if (!fits(r, c, t.rowSpan, t.colSpan)) continue
                val d = kotlin.math.abs(c - t.col) + kotlin.math.abs(r - t.row) * 1.2f
                if (d < bestD) { bestD = d; best = r to c }
            }
            if (best == null) { spilled += t; continue }
            val nt = t.copy(row = best.first, col = best.second)
            mark(nt)
            out[t.id] = nt
        }
        out[tileId] = moved
        // keep the page's tile order
        val tiles = page.tiles.mapNotNull { out[it.id] }
        val gone = spilled.map { it.id }.toSet()
        val portrait = page.portrait?.let { p -> if (gone.isEmpty()) p else p.copy(place = p.place - gone) }
        return Placed(page.copy(tiles = tiles, portrait = portrait), spilled)
    }

    fun resize(page: Page, tileId: String, rowSpan: Int, colSpan: Int): Page? {
        val t = page.tiles.firstOrNull { it.id == tileId } ?: return null
        if (rowSpan < 1 || colSpan < 1) return null
        return replace(page, t.copy(rowSpan = rowSpan, colSpan = colSpan)).takeIf(::isValid)
    }

    /** First free spot (row by row) where a rowSpan x colSpan tile fits. */
    fun findFree(page: Page, rowSpan: Int = 1, colSpan: Int = 1): Pair<Int, Int>? {
        for (r in 0..page.rows - rowSpan) for (c in 0..page.cols - colSpan) {
            val probe = Tile(id = "\u0000probe", row = r, col = c, rowSpan = rowSpan, colSpan = colSpan)
            if (isValid(page.copy(tiles = page.tiles + probe))) return r to c
        }
        return null
    }

    fun add(page: Page, tile: Tile): Page? = page.copy(tiles = page.tiles + tile).takeIf(::isValid)

    /**
     * Lays [tiles] out in order like a phone's home screen: each goes to the first free spot (row by
     * row) where it fits. Spans wider than [cols] are narrowed. Returns the placed tiles and those that
     * found no room within [rows].
     */
    fun flowPack(tiles: List<Tile>, rows: Int, cols: Int): Pair<List<Tile>, List<Tile>> {
        val used = HashSet<Long>()
        fun key(r: Int, c: Int) = r.toLong() * 64 + c
        val placed = ArrayList<Tile>()
        val left = ArrayList<Tile>()
        for (t in tiles) {
            val cs = t.colSpan.coerceIn(1, cols)
            val rs = t.rowSpan.coerceIn(1, rows.coerceAtLeast(1))
            var spot: Pair<Int, Int>? = null
            search@ for (r in 0..rows - rs) for (c in 0..cols - cs) {
                var free = true
                check@ for (rr in r until r + rs) for (cc in c until c + cs) if (key(rr, cc) in used) { free = false; break@check }
                if (free) { spot = r to c; break@search }
            }
            if (spot == null) { left += t; continue }
            for (rr in spot.first until spot.first + rs) for (cc in spot.second until spot.second + cs) used += key(rr, cc)
            placed += t.copy(row = spot.first, col = spot.second, rowSpan = rs, colSpan = cs)
        }
        return placed to left
    }

    /** The tiles in reading order (row by row, left to right). */
    fun readingOrder(tiles: List<Tile>): List<Tile> = tiles.sortedWith(compareBy({ it.row }, { it.col }))

    fun remove(page: Page, tileId: String): Page = page.copy(tiles = page.tiles.filterNot { it.id == tileId })

    /** Changes the grid size. Refused (null) if a tile would end up outside the new grid. */
    fun setGrid(page: Page, rows: Int, cols: Int): Page? {
        if (rows !in 1..MAX_GRID || cols !in 1..MAX_GRID) return null
        return page.copy(rows = rows, cols = cols).takeIf(::isValid)
    }

    fun allTileIds(cfg: DeckConfig): Set<String> =
        cfg.profiles.flatMap { p -> p.pages.flatMap { pg -> pg.tiles.map { it.id } } }.toSet()

    fun allPageIds(cfg: DeckConfig): Set<String> = cfg.profiles.flatMap { p -> p.pages.map { it.id } }.toSet()

    fun newId(prefix: String, taken: Set<String>, random: Random = Random.Default): String {
        val alphabet = "abcdefghijkmnopqrstuvwxyz23456789"
        while (true) {
            val id = prefix + (1..6).map { alphabet[random.nextInt(alphabet.length)] }.joinToString("")
            if (id !in taken) return id
        }
    }
}
