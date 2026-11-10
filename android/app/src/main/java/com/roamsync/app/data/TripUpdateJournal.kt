package com.roamsync.app.data

import android.content.Context
import androidx.lifecycle.SavedStateHandle
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

@Serializable data class PendingTripUpdate(
    val action: String, val tripVersion: Int, val updateId: String? = null,
    val presentationHash: String? = null, val policy: String? = null, val policyVersion: Int? = null,
)
interface TripUpdateJournal {
    fun read(scope: String, tripId: String): PendingTripUpdate?
    fun write(scope: String, tripId: String, command: PendingTripUpdate?)
    fun retainUnavailable(scope: String, tripId: String, command: PendingTripUpdate)
}
class PreferenceTripUpdateJournal(context: Context) : TripUpdateJournal {
    private val prefs = context.getSharedPreferences("trip_update_journal", Context.MODE_PRIVATE)
    override fun read(scope: String, tripId: String): PendingTripUpdate? =
        prefs.getString("$scope|$tripId", null)?.let { Json.decodeFromString(it) }
    override fun retainUnavailable(scope: String, tripId: String, command: PendingTripUpdate) {
        check(read(scope,tripId) == command) { "待核对决定已变化，请重新读取" }
        check(prefs.edit().putString("unavailable:$scope|$tripId|${java.util.UUID.randomUUID()}",Json.encodeToString(command))
            .remove("$scope|$tripId").commit()) { "无法保留旧决定记录，请稍后重试" }
    }
    override fun write(scope: String, tripId: String, command: PendingTripUpdate?) {
        val edit = prefs.edit()
        if (command == null) edit.remove("$scope|$tripId") else edit.putString("$scope|$tripId", Json.encodeToString(command))
        check(edit.commit()) { "无法保存本次决定，请检查设备存储后重试" }
    }
}
class SavedTripUpdateJournal(private val saved: SavedStateHandle) : TripUpdateJournal {
    override fun retainUnavailable(scope: String, tripId: String, command: PendingTripUpdate) {
        check(read(scope,tripId) == command) { "待核对决定已变化，请重新读取" }
        saved["unavailable:$scope:$tripId:${command.updateId}"] = Json.encodeToString(command)
        write(scope,tripId,null)
    }
    override fun read(scope: String, tripId: String): PendingTripUpdate? =
        saved.get<String>("updates:$scope:$tripId")?.let { Json.decodeFromString(it) }
    override fun write(scope: String, tripId: String, command: PendingTripUpdate?) {
        val key = "updates:$scope:$tripId"
        if (command == null) saved.remove<String>(key) else saved[key] = Json.encodeToString(command)
    }
}
