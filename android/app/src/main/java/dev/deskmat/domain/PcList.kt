package dev.deskmat.domain

import dev.deskmat.data.model.PairedPc

/** Pure rules for the list of paired PCs (unit-tested). PCs are told apart by certificate fingerprint. */
object PcList {
    /** Adds [pc], or replaces the entry for the same PC (pairing again gives a new token). */
    fun upsert(list: List<PairedPc>, pc: PairedPc): List<PairedPc> {
        val i = list.indexOfFirst { it.key == pc.key }
        return if (i < 0) list + pc else list.toMutableList().also { it[i] = pc }
    }

    fun remove(list: List<PairedPc>, key: String): List<PairedPc> = list.filterNot { it.key == key }

    /** The PC to show: the chosen one if it is still paired, else the first. */
    fun current(list: List<PairedPc>, key: String?): PairedPc? = list.firstOrNull { it.key == key } ?: list.firstOrNull()

    /**
     * New addresses from the PC (sent on every connect) or from Wi-Fi discovery. The USB tunnel
     * (127.0.0.1) always stays first: it works whenever the cable is in.
     */
    fun withHosts(pc: PairedPc, hosts: List<String>, port: Int = pc.port): PairedPc {
        val clean = hosts.map { it.trim() }.filter { it.isNotEmpty() && it.length <= 64 }.distinct()
        if (clean.isEmpty()) return pc
        val ordered = listOf(USB) + clean.filter { it != USB }
        return pc.copy(hosts = ordered.take(MAX_HOSTS), port = if (port in 1..65535) port else pc.port)
    }

    fun updateHosts(list: List<PairedPc>, key: String, hosts: List<String>, port: Int? = null): List<PairedPc> =
        list.map { if (it.key == key) withHosts(it, hosts, port ?: it.port) else it }

    const val USB = "127.0.0.1"
    private const val MAX_HOSTS = 8
}
