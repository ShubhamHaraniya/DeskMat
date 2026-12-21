package dev.deskmat.domain

import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Tile
import dev.deskmat.data.model.WidgetSpec
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlin.random.Random

/** Builds the ready-made "Vitals" page, using only metrics this PC actually reports. */
object VitalsPreset {
    private data class Slot(val row: Int, val col: Int, val type: String, val choices: List<String>, val colSpan: Int = 1)

    private val slots = listOf(
        Slot(0, 0, "gauge", listOf("cpu.usage")),
        Slot(0, 1, "gauge", listOf("gpu.usage", "swap.usage")),
        Slot(0, 2, "gauge", listOf("ram.usage")),
        Slot(0, 3, "gauge", listOf("gpu.temp", "cpu.temp", "battery.level")),
        Slot(1, 0, "graph", listOf("cpu.usage"), colSpan = 2),
        Slot(1, 2, "graph", listOf("net.down", "disk.read"), colSpan = 2),
        Slot(2, 0, "value", listOf("cpu.temp", "gpu.mem.used", "ram.used")),
        Slot(2, 1, "value", listOf("gpu.power", "cpu.power", "net.up")),
        Slot(2, 2, "bar", listOf("disk.C.usage", "disk.root.usage")),
        Slot(2, 3, "value", listOf("uptime")),
    )

    private val labels = mapOf(
        "cpu.usage" to "CPU", "gpu.usage" to "GPU", "ram.usage" to "RAM", "swap.usage" to "Page file",
        "gpu.temp" to "GPU temp", "cpu.temp" to "CPU temp", "battery.level" to "Battery",
        "net.down" to "Download", "disk.read" to "Disk read", "gpu.mem.used" to "VRAM",
        "ram.used" to "RAM used", "gpu.power" to "GPU power", "cpu.power" to "CPU power",
        "net.up" to "Upload", "disk.C.usage" to "Drive C:", "uptime" to "Uptime",
    )

    /** Default warning (amber) and critical (red) levels. crit < warn means "low is bad". */
    fun thresholds(metric: String): Pair<Float?, Float?> = when {
        metric == "battery.level" -> 30f to 15f
        metric.startsWith("disk.") && metric.endsWith(".usage") -> 85f to 95f
        metric == "cpu.temp" -> 80f to 90f
        metric.endsWith(".temp") -> 75f to 85f
        metric == "ram.usage" -> 75f to 90f
        metric.endsWith("usage") -> 70f to 90f
        else -> null to null
    }

    private fun pick(slot: Slot, available: Set<String>, used: Set<String>): String? {
        if (available.isEmpty()) return slot.choices.first()   // offline: use the usual choice
        slot.choices.firstOrNull { it in available && (it !in used || slot.type == "graph") }?.let { return it }
        if (slot.type == "bar") {                               // any drive will do
            available.sorted().firstOrNull { it.startsWith("disk.") && it.endsWith(".usage") }?.let { return it }
        }
        return null
    }

    fun page(pageId: String, available: Set<String>, takenTileIds: Set<String>, random: Random = Random.Default): Page {
        val taken = takenTileIds.toMutableSet()
        val used = mutableSetOf<String>()
        val tiles = slots.mapNotNull { slot ->
            val metric = pick(slot, available, used) ?: return@mapNotNull null
            used += metric
            val (warn, crit) = if (slot.type == "graph") null to null else thresholds(metric)
            val id = LayoutOps.newId("v", taken, random).also { taken += it }
            val drive = Regex("^disk\\.(\\w+)\\.usage$").find(metric)?.groupValues?.get(1)
            Tile(
                id = id, row = slot.row, col = slot.col, colSpan = slot.colSpan,
                label = when {
                    slot.type == "graph" && metric == "cpu.usage" -> "CPU history"
                    drive != null && drive != "root" -> "Drive $drive:"
                    else -> labels[metric] ?: ""
                },
                widget = WidgetSpec(type = slot.type, metric = metric, warn = warn, crit = crit),
                // Tapping the CPU gauge opens Task Manager.
                action = if (metric == "cpu.usage" && slot.type == "gauge") taskManager() else null,
            )
        }
        return Page(id = pageId, name = "Vitals", rows = 3, cols = 4, tiles = tiles)
    }

    private fun taskManager() = buildJsonObject {
        put("type", "hotkey")
        put("keys", JsonArray(listOf("ctrl", "shift", "esc").map(::JsonPrimitive)))
    }
}
