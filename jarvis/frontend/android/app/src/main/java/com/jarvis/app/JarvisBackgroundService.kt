package com.jarvis.app

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.PowerManager
import android.os.Bundle
import android.os.Looper
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat
import android.util.Log
import androidx.core.app.NotificationCompat
import okhttp3.*
import org.json.JSONObject
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

class JarvisBackgroundService : Service() {

    companion object {
        const val CHANNEL_ID = "JarvisServiceChannel"
        const val ALERTS_CHANNEL_ID = "JarvisAlertsChannel"
        const val TAG = "JarvisBackground"
        var instance: JarvisBackgroundService? = null
    }

    private var webSocket: WebSocket? = null
    private val client = OkHttpClient.Builder()
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .pingInterval(25, TimeUnit.SECONDS)
        .build()

    private var ttsEngine: JarvisTTS? = null
    private var wakeWordEngine: JarvisWakeWordEngine? = null
    private var wakeLock: PowerManager.WakeLock? = null

    private val scheduler: ScheduledExecutorService = Executors.newSingleThreadScheduledExecutor()
    private var heartbeatTask: ScheduledFuture<*>? = null
    private var reconnectTask: ScheduledFuture<*>? = null
    private var reconnectAttempts = 0
    private var lastPongTimestamp = System.currentTimeMillis()
    private var isDestroyed = false

    private var connectivityManager: ConnectivityManager? = null
    private var networkCallback: ConnectivityManager.NetworkCallback? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Re-evaluate foreground service types if permissions were just granted
        val fromBoot = intent?.getBooleanExtra("from_boot", false) ?: false
        ensureForeground(fromBoot)
        if (isWakeWordEnabled() && ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            wakeWordEngine?.startListening()
        } else {
            wakeWordEngine?.stopListening()
        }
        // Ensures the service is revived by Android if killed under memory pressure
        return START_STICKY
    }

    private fun isWakeWordEnabled(): Boolean {
        val prefs = getSharedPreferences("jarvis_prefs", Context.MODE_PRIVATE)
        return prefs.getBoolean("wake_word_enabled", false)
    }

    private fun buildNotification(): Notification {
        val statusText = if (isWakeWordEnabled()) {
            "Connected and listening for commands..."
        } else {
            "Connected and ready in background"
        }
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("Jarvis Background Service")
            .setContentText(statusText)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setOngoing(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    private fun ensureForeground(fromBoot: Boolean = false): Boolean {
        val notification = buildNotification()
        var fgType = 0
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            fgType = ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
            if (!fromBoot) {
                if (isWakeWordEnabled()) {
                    val hasMic = ContextCompat.checkSelfPermission(
                        this, Manifest.permission.RECORD_AUDIO
                    ) == PackageManager.PERMISSION_GRANTED
                    if (hasMic && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                        fgType = fgType or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
                    }
                }
                val hasLoc = ContextCompat.checkSelfPermission(
                    this, Manifest.permission.ACCESS_FINE_LOCATION
                ) == PackageManager.PERMISSION_GRANTED || ContextCompat.checkSelfPermission(
                    this, Manifest.permission.ACCESS_COARSE_LOCATION
                ) == PackageManager.PERMISSION_GRANTED
                if (hasLoc) {
                    fgType = fgType or ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION
                }
            }
        }
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(1, notification, fgType)
            } else {
                startForeground(1, notification)
            }
            true
        } catch (e: SecurityException) {
            Log.e(TAG, "SecurityException starting foreground with mask=$fgType, falling back to dataSync", e)
            try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
                } else {
                    startForeground(1, notification)
                }
                true
            } catch (e2: Exception) {
                Log.e(TAG, "Fallback startForeground failed", e2)
                false
            }
        } catch (e: Exception) {
            Log.e(TAG, "Failed to enter foreground", e)
            false
        }
    }

    override fun onCreate() {
        super.onCreate()
        instance = this
        isDestroyed = false
        createNotificationChannels()

        // Acquire partial WakeLock so CPU keeps WebSocket and background actions alive while screen is off
        try {
            val powerManager = getSystemService(Context.POWER_SERVICE) as? PowerManager
            wakeLock = powerManager?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Jarvis::ServiceWakeLock")?.apply {
                setReferenceCounted(false)
                acquire(24 * 60 * 60 * 1000L) // 24 hours fallback limit
            }
        } catch (e: Exception) {
            Log.w(TAG, "Could not acquire WakeLock", e)
        }

        if (!ensureForeground(fromBoot = false)) {
            stopSelf()
            return
        }

        ttsEngine = JarvisTTS(this)
        wakeWordEngine = JarvisWakeWordEngine(this) {
            ttsEngine?.speak("Yes, how can I help?")
            sendToBackend(JSONObject().apply {
                put("type", "wake_word_detected")
            })
        }
        if (isWakeWordEnabled() && ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            wakeWordEngine?.startListening()
        }

        // Register network callback to automatically reconnect when network changes or recovers
        registerNetworkCallback()

        // Start companion WebSocket connection
        connectWebSocket()
    }

    /**
     * Resolves the WebSocket URL for the companion connection:
     * 1. Checks SharedPreferences ("jarvis_prefs" -> "backend_url") saved by frontend.
     * 2. Falls back to BuildConfig.VITE_API_BASE_URL.
     */
    private fun getWebSocketUrls(): List<String> {
        val prefs = getSharedPreferences("jarvis_prefs", Context.MODE_PRIVATE)
        val savedUrl = prefs.getString("backend_url", null)
        val candidateBases = mutableListOf<String>()

        if (!savedUrl.isNullOrBlank()) {
            candidateBases.add(savedUrl)
        }

        val envUrls = if (savedUrl.isNullOrBlank()) BuildConfig.VITE_API_BASE_URL else ""
        envUrls.split(",")
            .map { it.trim() }
            .filter { it.isNotBlank() }
            .forEach { if (!candidateBases.contains(it)) candidateBases.add(it) }

        return candidateBases.take(1).mapNotNull { base ->
            val uri = runCatching { java.net.URI(base.trim()) }.getOrNull()
                ?: return@mapNotNull null
            if (uri.scheme != "https" || uri.host.isNullOrBlank() || uri.userInfo != null ||
                uri.rawPath !in listOf("", "/") || uri.query != null || uri.fragment != null
            ) return@mapNotNull null
            "wss://${uri.rawAuthority}/api/ws/companion"
        }
    }

    private var currentUrlIndex = 0
    private val mainHandler = Handler(Looper.getMainLooper())

    fun reconnect() {
        Log.d(TAG, "Triggering Companion WebSocket reconnect...")
        reconnectAttempts = 0
        mainHandler.post { connectWebSocket() }
    }

    @Synchronized
    private fun connectWebSocket() {
        if (isDestroyed) return

        // Detach existing socket before closing so its async onClosed/onFailure
        // callback cannot trigger another reconnect loop for the new socket.
        val previousWs = webSocket
        webSocket = null
        try {
            previousWs?.close(1000, "Reconnecting")
        } catch (ignored: Exception) {}

        val urls = getWebSocketUrls()
        if (urls.isEmpty()) {
            Log.e(TAG, "No backend URLs configured")
            return
        }

        if (currentUrlIndex >= urls.size) {
            currentUrlIndex = 0
        }
        val url = urls[currentUrlIndex]
        Log.d(TAG, "Connecting to the configured companion server")

        val prefs = getSharedPreferences("jarvis_prefs", Context.MODE_PRIVATE)
        val requestBuilder = Request.Builder().url(url)
        val apiKey = prefs.getString("api_key", null)?.takeIf { it.isNotBlank() } ?: ""
        if (apiKey.isNotBlank() && !prefs.getString("backend_url", null).isNullOrBlank()) {
            requestBuilder.addHeader("X-API-Key", apiKey)
        }
        val request = requestBuilder.build()
        webSocket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(ws: WebSocket, response: Response) {
                if (ws !== webSocket) return
                Log.d(TAG, "Connected to Jarvis Companion endpoint: $url")
                reconnectAttempts = 0
                lastPongTimestamp = System.currentTimeMillis()

                // Register as mobile companion device with the backend
                sendToBackend(JSONObject().apply {
                    put("type", "register")
                    put("device", "mobile")
                })

                // Start application-level heartbeat ping
                startHeartbeat()
            }

            override fun onMessage(ws: WebSocket, text: String) {
                if (ws !== webSocket) return
                Log.d(TAG, "Received companion event")
                try {
                    val json = JSONObject(text)
                    handleBackendMessage(json)
                } catch (e: Exception) {
                    Log.e(TAG, "Error parsing message from backend", e)
                }
            }

            override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                if (ws !== webSocket) return
                Log.w(TAG, "WebSocket failure on $url: ${t.message}")
                webSocket = null
                stopHeartbeat()
                scheduleReconnect()
            }

            override fun onClosed(ws: WebSocket, code: Int, reason: String) {
                if (ws !== webSocket) return
                Log.d(TAG, "WebSocket closed ($code): $reason")
                webSocket = null
                stopHeartbeat()
                scheduleReconnect()
            }
        })
    }

    private fun handleBackendMessage(data: JSONObject) {
        val type = data.optString("type")
        if (type == "pong") {
            lastPongTimestamp = System.currentTimeMillis()
            return
        }

        val action = data.optString("action")
        val taskId = data.optString("task_id")
        val params = data.optJSONObject("params") ?: JSONObject()

        if (action.isBlank() && taskId.isBlank()) {
            return
        }

        Log.d(TAG, "Processing action: $action, taskId: $taskId")

        try {
            when (action) {
                "make_call" -> {
                    val number = params.optString("number")
                    if (number.isNotBlank()) {
                        val dialIntent = Intent(Intent.ACTION_DIAL).apply {
                            this.data = Uri.parse("tel:$number")
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        }
                        startActivity(dialIntent)
                        sendResult(taskId, true, "Call initiated to $number", null)
                    } else {
                        sendResult(taskId, false, null, "Missing phone number")
                    }
                }
                "send_sms" -> {
                    val number = params.optString("number")
                    val message = params.optString("message")
                    if (number.isNotBlank()) {
                        val smsIntent = Intent(Intent.ACTION_SENDTO).apply {
                            this.data = Uri.parse("smsto:$number")
                            putExtra("sms_body", message)
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        }
                        startActivity(smsIntent)
                        sendResult(taskId, true, "SMS composer opened for $number", null)
                    } else {
                        sendResult(taskId, false, null, "Missing destination phone number")
                    }
                }
                "show_notification" -> {
                    val title = params.optString("title").ifBlank { "Jarvis" }
                    val message = params.optString("message").ifBlank { params.optString("body") }
                    showNativeAlert(title, message)
                    sendResult(taskId, true, "Notification displayed", null)
                }
                "get_battery" -> {
                    val ifilter = IntentFilter(Intent.ACTION_BATTERY_CHANGED)
                    val batteryStatus: Intent? = registerReceiver(null, ifilter)
                    val level: Int = batteryStatus?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
                    val scale: Int = batteryStatus?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
                    val batteryPct = if (level >= 0 && scale > 0) (level * 100 / scale) else 0
                    val status: Int = batteryStatus?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
                    val isCharging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL
                    sendResult(taskId, true, "Battery level: $batteryPct%, Charging: $isCharging", null)
                }
                "get_location", "location" -> {
                    fetchCurrentLocation { loc ->
                        if (loc != null) {
                            val locObj = JSONObject().apply {
                                put("latitude", loc.latitude)
                                put("longitude", loc.longitude)
                                put("accuracy", loc.accuracy)
                                put("altitude", loc.altitude)
                                put("provider", loc.provider)
                                put("time", loc.time)
                            }
                            sendResult(taskId, true, locObj.toString(), null)
                        } else {
                            sendResult(taskId, false, null, "Location permission not granted or GPS unavailable")
                        }
                    }
                }
                "open_app", "launch_app" -> {
                    val target = params.optString("app_name").ifBlank {
                        params.optString("name").ifBlank { params.optString("target") }
                    }
                    val success = AppLauncher.openApp(this, target)
                    sendResult(taskId, success, if (success) "Successfully opened $target" else null, if (!success) "Failed to open $target" else null)
                }
                "close_app" -> {
                    val target = params.optString("app_name").ifBlank {
                        params.optString("name").ifBlank { params.optString("target") }
                    }
                    val success = AppLauncher.closeApp(this, target.ifBlank { "current" })
                    sendResult(taskId, success, if (success) "Successfully closed $target" else null, if (!success) "Failed to close $target" else null)
                }
                "tap", "tapXY" -> {
                    val x = params.optDouble("x", 0.0).toFloat()
                    val y = params.optDouble("y", 0.0).toFloat()
                    val target = params.optString("target")
                    val success = JarvisAccessibilityService.instance?.performAction("tap", target, x, y, "") ?: false
                    sendResult(taskId, success, if (success) "Tapped element" else null, if (!success) "Accessibility service not running or tap failed" else null)
                }
                "type_text", "type" -> {
                    val text = params.optString("text").ifBlank { params.optString("target") }
                    val success = JarvisAccessibilityService.instance?.performAction("type_text", "", 0f, 0f, text) ?: false
                    sendResult(taskId, success, if (success) "Typed text" else null, if (!success) "Accessibility service not running or type failed" else null)
                }
                "scroll" -> {
                    val dir = params.optString("direction").ifBlank { params.optString("target").ifBlank { "down" } }
                    val success = JarvisAccessibilityService.instance?.performAction("scroll", dir, 0f, 0f, "") ?: false
                    sendResult(taskId, success, if (success) "Scrolled $dir" else null, if (!success) "Accessibility service not running or scroll failed" else null)
                }
                "back", "home", "recents", "notifications" -> {
                    val success = JarvisAccessibilityService.instance?.performAction(action, "", 0f, 0f, "") ?: false
                    sendResult(taskId, success, if (success) "Performed $action" else null, if (!success) "Accessibility action $action failed" else null)
                }
                "read_screen" -> {
                    val elements = JarvisAccessibilityService.instance?.readScreen() ?: "[]"
                    sendResult(taskId, true, elements, null)
                }
                "capture_screen", "take_screenshot" -> {
                    val service = JarvisAccessibilityService.instance
                    if (service == null) {
                        sendResult(taskId, false, null, "Accessibility service not running. Enable it in Settings.")
                    } else {
                        service.captureScreen { success, base64, width, height, error ->
                            if (success && base64 != null) {
                                val res = JSONObject().apply {
                                    put("task_id", taskId)
                                    put("status", "success")
                                    put("image_base64", base64)
                                    put("width", width)
                                    put("height", height)
                                }
                                sendToBackend(res)
                            } else {
                                sendResult(taskId, false, null, error ?: "Screen capture failed")
                            }
                        }
                    }
                }
                "speak", "tts", "play_audio" -> {
                    val speechText = params.optString("text")
                    if (speechText.isNotBlank()) {
                        ttsEngine?.speak(speechText)
                    }
                    sendResult(taskId, true, "Spoken successfully", null)
                }
                else -> {
                    sendResult(taskId, false, null, "Action '$action' not supported on mobile companion")
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error executing action: $action", e)
            sendResult(taskId, false, null, e.message ?: "Execution failed")
        }
    }

    private fun sendResult(taskId: String, success: Boolean, output: String?, error: String?) {
        if (taskId.isBlank()) return
        val res = JSONObject().apply {
            put("task_id", taskId)
            put("status", if (success) "success" else "error")
            if (output != null) put("output", output)
            if (error != null) put("error", error)
        }
        sendToBackend(res)
    }

    private fun fetchCurrentLocation(callback: (Location?) -> Unit) {
        val fineGranted = ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val coarseGranted = ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED

        if (!fineGranted && !coarseGranted) {
            Log.w(TAG, "Location permission not granted")
            callback(null)
            return
        }

        val lm = getSystemService(Context.LOCATION_SERVICE) as? LocationManager
        if (lm == null) {
            callback(null)
            return
        }

        try {
            // 1. Try to get most recent last known location
            var bestLoc: Location? = null
            if (lm.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
                val gpsLoc = lm.getLastKnownLocation(LocationManager.GPS_PROVIDER)
                if (gpsLoc != null) bestLoc = gpsLoc
            }
            if (lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                val netLoc = lm.getLastKnownLocation(LocationManager.NETWORK_PROVIDER)
                if (netLoc != null && (bestLoc == null || netLoc.time > bestLoc.time)) {
                    bestLoc = netLoc
                }
            }

            // If last known location is less than 3 minutes old, use it immediately
            val now = System.currentTimeMillis()
            if (bestLoc != null && (now - bestLoc.time) < 180_000) {
                callback(bestLoc)
                return
            }

            // 2. Request single fresh update with a 6-second timeout
            var callbackFired = false
            val provider = when {
                lm.isProviderEnabled(LocationManager.GPS_PROVIDER) -> LocationManager.GPS_PROVIDER
                lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER) -> LocationManager.NETWORK_PROVIDER
                else -> null
            }

            if (provider == null) {
                callback(bestLoc)
                return
            }

            val listener = object : LocationListener {
                override fun onLocationChanged(location: Location) {
                    if (!callbackFired) {
                        callbackFired = true
                        lm.removeUpdates(this)
                        callback(location)
                    }
                }
                override fun onProviderEnabled(provider: String) {}
                override fun onProviderDisabled(provider: String) {}
                @Deprecated("Deprecated in Java")
                override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
            }

            Looper.getMainLooper()?.let { looper ->
                lm.requestSingleUpdate(provider, listener, looper)
            }

            // Timeout safety
            scheduler.schedule({
                if (!callbackFired) {
                    callbackFired = true
                    try {
                        lm.removeUpdates(listener)
                    } catch (ignored: Exception) {}
                    callback(bestLoc)
                }
            }, 6, TimeUnit.SECONDS)

        } catch (e: SecurityException) {
            Log.e(TAG, "SecurityException fetching location", e)
            callback(null)
        } catch (e: Exception) {
            Log.e(TAG, "Error fetching location", e)
            callback(null)
        }
    }

    private fun showNativeAlert(title: String, message: String) {
        try {
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val notif = NotificationCompat.Builder(this, ALERTS_CHANNEL_ID)
                .setContentTitle(title)
                .setContentText(message)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setAutoCancel(true)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .build()
            nm.notify(System.currentTimeMillis().toInt(), notif)
        } catch (e: Exception) {
            Log.w(TAG, "Error showing alert notification", e)
        }
    }

    fun sendToBackend(payload: JSONObject) {
        try {
            webSocket?.send(payload.toString())
        } catch (e: Exception) {
            Log.w(TAG, "Failed sending to backend", e)
        }
    }

    /** Heartbeat ping every 25 seconds; checks if connection is stale */
    private fun startHeartbeat() {
        stopHeartbeat()
        heartbeatTask = scheduler.scheduleAtFixedRate({
            if (isDestroyed) return@scheduleAtFixedRate
            // Check if last pong was more than 40s ago
            if (System.currentTimeMillis() - lastPongTimestamp > 40000L) {
                Log.w(TAG, "Heartbeat timeout — no pong received. Reconnecting...")
                stopHeartbeat()
                scheduleReconnect()
                return@scheduleAtFixedRate
            }

            try {
                sendToBackend(JSONObject().apply {
                    put("type", "ping")
                })
            } catch (e: Exception) {
                Log.w(TAG, "Heartbeat ping send failed", e)
            }
        }, 25, 25, TimeUnit.SECONDS)
    }

    private fun stopHeartbeat() {
        heartbeatTask?.cancel(true)
        heartbeatTask = null
    }

    /** Exponential backoff reconnect: 1s, 2s, 4s, 8s, up to 60s max */
    @Synchronized
    private fun scheduleReconnect() {
        if (isDestroyed) return
        if (reconnectTask?.isDone == false) return

        val urls = getWebSocketUrls()
        if (urls.isNotEmpty()) {
            currentUrlIndex = (currentUrlIndex + 1) % urls.size
        }

        val delaySeconds = Math.min(1L shl Math.min(reconnectAttempts, 6), 60L)
        reconnectAttempts++
        Log.d(TAG, "Scheduling reconnect in ${delaySeconds}s (attempt $reconnectAttempts)...")

        reconnectTask = scheduler.schedule({
            connectWebSocket()
        }, delaySeconds, TimeUnit.SECONDS)
    }

    /** Called by DeviceHandsPlugin when frontend resolves a new backend URL */
    fun updateBackendUrl(newUrl: String) {
        Log.d(TAG, "Backend URL updated from frontend")
        currentUrlIndex = 0
        reconnectAttempts = 0
        reconnectTask?.cancel(true)
        connectWebSocket()
    }

    private fun registerNetworkCallback() {
        try {
            connectivityManager = getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
            val request = NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .build()

            networkCallback = object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    Log.d(TAG, "Network connection restored, checking WebSocket...")
                    // If not currently connected, trigger immediate reconnect
                    if (webSocket == null && !isDestroyed) {
                        reconnectAttempts = 0
                        reconnectTask?.cancel(true)
                        connectWebSocket()
                    }
                }
            }
            connectivityManager?.registerNetworkCallback(request, networkCallback!!)
        } catch (e: Exception) {
            Log.w(TAG, "Failed registering network callback", e)
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        isDestroyed = true
        stopHeartbeat()
        reconnectTask?.cancel(true)
        scheduler.shutdownNow()

        try {
            if (networkCallback != null && connectivityManager != null) {
                connectivityManager?.unregisterNetworkCallback(networkCallback!!)
            }
        } catch (ignored: Exception) {}

        wakeWordEngine?.stopListening()
        ttsEngine?.destroy()
        try {
            webSocket?.close(1000, "Service destroyed")
        } catch (ignored: Exception) {}
        webSocket = null

        try {
            if (wakeLock?.isHeld == true) {
                wakeLock?.release()
            }
        } catch (e: Exception) {
            Log.w(TAG, "Error releasing WakeLock", e)
        }
        wakeLock = null
        instance = null
    }

    override fun onBind(intent: Intent): IBinder? {
        return null
    }

    private fun createNotificationChannels() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NotificationManager::class.java)

            val serviceChannel = NotificationChannel(
                CHANNEL_ID,
                "Jarvis Background Service Channel",
                NotificationManager.IMPORTANCE_LOW
            )
            manager?.createNotificationChannel(serviceChannel)

            val alertsChannel = NotificationChannel(
                ALERTS_CHANNEL_ID,
                "Jarvis Alerts Channel",
                NotificationManager.IMPORTANCE_HIGH
            )
            manager?.createNotificationChannel(alertsChannel)
        }
    }
}
