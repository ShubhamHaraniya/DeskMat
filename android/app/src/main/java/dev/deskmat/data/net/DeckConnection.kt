package dev.deskmat.data.net

import android.util.Base64
import android.util.Log
import dev.deskmat.data.model.Ack
import dev.deskmat.data.model.AskAct
import dev.deskmat.data.model.AskReply
import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.LiveFace
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.model.PcInfo
import dev.deskmat.data.model.CtlReply
import dev.deskmat.data.model.CtlState
import dev.deskmat.data.model.PcReply
import dev.deskmat.data.model.PluginAction
import dev.deskmat.data.store.ConfigCache
import dev.deskmat.data.store.IconCache
import dev.deskmat.data.vitals.VitalsStore
import dev.deskmat.domain.PcList
import kotlinx.coroutines.flow.collectLatest
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import java.util.concurrent.ConcurrentHashMap
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import kotlin.coroutines.resume

sealed interface ConnState {
    data object Idle : ConnState
    data class Connecting(val host: String) : ConnState
    /** No known address answers; looking for the PC on the Wi-Fi. */
    data class Searching(val name: String) : ConnState
    data class Connected(val host: String, val server: String) : ConnState
    data class Waiting(val reason: String, val retryInMs: Long) : ConnState
    /** The PC refused this phone (unpaired, or incompatible version). Needs the user. */
    data class Rejected(val reason: String) : ConnState
}

private sealed interface Outcome {
    data class Closed(val wasOpen: Boolean, val reason: String) : Outcome
    data class Rejected(val reason: String) : Outcome
}

private const val PROTOCOL_VERSION = 1
private const val TAG = "DeckConnection"

/**
 * One persistent WebSocket to the PC. Tries each known host in order (127.0.0.1 = USB tunnel
 * first), and reconnects with a short back-off (0.5 s doubling to 5 s) for as long as it runs.
 */
sealed interface SaveResult {
    data class Saved(val revision: Int) : SaveResult
    /** The PC's config changed while editing (someone edited config.json, or another phone). */
    data class Conflict(val message: String) : SaveResult
    data class Invalid(val message: String) : SaveResult
    /** The edit adds buttons that run things on the PC, so it waits for approval there. */
    data class Pending(val message: String) : SaveResult
    data object Offline : SaveResult
}

data class AutoProfile(val id: String?, val app: String?)

class DeckConnection(
    private val scope: CoroutineScope,
    private val cache: ConfigCache,
    private val icons: IconCache,
    val vitals: VitalsStore = VitalsStore(),
) {
    /** Called when the PC reports new addresses (on connect, or found by Wi-Fi discovery). */
    var onHosts: (suspend (pcKey: String, hosts: List<String>, port: Int?) -> Unit)? = null
    private val _state = MutableStateFlow<ConnState>(ConnState.Idle)
    val state: StateFlow<ConnState> = _state

    private val _config = MutableStateFlow(cache.load())
    val config: StateFlow<DeckConfig?> = _config

    private val _acks = MutableSharedFlow<Ack>(extraBufferCapacity = 32)
    val acks: SharedFlow<Ack> = _acks

    /** On/off of toggle tiles, from the PC. */
    private val _tileStates = MutableStateFlow<Map<String, Boolean>>(emptyMap())
    val tileStates: StateFlow<Map<String, Boolean>> = _tileStates

    /** The profile that fits the app in front on the PC (id null = none fits). */
    private val _autoProfile = MutableStateFlow(AutoProfile(null, null))
    val autoProfile: StateFlow<AutoProfile> = _autoProfile

    /** Actions added by plugins on the PC, for the editor. */
    private val _pluginActions = MutableStateFlow<List<PluginAction>>(emptyList())
    val pluginActions: StateFlow<List<PluginAction>> = _pluginActions

    /** What the PC shows on live tiles right now (song titles, script output, slider positions). */
    private val _live = MutableStateFlow<Map<String, LiveFace>>(emptyMap())
    val live: StateFlow<Map<String, LiveFace>> = _live

    /** What this phone may do: full | press | safe | view (set in the PC window under Phones). */
    private val _role = MutableStateFlow("full")
    val role: StateFlow<String> = _role

    /** Messages from the PC meant for people ("The PC approved your changes"). */
    private val _notices = MutableSharedFlow<String>(extraBufferCapacity = 8)
    val notices: SharedFlow<String> = _notices

    /** Shows [text] on the deck like a message from the PC (for screens that close as they report). */
    fun showNotice(text: String) {
        _notices.tryEmit(text)
    }

    /** Why the last deck from the PC could not be shown; null when it was fine. */
    private val _configError = MutableStateFlow<String?>(null)
    val configError: StateFlow<String?> = _configError

    @Volatile private var pcKey: String? = null

    @Volatile private var socket: WebSocket? = null
    private val kicks = kotlinx.coroutines.channels.Channel<Unit>(kotlinx.coroutines.channels.Channel.CONFLATED)

    /** Try to reach the PC now instead of after the back-off (Wi-Fi back, app opened again). */
    fun kick() {
        if (socket == null) kicks.trySend(Unit)
    }
    private var job: Job? = null
    private val nextId = AtomicInteger(1)
    @Volatile private var vitalsOn = false

    init {
        // Subscribe to vitals while some screen shows live tiles. Unsubscribing waits a moment so
        // swiping past a vitals page doesn't stop and restart sampling on the PC.
        scope.launch {
            vitals.wanted.collectLatest { want ->
                if (!want) delay(3_000)
                vitalsOn = want
                sendVitalsSub()
            }
        }
    }

    private fun sendVitalsSub() {
        val ws = socket ?: return
        ws.send(buildJsonObject { put("t", "vitals.sub"); put("on", vitalsOn) }.toString())
    }

    fun start(pc: PairedPc, deviceId: String) {
        job?.cancel()
        socket?.close(1000, "switching")
        socket = null
        select(pc)
        job = scope.launch { runLoop(pc, deviceId) }
    }

    /** Shows [pc]'s cached deck (also while not connected). Does nothing if it is already shown. */
    fun select(pc: PairedPc) {
        if (pc.key != pcKey) {
            // Another PC: its own cached deck, and nothing left over from the last one.
            pcKey = pc.key
            cache.select(pc.key)
            _config.value = cache.load()
            _tileStates.value = emptyMap()
            _autoProfile.value = AutoProfile(null, null)
            _pluginActions.value = emptyList()
            _live.value = emptyMap()
            _role.value = "full"
            _configError.value = null
        }
    }

    fun stop() {
        job?.cancel()
        job = null
        socket?.close(1000, "bye")
        socket = null
        _state.value = ConnState.Idle
    }

    fun clearConfig() {
        cache.clear()
        _config.value = null
    }

    /** Forgets everything about a PC that was unpaired. */
    fun forget(pcKey: String) {
        cache.forget(pcKey)
        if (pcKey == this.pcKey) {
            this.pcKey = null
            _config.value = null
        }
    }

    /** Sends a press. [data] goes along (the phone's clipboard). Returns the request id, or null when not connected. */
    fun press(tileId: String, trigger: String, data: JsonObject? = null): Int? {
        val ws = socket ?: return null
        val id = nextId.getAndIncrement()
        val msg = buildJsonObject {
            put("t", "press")
            put("id", id)
            put("tile", tileId)
            put("trigger", trigger)
            if (data != null) put("data", data)
        }
        return if (ws.send(msg.toString())) id else null
    }

    /** A slider moved to [value] (0..100). The PC applies only the newest value, so sending often is fine. */
    fun slide(tileId: String, value: Int): Boolean {
        val ws = socket ?: return false
        val msg = buildJsonObject {
            put("t", "slide")
            put("id", nextId.getAndIncrement())
            put("tile", tileId)
            put("value", value.coerceIn(0, 100))
        }
        if (!ws.send(msg.toString())) return false
        // Show the new position straight away; the PC confirms it with the next "tiles".
        _live.value = _live.value + (tileId to (_live.value[tileId] ?: LiveFace()).copy(value = value.coerceIn(0, 100)))
        return true
    }

    // ---- trackpad and keyboard (many small messages; the PC adds up moves it can't keep up with) ----
    /** Moves the pointer by [dx]/[dy] PC pixels and scrolls by [wy]/[wx] wheel units (120 = a notch, + = up / right). */
    // Trackpad moves are added up and sent at a steady pace (about 125 a second) instead of one message per
    // touch event: smoother on the PC, and the Wi-Fi isn't flooded.
    private val padLock = Any()
    private val padSum = FloatArray(4)
    private var padQueued = false
    private var padLastSent = 0L
    private val padTimer = java.util.concurrent.Executors.newSingleThreadScheduledExecutor { r ->
        Thread(r, "trackpad").apply { isDaemon = true; priority = Thread.MAX_PRIORITY }
    }

    fun pointer(dx: Float, dy: Float, wy: Float = 0f, wx: Float = 0f): Boolean {
        socket ?: return false
        synchronized(padLock) {
            padSum[0] += dx; padSum[1] += dy; padSum[2] += wy; padSum[3] += wx
            if (padQueued) return true
            padQueued = true
            val wait = (8L - (android.os.SystemClock.uptimeMillis() - padLastSent)).coerceAtLeast(0L)
            padTimer.schedule({ flushPointer() }, wait, java.util.concurrent.TimeUnit.MILLISECONDS)
        }
        return true
    }

    private fun flushPointer() {
        val (dx, dy, wy, wx) = synchronized(padLock) {
            val v = padSum.copyOf()
            padSum.fill(0f)
            padQueued = false
            padLastSent = android.os.SystemClock.uptimeMillis()
            v
        }.let { listOf(it[0], it[1], it[2], it[3]) }
        if (dx == 0f && dy == 0f && wy == 0f && wx == 0f) return
        socket?.send(buildJsonObject {
            put("t", "pointer")
            if (dx != 0f) put("dx", dx)
            if (dy != 0f) put("dy", dy)
            if (wy != 0f) put("wy", wy)
            if (wx != 0f) put("wx", wx)
        }.toString())
    }

    /** [op]: click | double | down | up; [button]: left | right | middle. */
    fun mouseButton(op: String, button: String = "left"): Boolean {
        val ws = socket ?: return false
        flushPointer()      // moves first, then the click, in order
        return ws.send(buildJsonObject { put("t", "pointer"); put("button", button); put("op", op) }.toString())
    }

    /** Types [text] on the PC ("\n" = Enter). */
    fun typeText(text: String): Boolean {
        if (text.isEmpty()) return true
        val ws = socket ?: return false
        return ws.send(buildJsonObject { put("t", "keys"); put("text", text) }.toString())
    }

    /** One key (backspace, enter, esc, arrows…) or a shortcut like ["ctrl", "c"]. */
    fun key(name: String): Boolean {
        val ws = socket ?: return false
        return ws.send(buildJsonObject { put("t", "keys"); put("key", name) }.toString())
    }

    fun combo(keys: List<String>): Boolean {
        val ws = socket ?: return false
        return ws.send(buildJsonObject {
            put("t", "keys")
            put("combo", JsonArray(keys.map { JsonPrimitive(it) }))
        }.toString())
    }

    @Volatile private var oldPcSaid = false

    /** Reads ([set] false) or changes the PC's own settings. Null when not connected or no answer. */
    suspend fun pcRequest(set: Boolean, timeoutMs: Long = 20_000, fill: JsonObjectBuilder.() -> Unit = {}): PcReply? {
        val obj = request(if (set) "pc.set" else "pc.get", timeoutMs, fill) ?: return null
        val info = (obj["info"] as? JsonObject)?.let {
            runCatching { DeckJson.decodeFromJsonElement(PcInfo.serializer(), it) }
                .onFailure { e -> Log.w(TAG, "Could not read the PC's settings", e) }.getOrNull()
        }
        return PcReply(info, (obj["error"] as? JsonPrimitive)?.contentOrNull)
    }

    /** Control Center: the PC's state ([op] null), or one change and the state after it. */
    suspend fun ctl(op: String?, fill: JsonObjectBuilder.() -> Unit = {}): CtlReply? {
        val obj = request(if (op == null) "ctl.get" else "ctl.do", 20_000) {
            if (op != null) put("op", op)
            fill()
        } ?: return null
        val state = (obj["state"] as? JsonObject)?.let {
            runCatching { DeckJson.decodeFromJsonElement(CtlState.serializer(), it) }
                .onFailure { e -> Log.w(TAG, "Could not read the PC's controls", e) }.getOrNull()
        }
        state?.np?.icon?.let { fetchMissing(sequenceOf(it)) }
        return CtlReply(state, (obj["error"] as? JsonPrimitive)?.contentOrNull, (obj["text"] as? JsonPrimitive)?.contentOrNull)
    }

    /** The assistant: a command in words ([text]), or the answer to its question ([confirm] token + [yes]). */
    suspend fun ask(text: String? = null, confirm: String? = null, yes: Boolean = false): AskReply? {
        val obj = request("ask", 90_000) {
            if (confirm != null) {
                put("confirm", confirm)
                put("yes", yes)
            } else put("text", text.orEmpty())
        } ?: return null
        val q = obj["confirm"] as? JsonObject
        val card = obj["card"] as? JsonObject
        fun str(o: JsonObject?, k: String) = (o?.get(k) as? JsonPrimitive)?.contentOrNull
        val acts = (obj["acts"] as? JsonArray).orEmpty().mapNotNull { el ->
            val a = el as? JsonObject ?: return@mapNotNull null
            AskAct(
                icon = str(a, "icon").orEmpty(),
                text = str(a, "text").orEmpty(),
                ok = (a["ok"] as? JsonPrimitive)?.booleanOrNull ?: true,
                level = (a["level"] as? JsonPrimitive)?.intOrNull,
            )
        }
        return AskReply(
            ok = (obj["ok"] as? JsonPrimitive)?.booleanOrNull ?: false,
            say = str(obj, "say").orEmpty(),
            confirmToken = str(q, "token"),
            confirmText = str(q, "text"),
            byAi = str(obj, "by") == "ai",
            acts = acts,
            cardTitle = str(card, "title"),
            cardBody = str(card, "body"),
        )
    }

    /** Tells the PC to forget this phone, then disconnects. Works only while connected; returns whether it was sent. */
    suspend fun unpair(): Boolean {
        val ws = socket ?: return false
        val sent = ws.send(buildJsonObject { put("t", "unpair") }.toString())
        if (sent) withTimeoutOrNull(2_000) { while (socket === ws) delay(50) }
        return sent
    }

    /** Reports a problem the phone had with something the PC sent; it shows up in the PC's log. */
    private fun reportError(what: String, error: String) {
        socket?.send(buildJsonObject {
            put("t", "client.error")
            put("what", what)
            put("error", error.take(300))
        }.toString())
    }

    // ---- request / response (editor saves, icon uploads) --------------------------------------
    private val waiting = ConcurrentHashMap<Int, CompletableDeferred<JsonObject>>()

    private suspend fun request(type: String, timeoutMs: Long = 15_000, fill: JsonObjectBuilder.() -> Unit): JsonObject? {
        val ws = socket ?: return null
        val id = nextId.getAndIncrement()
        val reply = CompletableDeferred<JsonObject>()
        waiting[id] = reply
        val msg = buildJsonObject {
            put("t", type)
            put("id", id)
            fill()
        }
        return try {
            if (!ws.send(msg.toString())) null else withTimeoutOrNull(timeoutMs) { reply.await() }
        } finally {
            waiting.remove(id)
        }
    }

    /** Sends an edited config to the PC. [base] is the revision the edit started from. */
    suspend fun putConfig(config: DeckConfig, base: Int, force: Boolean): SaveResult {
        val element = DeckJson.encodeToJsonElement(DeckConfig.serializer(), config)
        val reply = request("config.put") {
            put("base", base)
            put("force", force)
            put("config", element)
        } ?: return SaveResult.Offline
        val error = reply["error"]?.jsonPrimitive?.contentOrNull ?: "Save failed"
        return when {
            reply["ok"]?.jsonPrimitive?.booleanOrNull == true ->
                SaveResult.Saved(reply["revision"]?.jsonPrimitive?.intOrNull ?: 0)
            reply["code"]?.jsonPrimitive?.contentOrNull == "conflict" -> SaveResult.Conflict(error)
            reply["code"]?.jsonPrimitive?.contentOrNull == "pending" -> SaveResult.Pending(error)
            else -> SaveResult.Invalid(error)
        }
    }

    /** Uploads an image; returns the "img:..." icon reference, or throws with a readable message. */
    suspend fun uploadIcon(bytes: ByteArray): String {
        val b64 = Base64.encodeToString(bytes, Base64.NO_WRAP)
        val reply = request("icon.put", timeoutMs = 30_000) { put("data", b64) }
            ?: throw IllegalStateException("Not connected to the PC")
        if (reply["ok"]?.jsonPrimitive?.booleanOrNull != true) {
            throw IllegalStateException(reply["error"]?.jsonPrimitive?.contentOrNull ?: "Upload failed")
        }
        val icon = reply["icon"]?.jsonPrimitive?.contentOrNull ?: throw IllegalStateException("No icon name")
        // The PC re-encodes the image; fetch its version so the phone shows exactly what is stored.
        IconCache.imageName(icon)?.let { fetchIcon(it) }
        return icon
    }

    private suspend fun fetchIcon(name: String) {
        val reply = request("icon.get") { put("name", name) } ?: return
        if (reply["ok"]?.jsonPrimitive?.booleanOrNull != true) return
        val data = reply["data"]?.jsonPrimitive?.contentOrNull ?: return
        runCatching { Base64.decode(data, Base64.DEFAULT) }.onSuccess { icons.save(name, it) }
    }

    private fun fetchMissingIcons(cfg: DeckConfig) {
        fetchMissing(
            cfg.profiles.asSequence()
                .flatMap { it.pages.asSequence() }
                .flatMap { it.tiles.asSequence() }
                .flatMap { sequenceOf(it.icon, it.onIcon) },
        )
    }

    private val fetching = ConcurrentHashMap.newKeySet<String>()

    private fun fetchMissing(iconRefs: Sequence<String>) {
        val missing = iconRefs.mapNotNull { IconCache.imageName(it) }.filterNot(icons::has).toSet()
        val todo = missing.filter { fetching.add(it) }
        if (todo.isEmpty()) return
        scope.launch {
            try {
                todo.forEach { fetchIcon(it) }
            } finally {
                fetching.removeAll(todo.toSet())
            }
        }
    }

    private suspend fun runLoop(pc: PairedPc, deviceId: String) {
        val client = PinnedTls.client(pc.fingerprint).newBuilder()
            .readTimeout(0, TimeUnit.MILLISECONDS)   // long-lived socket; liveness via pings
            .pingInterval(5, TimeUnit.SECONDS)     // a PC that went to sleep is noticed within seconds
            .build()
        var backoff = 500L
        var target = pc
        var failedRounds = 0
        try {
            while (currentCoroutineContext().isActive) {
                var lastReason = "PC not reachable"
                var reached = false
                for (host in target.hosts) {
                    _state.value = ConnState.Connecting(host)
                    when (val outcome = connectOnce(client, target, host, deviceId) { hosts -> target = PcList.withHosts(target, hosts) }) {
                        is Outcome.Rejected -> {
                            _state.value = ConnState.Rejected(outcome.reason)
                            return
                        }
                        is Outcome.Closed -> {
                            lastReason = outcome.reason
                            if (outcome.wasOpen) {
                                backoff = 500L
                                reached = true
                                break
                            }
                        }
                    }
                }
                if (reached) {
                    failedRounds = 0
                } else if (failedRounds++ % 3 == 0) {
                    // None of the known addresses answers: the PC may have a new one on the Wi-Fi.
                    _state.value = ConnState.Searching(target.name)
                    val found = Discovery.find(target.fingerprint)
                    if (found != null) {
                        val moved = PcList.withHosts(target, found.hosts, found.port)
                        if (moved.hosts != target.hosts || moved.port != target.port) {
                            Log.i(TAG, "Found ${target.name} at ${found.hosts}")
                            target = moved
                            onHosts?.invoke(target.key, found.hosts, found.port)
                            backoff = 500L
                            continue
                        }
                    }
                }
                _state.value = ConnState.Waiting(lastReason, backoff)
                // Waits, unless the Wi-Fi comes back or the app is opened again: then it tries at once,
                // and looks for the PC on the Wi-Fi first (it may have a new address there).
                val kicked = withTimeoutOrNull(backoff) { kicks.receive() } != null
                if (kicked) {
                    backoff = 500L
                    failedRounds = 0
                } else backoff = (backoff * 2).coerceAtMost(5_000L)
            }
        } finally {
            client.dispatcher.executorService.shutdown()
            client.connectionPool.evictAll()
        }
    }

    private suspend fun connectOnce(
        client: OkHttpClient,
        pc: PairedPc,
        host: String,
        deviceId: String,
        newHosts: (List<String>) -> Unit,
    ): Outcome = suspendCancellableCoroutine { cont ->
        val opened = AtomicBoolean(false)
        val done = AtomicBoolean(false)
        val rejected = AtomicBoolean(false)

        fun finish(ws: WebSocket, outcome: Outcome) {
            if (socket === ws) socket = null
            vitals.clearLive()
            if (done.compareAndSet(false, true)) cont.resume(outcome)
        }

        val listener = object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                opened.set(true)
                val hello = buildJsonObject {
                    put("t", "hello")
                    put("v", PROTOCOL_VERSION)
                    put("device", deviceId)
                    put("token", pc.token)
                    put("have", _config.value?.revision ?: 0)
                }
                webSocket.send(hello.toString())
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val obj = runCatching { DeckJson.parseToJsonElement(text).jsonObject }.getOrNull() ?: return
                when (obj["t"]?.jsonPrimitive?.content) {
                    "welcome" -> {
                        socket = webSocket
                        val server = obj["server"]?.jsonPrimitive?.content ?: pc.name
                        _state.value = ConnState.Connected(host, server)
                        if (vitalsOn) sendVitalsSub()
                        (obj["role"] as? JsonPrimitive)?.contentOrNull?.let { _role.value = it }
                        // The PC's addresses today: a new DHCP address or Wi-Fi switched on later needs no new pairing.
                        (obj["hosts"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.content }
                            ?.takeIf { it.isNotEmpty() }
                            ?.let { hosts ->
                                if (PcList.withHosts(pc, hosts).hosts != pc.hosts) {
                                    newHosts(hosts)
                                    scope.launch { onHosts?.invoke(pc.key, hosts, null) }
                                }
                            }
                        webSocket.send(buildJsonObject { put("t", "actions.get") }.toString())
                        // Config unchanged since last time: still fetch images the cache lacks.
                        if (obj["configSame"]?.jsonPrimitive?.booleanOrNull == true) {
                            _config.value?.let(::fetchMissingIcons)
                        }
                    }
                    "config" -> onConfig(obj)
                    "state" -> (obj["tiles"] as? JsonObject)?.let { tiles ->
                        _tileStates.value = tiles.mapNotNull { (k, v) ->
                            (v as? JsonPrimitive)?.booleanOrNull?.let { k to it }
                        }.toMap()
                    }
                    "profile" -> _autoProfile.value = AutoProfile(
                        id = (obj["id"] as? JsonPrimitive)?.contentOrNull,
                        app = (obj["app"] as? JsonPrimitive)?.contentOrNull,
                    )
                    "actions" -> (obj["plugins"] as? JsonArray)?.let { list ->
                        // One at a time: an action this app version can't read is left out, not all of them.
                        _pluginActions.value = list.mapNotNull {
                            runCatching { DeckJson.decodeFromJsonElement(PluginAction.serializer(), it) }.getOrNull()
                        }
                    }
                    "tiles" -> (obj["tiles"] as? JsonObject)?.let { tiles ->
                        val faces = tiles.mapNotNull { (k, v) -> (v as? JsonObject)?.let { k to LiveFace.of(it) } }.toMap()
                        _live.value = faces
                        fetchMissing(faces.values.asSequence().mapNotNull { it.icon })
                    }
                    "notice" -> (obj["text"] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
                        ?.let { _notices.tryEmit(it.take(300)) }
                    "vitals" -> (obj["m"] as? JsonObject)?.let(vitals::onSample)
                    "vitals.meta" -> (obj["metrics"] as? JsonArray)?.let(vitals::onMeta)
                    "ack" -> runCatching { DeckJson.decodeFromJsonElement(Ack.serializer(), obj) }
                        .onSuccess { _acks.tryEmit(it) }
                    "config.result", "icon.saved", "icon", "pc", "ctl", "ask" -> {
                        val id = obj["id"]?.jsonPrimitive?.intOrNull ?: return
                        waiting[id]?.complete(obj)
                    }
                    "error" -> {
                        val code = obj["code"]?.jsonPrimitive?.content
                        val what = (obj["type"] as? JsonPrimitive)?.contentOrNull
                        if (code == "unknown_type" && (what == "pointer" || what == "keys") && !oldPcSaid) {
                            oldPcSaid = true
                            _notices.tryEmit("The DeskMat app on the PC is older than this phone's. Update it on the PC to use the trackpad.")
                        }
                        if (code == "unauthorized" || code == "protocol_version") rejected.set(true)
                        Log.w(TAG, "PC error: $text")
                    }
                }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(code, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                // 4000 = the PC didn't get a proper hello in time (weak Wi-Fi): simply try again.
                val outcome = when (code) {
                    4001, 4003 -> Outcome.Rejected("This phone is no longer paired with the PC. Pair it again.")
                    4002 -> Outcome.Rejected("The phone app and the PC app use different protocol versions. Update both.")
                    else -> if (rejected.get()) Outcome.Rejected("The PC refused this phone. Pair it again.")
                    else Outcome.Closed(opened.get(), "Connection closed ($code)")
                }
                finish(webSocket, outcome)
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                finish(webSocket, Outcome.Closed(opened.get(), t.message ?: "connection failed"))
            }
        }

        val request = Request.Builder().url("wss://$host:${pc.port}/ws").build()
        val ws = client.newWebSocket(request, listener)
        cont.invokeOnCancellation { ws.cancel() }
    }

    private fun onConfig(obj: JsonObject) {
        val element = obj["config"] ?: return
        try {
            val revision = obj["revision"]?.jsonPrimitive?.intOrNull ?: 0
            val cfg = DeckJson.decodeFromJsonElement(DeckConfig.serializer(), element).copy(revision = revision)
            _config.value = cfg
            _configError.value = null
            cache.save(cfg)
            fetchMissingIcons(cfg)
        } catch (e: Exception) {
            // Keep showing the last deck, but say so, and tell the PC (it logs it) instead of failing quietly.
            Log.e(TAG, "Could not read config from PC", e)
            val why = (e.message ?: e.javaClass.simpleName).lineSequence().first().take(200)
            _configError.value = "Couldn't read the deck from the PC: $why"
            reportError("config", why)
        }
    }
}
