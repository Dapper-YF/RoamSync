package com.roamsync.app.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class DeviceAccount(val id: String, val kind: String, val identifier: String, val testAccount: Boolean)

data class DeviceAccountState(
    val account: DeviceAccount? = null,
    val restoring: Boolean = false,
    val expired: Boolean = false,
    val registrationEnabled: Boolean = false,
    val recoveryEnabled: Boolean = false,
    val clearDataEnabled: Boolean = false,
)

class DeviceApiError(val status: Int, val code: String, val field: String?, message: String) : IllegalStateException(message)

/** Only ciphertext is written to preferences. The endpoint is authenticated associated data. */
internal class DeviceTokenStore(context: Context) {
    private val prefs = context.getSharedPreferences("device_account_token", Context.MODE_PRIVATE)
    private val alias = "${context.packageName}.account.v1"

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        return (store.getKey(alias, null) as? SecretKey) ?: KeyGenerator
            .getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
            .apply {
                init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .build())
            }.generateKey()
    }

    fun read(endpoint: String): String? {
        val value = prefs.getString(endpoint, null) ?: return null
        return runCatching {
            val (iv, data) = value.split('.', limit = 2)
            Cipher.getInstance("AES/GCM/NoPadding").apply {
                init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, Base64.decode(iv, Base64.NO_WRAP)))
                updateAAD(endpoint.toByteArray(Charsets.UTF_8))
            }.doFinal(Base64.decode(data, Base64.NO_WRAP)).toString(Charsets.UTF_8)
        }.getOrElse { clear(endpoint); null }
    }

    fun write(endpoint: String, token: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.ENCRYPT_MODE, key())
            updateAAD(endpoint.toByteArray(Charsets.UTF_8))
        }
        val iv = Base64.encodeToString(cipher.iv, Base64.NO_WRAP)
        val data = Base64.encodeToString(cipher.doFinal(token.toByteArray(Charsets.UTF_8)), Base64.NO_WRAP)
        check(prefs.edit().putString(endpoint, "$iv.$data").commit()) { "无法安全保存设备会话，请重试" }
    }

    fun clear(endpoint: String) { prefs.edit().remove(endpoint).commit() }
}
