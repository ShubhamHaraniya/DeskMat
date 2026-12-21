package dev.deskmat

import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile
import dev.deskmat.domain.LayoutOps
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class LayoutOpsTest {
    private fun t(id: String, row: Int, col: Int, rs: Int = 1, cs: Int = 1) =
        Tile(id = id, row = row, col = col, rowSpan = rs, colSpan = cs)

    private val page = Page(
        id = "p", rows = 3, cols = 4,
        tiles = listOf(t("a", 0, 0), t("b", 0, 1, cs = 2), t("c", 2, 3)),
    )

    private fun Page.tile(id: String) = tiles.first { it.id == id }

    @Test
    fun validity() {
        assertTrue(LayoutOps.isValid(page))
        assertFalse(LayoutOps.isValid(page.copy(tiles = page.tiles + t("x", 0, 2))))   // overlaps b
        assertFalse(LayoutOps.isValid(page.copy(tiles = page.tiles + t("y", 2, 3, cs = 2))))  // off the edge
    }

    @Test
    fun moveIntoEmptyCell() {
        val moved = LayoutOps.moveOrSwap(page, "a", 1, 0)!!
        assertEquals(1, moved.tile("a").row)
    }

    @Test
    fun dropOnAnotherTileSwaps() {
        val swapped = LayoutOps.moveOrSwap(page, "a", 2, 3)!!
        assertEquals(2 to 3, swapped.tile("a").let { it.row to it.col })
        assertEquals(0 to 0, swapped.tile("c").let { it.row to it.col })
    }

    @Test
    fun swapRefusedWhenItWouldNotFit() {
        // b is 2 wide; it cannot go to c's spot in the last column.
        assertNull(LayoutOps.moveOrSwap(page, "b", 2, 3))
    }

    @Test
    fun resizeChecksSpace() {
        assertNotNull(LayoutOps.resize(page, "a", 2, 1))       // grows down into free cell
        assertNull(LayoutOps.resize(page, "a", 1, 2))          // would cover b
        assertNull(LayoutOps.resize(page, "c", 1, 2))          // off the edge
    }

    @Test
    fun gridShrinkRefusedWhenTilesWouldBeCutOff() {
        assertNull(LayoutOps.setGrid(page, 2, 4))              // c lives on row 3
        assertNotNull(LayoutOps.setGrid(page, 4, 5))
        assertNull(LayoutOps.setGrid(page, 0, 3))
        assertNull(LayoutOps.setGrid(page, 13, 3))
    }

    @Test
    fun findFreeSpot() {
        assertEquals(0 to 3, LayoutOps.findFree(page))
        assertEquals(1 to 0, LayoutOps.findFree(page, rowSpan = 2, colSpan = 2))
        val full = Page(id = "f", rows = 1, cols = 1, tiles = listOf(t("z", 0, 0)))
        assertNull(LayoutOps.findFree(full))
    }

    @Test
    fun newIdsAreUnique() {
        val taken = mutableSetOf<String>()
        val rnd = Random(1)
        repeat(500) { taken += LayoutOps.newId("t", taken, rnd) }
        assertEquals(500, taken.size)
    }

    @Test
    fun placeMakesRoom() {
        // a lands on b's first cell: b moves to the nearest free spot, nothing spills
        val res = LayoutOps.place(page, "a", 0, 1, 1, 1)!!
        assertTrue(LayoutOps.isValid(res.page))
        assertEquals(1, res.page.tile("a").col)
        assertTrue(res.spilled.isEmpty())
        assertEquals(3, res.page.tiles.size)
    }

    @Test
    fun placeSpillsWhatDoesNotFit() {
        val full = Page(id = "f", rows = 1, cols = 3, tiles = listOf(t("a", 0, 0), t("b", 0, 1), t("c", 0, 2)))
        val res = LayoutOps.place(full, "a", 0, 0, 1, 2)!!
        assertTrue(LayoutOps.isValid(res.page))
        assertEquals(1, res.spilled.size)
        assertEquals(2, res.page.tiles.size)
        assertNull(LayoutOps.place(full, "a", 0, 2, 1, 2))   // off the grid
    }

    @Test
    fun flowPackKeepsOrder() {
        val tiles = listOf(t("np", 0, 0, rs = 2, cs = 4), t("a", 0, 4), t("b", 0, 5), t("c", 1, 4, cs = 2), t("w", 2, 0, cs = 6))
        val (placed, left) = LayoutOps.flowPack(LayoutOps.readingOrder(tiles), 20, 4)
        assertTrue(left.isEmpty())
        val byId = placed.associateBy { it.id }
        assertEquals(0 to 0, byId.getValue("np").row to byId.getValue("np").col)
        assertEquals(2 to 0, byId.getValue("a").row to byId.getValue("a").col)     // after the big card
        assertEquals(4, byId.getValue("w").colSpan)                                  // narrowed to 4 columns
        assertTrue(LayoutOps.isValid(Page(id = "x", rows = 20, cols = 4, tiles = placed)))
        val (_, overflow) = LayoutOps.flowPack(tiles, 2, 4)
        assertEquals(listOf("a", "b", "c", "w").sorted(), overflow.map { it.id }.sorted())
    }

    @Test
    fun uprightLayoutIsAutomatic() {
        val wide = Page(id = "h", rows = 3, cols = 8, tiles = (0 until 8).map { t("t$it", 0, it) })
        val up = dev.deskmat.domain.DeckNav.portraitView(wide)
        assertEquals(4, up.cols)
        assertEquals(6, up.rows)
        assertEquals((0 until 8).map { "t$it" }, LayoutOps.readingOrder(up.tiles).map { it.id })
        assertEquals(page, dev.deskmat.domain.DeckNav.portraitView(page))      // 4 columns already
    }
}
