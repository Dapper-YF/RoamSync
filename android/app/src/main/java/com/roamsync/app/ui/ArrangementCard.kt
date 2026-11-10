package com.roamsync.app.ui

import androidx.compose.material3.*
import androidx.compose.runtime.*
import com.roamsync.app.data.text
import com.roamsync.app.data.remote.ArrangementItem

internal fun arrangementTiming(item: ArrangementItem): String {
    if (item.kind == "free_window") return "${item.start?.take(5) ?: "时间待核对"}—${item.end?.take(5) ?: "时间待核对"} · 保留留白"
    val meta = item.intent_metadata
    val parts = listOfNotNull(meta.text("preferred_start").takeIf(String::isNotBlank)?.let {
        "${it.take(5)}${meta.text("preferred_end").takeIf(String::isNotBlank)?.let { end -> "—${end.take(5)}" }.orEmpty()}" },
        meta.text("duration_minutes").takeIf(String::isNotBlank)?.let { "停留 $it 分钟" })
    return if (parts.isEmpty()) "未排入日程" else "意向：${parts.joinToString(" · ")}；尚未排程"
}

@Composable internal fun ArrangementCard(s: RoamSyncUiState, vm: RoamSyncViewModel) {
    val trip = s.trip ?: return
    var attempted by remember(trip.id, trip.version) { mutableStateOf(false) }
    LaunchedEffect(trip.id, trip.version, s.busy) {
        if (!attempted && !s.busy && s.arrangement == null) attempted = vm.loadArrangement()
    }
    AppCard {
        Text("留白与备选", style = MaterialTheme.typography.titleLarge)
        val rows = s.arrangement?.items?.filter { it.activity_id == null && it.kind != "cancelled" }
        if (s.arrangementError != null) Text(s.arrangementError, color = MaterialTheme.colorScheme.error)
        else if (rows == null) Text("正在读取已保存的选择…")
        else if (rows.isEmpty()) Text("没有额外的留白或未排程事项")
        rows?.forEach { item ->
            Text("${item.day_date.orEmpty()} · ${item.label}", style = MaterialTheme.typography.titleMedium)
            Text(when(item.kind) { "optional" -> "备选"; "selected" -> "已选，待安排时间"; else -> "留白" })
            Text(arrangementTiming(item))
            if (item.kind != "free_window") Text(if (item.place_id != null) "已保留核实过的地点身份" else "具体地点尚未核实")
            item.intent_metadata.text("note").takeIf(String::isNotBlank)?.let { Text(it) }
        }
        TextButton(onClick = { vm.loadArrangement() }, enabled = !s.busy) { Text("重新读取留白与备选") }
    }
}
