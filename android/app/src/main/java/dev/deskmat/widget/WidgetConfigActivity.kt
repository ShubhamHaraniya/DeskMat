package dev.deskmat.widget

import android.app.Activity
import android.appwidget.AppWidgetManager
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import dev.deskmat.DeskMatApp
import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.PairedPc
import dev.deskmat.data.store.ShortcutTile
import dev.deskmat.ui.shortcuts.TilePickerList
import kotlinx.coroutines.launch

/** Opens when a DeskMat widget is added: pick the deck button it presses. */
class WidgetConfigActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val widgetId = intent?.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
            ?: AppWidgetManager.INVALID_APPWIDGET_ID
        // Backing out without a pick removes the new widget.
        setResult(Activity.RESULT_CANCELED, Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId))
        if (widgetId == AppWidgetManager.INVALID_APPWIDGET_ID) {
            finish()
            return
        }
        val container = (application as DeskMatApp).container
        setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                Surface(Modifier.fillMaxSize()) {
                    var pc by remember { mutableStateOf<PairedPc?>(null) }
                    var config by remember { mutableStateOf<DeckConfig?>(null) }
                    var loaded by remember { mutableStateOf(false) }
                    val scope = rememberCoroutineScope()
                    LaunchedEffect(Unit) {
                        pc = container.settings.currentPc()?.also { container.connection.select(it) }
                        config = container.connection.config.value
                        loaded = true
                    }
                    Column(
                        Modifier.windowInsetsPadding(WindowInsets.safeDrawing).padding(20.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Text("DeskMat button", style = MaterialTheme.typography.headlineSmall)
                        val current = pc
                        when {
                            !loaded -> Text("Loading…")
                            current == null -> Text("Pair this phone with a PC in the DeskMat app first.")
                            else -> {
                                Text("Pick the button this widget presses on ${current.name}. It works without opening the app.")
                                TilePickerList(config, onPick = { tile ->
                                    scope.launch {
                                        container.settings.setWidgetTile(widgetId, ShortcutTile(current.key, tile.id, tile.label.ifEmpty { tile.id }))
                                        DeckWidget.draw(
                                            this@WidgetConfigActivity, AppWidgetManager.getInstance(this@WidgetConfigActivity),
                                            widgetId, container.settings.widgetTile(widgetId), null,
                                        )
                                        setResult(Activity.RESULT_OK, Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId))
                                        finish()
                                    }
                                })
                            }
                        }
                        TextButton(onClick = { finish() }) { Text("Cancel") }
                    }
                }
            }
        }
    }
}
