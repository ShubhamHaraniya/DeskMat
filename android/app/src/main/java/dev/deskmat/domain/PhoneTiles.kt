package dev.deskmat.domain

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import java.util.Locale

/**
 * Tiles the phone runs itself, without the PC: timer, stopwatch and counter.
 * Tap = start / pause (timer, stopwatch) or add a step (counter); hold = reset.
 * Pure rules (unit-tested); times are SystemClock.elapsedRealtime() milliseconds.
 */
data class PhoneTileState(
    /** When it was last started; null while paused or stopped. */
    val runningSince: Long? = null,
    /** Time counted before [runningSince]. */
    val elapsedMs: Long = 0,
    val count: Long = 0,
) {
    val running: Boolean get() = runningSince != null
}

object PhoneTiles {
    val TYPES = setOf("timer", "stopwatch", "counter")

    fun typeOf(action: JsonObject?): String? =
        (action?.get("type") as? JsonPrimitive)?.contentOrNull?.takeIf { it in TYPES }

    private fun number(action: JsonObject, key: String): Double? = (action[key] as? JsonPrimitive)?.doubleOrNull

    /** A timer's length: "seconds", 1 s .. 24 h (default 5 minutes). */
    fun timerMs(action: JsonObject): Long = ((number(action, "seconds") ?: 300.0).coerceIn(1.0, 86_400.0) * 1000).toLong()

    fun counterStep(action: JsonObject): Long = (number(action, "step") ?: 1.0).toLong().coerceIn(-1000, 1000)

    fun vibrates(action: JsonObject): Boolean = (action["vibrate"] as? JsonPrimitive)?.booleanOrNull ?: true

    fun elapsed(state: PhoneTileState, now: Long): Long =
        state.elapsedMs + (state.runningSince?.let { (now - it).coerceAtLeast(0) } ?: 0)

    fun timerLeft(state: PhoneTileState, action: JsonObject, now: Long): Long =
        (timerMs(action) - elapsed(state, now)).coerceAtLeast(0)

    fun tap(state: PhoneTileState, action: JsonObject, now: Long): PhoneTileState = when (typeOf(action)) {
        "counter" -> state.copy(count = (state.count + counterStep(action)).coerceIn(-999_999_999, 999_999_999))
        "timer" -> when {
            timerLeft(state, action, now) == 0L -> PhoneTileState(runningSince = now)  // done: start again
            state.running -> pause(state, now)
            else -> state.copy(runningSince = now)
        }
        "stopwatch" -> if (state.running) pause(state, now) else state.copy(runningSince = now)
        else -> state
    }

    fun pause(state: PhoneTileState, now: Long) = PhoneTileState(runningSince = null, elapsedMs = elapsed(state, now), count = state.count)

    fun reset(): PhoneTileState = PhoneTileState()

    /** What the tile shows. */
    fun text(state: PhoneTileState, action: JsonObject, now: Long): String = when (typeOf(action)) {
        "counter" -> state.count.toString()
        "timer" -> duration(timerLeft(state, action, now), roundUp = true)
        "stopwatch" -> duration(elapsed(state, now), roundUp = false, tenths = elapsed(state, now) < 60_000)
        else -> ""
    }

    /** 4:05, 1:02:03; a stopwatch under a minute shows tenths (12.3). */
    fun duration(ms: Long, roundUp: Boolean, tenths: Boolean = false): String {
        if (tenths) return "%d.%d".format(Locale.ROOT, ms / 1000, (ms % 1000) / 100)
        val total = if (roundUp) (ms + 999) / 1000 else ms / 1000
        val h = total / 3600
        val m = (total % 3600) / 60
        val s = total % 60
        return if (h > 0) "%d:%02d:%02d".format(Locale.ROOT, h, m, s) else "%d:%02d".format(Locale.ROOT, m, s)
    }
}
