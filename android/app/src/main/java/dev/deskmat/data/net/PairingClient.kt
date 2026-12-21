package dev.deskmat.data.net

import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.PairedPc
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import javax.net.ssl.SSLException

sealed interface PairResult {
    data class Success(val pc: PairedPc) : PairResult
    data class Failure(val message: String) : PairResult
}

class PairingClient {
    /**
     * Tries each host in order (127.0.0.1 first = USB, then LAN addresses) and exchanges the
     * one-time code for a long-lived device token.
     */
    suspend fun pair(
        hosts: List<String>,
        port: Int,
        code: String,
        pinHex: String?,
        deviceId: String,
        deviceName: String,
    ): PairResult = withContext(Dispatchers.IO) {
        var lastError = "Could not reach the PC."
        for (host in hosts) {
            var seen: String? = null
            val client = PinnedTls.client(pinHex) { seen = it }
            val body = buildJsonObject {
                put("code", code.trim())
                put("deviceId", deviceId)
                put("deviceName", deviceName)
            }.toString().toRequestBody("application/json".toMediaType())
            val request = Request.Builder().url("https://$host:$port/api/pair").post(body).build()
            try {
                client.newCall(request).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val json = runCatching { DeckJson.parseToJsonElement(text).jsonObject }.getOrNull()
                    if (resp.isSuccessful && json != null) {
                        val token = json["token"]?.jsonPrimitive?.content
                            ?: return@withContext PairResult.Failure("PC sent no token.")
                        val name = json["name"]?.jsonPrimitive?.content ?: host
                        val fp = pinHex ?: seen
                            ?: return@withContext PairResult.Failure("No certificate seen.")
                        val ordered = listOf(host) + hosts.filter { it != host }
                        return@withContext PairResult.Success(PairedPc(name, ordered, port, fp, token))
                    }
                    // The PC answered, so trying other addresses would not help.
                    val msg = when (json?.get("error")?.jsonPrimitive?.content) {
                        "wrong_code" -> "Wrong code. Check the code on the PC and try again."
                        "pairing_closed" -> "Pairing is not open on the PC (the code expires after 2 minutes). " +
                            "Click Pair a phone in DeskMat on the PC again."
                        else -> "PC refused pairing (HTTP ${resp.code})."
                    }
                    return@withContext PairResult.Failure(msg)
                }
            } catch (e: SSLException) {
                lastError = "Secure connection to $host failed: the PC certificate does not match the QR code."
            } catch (e: IOException) {
                lastError = "Can't reach the PC. Check that this phone is on the same Wi-Fi as the PC and that " +
                    "DeskMat runs there. If it still fails, open Phones in DeskMat on the PC: it may ask to let " +
                    "phones through Windows Firewall."
            }
        }
        PairResult.Failure(lastError)
    }
}
