package dev.deskmat.data.store

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import android.util.Log
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Encrypts the PC tokens with a key that lives in the Android Keystore, so the token can't be
 * read from a copy of the app's files. Text without the "ks1:" prefix is an older, plain token.
 */
object TokenCrypto {
    private const val ALIAS = "deskmat-token-key"
    private const val PREFIX = "ks1:"
    private const val IV_BYTES = 12

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return generator.generateKey()
    }

    fun isEncrypted(text: String) = text.startsWith(PREFIX)

    /** Falls back to the plain text if the Keystore fails (some old phones have broken ones). */
    fun encrypt(plain: String): String = try {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        PREFIX + Base64.encodeToString(cipher.iv + cipher.doFinal(plain.toByteArray()), Base64.NO_WRAP)
    } catch (e: Exception) {
        Log.w("TokenCrypto", "Keystore unavailable; token kept unencrypted", e)
        plain
    }

    /** null when the text can't be decrypted (the key is gone): the phone must pair again. */
    fun decrypt(text: String): String? {
        if (!isEncrypted(text)) return text
        return try {
            val raw = Base64.decode(text.removePrefix(PREFIX), Base64.NO_WRAP)
            if (raw.size <= IV_BYTES) return null
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, raw, 0, IV_BYTES))
            String(cipher.doFinal(raw, IV_BYTES, raw.size - IV_BYTES))
        } catch (e: Exception) {
            Log.w("TokenCrypto", "Could not decrypt a token", e)
            null
        }
    }
}
