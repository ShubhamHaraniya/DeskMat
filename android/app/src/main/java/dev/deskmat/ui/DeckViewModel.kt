package dev.deskmat.ui

import android.app.Application
import android.os.Build
import android.os.SystemClock
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import dev.deskmat.DeskMatApp
import dev.deskmat.data.device.PhoneBits
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.LiveFace
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.model.PairingQr
import dev.deskmat.data.model.Tile
import dev.deskmat.data.net.PairResult
import dev.deskmat.data.net.prettyFingerprint
import dev.deskmat.data.store.PinCheck
import dev.deskmat.data.store.ShortcutTile
import dev.deskmat.domain.ChargeReminder
import dev.deskmat.domain.DeckNav
import dev.deskmat.domain.PhoneAction
import dev.deskmat.domain.PhoneTileState
import dev.deskmat.domain.PhoneTiles
import kotlinx.coroutines.Job
import kotlinx.coroutines.isActive
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.distinctUntilChangedBy
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.util.concurrent.ConcurrentHashMap

sealed interface PairedLoad {
    data object Loading : PairedLoad
    data class Ready(val pc: PairedPc?) : PairedLoad
}

data class PairingUi(val busy: Boolean = false, val error: String? = null)

data class UiPrefs(
    val haptics: Boolean = true,
    val keepScreenOn: Boolean = true,
    val immersive: Boolean = true,
    val idleMinutes: Int = 0,
    val idleMode: String = "lock",
    val chargeReminder: Boolean = true,
)

class DeckViewModel(app: Application) : AndroidViewModel(app) {
    private val c = (app as DeskMatApp).container

    val paired: StateFlow<PairedLoad> = c.settings.pairedPc
        .map<PairedPc?, PairedLoad> { PairedLoad.Ready(it) }
        .stateIn(viewModelScope, SharingStarted.Eagerly, PairedLoad.Loading)

    /** Every PC this phone is paired with, for the switcher. */
    val pcs: StateFlow<List<PairedPc>> = c.settings.pairedPcs
        .stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    val connState = c.connection.state
    val config = c.connection.config
    val live: StateFlow<Map<String, LiveFace>> = c.connection.live
    val role: StateFlow<String> = c.connection.role
    val configError: StateFlow<String?> = c.connection.configError

    /** Timers, stopwatches and counters (run on this phone). */
    private val _phoneTiles = MutableStateFlow<Map<String, PhoneTileState>>(emptyMap())
    val phoneTiles: StateFlow<Map<String, PhoneTileState>> = _phoneTiles
    private val timerJobs = HashMap<String, Job>()

    /** True while pairing another PC from the settings (the deck stays paired meanwhile). */
    private val _addingPc = MutableStateFlow(false)
    val addingPc: StateFlow<Boolean> = _addingPc

    val prefs: StateFlow<UiPrefs> = combine(c.connection.config, c.settings.localPrefs) { cfg, local ->
        UiPrefs(
            haptics = local.haptics ?: cfg?.deck?.haptics ?: true,
            keepScreenOn = local.keepScreenOn ?: cfg?.deck?.keepScreenOn ?: true,
            immersive = local.immersive,
            idleMinutes = local.idleMinutes,
            idleMode = local.idleMode,
            chargeReminder = local.chargeReminder,
        )
    }.stateIn(viewModelScope, SharingStarted.Eagerly, UiPrefs())

    private val _pairingUi = MutableStateFlow(PairingUi())
    val pairingUi: StateFlow<PairingUi> = _pairingUi

    /** Tiles whose last press failed; drawn with a red outline for a moment. */
    private val _errorTiles = MutableStateFlow<Set<String>>(emptySet())
    val errorTiles: StateFlow<Set<String>> = _errorTiles

    private val _messages = Channel<String>(Channel.BUFFERED)
    val messages: Flow<String> = _messages.receiveAsFlow()

    // M4 state. Declared before init: init starts collectors that use it straight away.
    val tileStates = c.connection.tileStates
    val autoProfile = c.connection.autoProfile

    /** The profile picked by hand (null = the config's default). */
    private var manualProfile: String? = null

    /** The profile on screen: follows the PC's foreground app, else the hand-picked one. */
    private val _shownProfileId = MutableStateFlow<String?>(null)
    val shownProfileId: StateFlow<String?> = _shownProfileId

    /** True while the trackpad screen is open. */
    private val _trackpad = MutableStateFlow(false)
    val trackpad: StateFlow<Boolean> = _trackpad

    /** True when the trackpad should open with the keyboard up. */
    var trackpadKeyboard = false
        private set

    fun openTrackpad(keyboard: Boolean = false) {
        if (role.value == "view" || role.value == "safe") {
            _messages.trySend("This phone may not use the trackpad (see Phones in the DeskMat window on the PC)")
            return
        }
        trackpadKeyboard = keyboard
        _trackpad.value = true
    }

    /** A Settings button was pressed: the deck screen opens the Settings app. */
    private val _settingsRequests = Channel<Unit>(Channel.CONFLATED)
    val settingsRequests: Flow<Unit> = _settingsRequests.receiveAsFlow()

    // ---- the assistant (Search's "Ask DeskMat") ----------------------------------------------------
    private val _ask = MutableStateFlow<dev.deskmat.ui.deck.AskUi?>(null)
    val ask: StateFlow<dev.deskmat.ui.deck.AskUi?> = _ask.asStateFlow()

    fun ask(text: String) {
        if (text.isBlank() || _ask.value?.busy == true) return
        _ask.value = dev.deskmat.ui.deck.AskUi(text, busy = true)
        viewModelScope.launch {
            val r = c.connection.ask(text = text)
            _ask.value = dev.deskmat.ui.deck.AskUi(text, busy = false,
                reply = r ?: dev.deskmat.data.model.AskReply(false, "No answer from the PC.", null, null, false))
        }
    }

    /** Yes or no to the assistant's question (it asks before anything that can't be undone). */
    fun answerAsk(yes: Boolean) {
        val now = _ask.value ?: return
        val token = now.reply?.confirmToken ?: return
        _ask.value = now.copy(busy = true)
        viewModelScope.launch {
            val r = c.connection.ask(confirm = token, yes = yes)
            _ask.value = now.copy(busy = false,
                reply = r ?: dev.deskmat.data.model.AskReply(false, "No answer from the PC.", null, null, false))
        }
    }

    fun clearAsk() {
        if (_ask.value?.busy != true) _ask.value = null
    }

    fun closeTrackpad() {
        _trackpad.value = false
    }

    /** The connection, for the trackpad screen (it sends many small messages). */
    val input get() = c.connection

    /** The folder page open on top of the deck, if any. */
    private val _openFolder = MutableStateFlow<String?>(null)
    val openFolder: StateFlow<String?> = _openFolder

    private val foreground = MutableStateFlow(false)
    private val pending = ConcurrentHashMap<Int, String>()

    init {
        // Connect only while paired AND the app is on screen (saves phone battery and PC CPU).
        viewModelScope.launch {
            // The deck of the chosen PC shows straight away, even before it connects.
            c.settings.pairedPc.collect { pc -> if (pc != null) c.connection.select(pc) }
        }
        viewModelScope.launch {
            // New addresses (saved after each connect) must not restart the connection; another PC or a new token does.
            combine(c.settings.pairedPc, foreground) { pc, fg -> if (fg) pc else null }
                .distinctUntilChangedBy { it?.key to it?.token }
                .collect { pc ->
                    if (pc != null) c.connection.start(pc, c.settings.deviceId()) else c.connection.stop()
                }
        }
        viewModelScope.launch {
            c.connection.notices.collect { _messages.send(it) }
        }
        viewModelScope.launch {
            // Only a change of the PC's app moves the deck; picking by hand in between sticks
            // until the next change.
            c.connection.autoProfile.map { it.id }.distinctUntilChanged().collect { autoId ->
                showProfile(DeckNav.afterAutoChange(autoId, manualProfile, config.value))
            }
        }
        viewModelScope.launch {
            // A folder that disappears from the config (edited on the PC) closes.
            config.collect { cfg ->
                val folder = _openFolder.value ?: return@collect
                if (DeckNav.profile(cfg, _shownProfileId.value)?.pages?.none { it.id == folder } != false) {
                    _openFolder.value = null
                }
            }
        }
        viewModelScope.launch {
            c.connection.acks.collect { ack ->
                val tileId = ack.id?.let { pending.remove(it) } ?: return@collect
                val clip = ack.clipboard
                if (!ack.ok) {
                    flashError(tileId)
                    _messages.send(ack.error ?: "Action failed")
                } else if (clip != null) {
                    PhoneBits.setClipboard(getApplication<Application>(), clip)
                    _messages.send("Copied the PC's clipboard to this phone (${clip.length} characters)")
                } else {
                    ack.message?.let { _messages.send(it) }
                }
            }
        }
    }

    fun say(message: String) {
        _messages.trySend(message)
    }

    fun setForeground(fg: Boolean) {
        foreground.value = fg
        if (fg) c.connection.kick()     // opened again: reconnect now if the link dropped meanwhile
    }

    // ---- profiles, folders, toggles (M4) ----------------------------------------------------------
    private fun showProfile(id: String?) {
        if (id != _shownProfileId.value) {
            _shownProfileId.value = id
            _openFolder.value = null
        }
    }

    fun pickProfile(id: String) {
        manualProfile = id
        showProfile(id)
    }

    fun closeFolder() {
        _openFolder.value = null
    }

    /**
     * A tile gesture. Folder / back / profile actions and timers, stopwatches and counters happen
     * here on the phone; everything else goes to the PC.
     */
    /** Buttons pressed lately on this phone, newest first (the App Library's "Recently Used"). */
    private val _recent = MutableStateFlow<List<String>>(emptyList())
    val recent: StateFlow<List<String>> = _recent

    fun trigger(tile: Tile, trigger: String) {
        if (tile.action != null) _recent.value = (listOf(tile.id) + _recent.value.filterNot { it == tile.id }).take(12)
        if (trigger == "hold" && tile.holdAction == null && DeckNav.isPhoneTile(tile)) {
            resetPhoneTile(tile.id)
            return
        }
        val action = DeckNav.actionFor(tile, trigger)
        if (PhoneTiles.typeOf(action) != null && action != null) {
            tapPhoneTile(tile.id, action)
            return
        }
        when (val local = DeckNav.phoneAction(action)) {
            is PhoneAction.OpenFolder -> {
                val profile = DeckNav.profile(config.value, _shownProfileId.value)
                if (profile?.pages?.any { it.id == local.pageId } == true) _openFolder.value = local.pageId
                else {
                    flashError(tile.id)
                    _messages.trySend("That folder page no longer exists")
                }
            }
            PhoneAction.Back -> _openFolder.value = null
            PhoneAction.Trackpad -> openTrackpad()
            PhoneAction.Keyboard -> openTrackpad(keyboard = true)
            PhoneAction.Settings -> _settingsRequests.trySend(Unit)
            is PhoneAction.SwitchProfile -> {
                if (config.value?.profiles?.any { it.id == local.profileId } == true) pickProfile(local.profileId)
                else {
                    flashError(tile.id)
                    _messages.trySend("That profile no longer exists")
                }
            }
            null -> press(tile, trigger)
        }
    }

    // ---- timers, stopwatches, counters -------------------------------------------------------------
    private fun tapPhoneTile(tileId: String, action: JsonObject) {
        val now = SystemClock.elapsedRealtime()
        val next = PhoneTiles.tap(_phoneTiles.value[tileId] ?: PhoneTileState(), action, now)
        _phoneTiles.update { it + (tileId to next) }
        timerJobs.remove(tileId)?.cancel()
        if (PhoneTiles.typeOf(action) == "timer" && next.running) {
            timerJobs[tileId] = viewModelScope.launch {
                delay(PhoneTiles.timerLeft(next, action, now))
                if (!isActive) return@launch
                _phoneTiles.update { m -> m + (tileId to PhoneTiles.pause(next, SystemClock.elapsedRealtime())) }
                timerJobs.remove(tileId)
                if (PhoneTiles.vibrates(action)) PhoneBits.vibrate(getApplication<Application>())
                _messages.send("Time is up")
            }
        }
    }

    private fun resetPhoneTile(tileId: String) {
        timerJobs.remove(tileId)?.cancel()
        _phoneTiles.update { it - tileId }
    }

    // ---- deck -------------------------------------------------------------------------------
    fun press(tile: Tile, trigger: String) {
        // "Send this phone's clipboard to the PC": the text goes along with the press.
        val action = DeckNav.actionFor(tile, trigger)
        var data: JsonObject? = null
        if (action != null && action.str("type") == "clipboard" && action.str("op") == "from_phone") {
            val text = PhoneBits.clipboardText(getApplication<Application>())
            if (text == null) {
                flashError(tile.id)
                _messages.trySend("This phone's clipboard has no text")
                return
            }
            data = buildJsonObject { put("clipboard", text.take(100_000)) }
        }
        val id = c.connection.press(tile.id, trigger, data)
        if (id == null) {
            flashError(tile.id)
            _messages.trySend("Not connected to the PC")
            return
        }
        pending[id] = tile.id
        if (pending.size > 100) pending.keys.sorted().take(50).forEach { pending.remove(it) }
    }

    /** A slider tile moved (0..100). */
    fun slide(tile: Tile, value: Int) {
        if (!c.connection.slide(tile.id, value)) _messages.trySend("Not connected to the PC")
    }

    private fun JsonObject.str(key: String) = (this[key] as? JsonPrimitive)?.contentOrNull

    private fun flashError(tileId: String) {
        _errorTiles.update { it + tileId }
        viewModelScope.launch {
            delay(1200)
            _errorTiles.update { it - tileId }
        }
    }

    // ---- pairing ----------------------------------------------------------------------------
    fun onQrScanned(text: String) {
        val qr = runCatching { DeckJson.decodeFromString(PairingQr.serializer(), text) }.getOrNull()
        if (qr == null || qr.app != "deskmat") {
            _pairingUi.value = PairingUi(error = "That QR code is not a DeskMat pairing code.")
            return
        }
        if (qr.v != 1) {
            _pairingUi.value = PairingUi(error = "The PC app uses protocol v${qr.v}; this phone app needs v1. Update both.")
            return
        }
        pair(qr.hosts, qr.port, qr.code, qr.fp)
    }

    fun pairManually(host: String, port: String, code: String) {
        val p = port.trim().toIntOrNull()
        when {
            host.isBlank() -> _pairingUi.value = PairingUi(error = "Enter the PC address shown under the QR code on the PC.")
            p == null || p !in 1..65535 -> _pairingUi.value = PairingUi(error = "Port must be a number like 8765.")
            code.trim().length != 6 -> _pairingUi.value = PairingUi(error = "The code has 6 digits.")
            else -> pair(listOf(host.trim()), p, code.trim(), null)
        }
    }

    private fun pair(hosts: List<String>, port: Int, code: String, fp: String?) {
        if (_pairingUi.value.busy) return
        _pairingUi.value = PairingUi(busy = true)
        viewModelScope.launch {
            val deviceName = "${Build.MANUFACTURER.replaceFirstChar { it.uppercase() }} ${Build.MODEL}"
            when (val r = c.pairing.pair(hosts, port, code, fp, c.settings.deviceId(), deviceName)) {
                is PairResult.Success -> {
                    c.connection.forget(r.pc.key)   // a fresh deck from this PC
                    c.settings.savePairedPc(r.pc)
                    _pairingUi.value = PairingUi()
                    _addingPc.value = false
                    if (fp == null) {
                        _messages.send("Paired with ${r.pc.name}. Check that the fingerprint " +
                            "${prettyFingerprint(r.pc.fingerprint)} matches the PC's pairing page.")
                    } else {
                        _messages.send("Paired with ${r.pc.name}")
                    }
                }
                is PairResult.Failure -> _pairingUi.value = PairingUi(error = r.message)
            }
        }
    }

    /**
     * Unpairs the PC on screen. When connected, the PC is told to forget this phone too (its token stops
     * working); otherwise remove the phone in the PC window under Phones. The deck moves to another
     * paired PC, if any.
     */
    fun unpair() {
        viewModelScope.launch {
            val pc = c.settings.currentPc() ?: return@launch
            val told = c.connection.unpair()
            c.connection.stop()
            c.connection.forget(pc.key)
            c.settings.removePc(pc.key)
            if (!told) _messages.send("Unpaired here. Also remove this phone on ${pc.name} (Phones in the DeskMat window).")
        }
    }

    /** After the PC refused this phone: forget it here and pair again. */
    fun pairAgain() {
        viewModelScope.launch {
            val pc = c.settings.currentPc() ?: return@launch
            c.connection.stop()
            c.connection.forget(pc.key)
            c.settings.removePc(pc.key)
        }
    }

    fun switchPc(key: String) {
        viewModelScope.launch { c.settings.selectPc(key) }
    }

    fun startAddingPc() {
        _pairingUi.value = PairingUi()
        _addingPc.value = true
    }

    fun cancelAddingPc() {
        _addingPc.value = false
    }

    // ---- local settings -----------------------------------------------------------------------
    fun setHaptics(on: Boolean) {
        viewModelScope.launch { c.settings.setHaptics(on) }
    }

    fun setKeepScreenOn(on: Boolean) {
        viewModelScope.launch { c.settings.setKeepScreenOn(on) }
    }

    fun setImmersive(on: Boolean) {
        viewModelScope.launch { c.settings.setImmersive(on) }
    }

    fun setIdle(minutes: Int, mode: String) {
        viewModelScope.launch { c.settings.setIdle(minutes, mode) }
    }

    fun setChargeReminder(on: Boolean) {
        viewModelScope.launch { c.settings.setChargeReminder(on) }
    }

    /** The deck tile the Quick Settings button presses. */
    val quickTile: StateFlow<ShortcutTile?> = c.settings.quickTile
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    fun setQuickTile(tile: Tile?) {
        viewModelScope.launch {
            val pc = c.settings.currentPc()
            c.settings.setQuickTile(if (tile == null || pc == null) null else ShortcutTile(pc.key, tile.id, tile.label.ifEmpty { tile.id }))
            _messages.send(if (tile == null) "Quick Settings button cleared" else "Quick Settings button set. Add it from the quick settings panel's edit list.")
        }
    }

    // ---- battery ----------------------------------------------------------------------------------
    private var chargeSaid: String? = null

    /** Called about once a minute while the deck is on screen. */
    fun checkBattery() {
        if (!prefs.value.chargeReminder) return
        val b = PhoneBits.battery(getApplication<Application>()) ?: return
        val r = ChargeReminder.check(b.percent, b.charging, chargeSaid)
        chargeSaid = r.said
        r.message?.let { _messages.trySend(it) }
    }

    // ---- editing PIN ------------------------------------------------------------------------------
    val hasEditPin: StateFlow<Boolean> = c.settings.hasEditPin
        .stateIn(viewModelScope, SharingStarted.Eagerly, false)

    fun setEditPin(pin: String?) {
        viewModelScope.launch {
            c.settings.setEditPin(pin)
            _messages.send(if (pin.isNullOrEmpty()) "Editing PIN removed" else "Editing PIN set")
        }
    }

    suspend fun checkEditPin(pin: String): PinCheck = c.settings.checkEditPin(pin)

    // ---- deck changes made in Settings (saved to the PC straight away) -----------------------------
    private val _savingDeck = MutableStateFlow(false)
    val savingDeck: StateFlow<Boolean> = _savingDeck

    /**
     * Changes the deck and saves it on the PC at once, like a phone's settings. [change] gets the
     * deck as the PC has it now and returns the new one (or null to change nothing). [done] is said
     * when it is saved.
     */
    fun saveDeck(done: String? = null, change: (dev.deskmat.data.model.DeckConfig) -> dev.deskmat.data.model.DeckConfig?) {
        val cfg = config.value ?: run { _messages.trySend("Not connected to the PC yet"); return }
        if (role.value != "full") {
            _messages.trySend("This phone may not change the deck (see Phones on the PC)")
            return
        }
        val next = change(cfg) ?: return
        if (next == cfg) return
        viewModelScope.launch {
            _savingDeck.value = true
            try {
                val draft = next.copy(profiles = next.profiles.map { p -> p.copy(pages = p.pages.map(DeckNav::prunePortrait)) })
                when (val r = c.connection.putConfig(draft, cfg.revision, false)) {
                    is dev.deskmat.data.net.SaveResult.Saved -> done?.let { _messages.send(it) }
                    is dev.deskmat.data.net.SaveResult.Pending -> _messages.send(r.message)
                    is dev.deskmat.data.net.SaveResult.Conflict -> _messages.send("The deck changed on the PC just now. Try again.")
                    is dev.deskmat.data.net.SaveResult.Invalid -> _messages.send("The PC refused it: ${r.message}")
                    dev.deskmat.data.net.SaveResult.Offline -> _messages.send("Not connected to the PC. Nothing was changed.")
                }
            } finally {
                _savingDeck.value = false
            }
        }
    }

    /** The pages of profile [profileId], changed by [f] and saved. */
    fun savePages(profileId: String, done: String? = null, f: (List<dev.deskmat.data.model.Page>) -> List<dev.deskmat.data.model.Page>?) =
        saveDeck(done) { cfg ->
            val i = cfg.profiles.indexOfFirst { it.id == profileId }
            if (i < 0) return@saveDeck null
            val pages = f(cfg.profiles[i].pages) ?: return@saveDeck null
            cfg.copy(profiles = cfg.profiles.toMutableList().also { it[i] = it[i].copy(pages = pages) })
        }

    fun saveLook(f: (dev.deskmat.data.model.DeckSettings) -> dev.deskmat.data.model.DeckSettings) =
        saveDeck { it.copy(deck = f(it.deck)) }

    // ---- the PC's own settings ---------------------------------------------------------------------
    private val _pcInfo = MutableStateFlow<dev.deskmat.data.model.PcInfo?>(null)
    val pcInfo: StateFlow<dev.deskmat.data.model.PcInfo?> = _pcInfo
    private val _pcBusy = MutableStateFlow<String?>(null)
    /** The pc.set op that is waiting for the PC, if any. */
    val pcBusy: StateFlow<String?> = _pcBusy

    fun refreshPc() {
        viewModelScope.launch {
            val r = c.connection.pcRequest(false)
            if (r != null) {
                r.info?.let { _pcInfo.value = it }
                r.error?.let { _messages.send(it) }
            }
        }
    }

    /** One change to the PC's settings: [op] with its fields. Windows prompts (firewall) can take a while. */
    fun pcSet(op: String, done: String? = null, fill: kotlinx.serialization.json.JsonObjectBuilder.() -> Unit) {
        if (_pcBusy.value != null) return
        viewModelScope.launch {
            _pcBusy.value = op
            try {
                val r = c.connection.pcRequest(true, if (op == "firewall") 150_000 else 20_000) { put("op", op); fill() }
                when {
                    r == null -> _messages.send("No answer from the PC. Check the connection and try again.")
                    r.error != null -> _messages.send(r.error)
                    done != null -> _messages.send(done)
                }
                r?.info?.let { _pcInfo.value = it }
            } finally {
                _pcBusy.value = null
            }
        }
    }

    fun pcSetting(key: String, on: Boolean, done: String? = null) = pcSet("settings", done) {
        put("values", buildJsonObject { put(key, on) })
    }

    // ---- Control Center ------------------------------------------------------------------------------
    private val _ctl = MutableStateFlow<dev.deskmat.data.model.CtlState?>(null)
    val ctl: StateFlow<dev.deskmat.data.model.CtlState?> = _ctl
    private var ctlJob: Job? = null

    /** Asks the PC for its sound, screen and music state every 1.5 s while Control Center is open. */
    fun watchControls(on: Boolean) {
        ctlJob?.cancel()
        if (!on) return
        ctlJob = viewModelScope.launch {
            while (isActive) {
                c.connection.ctl(null)?.state?.let { _ctl.value = it }
                delay(1_500)
            }
        }
    }

    /** One change from Control Center. [optimistic] shows the new state at once. */
    fun control(op: String, done: String? = null, optimistic: ((dev.deskmat.data.model.CtlState) -> dev.deskmat.data.model.CtlState)? = null,
                fill: kotlinx.serialization.json.JsonObjectBuilder.() -> Unit = {}) {
        optimistic?.let { f -> _ctl.value?.let { _ctl.value = f(it) } }
        viewModelScope.launch {
            val r = c.connection.ctl(op, fill)
            when {
                r == null -> _messages.send("No answer from the PC")
                r.error != null -> _messages.send(r.error)
                r.text != null -> {
                    PhoneBits.setClipboard(getApplication<Application>(), r.text)
                    _messages.send("Copied the PC's clipboard to this phone (${r.text.length} characters)")
                }
                done != null -> _messages.send(done)
            }
            r?.state?.let { _ctl.value = it }
        }
    }

    /** A slider moved: only the newest value is sent, at most every 120 ms. */
    private var slideJob: Job? = null
    fun controlLevel(op: String, value: Int) {
        _ctl.value?.let { _ctl.value = if (op == "volume") it.copy(volume = value, muted = false) else it.copy(brightness = value) }
        // While the finger moves: at most one request every 90 ms, and always the last value at the end.
        pendingLevel = op to value
        if (slideJob?.isActive == true) return
        slideJob = viewModelScope.launch {
            while (true) {
                val (o, v) = pendingLevel ?: break
                pendingLevel = null
                val r = c.connection.ctl(o) { put("value", v) }
                if (r == null) { _messages.send("No answer from the PC"); break }
                if (r.error != null) { _messages.send(r.error); break }
                delay(90)
            }
        }
    }
    @Volatile private var pendingLevel: Pair<String, Int>? = null
}
