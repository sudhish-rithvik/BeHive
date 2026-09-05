package com.behive.app

/**
 * Common BeHive Data Models shared across Database and Compose UI
 */

data class HistoricalReading(
    val dateTime: String,
    val relative: String,
    val broodTemp: String,
    val humidity: String,
    val aiScore: Float,
    val status: String
)

data class AlertEvent(
    val id: String,
    val severity: String,
    val title: String,
    val detail: String,
    val time: String
)

data class HiveNode(
    val nodeId: String,
    val name: String,
    val overallStatus: String,
    val broodTemp: Double,
    val aiScore: Double,
    val batteryPct: Int,
    val batteryMv: Int,
    val signalDbm: Int,
    val snrDb: Double,
    val lastUpdated: String,
    val connectionStatus: String,
    val isPaired: Boolean
)
