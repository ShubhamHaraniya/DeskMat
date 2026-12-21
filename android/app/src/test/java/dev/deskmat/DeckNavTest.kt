package dev.deskmat

import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Profile
import dev.deskmat.data.model.Tile
import dev.deskmat.domain.DeckNav
import dev.deskmat.domain.PhoneAction
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DeckNavTest {
    private fun act(type: String, vararg kv: Pair<String, String>): JsonObject =
        buildJsonObject { put("type", type); kv.forEach { (k, v) -> put(k, v) } }

    private val cfg = DeckConfig(
        activeProfile = "main",
        profiles = listOf(
            Profile("main", "Main", listOf(Page("p1"), Page("f1", folder = true), Page("p2"))),
            Profile("obs", "Streaming", listOf(Page("o1")), apps = listOf("obs64.exe")),
        ),
    )

    @Test fun profileFallsBackToActive() {
        assertEquals("obs", DeckNav.profile(cfg, "obs")?.id)
        assertEquals("main", DeckNav.profile(cfg, "gone")?.id)
        assertEquals("main", DeckNav.profile(cfg, null)?.id)
        assertNull(DeckNav.profile(null, "obs"))
    }

    @Test fun foldersAreNotSwipeable() {
        assertEquals(listOf("p1", "p2"), DeckNav.swipePages(cfg.profiles[0]).map { it.id })
        // Every page a folder: show them anyway rather than an empty deck.
        val allFolders = Profile("x", pages = listOf(Page("a", folder = true)))
        assertEquals(listOf("a"), DeckNav.swipePages(allFolders).map { it.id })
    }

    @Test fun gestureActionsFallBackToTap() {
        val tap = act("media", "op" to "next")
        val dbl = act("media", "op" to "prev")
        val t = Tile("t", 0, 0, action = tap, doubleAction = dbl)
        assertEquals(tap, DeckNav.actionFor(t, "press"))
        assertEquals(dbl, DeckNav.actionFor(t, "double"))
        assertEquals(tap, DeckNav.actionFor(t, "hold"))
    }

    @Test fun phoneActions() {
        assertEquals(PhoneAction.OpenFolder("f1"), DeckNav.phoneAction(act("folder", "page" to "f1")))
        assertEquals(PhoneAction.Back, DeckNav.phoneAction(act("back")))
        assertEquals(PhoneAction.Trackpad, DeckNav.phoneAction(act("trackpad")))
        assertEquals(PhoneAction.Keyboard, DeckNav.phoneAction(buildJsonObject { put("type", "trackpad"); put("keyboard", true) }))
        assertEquals(PhoneAction.Settings, DeckNav.phoneAction(act("phone_settings")))
        assertEquals(PhoneAction.SwitchProfile("obs"), DeckNav.phoneAction(act("profile", "profile" to "obs")))
        assertNull(DeckNav.phoneAction(act("folder", "page" to "")))   // no target: nothing to do
        assertNull(DeckNav.phoneAction(act("media", "op" to "next")))
        assertNull(DeckNav.phoneAction(null))
    }

    @Test fun toggleOnLook() {
        val t = Tile("t", 0, 0, label = "Mic", icon = "mi:mic", bg = "#111111", bg2 = "#222222",
            action = act("toggle", "sense" to "mic_mute"), onIcon = "mi:mic_off", onBg = "#AA0000")
        assertTrue(DeckNav.isToggle(t))
        assertTrue(DeckNav.hasOnLook(t))
        val on = DeckNav.onFace(t)
        assertEquals("Mic", on.label)
        assertEquals("mi:mic_off", on.icon)
        assertEquals("#AA0000", on.bg)
        assertEquals("", on.bg2)   // a solid "on" colour replaces the gradient
        assertFalse(DeckNav.hasOnLook(t.copy(onIcon = "", onBg = "")))
    }

    @Test fun autoProfileWinsThenFallsBack() {
        assertEquals("obs", DeckNav.afterAutoChange("obs", "main", cfg))
        assertEquals("main", DeckNav.afterAutoChange(null, "main", cfg))
        assertNull(DeckNav.afterAutoChange(null, null, cfg))
        assertEquals("main", DeckNav.afterAutoChange("deleted", "main", cfg))
    }

    @Test fun m4FieldsRoundTripAndOldConfigsLoad() {
        val json = DeckJson.encodeToString(DeckConfig.serializer(), cfg)
        assertEquals(cfg, DeckJson.decodeFromString(DeckConfig.serializer(), json))
        val old = """{"profiles":[{"id":"a","pages":[{"id":"p","tiles":[{"id":"t","row":0,"col":0}]}]}]}"""
        val parsed = DeckJson.decodeFromString(DeckConfig.serializer(), old)
        val tile = parsed.profiles[0].pages[0].tiles[0]
        assertFalse(tile.confirm)
        assertFalse(parsed.profiles[0].pages[0].folder)
        assertEquals(emptyList<String>(), parsed.profiles[0].apps)
        assertNull(tile.doubleAction)
    }
}
