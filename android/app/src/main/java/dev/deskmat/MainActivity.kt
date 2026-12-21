package dev.deskmat

import android.os.Bundle
import android.os.SystemClock
import android.view.MotionEvent
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.SideEffect
import kotlinx.serialization.json.put
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import dev.deskmat.data.model.ThemeSpec
import dev.deskmat.data.net.ConnState
import dev.deskmat.data.store.PinCheck
import dev.deskmat.ui.DeckViewModel
import dev.deskmat.ui.PairedLoad
import dev.deskmat.ui.deck.DeckScreen
import dev.deskmat.ui.deck.IdleOverlay
import dev.deskmat.ui.deck.LocalIconCache
import dev.deskmat.ui.deck.LocalVitals
import dev.deskmat.ui.editor.EditorScreen
import dev.deskmat.ui.editor.EditorViewModel
import dev.deskmat.ui.pairing.PairingScreen
import dev.deskmat.ui.settings.PinDialog
import dev.deskmat.ui.theme.DeskMatTheme
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val vm: DeckViewModel by viewModels()
    private val editor: EditorViewModel by viewModels()
    private var immersive = true

    /** Last touch anywhere on the screen, for dimming an idle deck. */
    private var lastTouch by mutableLongStateOf(SystemClock.elapsedRealtime())
    private var idle by mutableStateOf(false)
    /** The touch that wakes an idle deck must not also press the tile under the finger. */
    private var swallowing = false
    /** The idle mode is the Lock Screen: its own buttons and swipe take the touches (it opens itself). */
    private var lockMode = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val container = (application as DeskMatApp).container
        val icons = container.icons
        val vitals = container.connection.vitals
        setContent {
            val prefs by vm.prefs.collectAsStateWithLifecycle()
            val config by vm.config.collectAsStateWithLifecycle()
            // While editing, the draft's theme is shown so theme changes preview live.
            val theme = editor.state?.draft?.deck?.theme ?: config?.deck?.theme ?: ThemeSpec()
            LaunchedEffect(prefs.keepScreenOn) { applyKeepScreenOn(prefs.keepScreenOn) }
            LaunchedEffect(prefs.immersive) {
                immersive = prefs.immersive
                applyImmersive()
            }
            // Dim (or switch to a moving clock) after the chosen minutes without a touch.
            LaunchedEffect(prefs.idleMinutes) {
                if (prefs.idleMinutes <= 0) {
                    goIdle(false)
                    return@LaunchedEffect
                }
                // Read through snapshotFlow so a touch doesn't recompose the screen.
                snapshotFlow { lastTouch }.collectLatest { touched ->
                    val wait = prefs.idleMinutes * 60_000L - (SystemClock.elapsedRealtime() - touched)
                    if (wait > 0) delay(wait)
                    goIdle(true)
                }
            }
            CompositionLocalProvider(LocalIconCache provides icons, LocalVitals provides vitals) {
                DeskMatTheme(theme) {
                    Box(Modifier.fillMaxSize()) {
                        AppRoot(vm, editor)
                        SideEffect { lockMode = prefs.idleMode == "lock" }
                        val live by vm.live.collectAsStateWithLifecycle()
                        val pairedNow by vm.paired.collectAsStateWithLifecycle()
                        val musicId = remember(config) {
                            config?.profiles?.flatMap { it.pages }?.flatMap { it.tiles }?.firstOrNull {
                                (it.live?.get("source") as? kotlinx.serialization.json.JsonPrimitive)?.content == "now_playing"
                            }?.id
                        }
                        // Fades in when the deck goes idle; the Lock Screen slides up when it opens.
                        androidx.compose.animation.AnimatedVisibility(
                            visible = idle,
                            enter = androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(450)),
                            exit = androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(160)),
                        ) {
                            IdleOverlay(prefs.idleMode, config?.deck, dev.deskmat.ui.deck.LockActions(
                                music = musicId?.let { live[it] },
                                pcName = (pairedNow as? PairedLoad.Ready)?.pc?.name.orEmpty(),
                                onWake = { goIdle(false) },
                                onMedia = { op -> vm.control("media") { put("action", op) } },
                                onTrackpad = { goIdle(false); vm.openTrackpad() },
                                onLockPc = { vm.control("power", "The PC is locked") { put("action", "lock") } },
                            ))
                        }
                    }
                }
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    vm.checkBattery()
                    delay(60_000)
                }
            }
        }
    }

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        if (ev.actionMasked == MotionEvent.ACTION_DOWN) {
            lastTouch = SystemClock.elapsedRealtime()
            if (idle && !lockMode) {
                goIdle(false)
                swallowing = true
            }
        }
        if (swallowing) {
            if (ev.actionMasked == MotionEvent.ACTION_UP || ev.actionMasked == MotionEvent.ACTION_CANCEL) swallowing = false
            return true
        }
        return super.dispatchTouchEvent(ev)
    }

    private fun goIdle(on: Boolean) {
        if (idle == on) return
        idle = on
        window.attributes = window.attributes.apply {
            // The Lock Screen stays readable (dim); the other idle modes go nearly dark.
            screenBrightness = if (on) (if (lockMode) 0.12f else 0.01f) else WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
        }
    }

    override fun onStart() {
        super.onStart()
        lastTouch = SystemClock.elapsedRealtime()
        vm.setForeground(true)
    }

    override fun onStop() {
        vm.setForeground(false)
        super.onStop()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) applyImmersive() // dialogs and the notification shade can bring the bars back
    }

    private fun applyKeepScreenOn(on: Boolean) {
        if (on) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private fun applyImmersive() {
        val controller = WindowInsetsControllerCompat(window, window.decorView)
        if (immersive) {
            controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            controller.hide(WindowInsetsCompat.Type.systemBars())
        } else {
            controller.show(WindowInsetsCompat.Type.systemBars())
        }
    }
}

@Composable
private fun AppRoot(vm: DeckViewModel, editor: EditorViewModel) {
    val paired by vm.paired.collectAsStateWithLifecycle()
    val conn by vm.connState.collectAsStateWithLifecycle()
    val addingPc by vm.addingPc.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    var pinForPage by remember { mutableStateOf<Int?>(null) }
    var pinError by remember { mutableStateOf<String?>(null) }

    when (val p = paired) {
        PairedLoad.Loading -> Box(Modifier.fillMaxSize().background(Color.Black))
        is PairedLoad.Ready -> {
            val pc = p.pc
            val screen = when {
                pc == null -> "pair"
                addingPc -> "add"
                editor.state != null -> "edit"
                else -> "deck"
            }
            // A soft fade between the home screen, editing and pairing instead of a hard cut.
            androidx.compose.animation.Crossfade(screen, animationSpec = androidx.compose.animation.core.tween(220), label = "screen") { shown ->
            when {
                shown == "pair" || pc == null -> PairingScreen(vm)
                shown == "add" -> PairingScreen(vm, onCancel = vm::cancelAddingPc)
                shown == "edit" -> EditorScreen(editor, connected = conn is ConnState.Connected)
                else -> DeckScreen(vm, pc, onEdit = { page ->
                    val cfg = vm.config.value
                    if (cfg != null) {
                        if (vm.hasEditPin.value) {
                            pinError = null
                            pinForPage = page
                        } else {
                            editor.begin(cfg, vm.shownProfileId.value, page)
                        }
                    }
                }, onEditTile = { page, tileId ->
                    val cfg = vm.config.value
                    if (cfg != null) {
                        if (vm.hasEditPin.value) {
                            pinError = null
                            pinForPage = page
                        } else {
                            editor.begin(cfg, vm.shownProfileId.value, page)
                            editor.select(tileId, inspect = true)
                        }
                    }
                })
            }
            }
        }
    }

    pinForPage?.let { page ->
        PinDialog(
            title = "Editing is locked",
            message = "Enter the PIN to edit the layout.",
            error = pinError,
            onSubmit = { pin ->
                scope.launch {
                    val cfg = vm.config.value
                    when (val r = vm.checkEditPin(pin)) {
                        PinCheck.Ok -> {
                            pinForPage = null
                            if (cfg != null) editor.begin(cfg, vm.shownProfileId.value, page)
                        }
                        is PinCheck.Wrong -> pinError = if (r.triesLeft == 1) "Wrong PIN. 1 more try before a lockout."
                            else "Wrong PIN. ${r.triesLeft} more tries before a lockout."
                        is PinCheck.Locked -> {
                            val minutes = ((r.untilMs - System.currentTimeMillis() + 59_999) / 60_000).coerceAtLeast(1)
                            pinError = "Too many wrong PINs. Try again in $minutes minute${if (minutes == 1L) "" else "s"}."
                        }
                    }
                }
            },
            onDismiss = { pinForPage = null },
        )
    }
}
