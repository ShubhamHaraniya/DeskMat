package dev.deskmat.domain

/**
 * After [MAX_TRIES] wrong editing PINs in a row the editor stays locked for a minute; each further
 * lockout doubles that, up to an hour (unit-tested).
 */
object PinLock {
    const val MAX_TRIES = 5

    /** 1, 2, 4 ... minutes, at most 60. */
    fun lockMs(lockouts: Int): Long = 60_000L * (1L shl (lockouts - 1).coerceIn(0, 6)).coerceAtMost(60L)
}
