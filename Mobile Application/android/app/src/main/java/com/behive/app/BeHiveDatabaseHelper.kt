package com.behive.app

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale
import java.util.TimeZone
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/**
 * BeHive SQLite Database Helper
 * Built-in local relational database for offline-first autonomous operation
 * in compliance with IEEE HART HardwAIre Phase 2 Specification.
 *
 * Pre-seeds all historical telemetry, node status, alerts, and system configuration.
 */
class BeHiveDatabaseHelper(context: Context) : SQLiteOpenHelper(context, DATABASE_NAME, null, DATABASE_VERSION) {

    companion object {
        const val DATABASE_NAME = "behive.db"
        const val DATABASE_VERSION = 2

        // Tables
        const val TABLE_NODES = "nodes"
        const val TABLE_TELEMETRY = "telemetry"
        const val TABLE_ALERTS = "alerts"
        const val TABLE_SYSTEM = "system_info"
    }

    override fun onCreate(db: SQLiteDatabase) {
        // 1. Nodes Table
        db.execSQL("""
            CREATE TABLE $TABLE_NODES (
                node_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                overall_status TEXT NOT NULL,
                brood_temp REAL,
                ai_score REAL,
                battery_pct INTEGER,
                battery_mv INTEGER,
                signal_dbm INTEGER,
                snr_db REAL,
                last_updated TEXT,
                connection_status TEXT,
                is_paired INTEGER DEFAULT 0
            )
        """.trimIndent())

        // 2. Historical Telemetry Table
        db.execSQL("""
            CREATE TABLE $TABLE_TELEMETRY (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id TEXT,
                timestamp TEXT,
                relative_time TEXT,
                brood_temp REAL,
                humidity REAL,
                ambient_temp REAL,
                ai_score REAL,
                pressure REAL,
                gas_resistance REAL,
                status TEXT
            )
        """.trimIndent())

        // 3. Alerts Table
        db.execSQL("""
            CREATE TABLE $TABLE_ALERTS (
                id TEXT PRIMARY KEY,
                node_id TEXT,
                severity TEXT,
                title TEXT,
                detail TEXT,
                timestamp TEXT,
                is_acknowledged INTEGER DEFAULT 0,
                operator_note TEXT
            )
        """.trimIndent())

        // 4. System Info Table
        db.execSQL("""
            CREATE TABLE $TABLE_SYSTEM (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """.trimIndent())

        // Pre-seed Dummy Data
        seedInitialData(db)
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        db.execSQL("DROP TABLE IF EXISTS $TABLE_NODES")
        db.execSQL("DROP TABLE IF EXISTS $TABLE_TELEMETRY")
        db.execSQL("DROP TABLE IF EXISTS $TABLE_ALERTS")
        db.execSQL("DROP TABLE IF EXISTS $TABLE_SYSTEM")
        onCreate(db)
    }

    private fun seedInitialData(db: SQLiteDatabase) {
        // Seed Primary Node
        val nodeValues = ContentValues().apply {
            put("node_id", "BEHIVE-001")
            put("name", "Main Hive")
            put("overall_status", "Normal")
            put("brood_temp", 34.7)
            put("ai_score", 0.12)
            put("battery_pct", 87)
            put("battery_mv", 3910)
            put("signal_dbm", -82)
            put("snr_db", 9.2)
            put("last_updated", "2 min ago (14:30 UTC)")
            put("connection_status", "Connected via LoRa (868 MHz)")
            put("is_paired", 0) // Starts as 0 so new user sees Add Node; gets set to 1 on pair
        }
        db.insert(TABLE_NODES, null, nodeValues)

        // One hourly aggregate for every hour in the preceding 30 days.
        // Raw packets may arrive every 30–45 seconds, but are never stored here.
        val utc = TimeZone.getTimeZone("UTC")
        val now = Calendar.getInstance(utc).apply {
            set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }
        val displayFormatter = SimpleDateFormat("MMM d, HH:00", Locale.US).apply { timeZone = utc }
        for (hoursAgo in 719 downTo 0) {
            val sample = (now.clone() as Calendar).apply { add(Calendar.HOUR_OF_DAY, -hoursAgo) }
            val hour = sample.get(Calendar.HOUR_OF_DAY)
            val day = sample.get(Calendar.DAY_OF_MONTH)
            var brood = 34.6 + 0.15 * sin(2 * PI * hour / 24.0)
            val humidity = 68.0 - 5.0 * sin(2 * PI * (hour - 8) / 24.0)
            val ambient = 24.0 + 7.0 * sin(2 * PI * (hour - 8) / 24.0)
            val pressure = 1012.8 + 1.5 * sin(2 * PI * (day % 7) / 7.0)
            val gas = 42.1 + 2.0 * cos(2 * PI * hour / 24.0)
            var aiScore = 0.10 + 0.05 * sin(hour.toDouble())
            var readingStatus = "Normal"
            if (hoursAgo == 4 || hoursAgo == 5) {
                brood = if (hoursAgo == 4) 31.7 else 32.2; aiScore = if (hoursAgo == 4) 0.94 else 0.82; readingStatus = "Critical"
            } else if (hoursAgo == 26 || hoursAgo == 72) {
                brood = if (hoursAgo == 26) 33.8 else 33.9; aiScore = if (hoursAgo == 26) 0.68 else 0.64; readingStatus = "Warning"
            }
            val cv = ContentValues().apply {
                put("node_id", "BEHIVE-001")
                put("timestamp", displayFormatter.format(sample.time))
                put("relative_time", if (hoursAgo == 0) "Just now" else "$hoursAgo h ago")
                put("brood_temp", brood)
                put("humidity", humidity)
                put("ambient_temp", ambient)
                put("ai_score", aiScore)
                put("pressure", pressure)
                put("gas_resistance", gas)
                put("status", readingStatus)
            }
            db.insert(TABLE_TELEMETRY, null, cv)
        }

        // Seed Alerts
        val alerts: List<Array<Any>> = listOf(
            arrayOf<Any>("1", "BEHIVE-001", "Critical", "Rapid Temperature Drop", "31.7°C • AI Anomaly Score: 0.94 • Inspect hive immediately", "Sep 5, 14:32", 0, ""),
            arrayOf<Any>("2", "BEHIVE-001", "Warning", "Unusual Thermal Variation", "33.8°C • AI Anomaly Score: 0.68 • Transient draft detected", "Sep 4, 11:15", 0, ""),
            arrayOf<Any>("3", "BEHIVE-001", "Normal", "Hive Returned to Normal", "34.6°C • AI Anomaly Score: 0.12 • Homeostasis recovered", "Sep 3, 08:00", 1, "Verified cluster active")
        )

        for (a in alerts) {
            val cv = ContentValues().apply {
                put("id", a[0] as String)
                put("node_id", a[1] as String)
                put("severity", a[2] as String)
                put("title", a[3] as String)
                put("detail", a[4] as String)
                put("timestamp", a[5] as String)
                put("is_acknowledged", a[6] as Int)
                put("operator_note", a[7] as String)
            }
            db.insert(TABLE_ALERTS, null, cv)
        }

        // Seed System Info
        val sysConfig = mapOf(
            "Node ID" to "BEHIVE-001",
            "Firmware Version" to "1.0.0 (ESP32-C3)",
            "AI Model" to "BeHive AI v1.0 (TinyML INT8)",
            "Model Architecture" to "24-8-3-8-24 Autoencoder (3.4 KB)",
            "Gateway Status" to "Online (Local SQLite WAL)",
            "Last Boot" to "Sep 3, 2026",
            "Uptime" to "48 Hours 24 Mins",
            "IEEE Challenge" to "HART HardwAIre Phase 2"
        )
        for ((k, v) in sysConfig) {
            val cv = ContentValues().apply {
                put("key", k)
                put("value", v)
            }
            db.insert(TABLE_SYSTEM, null, cv)
        }
    }

    // ========================================================================
    // DATABASE QUERY / MUTATION METHODS
    // ========================================================================

    fun isNodePaired(nodeId: String = "BEHIVE-001"): Boolean {
        val db = readableDatabase
        val cursor = db.rawQuery("SELECT is_paired FROM $TABLE_NODES WHERE node_id = ?", arrayOf(nodeId))
        var paired = false
        if (cursor.moveToFirst()) {
            paired = cursor.getInt(0) == 1
        }
        cursor.close()
        return paired
    }

    fun setNodePaired(nodeId: String = "BEHIVE-001", isPaired: Boolean) {
        val db = writableDatabase
        val cv = ContentValues().apply {
            put("is_paired", if (isPaired) 1 else 0)
        }
        db.update(TABLE_NODES, cv, "node_id = ?", arrayOf(nodeId))
    }

    fun getHiveName(nodeId: String = "BEHIVE-001"): String {
        val db = readableDatabase
        val cursor = db.rawQuery("SELECT name FROM $TABLE_NODES WHERE node_id = ?", arrayOf(nodeId))
        var name = "Main Hive"
        if (cursor.moveToFirst()) {
            name = cursor.getString(0)
        }
        cursor.close()
        return name
    }

    fun updateHiveName(nodeId: String = "BEHIVE-001", newName: String) {
        val db = writableDatabase
        val cv = ContentValues().apply {
            put("name", newName)
        }
        db.update(TABLE_NODES, cv, "node_id = ?", arrayOf(nodeId))
    }

    fun getAllReadings(
        searchQuery: String = "",
        statusFilter: String = "All",
        anomaliesOnly: Boolean = false,
        timeRange: String = "24H"
    ): List<HistoricalReading> {
        val db = readableDatabase
        val list = mutableListOf<HistoricalReading>()

        var sql = "SELECT timestamp, relative_time, brood_temp, humidity, ai_score, status FROM $TABLE_TELEMETRY WHERE 1=1"
        val args = mutableListOf<String>()

        if (statusFilter != "All") {
            sql += " AND status = ?"
            args.add(statusFilter)
        }
        if (anomaliesOnly) {
            sql += " AND ai_score >= 0.50"
        }
        if (searchQuery.isNotBlank()) {
            sql += " AND (timestamp LIKE ? OR status LIKE ?)"
            val param = "%$searchQuery%"
            args.add(param)
            args.add(param)
        }
        // The offline demo stores exactly one hourly aggregate. Apply the
        // selected window even when the cloud archive is not configured.
        val maxRows = when (timeRange) {
            "1H" -> 1
            "6H" -> 6
            "24H" -> 24
            "7D" -> 168
            "30D" -> 720
            else -> 24
        }
        sql += " ORDER BY id DESC LIMIT ?"
        args.add(maxRows.toString())

        val cursor = db.rawQuery(sql, args.toTypedArray())
        while (cursor.moveToNext()) {
            val ts = cursor.getString(0)
            val rel = cursor.getString(1)
            val bTemp = cursor.getDouble(2).toString()
            val hum = cursor.getDouble(3).toInt().toString()
            val aiScore = cursor.getDouble(4).toFloat()
            val st = cursor.getString(5)
            list.add(HistoricalReading(ts, rel, bTemp, hum, aiScore, st))
        }
        cursor.close()
        return list
    }

    fun getAlertEvents(severityFilter: String = "All"): List<AlertEvent> {
        val db = readableDatabase
        val list = mutableListOf<AlertEvent>()

        var sql = "SELECT id, severity, title, detail, timestamp FROM $TABLE_ALERTS"
        val args = mutableListOf<String>()
        if (severityFilter != "All") {
            sql += " WHERE severity = ?"
            args.add(severityFilter)
        }
        sql += " ORDER BY id ASC"

        val cursor = db.rawQuery(sql, args.toTypedArray())
        while (cursor.moveToNext()) {
            val id = cursor.getString(0)
            val sev = cursor.getString(1)
            val tit = cursor.getString(2)
            val det = cursor.getString(3)
            val time = cursor.getString(4)
            list.add(AlertEvent(id, sev, tit, det, time))
        }
        cursor.close()
        return list
    }

    fun acknowledgeAlert(id: String, note: String) {
        val db = writableDatabase
        val cv = ContentValues().apply {
            put("is_acknowledged", 1)
            put("operator_note", note)
        }
        db.update(TABLE_ALERTS, cv, "id = ?", arrayOf(id))
    }

    fun exportCsvString(): String {
        val readings = getAllReadings()
        val sb = StringBuilder()
        sb.append("Timestamp,BroodTemp_dC,Humidity_Pct,AI_Anomaly_Score,Status,Node_ID\n")
        for (r in readings) {
            sb.append("\"${r.dateTime}\",${r.broodTemp},${r.humidity},${r.aiScore},\"${r.status}\",\"BEHIVE-001\"\n")
        }
        return sb.toString()
    }
}
