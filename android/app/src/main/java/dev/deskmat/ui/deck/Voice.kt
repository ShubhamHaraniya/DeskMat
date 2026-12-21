package dev.deskmat.ui.deck

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.unit.dp
import java.util.Locale

/**
 * Talking to DeskMat from the phone: Android's own speech recognition (on the phone itself where Android offers
 * that, Android 12 and later), with the words appearing as you speak. Only for the length of one command.
 * Create it, set [onFinal], then [start]; everything happens on the main thread.
 */
class PhoneSpeech(private val context: Context) {
    var listening by mutableStateOf(false)
        private set
    var partial by mutableStateOf("")
        private set
    var level by mutableFloatStateOf(0f)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var onFinal: (String) -> Unit = {}

    private var recognizer: SpeechRecognizer? = null
    private var onDevice = false

    fun available(): Boolean = SpeechRecognizer.isRecognitionAvailable(context) ||
        (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context))

    fun start(preferOnDevice: Boolean = true) {
        stop()
        error = null
        partial = ""
        onDevice = preferOnDevice && Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
        val r = runCatching {
            if (onDevice && Build.VERSION.SDK_INT >= 31) SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
            else SpeechRecognizer.createSpeechRecognizer(context)
        }.getOrElse {
            error = "Speech recognition isn't available on this phone."
            return
        }
        recognizer = r
        r.setRecognitionListener(listener)
        val lang = Locale.getDefault().takeIf { it.language == "en" }?.toLanguageTag() ?: "en-US"
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang)
            putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
        }
        listening = true
        runCatching { r.startListening(intent) }.onFailure {
            listening = false
            error = "Speech recognition couldn't start."
        }
    }

    fun stop() {
        recognizer?.let { runCatching { it.cancel(); it.destroy() } }
        recognizer = null
        listening = false
        level = 0f
    }

    private val listener = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {
            level = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)
        }
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {
            level = 0f
        }
        override fun onEvent(eventType: Int, params: Bundle?) {}

        override fun onPartialResults(partialResults: Bundle?) {
            partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                ?.takeIf { it.isNotBlank() }?.let { partial = it }
        }

        override fun onResults(results: Bundle?) {
            val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty().trim()
            stop()
            if (text.isEmpty()) error = "I didn't catch that." else {
                partial = text
                onFinal(text)
            }
        }

        override fun onError(code: Int) {
            val retry = onDevice && code in listOf(12, 13)          // language not supported / not downloaded yet
            stop()
            if (retry) {
                start(preferOnDevice = false)
                return
            }
            error = when (code) {
                SpeechRecognizer.ERROR_NO_MATCH -> "I didn't catch that."
                SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "I didn't hear anything."
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "DeskMat needs the microphone permission."
                SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT ->
                    "Speech recognition on this phone needs the internet."
                SpeechRecognizer.ERROR_AUDIO -> "The microphone is busy."
                else -> "Speech recognition stopped (error $code)."
            }
        }
    }
}

private val KEY_COLORS = listOf(Color(0xFF0A84FF), Color(0xFF30D158), Color(0xFFFFD60A), Color(0xFFFF453A))

/** The four key colours running round the edge of the screen while the phone listens. */
@Composable
fun ListeningGlow(level: Float, modifier: Modifier = Modifier) {
    val t = rememberInfiniteTransition(label = "glow")
    val phase by t.animateFloat(0f, 1f, infiniteRepeatable(tween(2600, easing = LinearEasing), RepeatMode.Restart), label = "phase")
    Box(
        modifier.fillMaxSize().drawBehind {
            fun at(x: Float): Color {
                val p = ((x - phase) % 1f + 1f) % 1f * KEY_COLORS.size
                val i = p.toInt() % KEY_COLORS.size
                return lerp(KEY_COLORS[i], KEY_COLORS[(i + 1) % KEY_COLORS.size], p - p.toInt())
            }
            val stops = (0..16).map { k -> k / 16f to at(k / 16f) }.toTypedArray()
            val brush = Brush.sweepGradient(*stops, center = center)
            val r = CornerRadius(34.dp.toPx())
            val wide = (10 + 10 * level).dp.toPx()
            drawRoundRect(brush, cornerRadius = r, style = Stroke(wide), alpha = 0.28f)
            drawRoundRect(brush, cornerRadius = r, style = Stroke(4.dp.toPx()), alpha = 0.95f)
        },
    )
}
