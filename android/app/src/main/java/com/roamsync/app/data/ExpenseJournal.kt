package com.roamsync.app.data

import android.content.Context
import androidx.lifecycle.SavedStateHandle
import com.roamsync.app.data.remote.ExpenseCreateRequest
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

@Serializable
data class PendingExpenseCommand(val create: ExpenseCreateRequest? = null, val voidId: String? = null, val reason: String? = null)

interface ExpenseJournal {
    fun scope(): String
    fun read(scope: String, tripId: String): PendingExpenseCommand?
    fun write(scope: String, tripId: String, command: PendingExpenseCommand?)
}

/** Commit before sending; survives process death, app restart, and endpoint changes. */
class PreferenceExpenseJournal(context: Context, private val endpoint: TourismEndpoint) : ExpenseJournal {
    private val prefs = context.getSharedPreferences("expense_journal", Context.MODE_PRIVATE)
    override fun scope() = endpoint.scope()
    private fun key(scope: String, tripId: String) = "$scope|$tripId"
    override fun read(scope: String, tripId: String): PendingExpenseCommand? =
        prefs.getString(key(scope, tripId), null)?.let { Json.decodeFromString(it) }
    override fun write(scope: String, tripId: String, command: PendingExpenseCommand?) {
        val edit = prefs.edit()
        if (command == null) edit.remove(key(scope, tripId)) else edit.putString(key(scope, tripId), Json.encodeToString(command))
        check(edit.commit()) { "未能保存费用重试记录，请稍后重试" }
    }
}

/** Used by JVM ViewModel callers; the app injects PreferenceExpenseJournal. */
class SavedExpenseJournal(private val saved: SavedStateHandle) : ExpenseJournal {
    override fun scope() = "saved-state"
    override fun read(scope: String, tripId: String): PendingExpenseCommand? =
        saved.get<String>("expense:$scope:$tripId")?.let { Json.decodeFromString(it) }
    override fun write(scope: String, tripId: String, command: PendingExpenseCommand?) {
        if (command == null) saved.remove<String>("expense:$scope:$tripId")
        else saved["expense:$scope:$tripId"] = Json.encodeToString(command)
    }
}
