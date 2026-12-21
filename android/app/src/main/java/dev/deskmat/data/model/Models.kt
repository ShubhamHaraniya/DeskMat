package dev.deskmat.data.model

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** Shared JSON settings: unknown fields are ignored so newer PC versions don't break old phones. */
val DeckJson = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
    explicitNulls = false
}

// ---- Deck config (mirror of the PC's config.json minus the "server" section) --------------

@Serializable
data class DeckConfig(
    val schema: Int = 1,
    val revision: Int = 0,
    val deck: DeckSettings = DeckSettings(),
    val activeProfile: String = "default",
    val profiles: List<Profile> = emptyList(),
) {
    fun activeProfileOrFirst(): Profile? =
        profiles.firstOrNull { it.id == activeProfile } ?: profiles.firstOrNull()
}

@Serializable
data class DeckSettings(
    val haptics: Boolean = true,
    val clickSound: Boolean = false,
    val keepScreenOn: Boolean = true,
    val fireOnDown: Boolean = false,
    val tileRadius: Int = 16,
    val tileSpacing: Int = 8,
    val pagePadding: Int = 8,
    val iconScale: Float = 0.40f,
    val labelScale: Float = 0.13f,
    /** 0 = tiles stretch to fill the screen; otherwise width / height, e.g. 1.0 = square. */
    val tileAspect: Float = 0f,
    val showLabels: Boolean = true,
    val theme: ThemeSpec = ThemeSpec(),
    /** springboard (glossy icons with names under them, on a wallpaper) | classic (flat coloured tiles) */
    val look: String = "springboard",
    /** A built-in wallpaper (spring, bloom, sunset, ocean, mint, graphite, nebula), "photo" (a picture kept
     *  on this phone) or "none" (the theme's background colour). */
    val wallpaper: String = "spring",
) {
    val springboard: Boolean get() = look != "classic"
}

@Serializable
data class ThemeSpec(
    /** dark | amoled | light | dynamic (Material You, Android 12+) | custom */
    val mode: String = "amoled",
    val custom: ThemeColors = ThemeColors(),
)

@Serializable
data class ThemeColors(
    val background: String = "#0B1020",
    val tile: String = "#1C2541",
    val text: String = "#FFFFFF",
    val accent: String = "#5BC0BE",
)

@Serializable
data class Profile(
    val id: String,
    val name: String = "",
    val pages: List<Page> = emptyList(),
    /** Apps (exe names like "obs64.exe") that switch the deck to this profile when in front on the PC. */
    val apps: List<String> = emptyList(),
    /** Window titles ("*YouTube*", * = anything) that switch to this profile. Set in the PC window. */
    val titles: List<String> = emptyList(),
)

@Serializable
data class Page(
    val id: String,
    val name: String = "",
    val rows: Int = 3,
    val cols: Int = 5,
    val tiles: List<Tile> = emptyList(),
    /** A folder page isn't reachable by swiping; a "folder" tile opens it and a back tile returns. */
    val folder: Boolean = false,
    /** Its own layout for a phone held upright. Arranged in the PC window; null = same as landscape. */
    val portrait: PortraitLayout? = null,
    /** The dock: a folder page (1 row) whose buttons the Springboard look shows under every page. */
    val dock: Boolean = false,
)

@Serializable
data class PortraitLayout(
    val rows: Int = 5,
    val cols: Int = 3,
    /** Tile id -> [row, col, rowSpan, colSpan]. Tiles not listed are not shown upright. */
    val place: Map<String, List<Int>> = emptyMap(),
)

@Serializable
data class Tile(
    val id: String,
    val row: Int,
    val col: Int,
    val rowSpan: Int = 1,
    val colSpan: Int = 1,
    val label: String = "",
    /** "" (none) | an emoji or short text | "mi:<material icon>" | "img:<uploaded image>" */
    val icon: String = "",
    /** Colours are "#RRGGBB" / "#AARRGGBB"; "" means "use the theme's colour". */
    val bg: String = "",
    /** Optional second colour: the background becomes a top-to-bottom gradient bg -> bg2. */
    val bg2: String = "",
    val fg: String = "",
    val pressedBg: String = "",
    val border: String = "",
    val borderWidth: Int = 0,
    /** Per-tile icon size; null = the deck's iconScale. */
    val iconScale: Float? = null,
    /** bottom | top | hidden | only (label only, no icon) */
    val labelPos: String = "bottom",
    val bold: Boolean = false,
    // The phone never runs actions; the PC does. Kept as raw JSON.
    val action: JsonObject? = null,
    val holdAction: JsonObject? = null,
    /** Runs on a quick double tap. When set, single taps wait ~300 ms to rule out a second tap. */
    val doubleAction: JsonObject? = null,
    /** Ask "Are you sure?" before running the tap action (for shutdown and the like). */
    val confirm: Boolean = false,
    /** Keyboard shortcut on the PC that also presses this tile. Set in the PC window; kept here when saving. */
    val pcHotkey: List<String>? = null,
    /** How a toggle tile looks while it is on; "" = same as off (the tile is then tinted). */
    val onLabel: String = "",
    val onIcon: String = "",
    val onBg: String = "",
    /** When set, the tile shows live PC data (a gauge, bar, graph or number) instead of its icon. */
    val widget: WidgetSpec? = null,
    /** What the PC keeps up to date on this tile (now playing, a script, a variable). Set in the PC window. */
    val live: JsonObject? = null,
) {
    val actionType: String? get() = action?.get("type")?.let { (it as? kotlinx.serialization.json.JsonPrimitive)?.content }
}

@Serializable
data class WidgetSpec(
    /** gauge | bar | graph | value | slider | clock */
    val type: String = "gauge",
    /** A metric key the PC reports, e.g. "cpu.usage", "gpu.temp", "net.down". */
    val metric: String = "cpu.usage",
    /** Full-scale value; null = the metric's natural maximum (100 for %), or auto-scale. */
    val max: Float? = null,
    /** At or above these values the widget turns amber / red. */
    val warn: Float? = null,
    val crit: Float? = null,
    /** Normal colour; "" = the theme's accent. */
    val color: String = "",
    /** Seconds of history a graph shows (10..120). */
    val span: Int = 60,
    /** Slider: volume | mic | app_volume | brightness. */
    val control: String? = null,
    /** Slider with control app_volume: the app, like "spotify.exe". */
    val app: String? = null,
    /** Clock: HH:mm | HH:mm:ss | h:mm a | EEE d MMM. */
    val format: String? = null,
)

// ---- Pairing --------------------------------------------------------------------------------

/** What the PC's pairing QR code contains. */
@Serializable
data class PairingQr(
    val app: String,
    val v: Int,
    val name: String,
    val port: Int,
    val hosts: List<String>,
    val code: String,
    val fp: String,
)

/** A PC this phone is paired with (saved on the phone; the token is stored encrypted). */
@Serializable
data class PairedPc(
    val name: String,
    val hosts: List<String>,
    val port: Int,
    val fingerprint: String,
    val token: String,
) {
    /** Identifies the PC: its certificate never changes, its name and addresses may. */
    val key: String get() = fingerprint.lowercase()
}

/**
 * What the PC shows on a tile right now ({"t":"tiles"}): any of these replaces the tile's own.
 * [value] is a slider's position, 0..100.
 */
data class LiveFace(
    val label: String? = null,
    val sub: String? = null,
    val icon: String? = null,
    val bg: String? = null,
    val fg: String? = null,
    val on: Boolean? = null,
    val value: Int? = null,
    /** For "now playing": the app the sound comes from (Spotify, Chrome, ...). */
    val app: String? = null,
) {
    companion object {
        fun of(obj: JsonObject): LiveFace {
            fun str(k: String) = (obj[k] as? JsonPrimitive)?.takeIf { it.isString }?.content
            val on = (obj["on"] as? JsonPrimitive)?.takeIf { !it.isString }?.content?.toBooleanStrictOrNull()
            val value = (obj["value"] as? JsonPrimitive)?.takeIf { !it.isString }?.content?.toDoubleOrNull()
            return LiveFace(str("label"), str("sub"), str("icon"), str("bg"), str("fg"), on,
                value?.let { Math.round(it).toInt().coerceIn(0, 100) }, str("app"))
        }
    }
}

// ---- Protocol messages the phone receives -------------------------------------------------

@Serializable
data class Ack(
    val id: Int? = null,
    val ok: Boolean = false,
    val ms: Double? = null,
    val error: String? = null,
    val value: JsonElement? = null,
) {
    /** Text an action wants shown (plugins return it); other results aren't meant for people. */
    val message: String? get() = (value as? JsonPrimitive)?.takeIf { it.isString }?.content?.takeIf { it.isNotBlank() }

    /** Text the PC sends for this phone's clipboard ("Copy the PC's clipboard to this phone"). */
    val clipboard: String? get() = ((value as? JsonObject)?.get("clipboard") as? JsonPrimitive)
        ?.takeIf { it.isString }?.content
}

/** An action a PC plugin adds, with the form to fill in for it. */
@Serializable
data class PluginAction(
    val type: String,
    val label: String,
    val plugin: String = "",
    val hint: String = "",
    val fields: List<PluginField> = emptyList(),
) {
    /** A new action of this type with every field at its default. */
    fun template(): JsonObject = JsonObject(
        mapOf<String, JsonElement>("type" to JsonPrimitive(type)) +
            fields.mapNotNull { f -> f.default?.let { f.key to it } },
    )
}

@Serializable
data class PluginField(
    val key: String,
    val label: String,
    /** text | multiline | number | choice | switch */
    val kind: String = "text",
    val default: JsonElement? = null,
    val hint: String = "",
    val min: Double? = null,
    val max: Double? = null,
    /** For "choice": [value, shown text] pairs. */
    val options: List<List<String>> = emptyList(),
)

// ---- The PC's own settings, managed from a phone ({"t":"pc"}) ---------------------------------

@Serializable
data class PcAutostart(val supported: Boolean = false, val enabled: Boolean = false)

@Serializable
data class PcPhone(
    val id: String,
    val name: String = "",
    val role: String = "full",
    val lastSeen: Long = 0,
    val online: Boolean = false,
    /** This phone. */
    val me: Boolean = false,
)

@Serializable
data class PcApproval(
    val id: String,
    val deviceName: String = "",
    val time: Long = 0,
    val changes: List<String> = emptyList(),
)

@Serializable
data class PcInfo(
    val name: String = "",
    val version: String = "",
    /** lan_enabled, adb_reverse, phone_edit, approve_phone_edits, trackpad, update_check */
    val settings: Map<String, Boolean?> = emptyMap(),
    val autostart: PcAutostart = PcAutostart(),
    /** ok | missing | null (not Windows, or Wi-Fi off) */
    val firewall: String? = null,
    val usb: String = "",
    val phones: List<PcPhone> = emptyList(),
    val roles: Map<String, String> = emptyMap(),
    val approvals: List<PcApproval> = emptyList(),
) {
    fun on(key: String): Boolean = settings[key] == true
}

/** The answer to a pc.get / pc.set: what the PC has now, and what went wrong if something did. */
data class PcReply(val info: PcInfo?, val error: String?)

// ---- Control Center: the PC's sound, screen, music and power ({"t":"ctl"}) -------------------------

@Serializable
data class CtlOutput(val id: String = "", val name: String = "", val default: Boolean = false)

@Serializable
data class CtlNowPlaying(val title: String = "", val artist: String = "", val playing: Boolean = false, val icon: String? = null,
    val app: String = "")

@Serializable
data class CtlState(
    val volume: Int? = null,
    val muted: Boolean? = null,
    @kotlinx.serialization.SerialName("mic_muted") val micMuted: Boolean? = null,
    val brightness: Int? = null,
    val outputs: List<CtlOutput> = emptyList(),
    val np: CtlNowPlaying? = null,
    /** null = the PC has no Bluetooth it can switch */
    val bluetooth: Boolean? = null,
    /** Keyboard backlight 0-3 as DeskMat last set it; null = this PC's keyboard light can't be set */
    val kbd: Int? = null,
)

data class CtlReply(val state: CtlState?, val error: String?, val text: String?)

/** The assistant's answer: what it did or says, and a question to confirm first when [confirmToken] is set. */
data class AskReply(
    val ok: Boolean,
    val say: String,
    val confirmToken: String?,
    val confirmText: String?,
    val byAi: Boolean,
    val acts: List<AskAct> = emptyList(),
    val cardTitle: String? = null,
    val cardBody: String? = null,
)

/** One thing the assistant did: the same rows the PC's island shows. [level] 0-100 for volume and brightness. */
data class AskAct(val icon: String, val text: String, val ok: Boolean, val level: Int?)
