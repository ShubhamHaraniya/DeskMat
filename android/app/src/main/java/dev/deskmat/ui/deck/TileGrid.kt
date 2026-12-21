package dev.deskmat.ui.deck

import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile
import kotlin.math.floor
import kotlin.math.roundToInt

/**
 * Cell sizes and positions for a rows x cols grid inside width x height pixels.
 * With [aspect] > 0 every cell keeps that width/height ratio and the grid is centred.
 */
data class GridGeometry(
    val rows: Int,
    val cols: Int,
    val cellW: Float,
    val cellH: Float,
    val gap: Float,
    val offX: Float,
    val offY: Float,
) {
    fun x(col: Int) = offX + col * (cellW + gap)
    fun y(row: Int) = offY + row * (cellH + gap)
    fun w(span: Int) = cellW * span + gap * (span - 1)
    fun h(span: Int) = cellH * span + gap * (span - 1)

    /** The cell under a point (clamped to the grid). */
    fun cellAt(px: Float, py: Float): Pair<Int, Int> {
        val r = floor((py - offY) / (cellH + gap)).toInt().coerceIn(0, rows - 1)
        val c = floor((px - offX) / (cellW + gap)).toInt().coerceIn(0, cols - 1)
        return r to c
    }

    companion object {
        fun of(width: Float, height: Float, rows: Int, cols: Int, gap: Float, aspect: Float): GridGeometry {
            val r = rows.coerceAtLeast(1)
            val c = cols.coerceAtLeast(1)
            var cw = ((width - gap * (c - 1)) / c).coerceAtLeast(0f)
            var ch = ((height - gap * (r - 1)) / r).coerceAtLeast(0f)
            if (aspect > 0f && cw > 0f && ch > 0f) {
                if (cw / ch > aspect) cw = ch * aspect else ch = cw / aspect
            }
            val totalW = cw * c + gap * (c - 1)
            val totalH = ch * r + gap * (r - 1)
            return GridGeometry(r, c, cw, ch, gap, ((width - totalW) / 2).coerceAtLeast(0f),
                ((height - totalH) / 2).coerceAtLeast(0f))
        }
    }
}

/** Places tiles on the page's grid; a tile covers colSpan x rowSpan cells. */
@Composable
fun TileGrid(
    page: Page,
    spacing: Dp,
    aspect: Float,
    modifier: Modifier = Modifier,
    tileContent: @Composable (Tile) -> Unit,
) {
    Layout(
        modifier = modifier,
        content = {
            page.tiles.forEach { tile ->
                Box(Modifier.layoutId(tile)) { tileContent(tile) }
            }
        },
    ) { measurables, constraints ->
        val width = constraints.maxWidth
        val height = constraints.maxHeight
        val g = GridGeometry.of(width.toFloat(), height.toFloat(), page.rows, page.cols, spacing.toPx(), aspect)
        val placed = measurables.mapNotNull { m ->
            val tile = m.layoutId as? Tile ?: return@mapNotNull null
            val cs = tile.colSpan.coerceIn(1, g.cols)
            val rs = tile.rowSpan.coerceIn(1, g.rows)
            val w = g.w(cs).roundToInt().coerceAtLeast(0)
            val h = g.h(rs).roundToInt().coerceAtLeast(0)
            Triple(m.measure(Constraints.fixed(w, h)), g.x(tile.col).roundToInt(), g.y(tile.row).roundToInt())
        }
        layout(width, height) {
            placed.forEach { (p, x, y) -> p.place(x, y) }
        }
    }
}
