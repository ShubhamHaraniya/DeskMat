package dev.deskmat.domain

/**
 * A phone used as a deck often sits on its charger all day, which wears the battery and can make it
 * swell. This says, once per charging session, when to unplug (80 %) and when to plug in again (20 %).
 * Pure (unit-tested): [said] is what was said last, "high", "low" or null.
 */
object ChargeReminder {
    const val HIGH = 80
    const val LOW = 20

    data class Result(val message: String?, val said: String?)

    fun check(percent: Int, charging: Boolean, said: String?): Result = when {
        charging && percent >= HIGH && said != "high" ->
            Result("Battery at $percent %. Unplug the phone to keep its battery healthy.", "high")
        !charging && percent <= LOW && said != "low" ->
            Result("Battery at $percent %. Time to plug the phone in.", "low")
        // A new session starts once the charger goes in or out again.
        !charging && said == "high" -> Result(null, null)
        charging && said == "low" -> Result(null, null)
        else -> Result(null, said)
    }
}
