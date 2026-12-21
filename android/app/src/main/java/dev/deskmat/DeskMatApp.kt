package dev.deskmat

import android.app.Application
import dev.deskmat.data.net.DeckConnection
import dev.deskmat.data.net.PairingClient
import dev.deskmat.data.store.ConfigCache
import dev.deskmat.data.store.IconCache
import dev.deskmat.data.store.SettingsStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/** Hand-wired dependencies (small enough that a DI framework would only add weight). */
class AppContainer(app: Application) {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    val settings = SettingsStore(app)
    val cache = ConfigCache(app.filesDir)
    val icons = IconCache(app.filesDir)
    val connection = DeckConnection(scope, cache, icons).also { conn ->
        conn.onHosts = { key, hosts, port -> settings.updateHosts(key, hosts, port) }
    }
    val pairing = PairingClient()

    init {
        scope.launch { settings.migrate() }
        // When the phone's Wi-Fi (or any network) comes back, try the PC at once instead of waiting.
        runCatching {
            val cm = app.getSystemService(android.net.ConnectivityManager::class.java)
            cm?.registerDefaultNetworkCallback(object : android.net.ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: android.net.Network) = connection.kick()
                override fun onCapabilitiesChanged(network: android.net.Network, caps: android.net.NetworkCapabilities) = connection.kick()
            })
        }
    }
}

class DeskMatApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}
