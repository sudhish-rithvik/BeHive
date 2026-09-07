package com.behive.app

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/**
 * Cloud API connection.
 *
 * Configured at build time via BuildConfig values loaded from local.properties:
 *   BEHIVE_API_URL=https://behive.onrender.com
 *   BEHIVE_DEMO_API_KEY=1oHoKr5MKN61Noh-USQGC8M-Vu9Jy0UySOZSvL4Vi8c
 *
 * Do not paste Supabase anon / service_role keys here.
 */
object CloudConfig {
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

    private const val KEY_IS_LOGGED_IN = "is_logged_in"
    private const val KEY_PROFILE_NAME = "profile_name"
    private const val KEY_PROFILE_EMAIL = "profile_email"
    private const val KEY_PROFILE_PLACE = "profile_place"
    private const val KEY_PROFILE_CONTACT = "profile_contact"

    fun isLoggedIn(context: Context): Boolean {
        return prefs(context).getBoolean(KEY_IS_LOGGED_IN, false)
    }

    fun setLoggedIn(context: Context, loggedIn: Boolean) {
        prefs(context).edit().putBoolean(KEY_IS_LOGGED_IN, loggedIn).apply()
    }

    fun getProfileName(context: Context): String {
        return prefs(context).getString(KEY_PROFILE_NAME, "Rithvik S.") ?: "Rithvik S."
    }

    fun getProfileEmail(context: Context): String {
        return prefs(context).getString(KEY_PROFILE_EMAIL, "beekeeper@behive.io") ?: "beekeeper@behive.io"
    }

    fun getProfilePlace(context: Context): String {
        return prefs(context).getString(KEY_PROFILE_PLACE, "Bengaluru, Karnataka, India") ?: "Bengaluru, Karnataka, India"
    }

    fun getProfileContact(context: Context): String {
        return prefs(context).getString(KEY_PROFILE_CONTACT, "+91 98765 43210") ?: "+91 98765 43210"
    }

    fun saveProfile(context: Context, name: String, email: String, place: String, contact: String) {
        prefs(context).edit()
            .putString(KEY_PROFILE_NAME, name.trim())
            .putString(KEY_PROFILE_EMAIL, email.trim())
            .putString(KEY_PROFILE_PLACE, place.trim())
            .putString(KEY_PROFILE_CONTACT, contact.trim())
            .apply()
    }

    fun signOut(context: Context) {
        prefs(context).edit().putBoolean(KEY_IS_LOGGED_IN, false).apply()
    }

    val effectiveUrl: String
        get() = BuildConfig.BEHIVE_API_URL.trim().trimEnd('/')

    val apiKey: String
        get() = BuildConfig.BEHIVE_DEMO_API_KEY.trim()

    val isConfigured: Boolean
        get() = (effectiveUrl.startsWith("https://", ignoreCase = true) || effectiveUrl.startsWith("http://", ignoreCase = true)) && apiKey.isNotEmpty()
}
