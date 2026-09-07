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

        // Exactly 24 hourly normal readings (previous 24 hours).
        val utc = TimeZone.getTimeZone("UTC")
        val now = Calendar.getInstance(utc).apply {
            set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }
        val displayFormatter = SimpleDateFormat("MMM d, HH:00", Locale.US).apply { timeZone = utc }
        for (hoursAgo in 23 downTo 0) {
            val sample = (now.clone() as Calendar).apply { add(Calendar.HOUR_OF_DAY, -hoursAgo) }
            val hour = sample.get(Calendar.HOUR_OF_DAY)
            val day = sample.get(Calendar.DAY_OF_MONTH)
            val brood = (35.0 + 0.38 * sin(2 * PI * (hour - 6) / 24.0) + 0.12 * cos(hour * 0.7)).coerceIn(34.4, 35.6)
            val humidity = (66.0 - 3.2 * sin(2 * PI * (hour - 6) / 24.0) + 0.8 * cos(hour * 1.1)).coerceIn(62.0, 70.0)
            val ambient = (28.0 + 2.8 * sin(2 * PI * (hour - 8) / 24.0)).coerceIn(25.0, 31.0)
            val pressure = (1012.5 + 2.2 * sin(2 * PI * (hour + day) / 24.0)).coerceIn(1009.0, 1016.0)
            val gas = 42.0 + 1.5 * sin(2 * PI * hour / 24.0)
            val aiScore = (0.10 + 0.04 * sin(hour * 1.5) + 0.02 * cos(hour.toDouble())).coerceIn(0.05, 0.20)
            val readingStatus = "Normal"

            val cv = ContentValues().apply {
                put("node_id", "BEHIVE-001")
                put("timestamp", displayFormatter.format(sample.time))
                put("relative_time", if (hoursAgo == 0) "Just now" else "$hoursAgo h ago")
                put("brood_temp", Math.round(brood * 10.0) / 10.0)
                put("humidity", Math.round(humidity * 10.0) / 10.0)
                put("ambient_temp", Math.round(ambient * 10.0) / 10.0)
                put("ai_score", Math.round(aiScore * 100.0) / 100.0)
                put("pressure", Math.round(pressure * 10.0) / 10.0)
                put("gas_resistance", Math.round(gas * 10.0) / 10.0)
                put("status", readingStatus)
            }
            db.insert(TABLE_TELEMETRY, null, cv)
        }

        // Normal baseline starts with zero alerts seeded.

        // Seed System Info
        val sysConfig = mapOf(
            "Node ID" to "BEHIVE-001",
            "Firmware Version" to "1.0.0 (ESP32-C3)",
            "AI Model" to "BeHive AI v1.0 (TinyML INT8)",
            "Model Architecture" to "24-8-3-8-24 Autoencoder (3.4 KB)",
            "Gateway Status" to "Online (Active Sync)",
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

    fun deleteNodeData(nodeId: String = "BEHIVE-001") {
        val db = writableDatabase
        db.delete(TABLE_TELEMETRY, "node_id = ?", arrayOf(nodeId))
        db.delete(TABLE_ALERTS, "node_id = ?", arrayOf(nodeId))
        val cv = ContentValues().apply {
            put("is_paired", 0)
            put("overall_status", "Normal")
            put("brood_temp", 35.0)
            put("ai_score", 0.10)
        }
        db.update(TABLE_NODES, cv, "node_id = ?", arrayOf(nodeId))
    }

    fun resetNodeBaseline(nodeId: String = "BEHIVE-001") {
        val db = writableDatabase
        db.delete(TABLE_TELEMETRY, "node_id = ?", arrayOf(nodeId))
        db.delete(TABLE_ALERTS, "node_id = ?", arrayOf(nodeId))

        val utc = TimeZone.getTimeZone("UTC")
        val now = Calendar.getInstance(utc).apply {
            set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }
        val displayFormatter = SimpleDateFormat("MMM d, HH:00", Locale.US).apply { timeZone = utc }
        for (hoursAgo in 23 downTo 0) {
            val sample = (now.clone() as Calendar).apply { add(Calendar.HOUR_OF_DAY, -hoursAgo) }
            val hour = sample.get(Calendar.HOUR_OF_DAY)
            val day = sample.get(Calendar.DAY_OF_MONTH)
            val brood = (35.0 + 0.38 * sin(2 * PI * (hour - 6) / 24.0) + 0.12 * cos(hour * 0.7)).coerceIn(34.4, 35.6)
            val humidity = (66.0 - 3.2 * sin(2 * PI * (hour - 6) / 24.0) + 0.8 * cos(hour * 1.1)).coerceIn(62.0, 70.0)
            val ambient = (28.0 + 2.8 * sin(2 * PI * (hour - 8) / 24.0)).coerceIn(25.0, 31.0)
            val pressure = (1012.5 + 2.2 * sin(2 * PI * (hour + day) / 24.0)).coerceIn(1009.0, 1016.0)
            val gas = 42.0 + 1.5 * sin(2 * PI * hour / 24.0)
            val aiScore = (0.10 + 0.04 * sin(hour * 1.5) + 0.02 * cos(hour.toDouble())).coerceIn(0.05, 0.20)

            val cv = ContentValues().apply {
                put("node_id", nodeId)
                put("timestamp", displayFormatter.format(sample.time))
                put("relative_time", if (hoursAgo == 0) "Just now" else "$hoursAgo h ago")
                put("brood_temp", Math.round(brood * 10.0) / 10.0)
                put("humidity", Math.round(humidity * 10.0) / 10.0)
                put("ambient_temp", Math.round(ambient * 10.0) / 10.0)
                put("ai_score", Math.round(aiScore * 100.0) / 100.0)
                put("pressure", Math.round(pressure * 10.0) / 10.0)
                put("gas_resistance", Math.round(gas * 10.0) / 10.0)
                put("status", "Normal")
            }
            db.insert(TABLE_TELEMETRY, null, cv)
        }

        val nodeCv = ContentValues().apply {
            put("is_paired", 1)
            put("overall_status", "Normal")
            put("brood_temp", 35.0)
            put("ai_score", 0.10)
        }
        db.update(TABLE_NODES, nodeCv, "node_id = ?", arrayOf(nodeId))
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
