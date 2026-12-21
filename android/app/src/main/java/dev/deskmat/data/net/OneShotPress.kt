package dev.deskmat.data.net

import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.PairedPc
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener

/**
 * Presses one deck tile without the app on screen (home-screen widget, Quick Settings button):
 * connects, says hello, presses, waits for the answer and disconnects. Same pinned certificate and
 * token as the deck itself.
 */
object OneShotPress {
    sealed interface Result {
        data class Ok(val message: String?) : Result
        data class Failed(val message: String) : Result
    }

    private const val PRESS_ID = 1

    suspend fun press(pc: PairedPc, deviceId: String, tileId: String, timeoutMs: Long = 8_000): Result {
        if (pc.token.isEmpty()) return Result.Failed("Pair this phone with ${pc.name} again")
        val client = PinnedTls.client(pc.fingerprint)
        try {
            return withTimeoutOrNull(timeoutMs) {
                for (host in pc.hosts) {
                    val r = tryHost(client, pc, host, deviceId, tileId)
                    // An answer from the PC (good or bad) is final; an unreachable address is not.
                    if (r != null) return@withTimeoutOrNull r
                }
                Result.Failed("Can't reach ${pc.name}. Is DeskMat running on it?")
            } ?: Result.Failed("${pc.name} did not answer in time")
        } finally {
            client.dispatcher.executorService.shutdown()
            client.connectionPool.evictAll()
        }
    }

    /** null = this address can't be reached. */
    private suspend fun tryHost(
        client: okhttp3.OkHttpClient,
        pc: PairedPc,
        host: String,
        deviceId: String,
        tileId: String,
    ): Result? {
        val done = CompletableDeferred<Result?>()
        val listener = object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                webSocket.send(buildJsonObject {
                    put("t", "hello")
                    put("v", 1)
                    put("device", deviceId)
                    put("token", pc.token)
                    put("have", 0)
                }.toString())
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val obj = runCatching { DeckJson.parseToJsonElement(text).jsonObject }.getOrNull() ?: return
                when ((obj["t"] as? JsonPrimitive)?.contentOrNull) {
                    "welcome" -> webSocket.send(buildJsonObject {
                        put("t", "press")
                        put("id", PRESS_ID)
                        put("tile", tileId)
                        put("trigger", "press")
                    }.toString())
                    "ack" -> if ((obj["id"] as? JsonPrimitive)?.intOrNull == PRESS_ID) {
                        val ok = (obj["ok"] as? JsonPrimitive)?.booleanOrNull == true
                        val value = (obj["value"] as? JsonPrimitive)?.takeIf { it.isString }?.content
                        val error = (obj["error"] as? JsonPrimitive)?.contentOrNull
                        done.complete(if (ok) Result.Ok(value) else Result.Failed(error ?: "The action failed"))
                        webSocket.close(1000, "done")
                    }
                    "error" -> when ((obj["code"] as? JsonPrimitive)?.contentOrNull) {
                        "unauthorized" -> done.complete(Result.Failed("This phone is no longer paired with ${pc.name}"))
                        "protocol_version" -> done.complete(Result.Failed("Update DeskMat on the phone and the PC"))
                    }
                }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(code, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                done.complete(
                    when (code) {
                        4001, 4003 -> Result.Failed("This phone is no longer paired with ${pc.name}")
                        else -> Result.Failed("${pc.name} closed the connection")
                    },
                )
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                done.complete(null)
            }
        }
        val ws = client.newWebSocket(Request.Builder().url("wss://$host:${pc.port}/ws").build(), listener)
        return try {
            done.await()
        } finally {
            ws.cancel()
        }
    }
}
