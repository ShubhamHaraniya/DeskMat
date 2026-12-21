package dev.deskmat

import dev.deskmat.data.model.Ack
import dev.deskmat.data.model.DeckJson
import dev.deskmat.data.model.PluginAction
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PluginActionTest {
    /** Exactly what the PC sends (PluginManager.catalog()). */
    private val sent = """{"type":"obs.mute","label":"OBS: mute","plugin":"OBS Studio","hint":"","fields":[
        {"key":"input","label":"Audio source","kind":"text","default":"Mic/Aux","required":true},
        {"key":"op","label":"Do","kind":"choice","default":"toggle","options":[["toggle","Mute / unmute"],["mute","Mute"]]},
        {"key":"n","label":"Count","kind":"number","default":6,"min":2,"max":100},
        {"key":"show","label":"Show","kind":"switch","default":false}]}"""

    @Test
    fun readsThePcsDescriptionAndFillsInDefaults() {
        val a = DeckJson.decodeFromString(PluginAction.serializer(), sent)
        assertEquals(listOf("toggle", "Mute / unmute"), a.fields[1].options[0])
        assertEquals(100.0, a.fields[2].max!!, 0.0)
        assertEquals(
            """{"type":"obs.mute","input":"Mic/Aux","op":"toggle","n":6,"show":false}""",
            a.template().toString(),
        )
    }

    @Test
    fun onlyTextResultsAreShown() {
        fun msg(value: String) = DeckJson.decodeFromString(Ack.serializer(), """{"t":"ack","id":1,"ok":true,"value":$value}""").message
        assertEquals("You rolled 4", msg("\"You rolled 4\""))
        assertNull(msg("42"))
        assertNull(msg("null"))
        assertNull(msg("\" \""))
        assertNull(msg("""{"on":true}"""))
    }
}
