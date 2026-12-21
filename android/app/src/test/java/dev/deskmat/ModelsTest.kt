package dev.deskmat

import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.PairingQr
import dev.deskmat.data.net.prettyFingerprint
import dev.deskmat.data.net.sha256Hex
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelsTest {
    @Test
    fun parsesPcConfigAndIgnoresUnknownFields() {
        val json = """
            {"schema":1,"revision":7,"futureField":true,
             "deck":{"haptics":false,"keepScreenOn":true,"background":"#000000","tileRadius":12,"tileSpacing":6},
             "activeProfile":"default",
             "profiles":[{"id":"default","name":"Default","pages":[
               {"id":"main","name":"Main","rows":3,"cols":5,"tiles":[
                 {"id":"play","row":0,"col":1,"label":"Play","icon":"⏯","bg":"#37474F","fg":"#FFFFFF",
                  "action":{"type":"media","op":"play_pause"},"holdAction":{"type":"media","op":"stop"}},
                 {"id":"github","row":1,"col":0,"colSpan":2,"label":"GitHub","icon":"🐙",
                  "action":{"type":"open_url","url":"https://github.com"}}
               ]}]}]}
        """.trimIndent()
        val cfg = DeckJson.decodeFromString(DeckConfig.serializer(), json)
        assertEquals(7, cfg.revision)
        assertEquals(false, cfg.deck.haptics)
        val tiles = cfg.activeProfileOrFirst()!!.pages[0].tiles
        assertNotNull(tiles[0].holdAction)
        assertEquals(2, tiles[1].colSpan)
        assertEquals(1, tiles[1].rowSpan)
        assertNull(tiles[1].holdAction)
    }

    @Test
    fun parsesPairingQr() {
        val qr = DeckJson.decodeFromString(
            PairingQr.serializer(),
            """{"app":"deskmat","v":1,"name":"PC","port":8765,"hosts":["127.0.0.1"],"code":"052965","fp":"6fe9935a"}""",
        )
        assertEquals("052965", qr.code)
        assertEquals(listOf("127.0.0.1"), qr.hosts)
    }

    @Test
    fun fingerprintFormatting() {
        assertEquals(
            "BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD",
            sha256Hex("abc".toByteArray()).uppercase(),
        )
        assertEquals("BA78:16BF:8F01:CFEA:4141:40DE:5DAE:2223", prettyFingerprint(sha256Hex("abc".toByteArray())))
    }
}

class PcHotkeyTest {
    @Test
    fun shortcutSetOnThePcSurvivesEditingOnThePhone() {
        val ser = dev.deskmat.data.model.Tile.serializer()
        val json = dev.deskmat.data.model.DeckJson
        val tile = json.decodeFromString(ser, """{"id":"a","row":0,"col":0,"pcHotkey":["ctrl","alt","f1"]}""")
        val saved = json.encodeToString(ser, tile.copy(label = "New"))
        assertTrue(saved, saved.contains("\"pcHotkey\":[\"ctrl\",\"alt\",\"f1\"]"))
        assertEquals(-1, json.encodeToString(ser, tile.copy(pcHotkey = null)).indexOf("pcHotkey"))
    }
}
