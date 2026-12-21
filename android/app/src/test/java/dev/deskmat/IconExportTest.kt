package dev.deskmat

import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathNode
import androidx.compose.ui.graphics.vector.VectorGroup
import androidx.compose.ui.graphics.vector.VectorPath
import dev.deskmat.ui.icons.MaterialIconSet
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/**
 * Keeps the PC companion's icon pack (pc/deskmat/companion/web/icons.json) the same as the phone's.
 * After changing MaterialIconSet, rewrite the file with
 *   $env:DESKMAT_UPDATE_ICONS=1; .\gradlew.bat testDebugUnitTest --tests "*IconExportTest"
 */
class IconExportTest {
    private fun n(v: Float): String = String.format(java.util.Locale.ROOT, "%.3f", v).trimEnd('0').trimEnd('.').let {
        if (it == "-0") "0" else it
    }

    private fun f(b: Boolean) = if (b) 1 else 0
    private fun cmd(c: String, vararg v: Float) = c + v.joinToString(" ") { n(it) }

    private fun svg(p: PathNode): String = when (p) {
        is PathNode.Close -> "Z"
        is PathNode.MoveTo -> cmd("M", p.x, p.y)
        is PathNode.RelativeMoveTo -> cmd("m", p.dx, p.dy)
        is PathNode.LineTo -> cmd("L", p.x, p.y)
        is PathNode.RelativeLineTo -> cmd("l", p.dx, p.dy)
        is PathNode.HorizontalTo -> cmd("H", p.x)
        is PathNode.RelativeHorizontalTo -> cmd("h", p.dx)
        is PathNode.VerticalTo -> cmd("V", p.y)
        is PathNode.RelativeVerticalTo -> cmd("v", p.dy)
        is PathNode.CurveTo -> cmd("C", p.x1, p.y1, p.x2, p.y2, p.x3, p.y3)
        is PathNode.RelativeCurveTo -> cmd("c", p.dx1, p.dy1, p.dx2, p.dy2, p.dx3, p.dy3)
        is PathNode.ReflectiveCurveTo -> cmd("S", p.x1, p.y1, p.x2, p.y2)
        is PathNode.RelativeReflectiveCurveTo -> cmd("s", p.dx1, p.dy1, p.dx2, p.dy2)
        is PathNode.QuadTo -> cmd("Q", p.x1, p.y1, p.x2, p.y2)
        is PathNode.RelativeQuadTo -> cmd("q", p.dx1, p.dy1, p.dx2, p.dy2)
        is PathNode.ReflectiveQuadTo -> cmd("T", p.x, p.y)
        is PathNode.RelativeReflectiveQuadTo -> cmd("t", p.dx, p.dy)
        is PathNode.ArcTo -> cmd("A", p.horizontalEllipseRadius, p.verticalEllipseRadius, p.theta) +
            " ${f(p.isMoreThanHalf)} ${f(p.isPositiveArc)} ${n(p.arcStartX)} ${n(p.arcStartY)}"
        is PathNode.RelativeArcTo -> cmd("a", p.horizontalEllipseRadius, p.verticalEllipseRadius, p.theta) +
            " ${f(p.isMoreThanHalf)} ${f(p.isPositiveArc)} ${n(p.arcStartDx)} ${n(p.arcStartDy)}"
    }

    private fun paths(g: VectorGroup): List<String> = g.flatMap { node ->
        when (node) {
            is VectorPath -> listOf(node.pathData.joinToString("") { svg(it) })
            is VectorGroup -> paths(node)
        }
    }

    private fun path(v: ImageVector): String {
        assertEquals("every icon is drawn on a 24x24 canvas", 24f, v.viewportWidth)
        return paths(v.root).joinToString("")
    }

    @Test
    fun pcIconPackMatchesThePhone() {
        val json = buildJsonObject {
            put("icons", buildJsonObject { MaterialIconSet.byName.forEach { (name, v) -> put(name, path(v)) } })
            put("emoji", JsonArray(MaterialIconSet.emoji.map(::JsonPrimitive)))
        }.toString()
        val file = File("../../pc/deskmat/companion/web/icons.json")
        if (System.getenv("DESKMAT_UPDATE_ICONS") != null) file.writeText(json)
        assertEquals("icons.json is out of date (see this test's comment)", json, file.readText())
    }
}
