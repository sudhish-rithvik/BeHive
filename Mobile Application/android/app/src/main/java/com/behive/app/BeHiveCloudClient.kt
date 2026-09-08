package com.behive.app

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/**
 * Reads/writes BeHive telemetry through the FastAPI service,
 * which stores data in Supabase PostgreSQL.
 */
object BeHiveCloudClient {

    suspend fun fetchTelemetry(
        nodeId: String = "BEHIVE-001",
        timeRange: String = "24h",
        status: String = "All",
        anomaliesOnly: Boolean = false,
        search: String = "",
    ): List<HistoricalReading> = withContext(Dispatchers.IO) {
        val query = buildString {
            append("time_range=${enc(timeRange)}")
            append("&status=${enc(status)}")
            append("&anomalies_only=$anomaliesOnly")
            if (search.isNotBlank()) append("&search=${enc(search)}")
        }
        val json = get("/api/nodes/${enc(nodeId)}/telemetry?$query")
        val rows = json.optJSONArray("telemetry") ?: return@withContext emptyList()
        buildList {
            for (i in 0 until rows.length()) {
                val row = rows.getJSONObject(i)
                val brood = row.optDouble("brood_temp", 0.0)
                val humidity = row.optDouble("humidity", 0.0)
                add(
                    HistoricalReading(
                        dateTime = row.optString("display_time", ""),
                        relative = row.optString("timestamp_utc", ""),
                        broodTemp = brood.toString(),
                        humidity = humidity.toInt().toString(),
                        aiScore = row.optDouble("ai_score", 0.0).toFloat(),
                        status = row.optString("status", "Normal"),
                    )
                )
            }
        }
    }

    suspend fun fetchAlerts(
        nodeId: String = "BEHIVE-001",
        severityFilter: String = "All",
    ): List<AlertEvent> = withContext(Dispatchers.IO) {
        val json = get("/api/alerts/${enc(nodeId)}")
        val rows = json.optJSONArray("alerts") ?: return@withContext emptyList()
        buildList {
            for (i in 0 until rows.length()) {
                val row = rows.getJSONObject(i)
                val severity = row.optString("severity", "Normal")
                if (severityFilter != "All" && severity != severityFilter) continue
                add(
                    AlertEvent(
                        id = row.optString("id", ""),
                        severity = severity,
                        title = row.optString("title", ""),
                        detail = row.optString("detail", ""),
                        time = row.optString("timestamp_utc", ""),
                    )
                )
            }
        }
    }

    suspend fun acknowledgeAlert(alertId: String, note: String) = withContext(Dispatchers.IO) {
        post(
            "/api/alerts/${enc(alertId)}/ack",
            """{"operator_note":${JSONObject.quote(note)}}""",
        )
    }

    suspend fun exportCsv(): String = withContext(Dispatchers.IO) {
        rawGet("/api/export.csv")
    }

    private fun get(path: String): JSONObject = JSONObject(rawGet(path))

    private fun rawGet(path: String): String {
        return try {
            val conn = open(path, "GET")
            try {
                conn.inputStream.bufferedReader().use { it.readText() }
            } finally {
                conn.disconnect()
            }
        } catch (e: Exception) {
            android.util.Log.e("BeHiveCloudClient", "GET $path failed: ${e.message}", e)
            throw e
        }
    }

    private fun post(path: String, body: String): JSONObject {
        return try {
            val conn = open(path, "POST")
            try {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.bufferedWriter().use { it.write(body) }
                JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
            } finally {
                conn.disconnect()
            }
        } catch (e: Exception) {
            android.util.Log.e("BeHiveCloudClient", "POST $path failed: ${e.message}", e)
            throw e
        }
    }

    private fun open(path: String, method: String): HttpURLConnection {
        val fullUrl = CloudConfig.effectiveUrl + path
        val url = URL(fullUrl)
        return (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 8000
            readTimeout = 20000
            requestMethod = method
            setRequestProperty("Accept", "application/json")
            setRequestProperty("X-API-Key", CloudConfig.apiKey)
        }
    }

    suspend fun startDemoSession(nodeId: String = "BEHIVE-001", timeScale: Float = 1.0f): JSONObject = withContext(Dispatchers.IO) {
        post(
            "/api/demo/start",
            """{"node_id":${JSONObject.quote(nodeId)},"speed":$timeScale}"""
        )
    }

    suspend fun resetDemoSession(nodeId: String = "BEHIVE-001", timeScale: Float = 1.0f): JSONObject = withContext(Dispatchers.IO) {
        post(
            "/api/demo/reset",
            """{"node_id":${JSONObject.quote(nodeId)},"speed":$timeScale}"""
        )
    }

    suspend fun deleteDemoSession(nodeId: String = "BEHIVE-001"): JSONObject = withContext(Dispatchers.IO) {
        delete("/api/demo/node/${enc(nodeId)}")
    }

    suspend fun getDemoStatus(nodeId: String = "BEHIVE-001"): JSONObject = withContext(Dispatchers.IO) {
        get("/api/demo/status?node_id=${enc(nodeId)}")
    }

    private fun delete(path: String): JSONObject {
        val conn = open(path, "DELETE")
        return try {
            JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
        } finally {
            conn.disconnect()
        }
    }

    private fun enc(value: String): String =
        URLEncoder.encode(value, "UTF-8")
}

