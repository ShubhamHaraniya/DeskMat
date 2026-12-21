package dev.deskmat

import dev.deskmat.data.model.LiveFace
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.model.PortraitLayout
import dev.deskmat.data.model.Tile
import dev.deskmat.data.model.WidgetSpec
import dev.deskmat.data.net.Discovery
import dev.deskmat.domain.ChargeReminder
import dev.deskmat.domain.DeckNav
import dev.deskmat.domain.PcList
import dev.deskmat.domain.PhoneTileState
import dev.deskmat.domain.PhoneTiles
import dev.deskmat.domain.PinLock
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Rules added in 1.1 that need no Android: several PCs, phone-run tiles, portrait layouts, discovery. */
class V11LogicTest {
    private fun pc(fp: String, name: String = "PC", hosts: List<String> = listOf("127.0.0.1", "192.168.1.5")) =
        PairedPc(name, hosts, 8765, fp, "token-$fp")

    // ---- several PCs ----------------------------------------------------------------------------
    @Test
    fun upsertReplacesTheSamePcByFingerprint() {
        val a = pc("aa11"); val b = pc("bb22")
        val list = PcList.upsert(PcList.upsert(emptyList(), a), b)
        assertEquals(2, list.size)
        val again = PcList.upsert(list, pc("AA11", name = "Renamed"))
        assertEquals(2, again.size)
        assertEquals("Renamed", again[0].name)
    }

    @Test
    fun currentFallsBackToTheFirstPc() {
        val list = listOf(pc("aa"), pc("bb"))
        assertEquals("bb", PcList.current(list, "bb")?.key)
        assertEquals("aa", PcList.current(list, "gone")?.key)
        assertNull(PcList.current(emptyList(), "aa"))
        assertEquals(listOf("bb"), PcList.remove(list, "aa").map { it.key })
    }

    @Test
    fun newHostsKeepUsbFirstAndIgnoreJunk() {
        val p = PcList.withHosts(pc("aa"), listOf("10.0.0.7", " ", "127.0.0.1", "10.0.0.7"), port = 9000)
        assertEquals(listOf("127.0.0.1", "10.0.0.7"), p.hosts)
        assertEquals(9000, p.port)
        // Nothing usable: unchanged.
        assertEquals(pc("aa"), PcList.withHosts(pc("aa"), listOf("")))
        // A bad port is ignored.
        assertEquals(8765, PcList.withHosts(pc("aa"), listOf("10.0.0.7"), port = 0).port)
    }

    // ---- timers, stopwatches, counters ---------------------------------------------------------------
    private fun action(type: String, fill: kotlinx.serialization.json.JsonObjectBuilder.() -> Unit = {}): JsonObject =
        buildJsonObject { put("type", type); fill() }

    @Test
    fun timerCountsDownPausesAndRestartsWhenDone() {
        val a = action("timer") { put("seconds", 90) }
        var s = PhoneTileState()
        assertEquals("1:30", PhoneTiles.text(s, a, 0))
        s = PhoneTiles.tap(s, a, 1_000)                 // start
        assertTrue(s.running)
        assertEquals("1:20", PhoneTiles.text(s, a, 11_000))
        s = PhoneTiles.tap(s, a, 11_000)                // pause
        assertFalse(s.running)
        assertEquals("1:20", PhoneTiles.text(s, a, 50_000))
        s = PhoneTiles.tap(s, a, 50_000)                // go on
        assertEquals("0:00", PhoneTiles.text(s, a, 200_000))
        s = PhoneTiles.tap(s, a, 200_000)               // done: a tap starts it again
        assertEquals("1:30", PhoneTiles.text(s, a, 200_000))
        assertTrue(s.running)
    }

    @Test
    fun stopwatchShowsTenthsForTheFirstMinute() {
        val a = action("stopwatch")
        val s = PhoneTiles.tap(PhoneTileState(), a, 0)
        assertEquals("12.3", PhoneTiles.text(s, a, 12_345))
        assertEquals("1:05", PhoneTiles.text(s, a, 65_000))
        assertEquals("1:01:01", PhoneTiles.text(s, a, 3_661_000))
    }

    @Test
    fun counterStepsAndClamps() {
        val a = action("counter") { put("step", 5) }
        var s = PhoneTileState()
        repeat(3) { s = PhoneTiles.tap(s, a, 0) }
        assertEquals("15", PhoneTiles.text(s, a, 0))
        val down = action("counter") { put("step", -2000) }   // clamped to -1000
        assertEquals("-985", PhoneTiles.text(PhoneTiles.tap(s, down, 0), down, 0))
        assertEquals(PhoneTileState(), PhoneTiles.reset())
    }

    @Test
    fun timerLengthIsClampedAndDefaultsToFiveMinutes() {
        assertEquals(300_000L, PhoneTiles.timerMs(action("timer")))
        assertEquals(1_000L, PhoneTiles.timerMs(action("timer") { put("seconds", 0) }))
        assertEquals(86_400_000L, PhoneTiles.timerMs(action("timer") { put("seconds", 10_000_000) }))
        assertTrue(PhoneTiles.vibrates(action("timer")))
        assertFalse(PhoneTiles.vibrates(action("timer") { put("vibrate", false) }))
    }

    @Test
    fun phoneTypesNeverGoToThePc() {
        assertTrue("timer" in DeckNav.PHONE_TYPES && "counter" in DeckNav.PHONE_TYPES && "folder" in DeckNav.PHONE_TYPES)
        assertTrue(DeckNav.isPhoneTile(Tile("t", 0, 0, action = action("stopwatch"))))
        assertFalse(DeckNav.isPhoneTile(Tile("t", 0, 0, action = action("hotkey"))))
        assertNull(PhoneTiles.typeOf(null))
    }

    // ---- sliders and display-only tiles ---------------------------------------------------------------
    @Test
    fun slidersAndClocksAreNotPressedLikeButtons() {
        val slider = Tile("s", 0, 0, widget = WidgetSpec(type = "slider", control = "volume"))
        val clock = Tile("c", 0, 0, widget = WidgetSpec(type = "clock", format = "HH:mm"))
        assertTrue(DeckNav.isSlider(slider))
        assertTrue(DeckNav.isDisplayOnly(clock))
        assertFalse(DeckNav.isDisplayOnly(clock.copy(action = action("hotkey"))))
    }

    // ---- portrait layouts ----------------------------------------------------------------------------
    private val page = Page(
        "p", rows = 2, cols = 3,
        tiles = listOf(Tile("a", 0, 0), Tile("b", 0, 1, colSpan = 2), Tile("c", 1, 0)),
        portrait = PortraitLayout(
            rows = 3, cols = 2,
            place = mapOf("a" to listOf(0, 0, 1, 1), "b" to listOf(1, 0, 1, 2), "x" to listOf(0, 1, 1, 1), "bad" to listOf(2, 1, 2, 1)),
        ),
    )

    @Test
    fun portraitViewPlacesTilesAndHidesUnplacedOnes() {
        val v = DeckNav.portraitView(page)
        assertEquals(3, v.rows)
        assertEquals(2, v.cols)
        assertEquals(listOf("a", "b"), v.tiles.map { it.id })   // c has no spot
        val b = v.tiles.first { it.id == "b" }
        assertEquals(listOf(1, 0, 1, 2), listOf(b.row, b.col, b.rowSpan, b.colSpan))
        // A page without one is shown as it is.
        assertEquals(page.copy(portrait = null), DeckNav.portraitView(page.copy(portrait = null)))
    }

    @Test
    fun spotsOfDeletedTilesArePruned() {
        val pruned = DeckNav.prunePortrait(page)
        assertEquals(setOf("a", "b"), pruned.portrait?.place?.keys)
        assertEquals(pruned, DeckNav.prunePortrait(pruned))
    }

    // ---- live tiles ----------------------------------------------------------------------------------
    @Test
    fun liveFaceKeepsOnlyFieldsOfTheRightKind() {
        val f = LiveFace.of(buildJsonObject {
            put("label", "Song"); put("sub", "Artist"); put("on", true); put("value", 140.6); put("bg", 5)
        })
        assertEquals("Song", f.label)
        assertEquals("Artist", f.sub)
        assertEquals(true, f.on)
        assertEquals(100, f.value)
        assertNull(f.bg)
        assertNull(LiveFace.of(buildJsonObject { put("on", "yes") }).on)
    }

    // ---- Wi-Fi discovery -----------------------------------------------------------------------------
    private val fp = "6fe9935aebe9bf2b" + "0".repeat(48)

    @Test
    fun discoveryAsksWithAFingerprintPrefixOnly() {
        val q = kotlinx.serialization.json.Json.parseToJsonElement(Discovery.question(fp.uppercase())).jsonObject
        assertEquals("\"6fe9935aebe9bf2b\"", q["fp"].toString())
        assertEquals("\"where\"", q["q"].toString())
    }

    @Test
    fun discoveryAcceptsOnlyThePairedPc() {
        val answer = """{"app":"deskmat","fp":"${fp.uppercase()}","port":8765,"hosts":["192.168.1.9","10.0.0.2"],"name":"DESK"}"""
        val found = Discovery.parseAnswer(answer, fp, "192.168.1.9")
        assertEquals(listOf("192.168.1.9", "10.0.0.2"), found?.hosts)
        assertEquals(8765, found?.port)
        assertEquals("DESK", found?.name)
        // Another PC, a bad port, or not DeskMat at all: ignored.
        assertNull(Discovery.parseAnswer(answer.replace("6FE9", "0000"), fp, null))
        assertNull(Discovery.parseAnswer(answer.replace("8765", "70000"), fp, null))
        assertNull(Discovery.parseAnswer("""{"app":"other"}""", fp, null))
        assertNull(Discovery.parseAnswer("not json", fp, null))
    }

    // ---- battery and PIN ------------------------------------------------------------------------------
    @Test
    fun chargeRemindersComeOncePerSession() {
        var r = ChargeReminder.check(81, charging = true, said = null)
        assertTrue(r.message != null)
        r = ChargeReminder.check(85, charging = true, said = r.said)
        assertNull(r.message)
        r = ChargeReminder.check(84, charging = false, said = r.said)      // unplugged: new session
        assertNull(r.said)
        r = ChargeReminder.check(20, charging = false, said = r.said)
        assertTrue(r.message!!.contains("plug"))
        r = ChargeReminder.check(19, charging = false, said = r.said)
        assertNull(r.message)
        assertNull(ChargeReminder.check(50, charging = true, said = "low").said)
    }

    @Test
    fun pinLockoutsDoubleUpToAnHour() {
        assertEquals(5, PinLock.MAX_TRIES)
        assertEquals(listOf(1L, 2L, 4L, 8L, 16L, 32L, 60L, 60L), (1..8).map { PinLock.lockMs(it) / 60_000 })
    }
}
