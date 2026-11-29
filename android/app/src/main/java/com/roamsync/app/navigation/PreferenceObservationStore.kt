package com.roamsync.app.navigation

import android.content.Context
import com.roamsync.app.data.TourismEndpoint
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class PreferenceObservationStore @Inject constructor(@ApplicationContext context: Context, private val endpoint: TourismEndpoint) : ObservationStore {
    private val prefs = context.getSharedPreferences("navigation_outbox", Context.MODE_PRIVATE)
    fun endpointScope() = endpoint.scope()
    fun pendingKeys(scope: String): List<String> = prefs.all.keys.filter { it.startsWith("$scope|") }.filter {
        val queue = ObservationOutbox(this,it)
        !queue.isRetained() && queue.size() > 0
    }
    fun retainedCount(scope: String): Int = prefs.all.keys.filter { it.startsWith("$scope|") }.sumOf {
        val queue = ObservationOutbox(this,it)
        if (queue.isRetained()) queue.size() else 0
    }
    override fun read(key: String) = prefs.getString(key, null)
    override fun write(key: String, value: String) {
        check(prefs.edit().putString(key, value).commit()) { "未能保存导航同步记录，请检查设备存储后重试" }
    }
}
