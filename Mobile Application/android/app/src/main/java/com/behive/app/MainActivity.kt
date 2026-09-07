package com.behive.app

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.*
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/* ==========================================================================
   Apple-Inspired Minimalist White Design System
   Pristine whites, soft background neutrals, subtle hairline borders,
   crisp typography, and Apple system status accents.
   ========================================================================== */

private val BgCanvas = Color(0xFFF7F8FA)        // Apple grouped background
private val CardBg = Color(0xFFFFFFFF)          // Pure white card surface
private val TextPrimary = Color(0xFF1C1C1E)     // Apple system label (dark charcoal)
private val TextSecondary = Color(0xFF8E8E93)   // Apple system secondary label
private val TextTertiary = Color(0xFFAEB2B8)    // Apple tertiary label
private val BorderHairline = Color(0xFFE5E5EA)  // iOS 1px border divider
private val SegmentedBg = Color(0xFFEBECEF)     // Apple segmented control background
private val SegmentedSelected = Color(0xFFFFFFFF)

// Apple System Accents
private val AppleGreen = Color(0xFF34C759)      // Normal / Optimal status
private val AppleAmber = Color(0xFFFF9500)      // Warning / Caution
private val AppleRed = Color(0xFFFF3B30)        // Critical / Alert
private val AppleBlue = Color(0xFF007AFF)       // System Interactive / Connectivity
private val AppleGray = Color(0xFF8E8E93)       // Offline / Inactive

private const val DEMO_NOTIF_CHANNEL_ID = "behive_demo_alerts"

private fun createNotificationChannel(context: Context) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
        val name = "BeHive Demo Alerts"
        val desc = "Hive temperature critical and emergency notifications"
        val channel = NotificationChannel(DEMO_NOTIF_CHANNEL_ID, name, NotificationManager.IMPORTANCE_HIGH).apply {
            description = desc
            enableVibration(true)
            enableLights(true)
        }
        val manager = context.getSystemService(NotificationManager::class.java)
        manager?.createNotificationChannel(channel)
    }
}

private fun triggerLocalNotification(context: Context, id: Int, title: String, message: String) {
    try {
        val builder = NotificationCompat.Builder(context, DEMO_NOTIF_CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_dialog_alert)
            .setContentTitle(title)
            .setContentText(message)
            .setStyle(NotificationCompat.BigTextStyle().bigText(message))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setDefaults(NotificationCompat.DEFAULT_ALL)
            .setAutoCancel(true)

        val manager = NotificationManagerCompat.from(context)
        if (Build.VERSION.SDK_INT < 33 ||
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        ) {
            manager.notify(id, builder.build())
        }
    } catch (_: Exception) {}
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        createNotificationChannel(this)
        CloudConfig.init(this)
        setContent {
            BeHiveApp()
        }
    }
}

private enum class Screen {
    LOGIN, HOME, DISCOVER, DETAIL, DATA_HISTORY, PROFILE
}

@Composable
fun BeHiveApp() {
    val context = LocalContext.current
    val dbHelper = remember { BeHiveDatabaseHelper(context) }
    val sharedPrefs = remember { context.getSharedPreferences("behive_prefs", android.content.Context.MODE_PRIVATE) }
    val appScope = rememberCoroutineScope()

    var isLoggedIn by rememberSaveable { mutableStateOf(sharedPrefs.getBoolean("is_logged_in", false)) }
    var currentScreen by rememberSaveable { mutableStateOf(if (isLoggedIn) Screen.HOME else Screen.LOGIN) }
    var hasAddedNode by rememberSaveable { mutableStateOf(dbHelper.isNodePaired("BEHIVE-001")) }
    var hiveName by rememberSaveable { mutableStateOf(dbHelper.getHiveName("BEHIVE-001")) }

    val notifPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission()
    ) { _ -> }

    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= 33) {
            if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                notifPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }

    var isTransitionLoading by remember { mutableStateOf(false) }
    var transitionLoadingTitle by remember { mutableStateOf("Loading…") }
    var transitionLoadingSubtitle by remember { mutableStateOf("Synchronizing live telemetry") }

    fun navigateToWithLoading(
        target: Screen,
        title: String = "Loading…",
        subtitle: String = "Synchronizing data and telemetry",
        onBeforeNavigate: (() -> Unit)? = null
    ) {
        onBeforeNavigate?.invoke()
        transitionLoadingTitle = title
        transitionLoadingSubtitle = subtitle
        isTransitionLoading = true
        appScope.launch {
            delay(1500)
            currentScreen = target
            isTransitionLoading = false
        }
    }

    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = TextPrimary,
            secondary = AppleBlue,
            background = BgCanvas,
            surface = CardBg,
            onPrimary = Color.White,
            onBackground = TextPrimary,
            onSurface = TextPrimary
        )
    ) {
        Box(modifier = Modifier.fillMaxSize()) {
            Surface(
                color = BgCanvas,
                modifier = Modifier
                    .fillMaxSize()
                    .statusBarsPadding()
            ) {
                when (currentScreen) {
                    Screen.LOGIN -> LoginScreen(
                        onLoginSuccess = {
                            sharedPrefs.edit().putBoolean("is_logged_in", true).apply()
                            isLoggedIn = true
                            navigateToWithLoading(
                                Screen.HOME,
                                title = "Signing In…",
                                subtitle = "Authenticating secure session"
                            )
                        }
                    )
                    Screen.HOME -> HomeScreen(
                        hasNode = hasAddedNode,
                        hiveName = hiveName,
                        onAddNodeClick = {
                            navigateToWithLoading(
                                Screen.DISCOVER,
                                title = "Connecting to Node List…",
                                subtitle = "Scanning 868 MHz LoRa radio channels"
                            )
                        },
                        onOpenHive = {
                            navigateToWithLoading(
                                Screen.DETAIL,
                                title = "Entering Hive Node…",
                                subtitle = "Streaming live brood telemetry"
                            )
                        },
                        onOpenProfile = {
                            navigateToWithLoading(
                                Screen.PROFILE,
                                title = "Opening Profile…",
                                subtitle = "Fetching account and gateway settings"
                            )
                        }
                    )
                    Screen.DISCOVER -> DiscoverScreen(
                        onBack = {
                            navigateToWithLoading(
                                Screen.HOME,
                                title = "Returning to Main Page…",
                                subtitle = "Closing discovery session"
                            )
                        },
                        onNodeAdded = {
                            navigateToWithLoading(
                                Screen.HOME,
                                title = "Pairing BeHive Node…",
                                subtitle = "Syncing baseline calibration & telemetry",
                                onBeforeNavigate = {
                                    dbHelper.resetNodeBaseline("BEHIVE-001")
                                    hasAddedNode = true
                                    if (CloudConfig.isConfigured) {
                                        appScope.launch {
                                            try {
                                                BeHiveCloudClient.startDemoSession("BEHIVE-001", 1.0f)
                                            } catch (_: Exception) {}
                                        }
                                    }
                                }
                            )
                        }
                    )
                    Screen.DETAIL -> HiveDetailScreen(
                        hiveName = hiveName,
                        dbHelper = dbHelper,
                        onRename = { newName ->
                            dbHelper.updateHiveName("BEHIVE-001", newName)
                            hiveName = newName
                        },
                        onDelete = {
                            navigateToWithLoading(
                                Screen.HOME,
                                title = "Removing Hive Node…",
                                subtitle = "Clearing local SQLite database records",
                                onBeforeNavigate = {
                                    dbHelper.deleteNodeData("BEHIVE-001")
                                    hasAddedNode = false
                                    if (CloudConfig.isConfigured) {
                                        appScope.launch {
                                            try {
                                                BeHiveCloudClient.deleteDemoSession("BEHIVE-001")
                                            } catch (_: Exception) {}
                                        }
                                    }
                                }
                            )
                        },
                        onBack = {
                            navigateToWithLoading(
                                Screen.HOME,
                                title = "Returning to Main Page…",
                                subtitle = "Switching to overview dashboard"
                            )
                        },
                        onOpenHistory = {
                            navigateToWithLoading(
                                Screen.DATA_HISTORY,
                                title = "Loading Telemetry History…",
                                subtitle = "Querying historical sensor logs & anomalies"
                            )
                        }
                    )
                    Screen.DATA_HISTORY -> DataHistoryScreen(
                        hiveName = hiveName,
                        dbHelper = dbHelper,
                        onBack = {
                            navigateToWithLoading(
                                Screen.DETAIL,
                                title = "Returning to Hive Monitor…",
                                subtitle = "Resuming real-time monitoring"
                            )
                        }
                    )
                    Screen.PROFILE -> ProfileScreen(
                        onBack = {
                            navigateToWithLoading(
                                Screen.HOME,
                                title = "Returning to Main Page…",
                                subtitle = "Applying preferences"
                            )
                        },
                        onSignOut = {
                            sharedPrefs.edit().clear().apply()
                            isLoggedIn = false
                            navigateToWithLoading(
                                Screen.LOGIN,
                                title = "Signing Out…",
                                subtitle = "Terminating secure session"
                            )
                        }
                    )
                }
            }

            // 1.5 Second Apple-style Transition Loading Screen
            if (isTransitionLoading) {
                BeHiveTransitionLoadingView(
                    title = transitionLoadingTitle,
                    subtitle = transitionLoadingSubtitle
                )
            }
        }
    }
}


/* ==========================================================================
   SCREEN 1: LOGIN (Minimalist Apple Sign-in)
   ========================================================================== */

@Composable
private fun LoginScreen(onLoginSuccess: () -> Unit) {
    val context = LocalContext.current
    var email by remember { mutableStateOf("beekeeper@behive.io") }
    var password by remember { mutableStateOf("BeHive@2026") }
    var loginError by remember { mutableStateOf<String?>(null) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 28.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        // Minimalist Hexagonal Bee/Hive Mark
        Box(
            modifier = Modifier
                .size(72.dp)
                .clip(RoundedCornerShape(22.dp))
                .background(CardBg)
                .border(BorderStroke(1.dp, BorderHairline), RoundedCornerShape(22.dp)),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = "⬡",
                fontSize = 38.sp,
                color = TextPrimary,
                fontWeight = FontWeight.Light
            )
        }

        Spacer(Modifier.height(28.dp))

        Text(
            text = "BeHive",
            fontSize = 32.sp,
            fontWeight = FontWeight.Bold,
            color = TextPrimary,
            letterSpacing = (-0.5).sp
        )

        Text(
            text = "Intelligent Thermal Diagnostics • IEEE Phase 2",
            fontSize = 13.sp,
            color = TextSecondary,
            modifier = Modifier.padding(top = 6.dp, bottom = 36.dp)
        )

        // Apple-style Inset Input Container
        Card(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(16.dp),
            colors = CardDefaults.cardColors(containerColor = CardBg),
            border = BorderStroke(1.dp, BorderHairline),
            elevation = CardDefaults.cardElevation(0.dp)
        ) {
            Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp)) {
                TextField(
                    value = email,
                    onValueChange = { email = it },
                    placeholder = { Text("Email", color = TextTertiary) },
                    singleLine = true,
                    colors = TextFieldDefaults.colors(
                        focusedContainerColor = Color.Transparent,
                        unfocusedContainerColor = Color.Transparent,
                        focusedIndicatorColor = Color.Transparent,
                        unfocusedIndicatorColor = Color.Transparent,
                        focusedTextColor = TextPrimary,
                        unfocusedTextColor = TextPrimary
                    ),
                    modifier = Modifier.fillMaxWidth()
                )

                HorizontalDivider(color = BorderHairline, thickness = 0.8.dp)

                TextField(
                    value = password,
                    onValueChange = { password = it },
                    placeholder = { Text("Password", color = TextTertiary) },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                    colors = TextFieldDefaults.colors(
                        focusedContainerColor = Color.Transparent,
                        unfocusedContainerColor = Color.Transparent,
                        focusedIndicatorColor = Color.Transparent,
                        unfocusedIndicatorColor = Color.Transparent,
                        focusedTextColor = TextPrimary,
                        unfocusedTextColor = TextPrimary
                    ),
                    modifier = Modifier.fillMaxWidth()
                )
            }
        }

        Spacer(Modifier.height(24.dp))

        // Apple Solid Action Button
        Button(
            onClick = {
                if (email.trim().equals("beekeeper@behive.io", ignoreCase = true) && password == "BeHive@2026") {
                    onLoginSuccess()
                } else {
                    loginError = "Invalid email or password."
                }
            },
            modifier = Modifier
                .fillMaxWidth()
                .height(50.dp),
            shape = RoundedCornerShape(14.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = TextPrimary,
                contentColor = Color.White
            )
        ) {
            Text(
                text = "Sign In",
                fontSize = 16.sp,
                fontWeight = FontWeight.SemiBold
            )
        }

        if (loginError != null) {
            Text(loginError!!, color = AppleRed, fontSize = 12.sp, modifier = Modifier.padding(top = 10.dp))
        }
    }
}



/* ==========================================================================
   SCREEN 2: HOME (Clean Apple Home / Devices View)
   ========================================================================== */

@Composable
private fun HomeScreen(
    hasNode: Boolean,
    hiveName: String,
    onAddNodeClick: () -> Unit,
    onOpenHive: () -> Unit,
    onOpenProfile: () -> Unit = {}
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 20.dp, vertical = 16.dp)
    ) {
        // Apple Large Title Header
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 16.dp, bottom = 20.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column {
                Text(
                    text = "BeHive",
                    fontSize = 30.sp,
                    fontWeight = FontWeight.Bold,
                    color = TextPrimary,
                    letterSpacing = (-0.5).sp
                )
                Text(
                    text = if (hasNode) "1 Connected Hive" else "No Nodes Connected",
                    fontSize = 13.sp,
                    color = TextSecondary
                )
            }

            // Clean Avatar (Clickable to open About Me / Profile)
            Box(
                modifier = Modifier
                    .size(38.dp)
                    .clip(CircleShape)
                    .background(AppleBlue)
                    .border(BorderStroke(1.dp, BorderHairline), CircleShape)
                    .clickable { onOpenProfile() },
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "BH",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold,
                    color = Color.White
                )
            }
        }


        if (!hasNode) {
            // Apple-style Empty State
            Spacer(Modifier.weight(0.3f))
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Box(
                    modifier = Modifier
                        .size(96.dp)
                        .clip(RoundedCornerShape(28.dp))
                        .background(CardBg)
                        .border(BorderStroke(1.dp, BorderHairline), RoundedCornerShape(28.dp)),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = "⬡",
                        fontSize = 44.sp,
                        color = TextSecondary
                    )
                }

                Spacer(Modifier.height(20.dp))

                Text(
                    text = "No Hives Added",
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold,
                    color = TextPrimary
                )

                Text(
                    text = "Add a nearby BeHive wireless sensor node\nto monitor brood temperature & AI anomaly state.",
                    fontSize = 14.sp,
                    color = TextSecondary,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.padding(horizontal = 24.dp, vertical = 8.dp)
                )

                Spacer(Modifier.height(24.dp))

                Button(
                    onClick = onAddNodeClick,
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = TextPrimary,
                        contentColor = Color.White
                    ),
                    modifier = Modifier.height(48.dp)
                ) {
                    Text("+ Add BeHive Node", fontWeight = FontWeight.SemiBold)
                }
            }
            Spacer(Modifier.weight(0.7f))
        } else {
            // Added Hive Card (Apple Inset Grouped Card)
            Text(
                text = "MONITORED HIVES",
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold,
                color = TextSecondary,
                letterSpacing = 0.5.sp,
                modifier = Modifier.padding(bottom = 10.dp)
            )

            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(20.dp))
                    .clickable(onClick = onOpenHive),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(20.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column {
                            Text(
                                text = hiveName,
                                fontSize = 21.sp,
                                fontWeight = FontWeight.Bold,
                                color = TextPrimary
                            )
                            Text(
                                text = "BEHIVE-001 • LoRa 868MHz • " + if (CloudConfig.isConfigured) "Secure Cloud" else "Active Archive",
                                fontSize = 12.sp,
                                color = TextSecondary,
                                modifier = Modifier.padding(top = 2.dp)
                            )
                        }

                        AppleStatusBadge("Normal", AppleGreen)
                    }

                    Spacer(Modifier.height(20.dp))
                    HorizontalDivider(color = BorderHairline, thickness = 0.8.dp)
                    Spacer(Modifier.height(16.dp))

                    // 4 Mini Live Stats
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        StatPill("34.7°C", "Brood Temp")
                        StatPill("0.12", "AI Score")
                        StatPill("87%", "Battery")
                        StatPill("-82 dBm", "Signal")
                    }
                }
            }

            Spacer(Modifier.weight(1f))

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 12.dp),
                horizontalArrangement = Arrangement.Center
            ) {
                Text(
                    text = "BeHive v1.0 • IEEE HART HardwAIre Phase 2",
                    fontSize = 12.sp,
                    color = TextTertiary
                )
            }
        }
    }
}

/* ==========================================================================
   SCREEN 3: DISCOVERY (Scanning Nearby Network - 1 Node Demo)
   ========================================================================== */

@Composable
private fun DiscoverScreen(onBack: () -> Unit, onNodeAdded: () -> Unit) {
    var isScanning by remember { mutableStateOf(true) }

    LaunchedEffect(Unit) {
        delay(1400) // Simulates realistic RF discovery
        isScanning = false
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 20.dp, vertical = 16.dp)
    ) {
        // Apple Navigation Bar
        AppleNavBar(title = "Add Node", onBack = onBack)

        Spacer(Modifier.height(24.dp))

        Text(
            text = if (isScanning) "Searching Nearby…" else "1 Available Node Found",
            fontSize = 26.sp,
            fontWeight = FontWeight.Bold,
            color = TextPrimary
        )

        Text(
            text = if (isScanning)
                "Scanning 868 MHz LoRa channels & local RF gateway…"
            else
                "Select the node to pair with your BeHive wireless network.",
            fontSize = 14.sp,
            color = TextSecondary,
            modifier = Modifier.padding(top = 6.dp, bottom = 28.dp)
        )

        if (isScanning) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(220.dp),
                contentAlignment = Alignment.Center
            ) {
                CircularProgressIndicator(
                    color = TextPrimary,
                    strokeWidth = 2.5.dp,
                    modifier = Modifier.size(44.dp)
                )
            }
        } else {
            // Found Node Card (Only one available BeHive node for demo purpose)
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(18.dp))
                    .clickable(onClick = onNodeAdded),
                shape = RoundedCornerShape(18.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Row(
                    modifier = Modifier.padding(18.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Box(
                        modifier = Modifier
                            .size(48.dp)
                            .clip(RoundedCornerShape(14.dp))
                            .background(CardBg)
                            .border(BorderStroke(1.dp, BorderHairline), RoundedCornerShape(14.dp)),
                        contentAlignment = Alignment.Center
                    ) {
                        Text("⬡", fontSize = 24.sp, color = TextPrimary)
                    }

                    Spacer(Modifier.width(16.dp))

                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "BeHive Node 001",
                            fontSize = 17.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = TextPrimary
                        )
                        Text(
                            text = "Node ID: BEHIVE-001 • LoRa 868MHz • RSSI -82 dBm",
                            fontSize = 12.sp,
                            color = TextSecondary,
                            modifier = Modifier.padding(top = 2.dp)
                        )
                    }

                    Text(
                        text = "Add",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Bold,
                        color = AppleBlue,
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .background(AppleBlue.copy(alpha = 0.08f))
                            .padding(horizontal = 14.dp, vertical = 6.dp)
                    )
                }
            }

            Spacer(Modifier.height(14.dp))

            Text(
                text = "Single demo node configured per IEEE Phase 2 specification.",
                fontSize = 12.sp,
                color = TextTertiary,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth()
            )
        }
    }
}

/* ==========================================================================
   SCREEN 4: MAIN HIVE DETAILS (All 13 Required Sections)
   ========================================================================== */

@Composable
private fun HiveDetailScreen(
    hiveName: String,
    dbHelper: BeHiveDatabaseHelper,
    onRename: (String) -> Unit,
    onDelete: () -> Unit,
    onBack: () -> Unit,
    onOpenHistory: () -> Unit
) {
    var showRenameDialog by remember { mutableStateOf(false) }
    var showDeleteDialog by remember { mutableStateOf(false) }
    var renameDraft by remember { mutableStateOf(hiveName) }
    var selectedTimeRange by remember { mutableStateOf("24 Hours") }
    var selectedEnvTab by remember { mutableStateOf("Temperature") }
    var selectedEventFilter by remember { mutableStateOf("All") }
    var systemInfoExpanded by remember { mutableStateOf(false) }

    val context = LocalContext.current

    // Live simulation states (refreshed every 3-5s)
    var liveBroodTemp by remember { mutableDoubleStateOf(35.0) }
    var liveHumidity by remember { mutableDoubleStateOf(66.0) }
    var liveAiScore by remember { mutableFloatStateOf(0.10f) }
    var liveStatus by remember { mutableStateOf("Normal") }
    var liveScenarioMode by remember { mutableStateOf("normal") }
    var liveSpeedMultiplier by remember { mutableDoubleStateOf(1.0) }
    var liveDisplayTime by remember { mutableStateOf("") }
    val firedAlertKeys = remember { mutableStateListOf<String>() }

    // Critical flash overlay state
    var showCriticalFlash by remember { mutableStateOf(false) }
    var criticalFlashMessage by remember { mutableStateOf("") }
    var criticalFlashTemp by remember { mutableStateOf("") }

    // Pulse animation for the flash overlay
    val flashAlpha by animateFloatAsState(
        targetValue = if (showCriticalFlash) 0.72f else 0f,
        animationSpec = if (showCriticalFlash)
            infiniteRepeatable(
                animation = tween(durationMillis = 600, easing = FastOutSlowInEasing),
                repeatMode = RepeatMode.Reverse
            )
        else tween(durationMillis = 300),
        label = "criticalFlashAlpha"
    )

    // Dynamic readings for the selected time range and full history
    var chartReadings by remember { mutableStateOf<List<HistoricalReading>>(emptyList()) }
    var historyReadings by remember { mutableStateOf<List<HistoricalReading>>(emptyList()) }

    // Alert Acknowledgment Modal state
    var acknowledgingEventId by remember { mutableStateOf<String?>(null) }
    var ackNote by remember { mutableStateOf("") }
    var alertRefreshTrigger by remember { mutableIntStateOf(0) }
    var alertEvents by remember { mutableStateOf<List<AlertEvent>>(emptyList()) }
    val screenScope = rememberCoroutineScope()

    val timeRanges = listOf("1 Hour", "6 Hours", "24 Hours", "7 Days", "30 Days", "Custom")
    val envTabs = listOf("Temperature", "Humidity", "Environment")
    val eventFilters = listOf("All", "Normal", "Warning", "Critical")

    // Immediate reaction when selected time range changes
    LaunchedEffect(selectedTimeRange) {
        val compactRange = compactTimeRange(selectedTimeRange)
        val tele = if (CloudConfig.isConfigured) {
            try {
                BeHiveCloudClient.fetchTelemetry(timeRange = compactRange)
            } catch (_: Exception) {
                emptyList()
            }
        } else emptyList()
        chartReadings = if (tele.isNotEmpty()) tele else dbHelper.getAllReadings(timeRange = compactRange.uppercase())
    }

    // Periodic live status polling (every 3-5 seconds for demo responsiveness)
    LaunchedEffect(Unit) {
        while (true) {
            try {
                if (CloudConfig.isConfigured) {
                    val statusObj = BeHiveCloudClient.getDemoStatus("BEHIVE-001")
                    val alertFlash = statusObj.optBoolean("alert_flash", false)
                    val curState = statusObj.optJSONObject("current_state")
                    if (curState != null) {
                        val temp = curState.optDouble("brood_temp", liveBroodTemp)
                        val hum = curState.optDouble("humidity", liveHumidity)
                        val ai = curState.optDouble("ai_score", liveAiScore.toDouble()).toFloat()
                        val st = curState.optString("status", liveStatus)
                        val mode = curState.optString("scenario_mode", liveScenarioMode)
                        val speed = curState.optDouble("speed_multiplier", liveSpeedMultiplier)
                        val dTime = curState.optString("display_time", liveDisplayTime)

                        liveBroodTemp = temp
                        liveHumidity = hum
                        liveAiScore = ai
                        liveStatus = st
                        liveScenarioMode = mode
                        liveSpeedMultiplier = speed
                        liveDisplayTime = dTime

                        // Critical flash overlay: trigger when backend says alert_flash=true
                        // OR when status first becomes Critical/Emergency
                        val nowCritical = st == "Critical" || st == "Emergency" || temp >= 38.0
                        if ((alertFlash || nowCritical) && !firedAlertKeys.contains("flash_shown")) {
                            firedAlertKeys.add("flash_shown")
                            criticalFlashTemp = String.format("%.1f°C", temp)
                            criticalFlashMessage = when {
                                st == "Emergency" || temp > 40.0 ->
                                    "EMERGENCY — Hive Overheating!\nBrood temperature exceeded 40°C.\nImmediate inspection required."
                                else ->
                                    "CRITICAL — Heat Stress Alert!\nBrood temperature at $criticalFlashTemp.\nInspect ventilation immediately."
                            }
                            showCriticalFlash = true
                            // Auto-dismiss after 8 seconds
                            screenScope.launch {
                                delay(8000)
                                showCriticalFlash = false
                            }
                        }

                        // Notifications logic
                        if (temp >= 38.0 || st == "Critical" || st == "Emergency") {
                            if (!firedAlertKeys.contains("critical_alert")) {
                                firedAlertKeys.add("critical_alert")
                                triggerLocalNotification(
                                    context,
                                    101,
                                    "Critical Hive Temperature",
                                    "Hive temperature is approaching emergency range. Inspect ventilation immediately."
                                )
                            }
                        }
                        if (temp > 40.0 || st == "Emergency") {
                            if (!firedAlertKeys.contains("emergency_alert")) {
                                firedAlertKeys.add("emergency_alert")
                                triggerLocalNotification(
                                    context,
                                    102,
                                    "Emergency: Hive Overheating",
                                    "Brood temperature has exceeded 40°C. Immediate inspection required."
                                )
                            }
                        }
                        if (temp < 36.5 && st == "Normal") {
                            firedAlertKeys.clear()
                            showCriticalFlash = false
                        }
                    }
                    val compactRange = compactTimeRange(selectedTimeRange)
                    val updatedTele = try { BeHiveCloudClient.fetchTelemetry(timeRange = compactRange) } catch (_: Exception) { emptyList() }
                    if (updatedTele.isNotEmpty()) {
                        chartReadings = updatedTele
                    } else {
                        val fallback = dbHelper.getAllReadings(timeRange = compactRange.uppercase())
                        if (fallback.isNotEmpty()) chartReadings = fallback
                    }

                    val updatedAll = try { BeHiveCloudClient.fetchTelemetry(timeRange = "7d") } catch (_: Exception) { emptyList() }
                    if (updatedAll.isNotEmpty()) {
                        historyReadings = updatedAll
                    } else {
                        val fallbackAll = dbHelper.getAllReadings(timeRange = "7D")
                        if (fallbackAll.isNotEmpty()) historyReadings = fallbackAll
                    }

                    val cloudAlerts = try { BeHiveCloudClient.fetchAlerts("BEHIVE-001", selectedEventFilter) } catch (_: Exception) { emptyList() }
                    alertEvents = if (cloudAlerts.isNotEmpty()) cloudAlerts else dbHelper.getAlertEvents(selectedEventFilter)
                } else {
                    val compactRange = compactTimeRange(selectedTimeRange)
                    chartReadings = dbHelper.getAllReadings(timeRange = compactRange.uppercase())
                    historyReadings = dbHelper.getAllReadings(timeRange = "7D")
                    alertEvents = dbHelper.getAlertEvents(selectedEventFilter)
                    if (chartReadings.isNotEmpty()) {
                        val first = chartReadings.first()
                        liveBroodTemp = first.broodTemp.toDoubleOrNull() ?: liveBroodTemp
                        liveHumidity = first.humidity.toDoubleOrNull() ?: liveHumidity
                        liveAiScore = first.aiScore
                        liveStatus = first.status
                    }
                }
            } catch (_: Exception) {
                val compactRange = compactTimeRange(selectedTimeRange)
                val fallback = dbHelper.getAllReadings(timeRange = compactRange.uppercase())
                if (fallback.isNotEmpty()) chartReadings = fallback
                val fallbackAll = dbHelper.getAllReadings(timeRange = "7D")
                if (fallbackAll.isNotEmpty()) historyReadings = fallbackAll
                alertEvents = dbHelper.getAlertEvents(selectedEventFilter)
            }
            delay(3000)
        }
    }

    // Dynamic accent color based on live status
    val statusAccent = when {
        liveStatus == "Emergency" || liveBroodTemp > 40.0 -> Color(0xFFD70015)
        liveStatus == "Critical" || liveBroodTemp >= 38.0 || liveBroodTemp < 30.0 -> AppleRed
        liveStatus == "Warning" || (liveBroodTemp in 36.1..37.9) || (liveBroodTemp in 30.0..31.9) -> AppleAmber
        liveStatus == "Monitor" || (liveBroodTemp in 32.0..33.9) -> Color(0xFFFFCC00)
        else -> AppleGreen
    }

    Box(modifier = Modifier.fillMaxSize()) {
    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 18.dp)
    ) {
        // Top Navigation Bar
        item {
            Spacer(Modifier.height(12.dp))
            AppleNavBar(title = "Hive Telemetry", onBack = onBack)
            Spacer(Modifier.height(18.dp))
        }

        // ==================================================================
        // SIMULATION SPEED BANNER (Shown when speed != 1x)
        // ==================================================================
        if (liveSpeedMultiplier != 1.0) {
            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(bottom = 12.dp),
                    shape = RoundedCornerShape(14.dp),
                    colors = CardDefaults.cardColors(containerColor = AppleBlue.copy(alpha = 0.08f)),
                    border = BorderStroke(1.dp, AppleBlue.copy(alpha = 0.35f))
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(8.dp)
                                    .clip(CircleShape)
                                    .background(AppleBlue)
                            )
                            Spacer(Modifier.width(8.dp))
                            val speedStr = if (liveSpeedMultiplier % 1.0 == 0.0) "${liveSpeedMultiplier.toInt()}" else "$liveSpeedMultiplier"
                            Text(
                                text = "DEMO SIMULATION · ${speedStr}× SPEED",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold,
                                color = AppleBlue
                            )
                        }
                        Text(
                            text = "MODE: ${liveScenarioMode.uppercase()}",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = AppleBlue
                        )
                    }
                }
            }
        }

        // ==================================================================
        // IN-APP WARNING / CRITICAL / EMERGENCY CARD (> 37°C)
        // ==================================================================
        if (liveBroodTemp > 37.0) {
            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(bottom = 14.dp),
                    shape = RoundedCornerShape(16.dp),
                    colors = CardDefaults.cardColors(
                        containerColor = if (liveBroodTemp > 40.0) Color(0xFFFF3B30).copy(alpha = 0.15f)
                        else if (liveBroodTemp >= 38.0) AppleRed.copy(alpha = 0.12f)
                        else AppleAmber.copy(alpha = 0.12f)
                    ),
                    border = BorderStroke(
                        1.5.dp,
                        if (liveBroodTemp > 40.0) Color(0xFFD70015)
                        else if (liveBroodTemp >= 38.0) AppleRed
                        else AppleAmber
                    )
                ) {
                    Row(
                        modifier = Modifier.padding(16.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Box(
                            modifier = Modifier
                                .size(12.dp)
                                .clip(CircleShape)
                                .background(
                                    if (liveBroodTemp > 40.0) Color(0xFFD70015)
                                    else if (liveBroodTemp >= 38.0) AppleRed
                                    else AppleAmber
                                )
                        )
                        Spacer(Modifier.width(12.dp))
                        Column {
                            Text(
                                text = if (liveBroodTemp > 40.0) "EMERGENCY: HIVE OVERHEATING"
                                       else if (liveBroodTemp >= 38.0) "CRITICAL HIVE TEMPERATURE"
                                       else "Temperature rising — monitor hive ventilation.",
                                fontSize = 14.sp,
                                fontWeight = FontWeight.Bold,
                                color = if (liveBroodTemp >= 38.0) AppleRed else AppleAmber
                            )
                            Text(
                                text = "Brood: ${liveBroodTemp}°C • Status: $liveStatus • AI Score: $liveAiScore",
                                fontSize = 12.sp,
                                color = TextSecondary,
                                modifier = Modifier.padding(top = 3.dp)
                            )
                        }
                    }
                }
            }
        }

        // ==================================================================
        // 1. MAIN HIVE STATUS (Header & Status Badges)
        // ==================================================================
        item {
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(20.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.Top
                    ) {
                        Column {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    text = hiveName,
                                    fontSize = 24.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = TextPrimary
                                )
                                Spacer(Modifier.width(8.dp))
                                Text(
                                    text = "Rename",
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = AppleBlue,
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(6.dp))
                                        .clickable {
                                             renameDraft = hiveName
                                             showRenameDialog = true
                                        }
                                        .padding(horizontal = 6.dp, vertical = 2.dp)
                                )
                                Spacer(Modifier.width(6.dp))
                                Text(
                                    text = "Delete",
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = AppleRed,
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(6.dp))
                                        .clickable {
                                             showDeleteDialog = true
                                        }
                                        .padding(horizontal = 6.dp, vertical = 2.dp)
                                )
                            }
                            Text(
                                text = "Hive ID: BEHIVE-001 • " + if (CloudConfig.isConfigured) "Cloud Database" else "Data Collection Archive",
                                fontSize = 12.sp,
                                color = TextSecondary,
                                modifier = Modifier.padding(top = 2.dp)
                            )
                        }

                        AppleStatusBadge(liveStatus, statusAccent)
                    }

                    Spacer(Modifier.height(14.dp))
                    HorizontalDivider(color = BorderHairline, thickness = 0.8.dp)
                    Spacer(Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(
                            text = if (liveDisplayTime.isNotBlank()) "Last Updated: $liveDisplayTime" else "Last Updated: Just now",
                            fontSize = 12.sp,
                            color = TextSecondary
                        )
                        Text(
                            text = "LoRa: Connected",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Medium,
                            color = AppleGreen
                        )
                    }
                }
            }
            Spacer(Modifier.height(20.dp))
        }

        // ==================================================================
        // 2. PRIMARY LIVE STATISTICS (4 Main Cards)
        // ==================================================================
        item {
            AppleSectionHeader(title = "Primary Live Statistics")

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                MetricCard(
                    title = "Brood Temp",
                    value = "${liveBroodTemp}°C",
                    sub = if (liveBroodTemp in 34.0..36.0) "Optimal (34–36°C)" else "Status: $liveStatus",
                    accent = statusAccent,
                    modifier = Modifier.weight(1f)
                )
                MetricCard(
                    title = "AI Status",
                    value = liveStatus,
                    sub = "Score: $liveAiScore / 1.0",
                    accent = statusAccent,
                    modifier = Modifier.weight(1f)
                )
            }

            Spacer(Modifier.height(10.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                MetricCard(
                    title = "Humidity",
                    value = "${liveHumidity.toInt()}%",
                    sub = "Target 62–70%",
                    accent = AppleBlue,
                    modifier = Modifier.weight(1f)
                )
                MetricCard(
                    title = "Signal & Battery",
                    value = "87%",
                    sub = "-82 dBm • LoRa",
                    accent = TextPrimary,
                    modifier = Modifier.weight(1f)
                )
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 3. TEMPERATURE HISTORY (Selector, Graph, Min/Max/Avg, Events)
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Temperature History",
                subtitle = "Past brood readings & homeostasis band"
            )

            // Apple iOS Segmented Control
            AppleSegmentedControl(
                items = timeRanges,
                selectedItem = selectedTimeRange,
                onSelect = { selectedTimeRange = it }
            )

            Spacer(Modifier.height(12.dp))

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "Brood Nest Temperature",
                            fontSize = 14.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = TextPrimary
                        )
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(8.dp)
                                    .clip(CircleShape)
                                    .background(AppleGreen)
                            )
                            Spacer(Modifier.width(4.dp))
                            Text(
                                text = "Homeostasis (34–35°C)",
                                fontSize = 11.sp,
                                color = TextSecondary
                            )
                        }
                    }

                    Spacer(Modifier.height(14.dp))

                    // Clean Minimalist Apple Canvas Graph
                    AppleTempCanvas(readings = chartReadings)

                    Spacer(Modifier.height(16.dp))
                    HorizontalDivider(color = BorderHairline, thickness = 0.8.dp)
                    Spacer(Modifier.height(12.dp))

                    // Summary Row: Min, Avg, Max, Events (dynamically computed from chart readings)
                    val temps = chartReadings.mapNotNull { it.broodTemp.toDoubleOrNull() }
                    val minVal = temps.minOrNull() ?: liveBroodTemp
                    val avgVal = if (temps.isNotEmpty()) temps.average() else liveBroodTemp
                    val maxVal = temps.maxOrNull() ?: liveBroodTemp

                    val minStr = String.format(java.util.Locale.US, "%.1f°C", minVal)
                    val avgStr = String.format(java.util.Locale.US, "%.1f°C", avgVal)
                    val maxStr = String.format(java.util.Locale.US, "%.1f°C", maxVal)
                    val critCount = chartReadings.count { it.status == "Critical" || it.status == "Emergency" }
                    val warnCount = chartReadings.count { it.status == "Warning" }
                    val eventsStr = "$critCount Crit • $warnCount Warn"

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        StatColumn(minStr, "Minimum")
                        StatColumn(avgStr, "Average")
                        StatColumn(maxStr, "Maximum")
                        StatColumn(eventsStr, "Events", accent = if (critCount > 0) AppleRed else if (warnCount > 0) AppleAmber else TextPrimary)
                    }
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 4 & 5. HISTORICAL SUMMARY & ACCESS TO FULL HISTORY
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Historical Data Collection",
                subtitle = "Access all stored readings from Data Collection History"
            )

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Text(
                        text = "PERIOD SUMMARY — LAST 7 DAYS",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        color = TextSecondary,
                        letterSpacing = 0.5.sp
                    )

                    Spacer(Modifier.height(12.dp))

                    val histReadings = if (historyReadings.isNotEmpty()) historyReadings else chartReadings
                    val histTemps = histReadings.mapNotNull { it.broodTemp.toDoubleOrNull() }
                    val histHumids = histReadings.mapNotNull { it.humidity.toDoubleOrNull() }

                    val histAvgTemp = if (histTemps.isNotEmpty()) String.format(java.util.Locale.US, "%.1f°C", histTemps.average()) else String.format(java.util.Locale.US, "%.1f°C", liveBroodTemp)
                    val histMinTemp = if (histTemps.isNotEmpty()) String.format(java.util.Locale.US, "%.1f°C", histTemps.minOrNull()) else String.format(java.util.Locale.US, "%.1f°C", liveBroodTemp)
                    val histMaxTemp = if (histTemps.isNotEmpty()) String.format(java.util.Locale.US, "%.1f°C", histTemps.maxOrNull()) else String.format(java.util.Locale.US, "%.1f°C", liveBroodTemp)
                    val histAvgHum = if (histHumids.isNotEmpty()) String.format(java.util.Locale.US, "%.1f%%", histHumids.average()) else "${liveHumidity.toInt()}%"

                    val histAnomalies = histReadings.count { it.aiScore >= 0.50f || it.status == "Warning" || it.status == "Critical" || it.status == "Emergency" }
                    val histWarnings = histReadings.count { it.status == "Warning" }
                    val histCritical = histReadings.count { it.status == "Critical" || it.status == "Emergency" }
                    val histPdr = "98.6%"

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        StatColumn(histAvgTemp, "Avg Temp")
                        StatColumn(histMinTemp, "Min Temp")
                        StatColumn(histMaxTemp, "Max Temp")
                        StatColumn(histAvgHum, "Avg Humidity")
                    }

                    Spacer(Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        StatColumn("$histAnomalies", "Anomalies", accent = if (histAnomalies > 0) AppleAmber else TextPrimary)
                        StatColumn("$histWarnings", "Warnings", accent = if (histWarnings > 0) AppleAmber else TextPrimary)
                        StatColumn("$histCritical", "Critical", accent = if (histCritical > 0) AppleRed else TextPrimary)
                        StatColumn(histPdr, "PDR / Radio")
                    }

                    Spacer(Modifier.height(16.dp))

                    Button(
                        onClick = onOpenHistory,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(46.dp),
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = BgCanvas,
                            contentColor = TextPrimary
                        ),
                        border = BorderStroke(1.dp, BorderHairline)
                    ) {
                        Text(
                            text = "Open Data History Table →",
                            fontSize = 14.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 6. AI ANOMALY HISTORY (Score Graph 0.0 - 1.0)
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "AI Anomaly History",
                subtitle = "TinyML on-device INT8 autoencoder reconstruction error"
            )

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "Reconstruction Anomaly Score (0.0 – 1.0)",
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = TextPrimary
                        )
                        Text(
                            text = "Threshold: 0.70",
                            fontSize = 12.sp,
                            color = AppleAmber
                        )
                    }

                    Spacer(Modifier.height(14.dp))

                    AppleAiScoreCanvas(readings = chartReadings)

                    Spacer(Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(
                            text = "🟢 Normal: < 0.50",
                            fontSize = 11.sp,
                            color = TextSecondary
                        )
                        Text(
                            text = "🟡 Warning: 0.50–0.70",
                            fontSize = 11.sp,
                            color = TextSecondary
                        )
                        Text(
                            text = "🔴 Critical: > 0.70",
                            fontSize = 11.sp,
                            color = TextSecondary
                        )
                    }
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 7. ENVIRONMENTAL HISTORY (Selectable Graph Modes)
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Environmental History",
                subtitle = "Multi-parameter telemetry"
            )

            AppleSegmentedControl(
                items = envTabs,
                selectedItem = selectedEnvTab,
                onSelect = { selectedEnvTab = it }
            )

            Spacer(Modifier.height(12.dp))

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Text(
                        text = "$selectedEnvTab Trend (24h)",
                        fontSize = 14.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = TextPrimary
                    )

                    Spacer(Modifier.height(12.dp))

                    AppleEnvCanvas(mode = selectedEnvTab, readings = chartReadings)

                    Spacer(Modifier.height(12.dp))

                    Text(
                        text = when (selectedEnvTab) {
                            "Humidity" -> "Brood relative humidity consistently maintained at 66%–71%."
                            "Environment" -> "Atmospheric pressure: 1012.8 hPa • Gas resistance: 42.1 kΩ"
                            else -> "Thermal homeostasis maintained within 0.3°C variance."
                        },
                        fontSize = 12.sp,
                        color = TextSecondary
                    )
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 8. THERMAL BEHAVIOUR ANALYSIS (Calculated Insights & Compare)
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Thermal Behaviour Analysis",
                subtitle = "On-device derived thermal dynamics"
            )

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    val temps = chartReadings.mapNotNull { it.broodTemp.toDoubleOrNull() }
                    val minVal = temps.minOrNull() ?: liveBroodTemp
                    val avgVal = if (temps.isNotEmpty()) temps.average() else liveBroodTemp
                    val maxVal = temps.maxOrNull() ?: liveBroodTemp
                    val avgStr = String.format(java.util.Locale.US, "%.1f°C", avgVal)
                    val critCount = chartReadings.count { it.status == "Critical" || it.status == "Emergency" }
                    val warnCount = chartReadings.count { it.status == "Warning" }

                    val currentTrend = when {
                        liveBroodTemp > 36.0 -> "Heating"
                        liveBroodTemp < 34.0 -> "Cooling"
                        else -> "Stable"
                    }
                    val tempDiff = if (temps.size >= 2) temps.first() - temps.last() else 0.0
                    val tempDiffStr = if (tempDiff >= 0) String.format(java.util.Locale.US, "+%.1f°C", tempDiff) else String.format(java.util.Locale.US, "%.1f°C", tempDiff)
                    val rangeVal = (maxVal - minVal).coerceAtLeast(0.0)
                    val rangeStr = String.format(java.util.Locale.US, "%.1f°C", rangeVal)
                    val trend24h = when {
                        tempDiff > 0.4 -> "Warming"
                        tempDiff < -0.4 -> "Cooling"
                        else -> "Stable"
                    }

                    // Thermal Analysis Metrics
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        StatColumn(currentTrend, "Current Trend", accent = if (currentTrend == "Stable") AppleGreen else AppleAmber)
                        StatColumn(trend24h, "24h Trend")
                        StatColumn(tempDiffStr, "Temp Change")
                    }

                    Spacer(Modifier.height(14.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        StatColumn(rangeStr, "Avg Daily Range")
                        StatColumn(if (rangeVal <= 1.5) "Good" else "Variable", "Thermal Stability", accent = if (rangeVal <= 1.5) AppleGreen else AppleAmber)
                    }

                    Spacer(Modifier.height(16.dp))
                    HorizontalDivider(color = BorderHairline, thickness = 0.8.dp)
                    Spacer(Modifier.height(14.dp))

                    // Compare Periods Section
                    Text(
                        text = "COMPARE PERIODS — TODAY VS YESTERDAY",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        color = TextSecondary,
                        letterSpacing = 0.5.sp
                    )

                    Spacer(Modifier.height(10.dp))

                    AppleInsightRow("Average Temperature", avgStr, AppleGreen)
                    AppleInsightRow("Thermal Stability", if (rangeVal <= 1.5) "Optimal (Low Var)" else "Elevated Variance", AppleGreen)
                    AppleInsightRow("Anomaly Events", if (critCount + warnCount == 0) "0 Active (Normal)" else "$critCount Critical • $warnCount Warning", if (critCount + warnCount > 0) AppleAmber else TextPrimary)
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 9. EVENT AND ALERT HISTORY (With Filters & Acknowledge Modal)
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Event & Alert History",
                subtitle = "Traceable intervention log with operator sign-off"
            )

            AppleSegmentedControl(
                items = eventFilters,
                selectedItem = selectedEventFilter,
                onSelect = { selectedEventFilter = it }
            )

            Spacer(Modifier.height(12.dp))

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    if (alertEvents.isEmpty()) {
                        Text(
                            text = "No $selectedEventFilter events recorded.",
                            fontSize = 13.sp,
                            color = TextSecondary,
                            modifier = Modifier.padding(vertical = 12.dp)
                        )
                    } else {
                        alertEvents.forEachIndexed { index, event ->
                            AppleEventItem(
                                event = event,
                                onAcknowledge = {
                                    acknowledgingEventId = event.id
                                    ackNote = ""
                                }
                            )
                            if (index < alertEvents.lastIndex) {
                                HorizontalDivider(
                                    color = BorderHairline,
                                    thickness = 0.6.dp,
                                    modifier = Modifier.padding(vertical = 10.dp)
                                )
                            }
                        }
                    }
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 10. ENVIRONMENTAL STATS (Secondary Measurements)
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Environmental Stats",
                subtitle = "Secondary atmospheric measurements"
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                MetricCard(
                    title = "Humidity",
                    value = "${liveHumidity.toInt()}%",
                    sub = "Brood zone",
                    accent = TextPrimary,
                    modifier = Modifier.weight(1f)
                )
                MetricCard(
                    title = "Hive Air Quality",
                    value = "Normal",
                    sub = "BME688 sensor",
                    accent = AppleGreen,
                    modifier = Modifier.weight(1f)
                )
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 11. BATTERY AND POWER STATUS
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Battery & Power Status",
                subtitle = "Energy model & autonomous lifespan"
            )

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "Cell Capacity: 87%",
                            fontSize = 17.sp,
                            fontWeight = FontWeight.Bold,
                            color = TextPrimary
                        )
                        Text(
                            text = "3.91 V",
                            fontSize = 15.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = TextSecondary
                        )
                    }

                    Spacer(Modifier.height(10.dp))

                    // Battery Progress Bar
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(8.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .background(BorderHairline)
                    ) {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth(0.87f)
                                .fillMaxHeight()
                                .clip(RoundedCornerShape(4.dp))
                                .background(AppleGreen)
                        )
                    }

                    Spacer(Modifier.height(14.dp))

                    AppleInsightRow("Operating Status", "Normal (RTC Deep Sleep)", AppleGreen)
                    AppleInsightRow("Last Updated", "2 min ago", TextSecondary)
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 12. COMMUNICATION STATUS (Streamlined LoRa link status)
        // ==================================================================
        item {
            AppleSectionHeader(
                title = "Communication Status",
                subtitle = "Long-range LoRa link telemetry"
            )

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    AppleInsightRow("LoRa Link", "Connected (868 MHz)", AppleGreen)
                    AppleInsightRow("Signal Strength", "-82 dBm • Good", TextPrimary)
                    AppleInsightRow("Gateway Status", "Online", AppleGreen)
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        // ==================================================================
        // 13. SYSTEM INFORMATION (Collapsible About Device / System)
        // ==================================================================
        item {
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(20.dp))
                    .clickable { systemInfoExpanded = !systemInfoExpanded },
                shape = RoundedCornerShape(20.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline),
                elevation = CardDefaults.cardElevation(0.dp)
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "About Device & System",
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = TextPrimary
                        )
                        Text(
                            text = if (systemInfoExpanded) "▲ Hide" else "▼ Show Details",
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Medium,
                            color = AppleBlue
                        )
                    }

                    if (systemInfoExpanded) {
                        Spacer(Modifier.height(14.dp))
                        HorizontalDivider(color = BorderHairline, thickness = 0.8.dp)
                        Spacer(Modifier.height(12.dp))

                        AppleInsightRow("Node ID", "BEHIVE-001", TextPrimary)
                        AppleInsightRow("Firmware Version", "v1.0.0 (ESP32-C3)", TextPrimary)
                        AppleInsightRow("AI Model", "BeHive AI v1.0 (TinyML INT8)", TextPrimary)
                        AppleInsightRow("Model Footprint", "24-8-3-8-24 Autoencoder (3.4 KB)", TextSecondary)
                        AppleInsightRow("Gateway Status", "Online (Active Sync)", AppleGreen)
                        AppleInsightRow("Last Boot", "Sep 3, 2026", TextSecondary)
                        AppleInsightRow("Uptime", "48 Hours 24 Mins", TextSecondary)
                        AppleInsightRow("IEEE Challenge", "HART HardwAIre Phase 2", TextPrimary)
                    }
                }
            }

            Spacer(Modifier.height(16.dp))

            // Delete Hive Action Button
            Button(
                onClick = { showDeleteDialog = true },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(48.dp),
                shape = RoundedCornerShape(14.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = AppleRed.copy(alpha = 0.08f),
                    contentColor = AppleRed
                ),
                border = BorderStroke(1.dp, AppleRed.copy(alpha = 0.25f)),
                elevation = ButtonDefaults.buttonElevation(0.dp)
            ) {
                Text(
                    text = "Delete / Unpair Hive",
                    fontSize = 15.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = AppleRed
                )
            }

            Spacer(Modifier.height(36.dp))
        }
    }

    // ======================================================================
    // RED CRITICAL FLASH & WARNING BANNER OVERLAY
    // ======================================================================
    if (showCriticalFlash && flashAlpha > 0.01f) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Color(0xFFD70015).copy(alpha = flashAlpha))
                .clickable { showCriticalFlash = false },
            contentAlignment = Alignment.Center
        ) {
            Card(
                modifier = Modifier
                    .fillMaxWidth(0.92f)
                    .padding(16.dp),
                shape = RoundedCornerShape(24.dp),
                colors = CardDefaults.cardColors(containerColor = Color.White),
                border = BorderStroke(2.dp, Color(0xFFD70015)),
                elevation = CardDefaults.cardElevation(16.dp)
            ) {
                Column(
                    modifier = Modifier.padding(24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = "⚠️",
                        fontSize = 44.sp
                    )
                    Spacer(Modifier.height(10.dp))
                    Text(
                        text = "CRITICAL ALERT",
                        fontSize = 20.sp,
                        fontWeight = FontWeight.ExtraBold,
                        color = Color(0xFFD70015),
                        letterSpacing = 1.sp
                    )
                    Spacer(Modifier.height(6.dp))
                    if (criticalFlashTemp.isNotBlank()) {
                        Text(
                            text = criticalFlashTemp,
                            fontSize = 32.sp,
                            fontWeight = FontWeight.Black,
                            color = Color(0xFF1C1C1E)
                        )
                        Spacer(Modifier.height(6.dp))
                    }
                    Text(
                        text = criticalFlashMessage,
                        fontSize = 14.sp,
                        color = Color(0xFF3A3A3C),
                        textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                        lineHeight = 20.sp
                    )
                    Spacer(Modifier.height(20.dp))
                    Button(
                        onClick = { showCriticalFlash = false },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xFFD70015),
                            contentColor = Color.White
                        ),
                        shape = RoundedCornerShape(14.dp),
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(46.dp)
                    ) {
                        Text(
                            text = "DISMISS ALERT",
                            fontWeight = FontWeight.Bold,
                            fontSize = 14.sp
                        )
                    }
                }
            }
        }
    }
    }

    // ======================================================================
    // MODAL 1: RENAME HIVE DIALOG (Apple Style)
    // ======================================================================
    if (showRenameDialog) {
        AlertDialog(
            onDismissRequest = { showRenameDialog = false },
            containerColor = CardBg,
            shape = RoundedCornerShape(20.dp),
            title = {
                Text(
                    text = "Rename Hive",
                    fontSize = 18.sp,
                    fontWeight = FontWeight.Bold,
                    color = TextPrimary
                )
            },
            text = {
                Column {
                    Text(
                        text = "Enter a friendly identifier for this BeHive node:",
                        fontSize = 13.sp,
                        color = TextSecondary,
                        modifier = Modifier.padding(bottom = 12.dp)
                    )
                    OutlinedTextField(
                        value = renameDraft,
                        onValueChange = { renameDraft = it },
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        if (renameDraft.isNotBlank()) {
                            onRename(renameDraft.trim())
                        }
                        showRenameDialog = false
                    }
                ) {
                    Text("Save", fontWeight = FontWeight.Bold, color = AppleBlue)
                }
            },
            dismissButton = {
                TextButton(onClick = { showRenameDialog = false }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
    }

    // ======================================================================
    // MODAL: DELETE HIVE CONFIRMATION DIALOG (Apple Style)
    // ======================================================================
    if (showDeleteDialog) {
        AlertDialog(
            onDismissRequest = { showDeleteDialog = false },
            containerColor = CardBg,
            shape = RoundedCornerShape(20.dp),
            title = {
                Text(
                    text = "Delete Hive?",
                    fontSize = 18.sp,
                    fontWeight = FontWeight.Bold,
                    color = AppleRed
                )
            },
            text = {
                Text(
                    text = "Are you sure you want to unpair $hiveName (BEHIVE-001)? You can rediscover and re-add this node at any time.",
                    fontSize = 14.sp,
                    color = TextSecondary
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        showDeleteDialog = false
                        onDelete()
                    }
                ) {
                    Text("Delete Hive", fontWeight = FontWeight.Bold, color = AppleRed)
                }
            },
            dismissButton = {
                TextButton(onClick = { showDeleteDialog = false }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
    }

    // ======================================================================
    // MODAL 2: ACKNOWLEDGE ALERT (IEEE Spec Section 8.1 operator audit note)
    // ======================================================================
    if (acknowledgingEventId != null) {
        AlertDialog(
            onDismissRequest = { acknowledgingEventId = null },
            containerColor = CardBg,
            shape = RoundedCornerShape(20.dp),
            title = {
                Text(
                    text = "Acknowledge Alert",
                    fontSize = 18.sp,
                    fontWeight = FontWeight.Bold,
                    color = TextPrimary
                )
            },
            text = {
                Column {
                    Text(
                        text = "Add an operator intervention note for this anomaly:",
                        fontSize = 13.sp,
                        color = TextSecondary,
                        modifier = Modifier.padding(bottom = 12.dp)
                    )
                    OutlinedTextField(
                        value = ackNote,
                        onValueChange = { ackNote = it },
                        placeholder = { Text("e.g. Inspected hive; cluster contracted due to morning frost.") },
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val eventId = acknowledgingEventId
                        if (eventId != null) {
                            screenScope.launch {
                                try {
                                    if (CloudConfig.isConfigured) {
                                        BeHiveCloudClient.acknowledgeAlert(eventId, ackNote)
                                    }
                                } catch (_: Exception) {
                                }
                                dbHelper.acknowledgeAlert(eventId, ackNote)
                                alertRefreshTrigger++
                            }
                        }
                        acknowledgingEventId = null
                    }
                ) {
                    Text("Submit Note", fontWeight = FontWeight.Bold, color = AppleBlue)
                }
            },
            dismissButton = {
                TextButton(onClick = { acknowledgingEventId = null }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
    }
}

/* ==========================================================================
   SCREEN 5: DEDICATED DATA HISTORY (Section 4 with Search & Filters)
   ========================================================================== */

@Composable
private fun DataHistoryScreen(
    hiveName: String,
    dbHelper: BeHiveDatabaseHelper,
    onBack: () -> Unit
) {
    var searchQuery by remember { mutableStateOf("") }
    var selectedStatusFilter by remember { mutableStateOf("All") }
    var anomaliesOnly by remember { mutableStateOf(false) }
    var selectedTimeFilter by remember { mutableStateOf("24H") }
    var readingsFromDb by remember { mutableStateOf<List<HistoricalReading>>(emptyList()) }
    var usingCloud by remember { mutableStateOf(false) }
    val historyScope = rememberCoroutineScope()
    val context = LocalContext.current

    val statusFilters = listOf("All", "Normal", "Warning", "Critical")
    val timeFilters = listOf("1H", "6H", "24H", "7D", "30D")

    LaunchedEffect(searchQuery, selectedStatusFilter, anomaliesOnly, selectedTimeFilter) {
        val local = {
                dbHelper.getAllReadings(
                    searchQuery = searchQuery,
                    statusFilter = selectedStatusFilter,
                    anomaliesOnly = anomaliesOnly,
                    timeRange = selectedTimeFilter
                )
        }
        readingsFromDb = try {
            if (CloudConfig.isConfigured) {
                usingCloud = true
                BeHiveCloudClient.fetchTelemetry(
                    timeRange = compactTimeRange(selectedTimeFilter),
                    status = selectedStatusFilter,
                    anomaliesOnly = anomaliesOnly,
                    search = searchQuery,
                )
            } else {
                usingCloud = false
                local()
            }
        } catch (_: Exception) {
            usingCloud = false
            local()
        }
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 18.dp)
    ) {
        item {
            Spacer(Modifier.height(12.dp))
            AppleNavBar(title = "Data History", onBack = onBack)
            Spacer(Modifier.height(16.dp))

            Text(
                text = "📊 Historical Telemetry",
                fontSize = 24.sp,
                fontWeight = FontWeight.Bold,
                color = TextPrimary
            )
            Text(
                text = if (usingCloud) {
                    "$hiveName • BEHIVE-001 • Supabase cloud archive"
                } else {
                    "$hiveName • BEHIVE-001 • Local Data Collection Archive"
                },
                fontSize = 13.sp,
                color = TextSecondary,
                modifier = Modifier.padding(top = 2.dp, bottom = 18.dp)
            )

            // Search Bar (Apple Inset Style)
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(12.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(1.dp, BorderHairline)
            ) {
                TextField(
                    value = searchQuery,
                    onValueChange = { searchQuery = it },
                    placeholder = { Text("Search date, time, or status…", color = TextTertiary, fontSize = 14.sp) },
                    singleLine = true,
                    colors = TextFieldDefaults.colors(
                        focusedContainerColor = Color.Transparent,
                        unfocusedContainerColor = Color.Transparent,
                        focusedIndicatorColor = Color.Transparent,
                        unfocusedIndicatorColor = Color.Transparent
                    ),
                    modifier = Modifier.fillMaxWidth()
                )
            }

            Spacer(Modifier.height(12.dp))

            // Filters row
            AppleSegmentedControl(
                items = statusFilters,
                selectedItem = selectedStatusFilter,
                onSelect = { selectedStatusFilter = it }
            )

            Spacer(Modifier.height(10.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(
                        checked = anomaliesOnly,
                        onCheckedChange = { anomaliesOnly = it },
                        colors = CheckboxDefaults.colors(checkedColor = AppleAmber)
                    )
                    Text("Anomalies Only (Score ≥ 0.50)", fontSize = 13.sp, color = TextPrimary)
                }

                AppleSegmentedControl(
                    items = timeFilters,
                    selectedItem = selectedTimeFilter,
                    onSelect = { selectedTimeFilter = it },
                    modifier = Modifier.width(160.dp)
                )
            }

            Spacer(Modifier.height(16.dp))

            // History Table Header Card
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp),
                colors = CardDefaults.cardColors(containerColor = SegmentedBg)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text("Date & Time", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = TextSecondary, modifier = Modifier.weight(1.3f))
                    Text("Brood", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = TextSecondary, modifier = Modifier.weight(0.9f))
                    Text("Humidity", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = TextSecondary, modifier = Modifier.weight(0.9f))
                    Text("AI Score", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = TextSecondary, modifier = Modifier.weight(0.9f))
                    Text("Status", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = TextSecondary, modifier = Modifier.weight(1.0f), textAlign = TextAlign.End)
                }
            }
        }

        // History Table Rows
        items(readingsFromDb) { reading ->
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(0.dp),
                colors = CardDefaults.cardColors(containerColor = CardBg),
                border = BorderStroke(0.5.dp, BorderHairline)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 12.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(modifier = Modifier.weight(1.3f)) {
                        Text(reading.dateTime, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary)
                        Text(reading.relative, fontSize = 11.sp, color = TextSecondary)
                    }

                    Text("${reading.broodTemp}°C", fontSize = 13.sp, color = TextPrimary, modifier = Modifier.weight(0.9f))
                    Text("${reading.humidity}%", fontSize = 13.sp, color = TextSecondary, modifier = Modifier.weight(0.9f))
                    Text(String.format("%.2f", reading.aiScore), fontSize = 13.sp, fontWeight = FontWeight.Medium, color = if (reading.aiScore >= 0.70f) AppleRed else if (reading.aiScore >= 0.50f) AppleAmber else TextPrimary, modifier = Modifier.weight(0.9f))

                    Box(modifier = Modifier.weight(1.0f), contentAlignment = Alignment.CenterEnd) {
                        val badgeColor = when (reading.status) {
                            "Critical" -> AppleRed
                            "Warning" -> AppleAmber
                            else -> AppleGreen
                        }
                        AppleStatusBadge(reading.status, badgeColor)
                    }
                }
            }
        }

        item {
            Spacer(Modifier.height(18.dp))

            // Export CSV button as required by IEEE section 8.1
            OutlinedButton(
                onClick = {
                    historyScope.launch {
                        val csv = try {
                            if (CloudConfig.isConfigured) {
                                BeHiveCloudClient.exportCsv()
                            } else {
                                dbHelper.exportCsvString()
                            }
                        } catch (_: Exception) {
                            dbHelper.exportCsvString()
                        }
                        val send = Intent(Intent.ACTION_SEND).apply {
                            type = "text/csv"
                            putExtra(Intent.EXTRA_SUBJECT, "behive_telemetry.csv")
                            putExtra(Intent.EXTRA_TEXT, csv)
                        }
                        context.startActivity(Intent.createChooser(send, "Export CSV"))
                    }
                },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(48.dp),
                shape = RoundedCornerShape(12.dp),
                border = BorderStroke(1.dp, BorderHairline)
            ) {
                Text(
                    if (usingCloud) "Export Verified CSV Dataset (From Supabase)"
                    else "Export Verified CSV Dataset",
                    fontSize = 13.sp,
                    color = TextPrimary
                )
            }

            Spacer(Modifier.height(36.dp))
        }
    }
}

private fun compactTimeRange(label: String): String = when {
    label.startsWith("1H") || label.startsWith("1 Hour") -> "1h"
    label.startsWith("6H") || label.startsWith("6 Hours") -> "6h"
    label.startsWith("7D") || label.startsWith("7 Days") -> "7d"
    label.startsWith("30D") || label.startsWith("30 Days") -> "30d"
    else -> "24h"
}

/* ==========================================================================
   MINIMALIST APPLE REUSABLE COMPONENTS
   ========================================================================== */

@Composable
private fun AppleNavBar(title: String, onBack: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Row(
            modifier = Modifier
                .defaultMinSize(minWidth = 56.dp, minHeight = 44.dp)
                .clip(RoundedCornerShape(10.dp))
                .clickable(onClick = onBack)
                .padding(horizontal = 8.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "‹",
                fontSize = 32.sp,
                fontWeight = FontWeight.Light,
                color = AppleBlue
            )
            Spacer(Modifier.width(2.dp))
            Text(
                text = "Back",
                fontSize = 17.sp,
                fontWeight = FontWeight.Normal,
                color = AppleBlue
            )
        }

        Spacer(Modifier.weight(1f))

        Text(
            text = title,
            fontSize = 17.sp,
            fontWeight = FontWeight.SemiBold,
            color = TextPrimary
        )

        Spacer(Modifier.weight(1f))
        Spacer(Modifier.width(56.dp)) // Optical balance matching back button
    }
}

@Composable
private fun AppleSectionHeader(title: String, subtitle: String? = null) {
    Column(modifier = Modifier.padding(bottom = 10.dp)) {
        Text(
            text = title,
            fontSize = 18.sp,
            fontWeight = FontWeight.Bold,
            color = TextPrimary,
            letterSpacing = (-0.3).sp
        )
        if (subtitle != null) {
            Text(
                text = subtitle,
                fontSize = 12.sp,
                color = TextSecondary,
                modifier = Modifier.padding(top = 2.dp)
            )
        }
    }
}

@Composable
private fun AppleStatusBadge(status: String, color: Color) {
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(12.dp))
            .background(color.copy(alpha = 0.12f))
            .padding(horizontal = 9.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(color)
        )
        Spacer(Modifier.width(5.dp))
        Text(
            text = status,
            fontSize = 12.sp,
            fontWeight = FontWeight.SemiBold,
            color = color
        )
    }
}

@Composable
private fun StatPill(value: String, label: String) {
    Column {
        Text(value, fontSize = 16.sp, fontWeight = FontWeight.Bold, color = TextPrimary)
        Text(label, fontSize = 11.sp, color = TextSecondary)
    }
}

@Composable
private fun StatColumn(value: String, label: String, accent: Color = TextPrimary) {
    Column {
        Text(value, fontSize = 15.sp, fontWeight = FontWeight.Bold, color = accent)
        Text(label, fontSize = 11.sp, color = TextSecondary)
    }
}

@Composable
private fun MetricCard(
    title: String,
    value: String,
    sub: String,
    accent: Color,
    modifier: Modifier = Modifier
) {
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = CardBg),
        border = BorderStroke(1.dp, BorderHairline),
        elevation = CardDefaults.cardElevation(0.dp)
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(title, fontSize = 12.sp, color = TextSecondary, fontWeight = FontWeight.Medium)
            Spacer(Modifier.height(6.dp))
            Text(value, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = accent)
            Spacer(Modifier.height(3.dp))
            Text(sub, fontSize = 11.sp, color = TextTertiary)
        }
    }
}

@Composable
private fun AppleInsightRow(label: String, value: String, valueColor: Color = TextPrimary) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 5.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(label, fontSize = 13.sp, color = TextSecondary)
        Text(value, fontSize = 13.sp, fontWeight = FontWeight.Medium, color = valueColor)
    }
}

@Composable
private fun AppleSegmentedControl(
    items: List<String>,
    selectedItem: String,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier.fillMaxWidth()
) {
    Row(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(SegmentedBg)
            .padding(3.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        items.forEach { item ->
            val isSelected = item == selectedItem
            Box(
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(9.dp))
                    .background(if (isSelected) SegmentedSelected else Color.Transparent)
                    .clickable { onSelect(item) }
                    .padding(vertical = 6.dp),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = item,
                    fontSize = 12.sp,
                    fontWeight = if (isSelected) FontWeight.SemiBold else FontWeight.Normal,
                    color = if (isSelected) TextPrimary else TextSecondary,
                    textAlign = TextAlign.Center
                )
            }
        }
    }
}

@Composable
private fun AppleEventItem(event: AlertEvent, onAcknowledge: () -> Unit) {
    val indicatorColor = when (event.severity) {
        "Critical" -> AppleRed
        "Warning" -> AppleAmber
        else -> AppleGreen
    }

    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top
    ) {
        Box(
            modifier = Modifier
                .padding(top = 4.dp)
                .size(9.dp)
                .clip(CircleShape)
                .background(indicatorColor)
        )

        Spacer(Modifier.width(12.dp))

        Column(modifier = Modifier.weight(1f)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(event.title, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary)
                Text(event.time, fontSize = 11.sp, color = TextSecondary)
            }
            Text(event.detail, fontSize = 12.sp, color = TextSecondary, modifier = Modifier.padding(top = 2.dp))

            if (event.severity == "Critical" || event.severity == "Warning") {
                Spacer(Modifier.height(6.dp))
                Text(
                    text = "Acknowledge Alert & Add Note",
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = AppleBlue,
                    modifier = Modifier
                        .clickable(onClick = onAcknowledge)
                        .padding(vertical = 2.dp)
                )
            }
        }
    }
}

/* ==========================================================================
   MINIMALIST CANVAS CHARTS (Smooth curves, gradients, and event markers)
   ========================================================================== */

@Composable
private fun AppleTempCanvas(readings: List<HistoricalReading>) {
    Canvas(
        modifier = Modifier
            .fillMaxWidth()
            .height(150.dp)
    ) {
        val w = size.width
        val h = size.height

        // Parse readings in chronological order (oldest -> newest)
        val chronList = readings.reversed()
        val temps = chronList.mapNotNull { it.broodTemp.toDoubleOrNull() }
        val effectiveTemps = if (temps.isNotEmpty()) temps else listOf(34.8, 35.0, 35.2, 35.1, 35.0, 34.9, 35.1, 35.0)

        val minT = (effectiveTemps.minOrNull() ?: 34.0).coerceAtMost(30.0)
        val maxT = (effectiveTemps.maxOrNull() ?: 36.0).coerceAtLeast(42.5)

        // Shaded optimal brood homeostasis band (34°C - 36°C)
        val bandTopVal = ((36.0 - minT) / (maxT - minT)).toFloat().coerceIn(0.05f, 0.95f)
        val bandBottomVal = ((34.0 - minT) / (maxT - minT)).toFloat().coerceIn(0.05f, 0.95f)
        val bandTop = h * (1f - bandTopVal)
        val bandBottom = h * (1f - bandBottomVal)

        drawRect(
            color = AppleGreen.copy(alpha = 0.08f),
            topLeft = Offset(0f, bandTop),
            size = androidx.compose.ui.geometry.Size(w, (bandBottom - bandTop).coerceAtLeast(4f))
        )

        drawLine(color = BorderHairline, start = Offset(0f, bandTop), end = Offset(w, bandTop), strokeWidth = 1f)
        drawLine(color = BorderHairline, start = Offset(0f, bandBottom), end = Offset(w, bandBottom), strokeWidth = 1f)

        val points = effectiveTemps.map { t ->
            ((t - minT) / (maxT - minT)).toFloat().coerceIn(0.05f, 0.95f)
        }

        val path = Path()
        val fillPath = Path()

        points.forEachIndexed { index, normVal ->
            val x = if (points.size > 1) w * (index.toFloat() / (points.size - 1)) else w / 2f
            val y = h * (1f - normVal)

            if (index == 0) {
                path.moveTo(x, y)
                fillPath.moveTo(x, h)
                fillPath.lineTo(x, y)
            } else {
                path.lineTo(x, y)
                fillPath.lineTo(x, y)
            }
        }
        fillPath.lineTo(w, h)
        fillPath.close()

        val latestTemp = effectiveTemps.lastOrNull() ?: 35.0
        val lineStrokeColor = when {
            latestTemp > 40.0 -> Color(0xFFD70015)
            latestTemp >= 38.0 -> AppleRed
            latestTemp > 36.0 -> AppleAmber
            else -> AppleGreen
        }

        drawPath(
            fillPath,
            brush = Brush.verticalGradient(
                colors = listOf(lineStrokeColor.copy(alpha = 0.15f), Color.Transparent),
                startY = 0f,
                endY = h
            )
        )

        drawPath(
            path,
            color = lineStrokeColor,
            style = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round)
        )

        points.forEachIndexed { index, normVal ->
            val x = if (points.size > 1) w * (index.toFloat() / (points.size - 1)) else w / 2f
            val y = h * (1f - normVal)

            val reading = chronList.getOrNull(index)
            val isEmerg = reading?.status == "Emergency" || (reading?.broodTemp?.toDoubleOrNull() ?: 0.0) > 40.0
            val isCritical = reading?.status == "Critical" || (reading?.broodTemp?.toDoubleOrNull() ?: 0.0) >= 38.0
            val isWarning = reading?.status == "Warning" || (reading?.broodTemp?.toDoubleOrNull() ?: 0.0) > 36.0

            val ptColor = when {
                isEmerg -> Color(0xFFD70015)
                isCritical -> AppleRed
                isWarning -> AppleAmber
                else -> CardBg
            }
            val borderColor = when {
                isEmerg -> Color(0xFFD70015)
                isCritical -> AppleRed
                isWarning -> AppleAmber
                else -> AppleGreen
            }

            if (points.size <= 24 || isEmerg || isCritical || isWarning || index == 0 || index == points.lastIndex) {
                drawCircle(borderColor, radius = 5.dp.toPx(), center = Offset(x, y))
                drawCircle(ptColor, radius = 3.dp.toPx(), center = Offset(x, y))
            }
        }
    }
}

@Composable
private fun AppleAiScoreCanvas(readings: List<HistoricalReading>) {
    Canvas(
        modifier = Modifier
            .fillMaxWidth()
            .height(130.dp)
    ) {
        val w = size.width
        val h = size.height

        val critY = h * (1f - 0.70f)
        val warnY = h * (1f - 0.50f)

        drawLine(color = AppleRed.copy(alpha = 0.4f), start = Offset(0f, critY), end = Offset(w, critY), strokeWidth = 1.dp.toPx())
        drawLine(color = AppleAmber.copy(alpha = 0.4f), start = Offset(0f, warnY), end = Offset(w, warnY), strokeWidth = 1.dp.toPx())

        val chronList = readings.reversed()
        val scores = if (chronList.isNotEmpty()) {
            chronList.map { it.aiScore.coerceIn(0.0f, 1.0f) }
        } else {
            listOf(0.08f, 0.10f, 0.12f, 0.09f, 0.11f, 0.10f, 0.09f, 0.10f)
        }
        val path = Path()

        scores.forEachIndexed { i, score ->
            val x = if (scores.size > 1) w * (i.toFloat() / (scores.size - 1)) else w / 2f
            val y = h * (1f - score)
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }

        val latestScore = scores.lastOrNull() ?: 0.1f
        val lineColor = when {
            latestScore >= 0.70f -> AppleRed
            latestScore >= 0.50f -> AppleAmber
            else -> AppleGreen
        }

        drawPath(path, color = lineColor, style = Stroke(width = 2.5.dp.toPx(), cap = StrokeCap.Round))

        scores.forEachIndexed { i, score ->
            val x = if (scores.size > 1) w * (i.toFloat() / (scores.size - 1)) else w / 2f
            val y = h * (1f - score)
            val color = if (score >= 0.70f) AppleRed else if (score >= 0.50f) AppleAmber else AppleGreen
            if (scores.size <= 24 || score >= 0.50f || i == 0 || i == scores.lastIndex) {
                drawCircle(color, radius = 3.5.dp.toPx(), center = Offset(x, y))
            }
        }
    }
}

@Composable
private fun AppleEnvCanvas(mode: String, readings: List<HistoricalReading>) {
    Canvas(
        modifier = Modifier
            .fillMaxWidth()
            .height(120.dp)
    ) {
        val w = size.width
        val h = size.height

        val chronList = readings.reversed()
        val vals = when (mode) {
            "Humidity" -> {
                if (chronList.isNotEmpty()) {
                    chronList.map { (it.humidity.toFloatOrNull() ?: 65f) / 100f }
                } else {
                    listOf(0.66f, 0.68f, 0.67f, 0.65f, 0.66f, 0.65f, 0.67f)
                }
            }
            "Environment" -> {
                listOf(0.50f, 0.52f, 0.51f, 0.51f, 0.53f, 0.52f, 0.52f)
            }
            else -> {
                if (chronList.isNotEmpty()) {
                    val temps = chronList.mapNotNull { it.broodTemp.toDoubleOrNull() }
                    temps.map { ((it - 30.0) / 15.0).toFloat().coerceIn(0.1f, 0.9f) }
                } else {
                    listOf(0.48f, 0.50f, 0.49f, 0.51f, 0.50f, 0.49f, 0.50f)
                }
            }
        }

        val path = Path()
        vals.forEachIndexed { i, v ->
            val x = if (vals.size > 1) w * (i.toFloat() / (vals.size - 1)) else w / 2f
            val y = h * (1f - v.coerceIn(0.05f, 0.95f))
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }

        val lineColor = if (mode == "Humidity") AppleBlue else TextPrimary
        drawPath(path, color = lineColor, style = Stroke(width = 2.5.dp.toPx(), cap = StrokeCap.Round))
    }
}

/* ==========================================================================
   SCREEN 6: PROFILE / ABOUT ME (User Profile & Account Management)
   ========================================================================== */

@Composable
private fun ProfileScreen(
    onBack: () -> Unit,
    onSignOut: () -> Unit
) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("behive_prefs", android.content.Context.MODE_PRIVATE) }

    var name by remember { mutableStateOf(prefs.getString("user_name", "BeHive Demo Beekeeper") ?: "BeHive Demo Beekeeper") }
    var email by remember { mutableStateOf(prefs.getString("user_email", "beekeeper@behive.io") ?: "beekeeper@behive.io") }
    var phone by remember { mutableStateOf(prefs.getString("user_phone", "+1 (555) 019-2834") ?: "+1 (555) 019-2834") }
    var place by remember { mutableStateOf(prefs.getString("user_place", "San Francisco, CA") ?: "San Francisco, CA") }
    var isEditing by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 20.dp, vertical = 16.dp)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(bottom = 16.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "‹ Home",
                fontSize = 16.sp,
                color = AppleBlue,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.clickable { onBack() }
            )
            Spacer(Modifier.weight(1f))
            Text("About Me / Profile", fontSize = 17.sp, fontWeight = FontWeight.Bold, color = TextPrimary)
            Spacer(Modifier.weight(1f))
        }

        LazyColumn(
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            item {
                Card(
                    colors = CardDefaults.cardColors(containerColor = CardBg),
                    shape = RoundedCornerShape(20.dp),
                    border = BorderStroke(1.dp, BorderHairline),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier
                            .padding(24.dp)
                            .fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Box(
                            modifier = Modifier
                                .size(72.dp)
                                .clip(CircleShape)
                                .background(AppleBlue),
                            contentAlignment = Alignment.Center
                        ) {
                            Text("BH", fontSize = 26.sp, fontWeight = FontWeight.Bold, color = Color.White)
                        }
                        Spacer(Modifier.height(12.dp))
                        Text(name, fontSize = 20.sp, fontWeight = FontWeight.Bold, color = TextPrimary)
                        Text(email, fontSize = 13.sp, color = TextSecondary)
                    }
                }
            }

            item {
                Text("Profile Information", fontSize = 18.sp, fontWeight = FontWeight.Bold, color = TextPrimary)
                Text("Account details stored permanently", fontSize = 12.sp, color = TextSecondary)

                Card(
                    colors = CardDefaults.cardColors(containerColor = CardBg),
                    shape = RoundedCornerShape(20.dp),
                    border = BorderStroke(1.dp, BorderHairline),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 10.dp)
                ) {
                    Column(modifier = Modifier.padding(18.dp)) {
                        if (!isEditing) {
                            ProfileDetailRow("Full Name", name)
                            Divider(color = BorderHairline, modifier = Modifier.padding(vertical = 8.dp))
                            ProfileDetailRow("Email Address", email)
                            Divider(color = BorderHairline, modifier = Modifier.padding(vertical = 8.dp))
                            ProfileDetailRow("Phone / Contact", phone)
                            Divider(color = BorderHairline, modifier = Modifier.padding(vertical = 8.dp))
                            ProfileDetailRow("Place / Location", place)

                            Spacer(Modifier.height(16.dp))
                            OutlinedButton(
                                onClick = { isEditing = true },
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Text("✏️ Edit Profile Details")
                            }
                        } else {
                            OutlinedTextField(
                                value = name,
                                onValueChange = { name = it },
                                label = { Text("Full Name") },
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(Modifier.height(10.dp))
                            OutlinedTextField(
                                value = phone,
                                onValueChange = { phone = it },
                                label = { Text("Phone / Contact Number") },
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(Modifier.height(10.dp))
                            OutlinedTextField(
                                value = place,
                                onValueChange = { place = it },
                                label = { Text("Place / Location") },
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(Modifier.height(16.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                OutlinedButton(
                                    onClick = { isEditing = false },
                                    modifier = Modifier.weight(1f)
                                ) {
                                    Text("Cancel")
                                }
                                Button(
                                    onClick = {
                                        prefs.edit()
                                            .putString("user_name", name)
                                            .putString("user_phone", phone)
                                            .putString("user_place", place)
                                            .apply()
                                        isEditing = false
                                    },
                                    modifier = Modifier.weight(1f),
                                    colors = ButtonDefaults.buttonColors(containerColor = AppleBlue)
                                ) {
                                    Text("Save Changes")
                                }
                            }
                        }
                    }
                }
            }

            item {
                Card(
                    colors = CardDefaults.cardColors(containerColor = CardBg),
                    shape = RoundedCornerShape(20.dp),
                    border = BorderStroke(1.dp, BorderHairline),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(18.dp)) {
                        Text("Session & Account", fontSize = 13.sp, fontWeight = FontWeight.Bold, color = TextSecondary)
                        Spacer(Modifier.height(10.dp))
                        Button(
                            onClick = { onSignOut() },
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = AppleRed)
                        ) {
                            Text("🚪 Sign Out of Account")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ProfileDetailRow(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(label, fontSize = 13.sp, color = TextSecondary)
        Text(value, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary)
    }
}

/* ==========================================================================
   ELEGANT TRANSITION LOADING OVERLAY (1.5s Step Transition)
   ========================================================================== */

@Composable
private fun BeHiveTransitionLoadingView(
    title: String,
    subtitle: String
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(BgCanvas)
            .clickable(enabled = false) {}, // Intercept clicks during loading
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
            modifier = Modifier.padding(32.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(80.dp)
                    .clip(RoundedCornerShape(24.dp))
                    .background(CardBg)
                    .border(BorderStroke(1.dp, BorderHairline), RoundedCornerShape(24.dp)),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "⬡",
                    fontSize = 38.sp,
                    color = AppleBlue
                )
            }

            Spacer(Modifier.height(28.dp))

            CircularProgressIndicator(
                color = AppleBlue,
                trackColor = SegmentedBg,
                strokeWidth = 3.dp,
                modifier = Modifier.size(36.dp)
            )

            Spacer(Modifier.height(20.dp))

            Text(
                text = title,
                fontSize = 18.sp,
                fontWeight = FontWeight.Bold,
                color = TextPrimary,
                textAlign = TextAlign.Center
            )

            Spacer(Modifier.height(6.dp))

            Text(
                text = subtitle,
                fontSize = 13.sp,
                color = TextSecondary,
                textAlign = TextAlign.Center
            )
        }
    }
}


