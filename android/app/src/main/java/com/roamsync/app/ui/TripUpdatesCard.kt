package com.roamsync.app.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.roamsync.app.data.remote.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.serialization.json.*

private val updateLabels = mapOf("suggested" to "发现影响", "planning" to "正在准备修改预览", "ready" to "修改预览就绪",
    "accepted" to "已采用", "dismissed" to "已保留原案", "undone" to "已撤销调整", "unchanged" to "没有可采用的活动变更", "needs_attention" to "需要你查看")

@Composable
internal fun TripUpdatesCard(s: RoamSyncUiState, vm: RoamSyncViewModel) {
    val trip = s.trip ?: return
    var open by rememberSaveable(trip.id) { mutableStateOf(false) }
    var consent by rememberSaveable(trip.id, trip.version, s.tripUpdates?.policy_version) { mutableStateOf(false) }
    var expanded by rememberSaveable(trip.id, trip.version) { mutableStateOf<String?>(null) }
    var confirmUndo by rememberSaveable(trip.id, trip.version) { mutableStateOf<String?>(null) }
    LaunchedEffect(trip.id, s.busy, s.tripUpdates, s.updatesError) {
        if (!s.busy && s.tripUpdates == null && s.updatesError == null) vm.loadTripUpdates(check = true)
    }
    val data = s.tripUpdates
    val waiting = data?.let { it.check_status == "checking" || it.items.any { item -> item.status == "planning" } } == true
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(trip.id, waiting, lifecycle) {
        if (waiting) lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (isActive) { delay(4000); vm.loadTripUpdates() }
        }
    }
    AppCard {
        Text("旅行更新", style = MaterialTheme.typography.titleLarge)
        Text("天气与已保存偏好的影响，可以先查看再决定。")
        s.updatesError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        TextButton(onClick = { vm.loadTripUpdates() }, enabled = !s.busy) { Text("刷新旅行更新") }
        if (data == null && s.updatesError == null) Text("正在读取更新…")
        s.pendingUpdate?.let {
            Text("上次决定结果待核对。读取服务端结果后，才会提供同一决定的重试。")
            if (s.updateRetryAllowed) OutlinedButton(onClick = vm::retryTripUpdate, enabled = !s.busy) { Text("重试上次同一决定") }
        }
        if (data != null) {
            if (data.opening_coverage.isNotEmpty()) {
                Text("开放依据支持范围", style = MaterialTheme.typography.titleSmall)
                data.opening_coverage.forEach { Text("${it.venue}：${it.dates}。${it.message}") }
                Text("行程日期不在上述范围内时，开放时间无法自动核实，继续由你查看后决定。")
            }
            Text(data.check_message.ifBlank { "自动检查仅覆盖未来七天及供应商实际预报范围。" })
            TextButton(onClick = { vm.loadTripUpdates(check = true, refreshExpired = true) }, enabled = !s.busy) { Text("重新核实天气") }
            TextButton(onClick = { open = !open }) { Text("调整方式：" + if (data.policy == "suggest") "先给建议，由我采用" else "已授权低风险自动调整") }
            if (open) {
                Text("仅限这趟旅行：调整未来、尚未开始、未锁定且无预约的同日活动顺序，或在已认可备选间替换。城市、日期、住宿、必去项目、预约和预算上限受保护。")
                Text("当前开放公告只能核实少数场馆与日期。费用、营业时间或约束无法核实时继续由你决定；同日自动排序还需保持原地点和费用，并有已核实的步行路线及开放证据。")
                if (data.policy == "suggest") {
                    Row { Checkbox(consent, { consent = it }, enabled = !s.busy && s.pendingUpdate == null); Text("我确认仅对这趟旅行授权上述范围") }
                    Button(onClick = { vm.setTripUpdatePolicy("low_risk_auto", trip.version, data.policy_version, consent) }, enabled = consent && !s.busy && s.pendingUpdate == null) { Text("开启此旅行的低风险自动调整") }
                } else OutlinedButton(onClick = { vm.setTripUpdatePolicy("suggest", trip.version, data.policy_version, false) }, enabled = !s.busy && s.pendingUpdate == null) { Text("关闭自动调整，恢复只给建议") }
            }
            if (data.items.isEmpty()) Text("暂无需要处理的更新。")
            data.items.forEach { item ->
                // Expansion authorizes this exact presentation, never a later
                // replacement that happens to reuse the update ID.
                val reviewKey = "${item.id}:${item.presentation_hash}"
                val shown = expanded == reviewKey
                val disabled = s.busy || s.pendingUpdate != null
                HorizontalDivider()
                Text("${if (item.kind == "weather") "天气影响" else "偏好影响"} · ${updateLabels[item.status] ?: "待查看"}", style = MaterialTheme.typography.titleMedium)
                if (item.status == "accepted" && item.authorization["policy"]?.jsonPrimitive?.contentOrNull == "low_risk_auto") Text("已按此旅行的明确授权自动采用")
                Text(item.reason)
                item.affected.forEach { Text("${it.date} ${it.scheduled_time.take(5)} · ${it.name}") }
                item.auto_blockers.forEach { Text(it) }
                val done = item.status in setOf("accepted", "dismissed", "undone", "unchanged")
                if (!done && item.base_trip_version != trip.version) Text("旅行已有后续修改，此建议需要重新检查。")
                if (!done && updateEvidenceExpired(item)) Text("天气依据已过期，请先重新核实。")
                item.review?.let { review ->
                    TextButton(onClick = { expanded = if (shown) null else reviewKey }) { Text(if (shown) "收起前后对照" else "查看替代与前后差异") }
                    if (shown) {
                        review.changes.forEach { change ->
                            Text("原安排：${updateStopText(change.before)}")
                            Text("建议安排：${updateStopText(change.after)}")
                        }
                        review.warnings.forEach { Text(it["message"]?.jsonPrimitive?.contentOrNull ?: "此建议有待核实事项。") }
                        if (!review.complete) Text("对照信息不完整，暂不能采用。")
                    }
                }
                if (!done) {
                    if (item.review == null && item.status != "planning") OutlinedButton(onClick = { vm.decideTripUpdate(item.id, "preview", trip.version) }, enabled = !disabled && updateActionAllowed(item, "preview", trip.version)) { Text("生成修改预览") }
                    if (item.status == "ready" && item.review?.complete == true && item.review.changes.isEmpty()) Text("本次预览没有可采用的活动变更，正式安排保持原样。")
                    if (item.status == "ready" && item.review?.changes?.isNotEmpty() == true) Button(onClick = { vm.decideTripUpdate(item.id, "accept", trip.version, item.presentation_hash) }, enabled = !disabled && shown && updateActionAllowed(item, "accept", trip.version, item.presentation_hash)) { Text("采用这份调整") }
                    TextButton(onClick = { vm.decideTripUpdate(item.id, "dismiss", trip.version) }, enabled = !disabled) { Text("保留原案") }
                }
                if (item.status == "accepted") {
                    OutlinedButton(onClick = { confirmUndo = item.id }, enabled = !disabled && updateActionAllowed(item, "undo", trip.version)) { Text("撤销这项调整") }
                    if (item.accepted_trip_version != trip.version) Text("采用后已有后续修改，不能用撤销覆盖它。")
                    if (confirmUndo == item.id) {
                        Text("确认撤销这项已采用调整？服务端会再次核对版本与可撤销范围。")
                        Button(onClick = { confirmUndo = null; vm.decideTripUpdate(item.id, "undo", trip.version) }, enabled = !disabled && updateActionAllowed(item, "undo", trip.version)) { Text("确认撤销调整") }
                        TextButton(onClick = { confirmUndo = null }) { Text("保留当前安排") }
                    }
                }
            }
        }
    }
}

private fun updateStopText(value: UpdateStop?): String = value?.let {
    "${it.date} ${it.time.take(5)} · ${it.name} · ${it.duration_minutes}分钟 · ${it.estimated_cost_fen?.let { fen -> "估计${formatFen(fen)}" } ?: "费用未知"}${if (it.locked) " · 时间锁定" else ""}"
} ?: "无安排"
