package dev.deskmat.data.store

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.MutablePreferences
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.net.sha256Hex
import dev.deskmat.domain.PcList
import dev.deskmat.domain.PinLock
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.distinctUntilChangedBy
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.map
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import java.security.MessageDigest
import java.util.UUID

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "deskmat")

/** Local phone settings that override the deck's defaults. null = follow the PC's config. */
data class LocalPrefs(
    val haptics: Boolean? = null,
    val keepScreenOn: Boolean? = null,
    val immersive: Boolean = true,
    /** Minutes without a touch before the screen dims; 0 = never. */
    val idleMinutes: Int = 0,
    /** "dim" = darker deck, "clock" = black screen with a slowly moving clock (no burn-in). */
    val idleMode: String = "lock",
    /** Remind to unplug at 80 % and to plug in at 20 % (a phone that is always charging can swell). */
    val chargeReminder: Boolean = true,
)

/** A deck tile chosen for a home-screen widget or the Quick Settings button. */
@Serializable
data class ShortcutTile(val pc: String, val tile: String, val label: String)

sealed interface PinCheck {
    data object Ok : PinCheck
    data class Wrong(val triesLeft: Int) : PinCheck
    data class Locked(val untilMs: Long) : PinCheck
}

class SettingsStore(private val context: Context) {
    private object Keys {
        val deviceId = stringPreferencesKey("device_id")
        val pairedPc = stringPreferencesKey("paired_pc")        // before 1.1: one PC, plain token
        val pairedPcs = stringPreferencesKey("paired_pcs")
        val currentPc = stringPreferencesKey("current_pc")
        val haptics = stringPreferencesKey("haptics")          // "on" | "off" | absent
        val keepScreenOn = stringPreferencesKey("keep_screen_on")
        val immersive = booleanPreferencesKey("immersive")
        val idleMinutes = intPreferencesKey("idle_minutes")
        val idleMode = stringPreferencesKey("idle_mode")
        val chargeReminder = booleanPreferencesKey("charge_reminder")
        val editPin = stringPreferencesKey("edit_pin_hash")
        val pinFails = intPreferencesKey("pin_fails")
        val pinLockouts = intPreferencesKey("pin_lockouts")
        val pinLockedUntil = longPreferencesKey("pin_locked_until")
        val quickTile = stringPreferencesKey("quick_settings_tile")
        fun widget(id: Int) = stringPreferencesKey("widget_$id")
    }

    private val listSerializer = ListSerializer(PairedPc.serializer())

    private fun decode(prefs: Preferences): List<PairedPc> {
        prefs[Keys.pairedPcs]?.let { text ->
            val stored = runCatching { DeckJson.decodeFromString(listSerializer, text) }.getOrNull() ?: return emptyList()
            return stored.map { it.copy(token = TokenCrypto.decrypt(it.token) ?: "") }
        }
        // Moved over on the next write (see migrate()).
        return listOfNotNull(prefs[Keys.pairedPc]?.let { runCatching { DeckJson.decodeFromString(PairedPc.serializer(), it) }.getOrNull() })
    }

    private fun encode(prefs: MutablePreferences, list: List<PairedPc>) {
        val stored = list.map { if (TokenCrypto.isEncrypted(it.token)) it else it.copy(token = TokenCrypto.encrypt(it.token)) }
        prefs[Keys.pairedPcs] = DeckJson.encodeToString(listSerializer, stored)
        prefs.remove(Keys.pairedPc)
    }

    /** The paired PCs (tokens decrypted) and the key of the one shown. Decrypts only when they changed. */
    private val pcState: Flow<Pair<List<PairedPc>, String?>> = context.dataStore.data
        .distinctUntilChangedBy { (it[Keys.pairedPcs] ?: it[Keys.pairedPc]) to it[Keys.currentPc] }
        .map { decode(it) to it[Keys.currentPc] }
        .flowOn(Dispatchers.Default)   // decrypting uses the Keystore; keep it off the main thread

    val pairedPcs: Flow<List<PairedPc>> = pcState.map { it.first }

    /** The PC the deck shows (null = not paired with any). */
    val pairedPc: Flow<PairedPc?> = pcState.map { (list, current) -> PcList.current(list, current) }

    suspend fun currentPc(): PairedPc? {
        val prefs = context.dataStore.data.first()
        return PcList.current(decode(prefs), prefs[Keys.currentPc])
    }

    suspend fun pcByKey(key: String): PairedPc? = decode(context.dataStore.data.first()).firstOrNull { it.key == key }

    /** Encrypts a plain token left by version 1.0. */
    suspend fun migrate() {
        context.dataStore.edit { prefs ->
            if (prefs[Keys.pairedPcs] == null && prefs[Keys.pairedPc] != null) encode(prefs, decode(prefs))
        }
    }

    val localPrefs: Flow<LocalPrefs> = context.dataStore.data.map { prefs ->
        LocalPrefs(
            haptics = prefs[Keys.haptics]?.let { it == "on" },
            keepScreenOn = prefs[Keys.keepScreenOn]?.let { it == "on" },
            immersive = prefs[Keys.immersive] ?: true,
            idleMinutes = prefs[Keys.idleMinutes] ?: 0,
            idleMode = prefs[Keys.idleMode] ?: "lock",
            chargeReminder = prefs[Keys.chargeReminder] ?: true,
        )
    }

    suspend fun deviceId(): String {
        val existing = context.dataStore.data.first()[Keys.deviceId]
        if (existing != null) return existing
        val id = "android-" + UUID.randomUUID().toString().replace("-", "").take(20)
        context.dataStore.edit { it[Keys.deviceId] = id }
        return id
    }

    /** Adds (or updates) a PC after pairing and shows it. */
    suspend fun savePairedPc(pc: PairedPc) {
        context.dataStore.edit { prefs ->
            encode(prefs, PcList.upsert(decode(prefs), pc))
            prefs[Keys.currentPc] = pc.key
        }
    }

    /** Forgets a PC; the deck moves to another paired PC, if any. */
    suspend fun removePc(key: String) {
        context.dataStore.edit { prefs ->
            encode(prefs, PcList.remove(decode(prefs), key))
            if (prefs[Keys.currentPc] == key) prefs.remove(Keys.currentPc)
        }
    }

    suspend fun selectPc(key: String) {
        context.dataStore.edit { it[Keys.currentPc] = key }
    }

    /** The PC's current addresses (from welcome or Wi-Fi discovery). Writes only when they changed. */
    suspend fun updateHosts(key: String, hosts: List<String>, port: Int? = null) {
        context.dataStore.edit { prefs ->
            val list = decode(prefs)
            val updated = PcList.updateHosts(list, key, hosts, port)
            if (updated != list) encode(prefs, updated)
        }
    }

    suspend fun setHaptics(on: Boolean) {
        context.dataStore.edit { it[Keys.haptics] = if (on) "on" else "off" }
    }

    suspend fun setKeepScreenOn(on: Boolean) {
        context.dataStore.edit { it[Keys.keepScreenOn] = if (on) "on" else "off" }
    }

    suspend fun setImmersive(on: Boolean) {
        context.dataStore.edit { it[Keys.immersive] = on }
    }

    suspend fun setIdle(minutes: Int, mode: String) {
        context.dataStore.edit {
            it[Keys.idleMinutes] = minutes.coerceIn(0, 240)
            it[Keys.idleMode] = if (mode in setOf("dim", "lock")) mode else "clock"
        }
    }

    suspend fun setChargeReminder(on: Boolean) {
        context.dataStore.edit { it[Keys.chargeReminder] = on }
    }

    // ---- shortcuts outside the app ------------------------------------------------------------
    val quickTile: Flow<ShortcutTile?> = context.dataStore.data.map { prefs -> prefs[Keys.quickTile]?.let(::shortcut) }

    suspend fun setQuickTile(tile: ShortcutTile?) {
        context.dataStore.edit { prefs ->
            if (tile == null) prefs.remove(Keys.quickTile)
            else prefs[Keys.quickTile] = DeckJson.encodeToString(ShortcutTile.serializer(), tile)
        }
    }

    suspend fun widgetTile(id: Int): ShortcutTile? = context.dataStore.data.first()[Keys.widget(id)]?.let(::shortcut)

    suspend fun setWidgetTile(id: Int, tile: ShortcutTile?) {
        context.dataStore.edit { prefs ->
            if (tile == null) prefs.remove(Keys.widget(id))
            else prefs[Keys.widget(id)] = DeckJson.encodeToString(ShortcutTile.serializer(), tile)
        }
    }

    private fun shortcut(text: String): ShortcutTile? =
        runCatching { DeckJson.decodeFromString(ShortcutTile.serializer(), text) }.getOrNull()

    // ---- editing PIN (stored on this phone only, as a salted hash) ----------------------------
    val hasEditPin: Flow<Boolean> = context.dataStore.data.map { it[Keys.editPin] != null }

    suspend fun setEditPin(pin: String?) {
        val hash = if (pin.isNullOrEmpty()) null else hashPin(pin)
        context.dataStore.edit { prefs ->
            if (hash == null) prefs.remove(Keys.editPin) else prefs[Keys.editPin] = hash
            prefs.remove(Keys.pinFails)
            prefs.remove(Keys.pinLockouts)
            prefs.remove(Keys.pinLockedUntil)
        }
    }

    /** Wrong PINs lock the editor for a while (see [PinLock]). A right PIN resets the count. */
    suspend fun checkEditPin(pin: String, now: Long = System.currentTimeMillis()): PinCheck {
        val prefs = context.dataStore.data.first()
        val stored = prefs[Keys.editPin] ?: return PinCheck.Ok
        val lockedUntil = prefs[Keys.pinLockedUntil] ?: 0L
        if (now < lockedUntil) return PinCheck.Locked(lockedUntil)
        if (MessageDigest.isEqual(stored.toByteArray(), hashPin(pin).toByteArray())) {
            context.dataStore.edit {
                it.remove(Keys.pinFails)
                it.remove(Keys.pinLockouts)
                it.remove(Keys.pinLockedUntil)
            }
            return PinCheck.Ok
        }
        var result: PinCheck = PinCheck.Wrong(0)
        context.dataStore.edit {
            val fails = (it[Keys.pinFails] ?: 0) + 1
            if (fails >= PinLock.MAX_TRIES) {
                val lockouts = (it[Keys.pinLockouts] ?: 0) + 1
                val until = now + PinLock.lockMs(lockouts)
                it[Keys.pinLockouts] = lockouts
                it[Keys.pinLockedUntil] = until
                it[Keys.pinFails] = 0
                result = PinCheck.Locked(until)
            } else {
                it[Keys.pinFails] = fails
                result = PinCheck.Wrong(PinLock.MAX_TRIES - fails)
            }
        }
        return result
    }

    private suspend fun hashPin(pin: String): String = sha256Hex(("deskmat-pin:" + deviceId() + ":" + pin).toByteArray())
}
