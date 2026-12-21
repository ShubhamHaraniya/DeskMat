package dev.deskmat.data.vitals

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull

/** How the PC describes one metric. [max] 0 means "no natural maximum": scale to recent values. */
data class MetricMeta(
    val key: String,
    val label: String,
    val unit: String,
    val max: Float,
    val group: String,
)

/** The latest values. [seq] changes with every sample so Compose redraws graphs. */
data class VitalsFrame(val seq: Long, val values: Map<String, Float>)

/**
 * Live PC vitals on the phone: what the PC can measure, the latest values, and a short history
 * per metric for graphs. Screens say whether they need live data with [want]; the connection
 * subscribes while anyone does.
 */
class VitalsStore(private val historySize: Int = HISTORY) {
    private val _meta = MutableStateFlow<Map<String, MetricMeta>>(emptyMap())
    val meta: StateFlow<Map<String, MetricMeta>> = _meta

    private val _frame = MutableStateFlow(VitalsFrame(0, emptyMap()))
    val frame: StateFlow<VitalsFrame> = _frame

    private val _wanted = MutableStateFlow(false)
    val wanted: StateFlow<Boolean> = _wanted
    private val owners = mutableSetOf<String>()

    private val history = HashMap<String, FloatRing>()
    private var seq = 0L

    fun want(owner: String, on: Boolean) = synchronized(owners) {
        if (on) owners += owner else owners -= owner
        _wanted.value = owners.isNotEmpty()
    }

    /** The last [n] values of [key], oldest first; NaN where a sample had no value. */
    fun history(key: String, n: Int): FloatArray = synchronized(history) {
        history[key]?.last(n) ?: FloatArray(0)
    }

    fun onMeta(metrics: JsonArray) {
        val parsed = LinkedHashMap<String, MetricMeta>()
        for (el in metrics) {
            val o = el as? JsonObject ?: continue
            val key = o.str("key") ?: continue
            parsed[key] = MetricMeta(
                key = key,
                label = o.str("label") ?: key,
                unit = o.str("unit") ?: "",
                max = (o["max"] as? JsonPrimitive)?.doubleOrNull?.toFloat() ?: 0f,
                group = o.str("group") ?: "",
            )
        }
        _meta.value = parsed
    }

    fun onSample(values: JsonObject) {
        val map = HashMap<String, Float>(values.size)
        for ((k, v) in values) {
            val d = (v as? JsonPrimitive)?.doubleOrNull ?: (v as? JsonPrimitive)?.longOrNull?.toDouble() ?: continue
            map[k] = d.toFloat()
        }
        synchronized(history) {
            // Every known series gets a slot per sample, so all graphs stay aligned in time.
            val keys = history.keys + map.keys
            for (k in keys) history.getOrPut(k) { FloatRing(historySize) }.add(map[k] ?: Float.NaN)
            seq++
        }
        _frame.value = VitalsFrame(seq, map)
    }

    /** Disconnected: values are no longer live. History is kept so graphs resume where they were. */
    fun clearLive() {
        _frame.value = VitalsFrame(++seq, emptyMap())
    }

    private fun JsonObject.str(k: String) = (this[k] as? JsonPrimitive)?.contentOrNull

    companion object {
        const val HISTORY = 120
    }
}

/** Fixed-size ring buffer of floats. */
class FloatRing(private val capacity: Int) {
    private val data = FloatArray(capacity)
    private var start = 0
    var size = 0
        private set

    fun add(v: Float) {
        if (size < capacity) {
            data[(start + size) % capacity] = v
            size++
        } else {
            data[start] = v
            start = (start + 1) % capacity
        }
    }

    fun last(n: Int): FloatArray {
        val count = n.coerceIn(0, size)
        val out = FloatArray(count)
        val first = size - count
        for (i in 0 until count) out[i] = data[(start + first + i) % capacity]
        return out
    }
}
