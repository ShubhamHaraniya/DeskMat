package dev.deskmat.ui.theme

import android.os.Build
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import dev.deskmat.data.model.ThemeColors
import dev.deskmat.data.model.ThemeSpec

/** The handful of colours the deck itself uses. Tiles fall back to these when they set no colour. */
data class DeckColors(
    val background: Color,
    val tile: Color,
    val text: Color,
    val accent: Color,
) {
    val isLight: Boolean get() = background.luminance() > 0.5f
}

val AmoledColors = DeckColors(Color(0xFF000000), Color(0xFF1C1C1E), Color(0xFFFFFFFF), Color(0xFF0A84FF))
val DarkColors = DeckColors(Color(0xFF151517), Color(0xFF2C2C2E), Color(0xFFFFFFFF), Color(0xFF0A84FF))
val LightColors = DeckColors(Color(0xFFF2F2F7), Color(0xFFFFFFFF), Color(0xFF1C1C1E), Color(0xFF007AFF))

/** Text sizes of iOS (Large Title 34, Title 22, Headline and Body 17, Subheadline 15, Footnote 13). */
val IosTypography = androidx.compose.material3.Typography(
    displaySmall = androidx.compose.ui.text.TextStyle(fontSize = 34.sp, fontWeight = FontWeight.Bold, lineHeight = 41.sp),
    headlineMedium = androidx.compose.ui.text.TextStyle(fontSize = 28.sp, fontWeight = FontWeight.Bold, lineHeight = 34.sp),
    headlineSmall = androidx.compose.ui.text.TextStyle(fontSize = 22.sp, fontWeight = FontWeight.Bold, lineHeight = 28.sp),
    titleLarge = androidx.compose.ui.text.TextStyle(fontSize = 20.sp, fontWeight = FontWeight.SemiBold, lineHeight = 25.sp),
    titleMedium = androidx.compose.ui.text.TextStyle(fontSize = 17.sp, fontWeight = FontWeight.SemiBold, lineHeight = 22.sp),
    titleSmall = androidx.compose.ui.text.TextStyle(fontSize = 15.sp, fontWeight = FontWeight.SemiBold, lineHeight = 20.sp),
    bodyLarge = androidx.compose.ui.text.TextStyle(fontSize = 17.sp, lineHeight = 22.sp),
    bodyMedium = androidx.compose.ui.text.TextStyle(fontSize = 15.sp, lineHeight = 20.sp),
    bodySmall = androidx.compose.ui.text.TextStyle(fontSize = 13.sp, lineHeight = 18.sp),
    labelLarge = androidx.compose.ui.text.TextStyle(fontSize = 17.sp, fontWeight = FontWeight.Medium, lineHeight = 22.sp),
    labelMedium = androidx.compose.ui.text.TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Medium, lineHeight = 18.sp),
    labelSmall = androidx.compose.ui.text.TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium, lineHeight = 13.sp),
)

/** Rounder corners everywhere, like iOS sheets and cards. */
val DeskMatShapes = Shapes(
    extraSmall = RoundedCornerShape(8.dp), small = RoundedCornerShape(12.dp), medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(22.dp), extraLarge = RoundedCornerShape(28.dp),
)

val LocalDeckColors = staticCompositionLocalOf { AmoledColors }

/** Material You colours come from the wallpaper and need Android 12 (API 31) or newer. */
fun dynamicColorAvailable(): Boolean = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S

@Composable
fun resolveDeckColors(theme: ThemeSpec): DeckColors = when (theme.mode) {
    "dark" -> DarkColors
    "light" -> LightColors
    "custom" -> customColors(theme.custom)
    "dynamic" -> if (dynamicColorAvailable()) {
        val s = dynamicDarkColorScheme(LocalContext.current)
        DeckColors(s.background, s.surfaceVariant, s.onSurfaceVariant, s.primary)
    } else {
        DarkColors
    }
    else -> AmoledColors
}

fun customColors(c: ThemeColors) = DeckColors(
    background = parseHexColor(c.background, AmoledColors.background),
    tile = parseHexColor(c.tile, AmoledColors.tile),
    text = parseHexColor(c.text, AmoledColors.text),
    accent = parseHexColor(c.accent, AmoledColors.accent),
)

/** Black or white, whichever reads better on [c]. */
fun contentColorFor(c: Color): Color = if (c.luminance() > 0.5f) Color(0xFF111111) else Color.White

@Composable
fun DeskMatTheme(theme: ThemeSpec = ThemeSpec(), content: @Composable () -> Unit) {
    val deck = resolveDeckColors(theme)
    val onAccent = contentColorFor(deck.accent)
    val scheme = if (deck.isLight) {
        lightColorScheme(
            primary = deck.accent, onPrimary = onAccent, secondary = deck.accent,
            background = deck.background, surface = Color.White, onSurface = Color.Black, onBackground = deck.text,
            surfaceVariant = Color(0xFFE5E5EA), onSurfaceVariant = Color(0xFF8A8A8E), outline = Color(0xFFC6C6C8),
            outlineVariant = Color(0xFFD1D1D6), error = Color(0xFFFF3B30),
            surfaceContainerLowest = Color.White, surfaceContainerLow = Color(0xFFF2F2F7), surfaceContainer = Color(0xFFF2F2F7),
            surfaceContainerHigh = Color(0xFFF7F7F7), surfaceContainerHighest = Color(0xFFE5E5EA),
            secondaryContainer = deck.accent.copy(alpha = 0.16f), onSecondaryContainer = Color.Black,
            primaryContainer = deck.accent.copy(alpha = 0.16f), onPrimaryContainer = Color.Black,
        )
    } else {
        darkColorScheme(
            primary = deck.accent, onPrimary = onAccent, secondary = deck.accent,
            background = deck.background, surface = Color(0xFF1C1C1E), onSurface = Color.White,
            surfaceVariant = Color(0xFF2C2C2E), onBackground = Color.White, error = Color(0xFFFF453A),
            surfaceContainerLow = Color(0xFF1C1C1E), surfaceContainer = Color(0xFF1C1C1E), surfaceContainerHigh = Color(0xFF2C2C2E),
            surfaceContainerLowest = Color.Black, surfaceContainerHighest = Color(0xFF3A3A3C),
            onSurfaceVariant = Color(0xFF8D8D93), outline = Color(0xFF545458), outlineVariant = Color(0xFF38383A),
            secondaryContainer = deck.accent.copy(alpha = 0.28f), onSecondaryContainer = Color.White,
            primaryContainer = deck.accent.copy(alpha = 0.28f), onPrimaryContainer = Color.White,
        )
    }
    CompositionLocalProvider(LocalDeckColors provides deck) {
        MaterialTheme(colorScheme = scheme, shapes = DeskMatShapes, typography = IosTypography, content = content)
    }
}

fun parseHexColor(hex: String?, fallback: Color): Color {
    if (hex.isNullOrBlank()) return fallback
    return try {
        Color(android.graphics.Color.parseColor(hex.trim()))
    } catch (e: IllegalArgumentException) {
        fallback
    }
}

/** "#RRGGBB" (or "#AARRGGBB" when not opaque) for storing in the config. */
fun Color.toHex(): String {
    val argb = android.graphics.Color.argb(
        (alpha * 255).toInt(), (red * 255).toInt(), (green * 255).toInt(), (blue * 255).toInt(),
    )
    return if (alpha >= 0.999f) String.format("#%06X", argb and 0xFFFFFF) else String.format("#%08X", argb)
}
