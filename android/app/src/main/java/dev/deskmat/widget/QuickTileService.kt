package dev.deskmat.widget

import android.app.PendingIntent
import android.content.Intent
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import dev.deskmat.DeskMatApp
import dev.deskmat.MainActivity
import dev.deskmat.data.net.OneShotPress
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

/**
 * The DeskMat button in the quick settings panel: presses the deck tile chosen in the app's settings.
 * On a locked phone it asks to unlock first. Without a tile chosen it opens the app.
 */
class QuickTileService : TileService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var busy = false

    override fun onStartListening() {
        super.onStartListening()
        scope.launch { show(null) }
    }

    override fun onClick() {
        super.onClick()
        if (busy) return
        if (isLocked) unlockAndRun { pressNow() } else pressNow()
    }

    private fun pressNow() {
        scope.launch {
            val container = (application as DeskMatApp).container
            val shortcut = container.settings.quickTile.first()
            val pc = shortcut?.let { container.settings.pcByKey(it.pc) }
            if (shortcut == null || pc == null) {
                openApp()
                return@launch
            }
            busy = true
            try {
                show("Pressing…", Tile.STATE_ACTIVE)
                val result = OneShotPress.press(pc, container.settings.deviceId(), shortcut.tile)
                show(
                    when (result) {
                        is OneShotPress.Result.Ok -> result.message ?: "Done"
                        is OneShotPress.Result.Failed -> result.message
                    },
                    Tile.STATE_INACTIVE,
                )
                delay(2_000)
                show(null)
            } finally {
                busy = false
            }
        }
    }

    private suspend fun show(status: String?, state: Int = Tile.STATE_INACTIVE) {
        val tile = qsTile ?: return
        val shortcut = (application as DeskMatApp).container.settings.quickTile.first()
        tile.label = shortcut?.label ?: "DeskMat"
        tile.state = if (shortcut == null) Tile.STATE_INACTIVE else state
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            tile.subtitle = status ?: if (shortcut == null) "Choose a button in the app" else "DeskMat"
        }
        tile.updateTile()
    }

    private fun openApp() {
        val intent = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startActivityAndCollapse(PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_IMMUTABLE))
        } else {
            @Suppress("DEPRECATION")
            startActivityAndCollapse(intent)
        }
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }
}
