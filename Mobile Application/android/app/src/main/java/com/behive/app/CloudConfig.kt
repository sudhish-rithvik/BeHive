package com.behive.app

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/**
 * Cloud API connection.
 *
 * You can either:
 *  1. Paste the FastAPI URL into [BASE_URL] below and rebuild, or
 *  2. Paste it and its API key on the Sign In screen (saved on the device).
 *
 * Example: "https://behive-cloud-api.onrender.com"
 *
 * Do not paste Supabase anon / service_role keys here.
 */
object CloudConfig {
    const val BASE_URL = ""

    // New encrypted store; keeping a different name prevents a crash when an
    // older demo build left an unencrypted SharedPreferences XML behind.
    private const val PREFS = "behive_secure_cloud"
    private const val KEY_URL = "base_url"
    private const val KEY_API_KEY = "api_key"

    @Volatile
    private var cachedUrl: String? = null
    @Volatile
    private var cachedApiKey: String? = null

    private fun prefs(context: Context): SharedPreferences {
        val masterKey = MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        return EncryptedSharedPreferences.create(
            context,
            PREFS,
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    fun init(context: Context) {
        if (cachedUrl == null) {
            cachedUrl = prefs(context)
                .getString(KEY_URL, "") ?: ""
            cachedApiKey = prefs(context)
                .getString(KEY_API_KEY, "") ?: ""
        }
    }

    fun saveConnection(context: Context, url: String, apiKey: String) {
        val cleaned = url.trim().trimEnd('/')
        cachedUrl = cleaned
        cachedApiKey = apiKey.trim()
        prefs(context)
            .edit()
            .putString(KEY_URL, cleaned)
            .putString(KEY_API_KEY, cachedApiKey)
            .apply()
    }

    fun storedUrl(context: Context): String {
        init(context)
        return cachedUrl.orEmpty()
    }

    fun storedApiKey(context: Context): String {
        init(context)
        return cachedApiKey.orEmpty()
    }

    val effectiveUrl: String
        get() {
            val runtime = cachedUrl?.trim().orEmpty()
            return (runtime.ifBlank { BASE_URL }).trim().trimEnd('/')
        }

    val isConfigured: Boolean
        get() = effectiveUrl.startsWith("https://") && cachedApiKey?.isNotBlank() == true

    val apiKey: String
        get() = cachedApiKey.orEmpty()
}
