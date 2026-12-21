package dev.deskmat.data.vitals

import java.util.Locale
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.roundToLong

/** Pure helpers for showing vitals: text formatting, scaling and warning levels. */
object VitalsFormat {
    const val NORMAL = 0
    const val WARN = 1
    const val CRIT = 2

    fun format(v: Float, unit: String, key: String = ""): String {
        if (v.isNaN()) return "—"
        if (key == "battery.plugged") return if (v >= 0.5f) "Plugged in" else "On battery"
        return when (unit) {
            "%" -> "${v.roundToInt()}%"
            "°C" -> "${v.roundToInt()}°"
            "W" -> if (abs(v) < 10f) "${f1(v)} W" else "${v.roundToInt()} W"
            "MHz" -> if (v >= 1000f) "${f2(v / 1000f)} GHz" else "${v.roundToInt()} MHz"
            "B" -> bytes(v)
            "B/s" -> bytes(v) + "/s"
            "s" -> duration(v)
            "" -> if (v == v.roundToInt().toFloat()) "${v.roundToInt()}" else f1(v)
            else -> "${f1(v)} $unit"
        }
    }

    fun bytes(v: Float): String {
        val units = arrayOf("B", "KB", "MB", "GB", "TB")
        var x = max(v, 0f)
        var i = 0
        while (x >= 1024f && i < units.lastIndex) {
            x /= 1024f
            i++
        }
        return when {
            i == 0 -> "${x.roundToInt()} B"
            x < 10f -> "${f1(x)} ${units[i]}"
            else -> "${x.roundToInt()} ${units[i]}"
        }
    }

    fun duration(seconds: Float): String {
        val s = max(seconds, 0f).roundToLong()
        val d = s / 86_400
        val h = s % 86_400 / 3_600
        val m = s % 3_600 / 60
        return when {
            d > 0 -> "${d}d ${h}h"
            h > 0 -> "${h}h ${m}m"
            m > 0 -> "${m}m ${s % 60}s"
            else -> "${s}s"
        }
    }

    /**
     * Full-scale value for gauges, bars and graphs: the tile's own max, else the metric's natural
     * max (100 for percentages), else the largest recent value rounded up to a "nice" number.
     */
    fun scaleMax(tileMax: Float?, metricMax: Float?, current: Float?, history: FloatArray?): Float {
        if (tileMax != null && tileMax > 0f) return tileMax
        if (metricMax != null && metricMax > 0f) return metricMax
        var peak = current?.takeUnless { it.isNaN() } ?: 0f
        history?.forEach { if (!it.isNaN() && it > peak) peak = it }
        return niceCeil(peak * 1.15f)
    }

    /** Rounds up to 1, 2 or 5 times a power of ten (at least 1). */
    fun niceCeil(v: Float): Float {
        if (v <= 1f) return 1f
        val p = 10.0.pow(kotlin.math.floor(log10(v.toDouble())))
        val f = v / p
        val n = when {
            f <= 1.0 -> 1.0
            f <= 2.0 -> 2.0
            f <= 5.0 -> 5.0
            else -> 10.0
        }
        return ceil(n * p).toFloat()
    }

    /**
     * NORMAL / WARN / CRIT. If crit is below warn, low values are the bad ones
     * (battery level, free space).
     */
    fun level(v: Float?, warn: Float?, crit: Float?): Int {
        if (v == null || v.isNaN()) return NORMAL
        val lowIsBad = warn != null && crit != null && crit < warn
        fun past(limit: Float?) = limit != null && if (lowIsBad) v <= limit else v >= limit
        return when {
            past(crit) -> CRIT
            past(warn) -> WARN
            else -> NORMAL
        }
    }

    private fun f1(v: Float) = String.format(Locale.ROOT, "%.1f", v)
    private fun f2(v: Float) = String.format(Locale.ROOT, "%.2f", v)
}
