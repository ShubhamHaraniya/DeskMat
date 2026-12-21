package dev.deskmat

import dev.deskmat.data.model.Ack
import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.WidgetSpec
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Test

/** Fields the PC window writes (1.1) must survive a save from the phone's editor. */
class V11ModelsTest {
    private val json = """
        {"schema":1,"activeProfile":"p","profiles":[{"id":"p","name":"P","apps":["chrome.exe"],"titles":["*YouTube*"],
          "pages":[{"id":"main","rows":2,"cols":3,
            "portrait":{"rows":3,"cols":2,"place":{"np":[0,0,1,2],"vol":[1,0,1,1]}},
            "tiles":[
              {"id":"np","row":0,"col":0,"label":"Song","live":{"source":"now_playing"},
               "action":{"type":"media","op":"play_pause"}},
              {"id":"vol","row":0,"col":1,"widget":{"type":"slider","control":"app_volume","app":"spotify.exe"}},
              {"id":"clk","row":1,"col":0,"widget":{"type":"clock","format":"h:mm a"}},
              {"id":"t","row":1,"col":1,"action":{"type":"timer","seconds":60,"vibrate":true}}
            ]}]}]}
    """.trimIndent()

    @Test
    fun newFieldsRoundTrip() {
        val cfg = DeckJson.decodeFromString(DeckConfig.serializer(), json)
        val page = cfg.profiles[0].pages[0]
        assertEquals(listOf("*YouTube*"), cfg.profiles[0].titles)
        assertEquals(listOf(0, 0, 1, 2), page.portrait?.place?.get("np"))
        assertNotNull(page.tiles[0].live)
        assertEquals("app_volume", page.tiles[1].widget?.control)
        assertEquals("spotify.exe", page.tiles[1].widget?.app)
        assertEquals("h:mm a", page.tiles[2].widget?.format)

        val again = DeckJson.decodeFromString(DeckConfig.serializer(), DeckJson.encodeToString(DeckConfig.serializer(), cfg))
        assertEquals(cfg, again)
    }

    @Test
    fun unsetNewFieldsAreLeftOut() {
        // The PC checks types strictly, so a gauge must not gain "control": null and the like.
        val text = DeckJson.encodeToString(WidgetSpec.serializer(), WidgetSpec(type = "gauge"))
        val obj = DeckJson.parseToJsonElement(text).jsonObject
        assertFalse("control" in obj || "app" in obj || "format" in obj)
    }

    @Test
    fun ackCarriesThePcClipboard() {
        val ack = DeckJson.decodeFromString(Ack.serializer(), """{"id":3,"ok":true,"value":{"clipboard":"hello"}}""")
        assertEquals("hello", ack.clipboard)
        assertEquals(null, ack.message)
    }
}
