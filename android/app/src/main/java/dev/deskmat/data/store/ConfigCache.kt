package dev.deskmat.data.store

import android.util.Log
import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.DeckJson
import java.io.File

/**
 * Last config received from each PC, so the deck draws instantly on start-up, even offline.
 * One file per PC (named after its certificate fingerprint); [select] picks the PC.
 */
class ConfigCache(private val dir: File) {
    @Volatile private var file = File(dir, "deck_config.json")

    /** Switches to the cache of the PC with this fingerprint. Version 1.0 kept a single file: it goes to the first PC. */
    fun select(pcKey: String) {
        val next = File(dir, "deck_config_${pcKey.filter(Char::isLetterOrDigit).take(16)}.json")
        val legacy = File(dir, "deck_config.json")
        if (!next.exists() && legacy.exists()) legacy.renameTo(next)
        file = next
    }

    fun load(): DeckConfig? = try {
        val f = file
        if (f.exists()) DeckJson.decodeFromString(DeckConfig.serializer(), f.readText()) else null
    } catch (e: Exception) {
        Log.w("ConfigCache", "Cached config unreadable, ignoring", e)
        null
    }

    fun save(config: DeckConfig) {
        val f = file
        val tmp = File(f.parentFile, f.name + ".tmp")
        tmp.writeText(DeckJson.encodeToString(DeckConfig.serializer(), config))
        if (!tmp.renameTo(f)) {
            f.delete()
            tmp.renameTo(f)
        }
    }

    fun clear() {
        file.delete()
    }

    /** Removes the cache of a PC that was unpaired. */
    fun forget(pcKey: String) {
        File(dir, "deck_config_${pcKey.filter(Char::isLetterOrDigit).take(16)}.json").delete()
    }
}
