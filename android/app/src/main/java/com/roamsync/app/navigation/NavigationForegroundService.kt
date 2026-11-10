package com.roamsync.app.navigation

import android.app.*
import android.content.Intent
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.roamsync.app.MainActivity
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import kotlinx.coroutines.*

/** User-started live navigation survives screen-off; process recreation requires rereading the trip. */
@AndroidEntryPoint
class NavigationForegroundService : Service() {
    @Inject lateinit var runtime: NavigationRuntime
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var started = false
    private var startedGeneration = -1L
    override fun onBind(intent: Intent?): IBinder? = null
    override fun onCreate() {
        super.onCreate()
        if (androidx.core.content.ContextCompat.checkSelfPermission(this,android.Manifest.permission.ACCESS_FINE_LOCATION) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            stopSelf()
            return
        }
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel("navigation", "进行中的导航", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        try {
            startForeground(27, NotificationCompat.Builder(this,"navigation").setSmallIcon(android.R.drawable.ic_menu_mylocation)
                .setContentTitle("RoamSync 正在导航").setContentText("点击返回旅行；可在应用内停止导航")
                .setContentIntent(open).setOngoing(true).build())
        } catch (_: SecurityException) { stopSelf() }
    }
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.getLongExtra("generation",-1L) != runtime.state.value.generation) {
            stopSelf(startId)
            return START_NOT_STICKY
        }
        if (!started) {
            started = true
            startedGeneration = runtime.state.value.generation
            scope.launch {
                try {
                    runtime.startGps()
                    runtime.state.collect { state ->
                        if (state.generation != startedGeneration || state.lifecycle in setOf(NavigationLifecycle.STOPPED,NavigationLifecycle.FAILED,NavigationLifecycle.ARRIVED)) stopSelf()
                    }
                } catch (e: CancellationException) { throw e }
                catch (_: Exception) { stopSelf() }
            }
        }
        return START_NOT_STICKY
    }
    override fun onDestroy() {
        scope.cancel()
        // Retain persisted unsent observations. Never invent a completed visit.
        runtime.stopInBackground(startedGeneration)
        super.onDestroy()
    }
}
