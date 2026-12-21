package dev.deskmat.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.view.View
import android.widget.RemoteViews
import dev.deskmat.DeskMatApp
import dev.deskmat.R
import dev.deskmat.data.net.OneShotPress
import dev.deskmat.data.store.ShortcutTile
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * A 1x1 (resizable) home-screen button that presses one deck tile on the PC, without opening the app.
 * The tile is picked in [WidgetConfigActivity] when the widget is added.
 */
class DeckWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, appWidgetIds: IntArray) {
        val pending = goAsync()
        scope.launch {
            try {
                val settings = (context.applicationContext as DeskMatApp).container.settings
                appWidgetIds.forEach { id -> draw(context, manager, id, settings.widgetTile(id), null) }
            } finally {
                pending.finish()
            }
        }
    }

    override fun onDeleted(context: Context, appWidgetIds: IntArray) {
        val pending = goAsync()
        scope.launch {
            try {
                val settings = (context.applicationContext as DeskMatApp).container.settings
                appWidgetIds.forEach { settings.setWidgetTile(it, null) }
            } finally {
                pending.finish()
            }
        }
    }

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != ACTION_PRESS) {
            super.onReceive(context, intent)
            return
        }
        val id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
        if (id == AppWidgetManager.INVALID_APPWIDGET_ID) return
        val pending = goAsync()
        scope.launch {
            val manager = AppWidgetManager.getInstance(context)
            val container = (context.applicationContext as DeskMatApp).container
            try {
                val shortcut = container.settings.widgetTile(id)
                val pc = shortcut?.let { container.settings.pcByKey(it.pc) }
                if (shortcut == null || pc == null) {
                    draw(context, manager, id, shortcut, "!")
                    return@launch
                }
                draw(context, manager, id, shortcut, "…")
                val result = OneShotPress.press(pc, container.settings.deviceId(), shortcut.tile, timeoutMs = 7_000)
                draw(context, manager, id, shortcut, if (result is OneShotPress.Result.Ok) "✓" else "!")
                delay(1_500)
                draw(context, manager, id, shortcut, null)
            } finally {
                pending.finish()
            }
        }
    }

    companion object {
        const val ACTION_PRESS = "dev.deskmat.widget.PRESS"
        private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

        /** Draws one widget; [status] is a short mark shown in its corner (…, ✓ or !). */
        fun draw(context: Context, manager: AppWidgetManager, id: Int, tile: ShortcutTile?, status: String?) {
            val views = RemoteViews(context.packageName, R.layout.widget_tile)
            views.setTextViewText(R.id.widget_label, tile?.label ?: "Tap to set up")
            views.setTextViewText(R.id.widget_status, status ?: "")
            views.setViewVisibility(R.id.widget_status, if (status == null) View.GONE else View.VISIBLE)
            val intent = if (tile != null) {
                Intent(context, DeckWidget::class.java).setAction(ACTION_PRESS)
                    .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id)
                    .let { PendingIntent.getBroadcast(context, id, it, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE) }
            } else {
                Intent(context, WidgetConfigActivity::class.java)
                    .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    .let { PendingIntent.getActivity(context, id, it, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE) }
            }
            views.setOnClickPendingIntent(R.id.widget_root, intent)
            manager.updateAppWidget(id, views)
        }

        /** Redraws every DeskMat widget (after a tile was picked, say). */
        fun refreshAll(context: Context) {
            val manager = AppWidgetManager.getInstance(context)
            val ids = manager.getAppWidgetIds(ComponentName(context, DeckWidget::class.java))
            context.sendBroadcast(
                Intent(context, DeckWidget::class.java).setAction(AppWidgetManager.ACTION_APPWIDGET_UPDATE)
                    .putExtra(AppWidgetManager.EXTRA_APPWIDGET_IDS, ids),
            )
        }
    }
}
