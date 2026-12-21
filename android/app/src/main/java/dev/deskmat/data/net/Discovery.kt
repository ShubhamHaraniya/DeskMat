package dev.deskmat.data.net

import android.util.Log
import dev.deskmat.data.model.DeckJson
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.NetworkInterface
import java.net.SocketTimeoutException

/**
 * Finds a paired PC on the Wi-Fi when none of its known addresses answers (its address changed).
 * Broadcasts {"app":"deskmat","q":"where","fp":<first 16 hex of the fingerprint>} to UDP 8767; only
 * the PC with that certificate answers. The answer is only a hint: connecting still checks the
 * full fingerprint, and the PC still checks this phone's token.
 */
object Discovery {
    const val PORT = 8767
    private const val TAG = "Discovery"

    data class Found(val hosts: List<String>, val port: Int, val name: String)

    /** Pure: reads one answer; null unless it is from the PC with exactly this fingerprint. */
    fun parseAnswer(text: String, fingerprint: String, from: String?): Found? {
        val obj = runCatching { DeckJson.parseToJsonElement(text).jsonObject }.getOrNull() ?: return null
        if ((obj["app"] as? JsonPrimitive)?.contentOrNull != "deskmat") return null
        val fp = (obj["fp"] as? JsonPrimitive)?.contentOrNull ?: return null
        if (!fp.equals(fingerprint, ignoreCase = true)) return null
        val port = (obj["port"] as? JsonPrimitive)?.intOrNull?.takeIf { it in 1..65535 } ?: return null
        val hosts = (obj["hosts"] as? JsonArray).orEmpty()
            .mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.content }
        // The address the answer came from works for sure, so it goes first (after USB).
        val all = listOfNotNull(from) + hosts
        val name = (obj["name"] as? JsonPrimitive)?.contentOrNull ?: ""
        return Found(all.distinct(), port, name)
    }

    fun question(fingerprint: String): String = buildJsonObject {
        put("app", "deskmat")
        put("q", "where")
        put("fp", fingerprint.lowercase().take(16))
    }.toString()

    suspend fun find(fingerprint: String, timeoutMs: Long = 1_500): Found? = withContext(Dispatchers.IO) {
        try {
            DatagramSocket().use { socket ->
                socket.broadcast = true
                socket.soTimeout = 250
                val msg = question(fingerprint).toByteArray()
                val targets = broadcastAddresses()
                val buf = ByteArray(2048)
                val deadline = System.currentTimeMillis() + timeoutMs
                var sentAt = 0L
                while (System.currentTimeMillis() < deadline && currentCoroutineContext().isActive) {
                    val now = System.currentTimeMillis()
                    if (now - sentAt >= 500) {
                        targets.forEach { addr -> runCatching { socket.send(DatagramPacket(msg, msg.size, addr, PORT)) } }
                        sentAt = now
                    }
                    val packet = DatagramPacket(buf, buf.size)
                    try {
                        socket.receive(packet)
                    } catch (e: SocketTimeoutException) {
                        continue
                    }
                    val text = String(packet.data, 0, packet.length)
                    parseAnswer(text, fingerprint, packet.address?.hostAddress)?.let { return@withContext it }
                }
                null
            }
        } catch (e: Exception) {
            Log.d(TAG, "Discovery failed", e)
            null
        }
    }

    private fun broadcastAddresses(): List<InetAddress> {
        val out = mutableListOf(InetAddress.getByAddress(byteArrayOf(-1, -1, -1, -1)))
        runCatching {
            NetworkInterface.getNetworkInterfaces()?.toList().orEmpty()
                .filter { it.isUp && !it.isLoopback }
                .forEach { ni -> ni.interfaceAddresses.mapNotNullTo(out) { it.broadcast } }
        }
        return out.distinct()
    }
}
