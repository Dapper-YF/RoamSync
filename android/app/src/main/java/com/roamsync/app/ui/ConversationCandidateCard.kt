package com.roamsync.app.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.roamsync.app.data.*
import kotlinx.coroutines.delay
import kotlinx.serialization.json.*
import java.time.Instant

private val candidateModes = mapOf("walk" to "步行", "driving" to "驾车", "transit" to "公共交通")
private val windowKinds = mapOf("meal" to "用餐", "rest" to "休息", "free_window" to "自由时间", "blank_day" to "全天留白", "optional" to "备选 · 未排程")
private fun clockText(value: String) = value.take(5).ifBlank { "时间待定" }

internal fun candidateTimeline(candidate: JsonObject): List<JsonObject> =
    (candidate.rows("stops").map { JsonObject(it + ("kind" to JsonPrimitive("visit"))) } + candidate.rows("windows"))
        .sortedWith(compareBy({ it.text("day_date") }, { it.text("start_time").ifBlank { "99:99" } }, { it.text("ref") }))

@Composable
internal fun ConversationCandidateCard(candidate: JsonObject, busy: Boolean,
    onAction: (Boolean?, JsonObject) -> Unit, onOpenPlace: (String) -> Unit,
    loadImage: suspend (String) -> ByteArray?) {
    val binding = candidate.text("presentation_hash") + candidate.text("draft_version")
    var details by rememberSaveable(binding) { mutableStateOf(false) }
    var now by remember(binding) { mutableStateOf(Instant.now()) }
    LaunchedEffect(binding, candidate.text("evidence_expires_at")) {
        now = Instant.now()
        val deadline = runCatching { Instant.parse(candidate.text("evidence_expires_at")) }.getOrNull()
        if (deadline != null && deadline.isAfter(now)) {
            delay((deadline.toEpochMilli() - now.toEpochMilli()).coerceAtLeast(1) + 1)
            now = Instant.now()
        }
    }
    val issue = candidateSaveIssue(candidate, now)
    val saved = candidate.text("trip_id").isNotBlank()
    AppCard {
        Text(candidate.text("title"), style = MaterialTheme.typography.titleMedium)
        Text("${candidate.text("city")} · ${candidate.text("start_date")} 至 ${candidate.text("end_date")}")
        Text("候选版本 v${candidate.text("draft_version")} · ${if (saved) "已保存" else "尚未保存"}")
        Text(candidate.text("summary"))
        candidate.rows("day_constraints").forEach { day ->
            Text("第${day.text("day_index")}天 · ${clockText(day.text("start_time"))}—${clockText(day.text("end_time"))} · ${candidateModes[day.text("transport_mode")] ?: "交通待确认"}")
        }
        listOf("blockers", "change_summary").forEach { key ->
            (candidate[key] as? JsonArray)?.forEach { Text(it.jsonPrimitive.content) }
        }
        if (!saved && issue != null) Text(issue, color = MaterialTheme.colorScheme.error)
        OutlinedButton(onClick = { details = true }) { Text("查看完整候选") }
        CandidateActions(candidate, busy, issue, onAction)
    }
    if (details) Dialog(onDismissRequest = { details = false }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.fillMaxSize()) {
            Column(Modifier.safeDrawingPadding().padding(16.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("完整候选 · v${candidate.text("draft_version")}", style = MaterialTheme.typography.titleLarge)
                    TextButton(onClick = { details = false }) { Text("关闭") }
                }
                val rows = remember(candidate) { candidateTimeline(candidate) }
                val names = candidate.rows("stops").associate { it.text("ref") to it.text("name") }
                LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    item { Text("${candidate.text("city")} · ${candidate.text("start_date")} 至 ${candidate.text("end_date")}") }
                    items(rows, key = { it.text("ref") }) { row ->
                        AppCard {
                            val visit = row.text("kind") == "visit"
                            Text(row.text("day_date"), style = MaterialTheme.typography.labelLarge)
                            Text(row.text(if (visit) "name" else "label"), style = MaterialTheme.typography.titleMedium)
                            if (row.text("kind") == "optional") Text("备选 · 未排入日程")
                            else Text("${clockText(row.text("start_time"))}—${clockText(row.text("end_time"))}")
                            if (visit) {
                                Text("停留 ${row.text("duration_minutes")} 分钟 · ${row.text("address").ifBlank { "地址待核对" }}")
                                if (row.text("note").isNotBlank()) Text(row.text("note"))
                                val amount = row["estimated_cost_fen"]?.jsonPrimitive?.longOrNull
                                if (amount != null) Text("${formatFen(amount)} · ${if (row.text("cost_nature") == "provider_reference") "地图参考价" else "规划估计"}")
                                val place = buildJsonObject { put("ref", row.obj("place_ref")); put("name", row.text("name")); put("images", row["images"] ?: JsonArray(emptyList())) }
                                if (approvedPhotos(place).isNotEmpty()) ReviewedPlacePhotos(place, loadImage)
                                val placeId = row.obj("place_ref").text("place_id")
                                if (placeId.isNotBlank()) OutlinedButton(onClick = { details = false; onOpenPlace(placeId) }, enabled = !busy) { Text("地点详情与地图") }
                            } else {
                                Text(windowKinds[row.text("kind")] ?: "安排类型待核对")
                                if (row.text("kind") == "optional") {
                                    Text("备选不计入已排程费用；意向时间仍需另行安排")
                                    if (row.text("start_time").isNotBlank()) Text("意向 ${clockText(row.text("start_time"))}—${clockText(row.text("end_time"))}")
                                    row["suggested_duration_minutes"]?.jsonPrimitive?.intOrNull?.let {
                                        Text("参考停留 $it 分钟${if (row["duration_is_default"]?.jsonPrimitive?.booleanOrNull == true) "（规划建议）" else ""}")
                                    }
                                    row["estimated_cost_fen"]?.jsonPrimitive?.longOrNull?.let {
                                        Text("备选费用参考 ${formatFen(it)} · ${if (row.text("cost_nature") == "provider_reference") "地图参考价" else "规划估计"}")
                                    }
                                    if (row.text("note").isNotBlank()) Text(row.text("note"))
                                    val id = row.obj("place_ref").text("place_id")
                                    if (id.isNotBlank()) {
                                        Text("地点身份已核实 · ${row.text("address").ifBlank { "地址待核对" }}")
                                        OutlinedButton(onClick = { details = false; onOpenPlace(id) }, enabled = !busy) { Text("备选地点详情与地图") }
                                    }
                                }
                            }
                            candidate.rows("routes").filter { it.text("from_ref") == row.text("ref") }.forEach { route ->
                                Text("${names[route.text("from_ref")] ?: "起点待核对"} → ${names[route.text("to_ref")] ?: "终点待核对"} · ${candidateModes[route.text("mode")] ?: "交通待确认"} · 约${route.text("duration_minutes")}分钟 · ${route.text("distance_meters")}米")
                                Text("${if (route.text("provider") == "amap") "高德" else "地图"}路线估计")
                            }
                        }
                    }
                    item { CandidateConstraints(candidate) }
                    item {
                        Text("尚需核对", style = MaterialTheme.typography.titleMedium)
                        (candidate["warnings"] as? JsonArray)?.forEach { Text(it.jsonPrimitive.content) }
                        Text("费用为参考或规划估计，实际票价、餐饮与现场支出仍需核对。")
                    }
                }
                if (!saved && issue != null) Text(issue, color = MaterialTheme.colorScheme.error)
                CandidateActions(candidate, busy, issue, onAction)
            }
        }
    }
}

@Composable private fun CandidateActions(candidate: JsonObject, busy: Boolean, issue: String?, action: (Boolean?, JsonObject) -> Unit) {
    if (candidate.text("trip_id").isNotBlank()) return
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(onClick = { action(true, candidate) }, enabled = !busy && issue == null) { Text("确认保存") }
        OutlinedButton(onClick = { action(null, candidate) }, enabled = !busy) { Text("重新核对") }
    }
}

@Composable private fun CandidateConstraints(candidate: JsonObject) {
    val bounds = candidate.obj("constraints")
    Text("条件与费用", style = MaterialTheme.typography.titleMedium)
    if (bounds.isNotEmpty()) {
        Text("默认可用时间 ${clockText(bounds.text("daily_start_time"))}—${clockText(bounds.text("daily_end_time"))}")
        Text("默认交通 ${candidateModes[bounds.text("transport_mode")] ?: "待确认"}")
        listOf("total_budget_fen" to "总预算", "daily_budget_fen" to "每日预算").forEach { (key, label) ->
            bounds[key]?.jsonPrimitive?.longOrNull?.let { Text("$label ${formatFen(it)}") }
        }
        bounds["max_walking_minutes"]?.jsonPrimitive?.intOrNull?.let { limit ->
            val scope = mapOf("inter_activity" to "仅活动间交通", "inter_activity_travel_only" to "仅活动间交通", "all_day" to "全天步行", "continuous" to "连续步行")[bounds.text("walking_scope")] ?: "范围待核对"
            Text("步行上限 $limit 分钟 · $scope")
        }
    }
    candidate.rows("day_constraints").forEach { day ->
        Text("第${day.text("day_index")}天 ${clockText(day.text("start_time"))}—${clockText(day.text("end_time"))} · ${candidateModes[day.text("transport_mode")] ?: "交通待确认"}")
    }
    candidate.rows("constraint_checks").forEach { check ->
        val status = mapOf("satisfied" to "已满足", "violated" to "未满足", "unverified" to "尚未核实")[check.text("status")] ?: "待核对"
        Text("${check.text("source_quote").ifBlank { "原要求暂不可读，请重新核对" }} · $status")
    }
}
