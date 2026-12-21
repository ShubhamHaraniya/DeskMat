package dev.deskmat

import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.vitals.FloatRing
import dev.deskmat.data.vitals.VitalsFormat
import dev.deskmat.data.vitals.VitalsFormat.CRIT
import dev.deskmat.data.vitals.VitalsFormat.NORMAL
import dev.deskmat.data.vitals.VitalsFormat.WARN
import dev.deskmat.data.vitals.VitalsStore
import dev.deskmat.domain.LayoutOps
import dev.deskmat.domain.VitalsPreset
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class VitalsTest {
    @Test
    fun formatting() {
        assertEquals("37%", VitalsFormat.format(37.4f, "%"))
        assertEquals("46°", VitalsFormat.format(45.6f, "°C"))
        assertEquals("3.0 W", VitalsFormat.format(3.007f, "W"))
        assertEquals("48 W", VitalsFormat.format(47.9f, "W"))
        assertEquals("300 MHz", VitalsFormat.format(300f, "MHz"))
        assertEquals("1.79 GHz", VitalsFormat.format(1790f, "MHz"))
        assertEquals("512 B", VitalsFormat.format(512f, "B"))
        assertEquals("5.8 GB", VitalsFormat.format(6_247_829_504f, "B"))
        assertEquals("258 KB/s", VitalsFormat.format(264_330f, "B/s"))
        assertEquals("23h 50m", VitalsFormat.format(85_811f, "s"))
        assertEquals("3d 2h", VitalsFormat.format(3 * 86_400f + 7_300f, "s"))
        assertEquals("42s", VitalsFormat.format(42f, "s"))
        assertEquals("Plugged in", VitalsFormat.format(1f, "", "battery.plugged"))
        assertEquals("—", VitalsFormat.format(Float.NaN, "%"))
    }

    @Test
    fun scaling() {
        assertEquals(80f, VitalsFormat.scaleMax(80f, 100f, 50f, null))          // tile's own max
        assertEquals(100f, VitalsFormat.scaleMax(null, 100f, 50f, null))        // metric's natural max
        assertEquals(5_000_000f, VitalsFormat.scaleMax(null, 0f, 1_000f, floatArrayOf(3_000_000f, Float.NaN)))
        assertEquals(1f, VitalsFormat.scaleMax(null, null, null, null))
        assertEquals(20f, VitalsFormat.niceCeil(13f))
        assertEquals(100f, VitalsFormat.niceCeil(60f))
    }

    @Test
    fun levels() {
        assertEquals(NORMAL, VitalsFormat.level(50f, 70f, 90f))
        assertEquals(WARN, VitalsFormat.level(70f, 70f, 90f))
        assertEquals(CRIT, VitalsFormat.level(95f, 70f, 90f))
        assertEquals(NORMAL, VitalsFormat.level(null, 70f, 90f))
        // crit below warn: low values are bad (battery)
        assertEquals(NORMAL, VitalsFormat.level(80f, 30f, 15f))
        assertEquals(WARN, VitalsFormat.level(25f, 30f, 15f))
        assertEquals(CRIT, VitalsFormat.level(10f, 30f, 15f))
        assertEquals(WARN, VitalsFormat.level(80f, 75f, null))
    }

    @Test
    fun ringKeepsNewest() {
        val r = FloatRing(3)
        listOf(1f, 2f, 3f, 4f, 5f).forEach(r::add)
        assertArrayEquals(floatArrayOf(3f, 4f, 5f), r.last(10), 0f)
        assertArrayEquals(floatArrayOf(4f, 5f), r.last(2), 0f)
    }

    @Test
    fun storeTracksMetaValuesHistoryAndDemand() {
        val s = VitalsStore(historySize = 4)
        s.onMeta(DeckJson.parseToJsonElement(
            """[{"key":"cpu.usage","label":"CPU","unit":"%","max":100,"group":"CPU"}]""",
        ).jsonArray)
        assertEquals("CPU", s.meta.value["cpu.usage"]?.label)
        s.onSample(DeckJson.parseToJsonElement("""{"cpu.usage":10,"net.down":5.5}""").jsonObject)
        s.onSample(DeckJson.parseToJsonElement("""{"cpu.usage":20.5}""").jsonObject)
        assertEquals(20.5f, s.frame.value.values["cpu.usage"])
        assertArrayEquals(floatArrayOf(10f, 20.5f), s.history("cpu.usage", 10), 0f)
        val net = s.history("net.down", 10)                 // missing sample keeps graphs aligned
        assertEquals(5.5f, net[0])
        assertTrue(net[1].isNaN())
        s.clearLive()
        assertNull(s.frame.value.values["cpu.usage"])
        assertEquals(2, s.history("cpu.usage", 10).size)   // history survives a disconnect

        assertFalse(s.wanted.value)
        s.want("deck", true)
        s.want("editor", true)
        s.want("deck", false)
        assertTrue(s.wanted.value)
        s.want("editor", false)
        assertFalse(s.wanted.value)
    }

    @Test
    fun presetUsesAvailableMetricsAndFits() {
        val available = setOf("cpu.usage", "ram.usage", "ram.used", "swap.usage", "net.down", "net.up",
            "disk.D.usage", "uptime", "gpu.usage", "gpu.temp", "gpu.mem.used", "gpu.power")
        val page = VitalsPreset.page("pv", available, setOf("v_taken"), Random(3))
        assertTrue(LayoutOps.isValid(page))
        val metrics = page.tiles.map { it.widget!!.metric }
        assertTrue(metrics.all { it in available })
        assertTrue("gpu.mem.used" in metrics)                 // no cpu.temp without LibreHardwareMonitor
        assertTrue("disk.D.usage" in metrics)                 // no C: drive here: any drive is used
        assertEquals("Drive D:", page.tiles.first { it.widget!!.metric == "disk.D.usage" }.label)
        assertEquals(page.tiles.size, page.tiles.map { it.id }.toSet().size)

        val offline = VitalsPreset.page("pv", emptySet(), emptySet())
        assertEquals(10, offline.tiles.size)
        val battery = VitalsPreset.thresholds("battery.level")
        assertTrue(battery.second!! < battery.first!!)
    }

    @Test
    fun widgetSurvivesJsonRoundTrip() {
        val json = """{"profiles":[{"id":"d","pages":[{"id":"p","tiles":[
            {"id":"t","row":0,"col":0,"widget":{"type":"graph","metric":"net.down","span":30}}]}]}]}"""
        val cfg = DeckJson.decodeFromString(DeckConfig.serializer(), json)
        val w = cfg.profiles[0].pages[0].tiles[0].widget!!
        assertEquals("graph", w.type)
        assertEquals(30, w.span)
        assertNull(w.max)
        val out = DeckJson.encodeToString(DeckConfig.serializer(), cfg)
        assertTrue(out.contains("\"metric\":\"net.down\"") && !out.contains("\"max\""))
    }
}
