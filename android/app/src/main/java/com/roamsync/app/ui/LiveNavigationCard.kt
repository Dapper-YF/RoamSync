package com.roamsync.app.ui

import android.widget.TextView
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.roamsync.app.navigation.NavigationLifecycle

@Composable internal fun LiveNavigationCard(s: RoamSyncUiState, vm: RoamSyncViewModel) {
    val runtime = s.navigationRuntime
    val session = s.executionProgress?.navigationSession
    val context = LocalContext.current
    val uri = LocalUriHandler.current
    val lifecycle = LocalLifecycleOwner.current
    AppCard {
        Text("实时导航", style = MaterialTheme.typography.titleLarge)
        Text("目标：${s.executionProgress?.navigationTargetName ?: "正在核对"}")
        if (runtime.binding == null || session?.id != runtime.binding.sessionId) {
            Text("已读取服务端导航。请在下一站处重新定位，核对目标后恢复。")
        } else when (runtime.lifecycle) {
            NavigationLifecycle.PRIVACY_REQUIRED -> {
                Text("实时导航会使用高德导航服务处理当前位置。请阅读隐私政策后决定是否启用。")
                TextButton(onClick = { uri.openUri("https://lbs.amap.com/pages/privacy/") }) { Text("高德隐私政策") }
                Button(onClick = vm::acceptAmapPrivacy, enabled = !s.busy) { Text("同意并核实导航路线") }
            }
            NavigationLifecycle.CALCULATING -> Text("正在核实导航路线…")
            NavigationLifecycle.ROUTE_READY -> Button(onClick = { vm.startGpsNavigation(context) }, enabled = !s.busy) { Text("开始实时导航") }
            NavigationLifecycle.NAVIGATING, NavigationLifecycle.REROUTING -> {
                Text(if (runtime.observationSource == "real_gps") "真实定位导航中" else "模拟导航")
                runtime.remainingDistanceMeters?.let { Text("剩余 ${it} 米 · 约 ${(runtime.remainingDurationSeconds ?: 0)/60} 分钟") }
                runtime.nextInstruction?.takeIf(String::isNotBlank)?.let { Text(it) }
            }
            NavigationLifecycle.ARRIVED -> Text("导航提示已到达，请核对现场后点击“我已到达”。")
            NavigationLifecycle.STOPPED -> Text("导航引擎已停止；可重新定位后恢复。")
            NavigationLifecycle.FAILED -> Text(runtime.error ?: "导航暂不可用，请重新定位后重试。")
            else -> Unit
        }
        runtime.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        if (s.serverNavigation.syncDelayed || s.executionStateSyncDelayed) Text("导航状态尚未同步完成，已保留待发送记录。")
        if (s.serverNavigation.retainedInactiveCount > 0) Text("旧路线已结束或变更，有 ${s.serverNavigation.retainedInactiveCount} 条未同步记录留存在本机，不会发送到新路线。")
        if (runtime.lifecycle in setOf(NavigationLifecycle.ROUTE_READY, NavigationLifecycle.NAVIGATING, NavigationLifecycle.REROUTING)) key(runtime.generation) {
            val view = remember(runtime.generation) { vm.navigationView() }
            DisposableEffect(view, lifecycle) {
                val observer = LifecycleEventObserver { _, event ->
                    val method = when(event) { Lifecycle.Event.ON_RESUME -> "onResume"; Lifecycle.Event.ON_PAUSE -> "onPause"; else -> null }
                    if (method != null) runCatching { view?.javaClass?.getMethod(method)?.invoke(view) }
                }
                lifecycle.lifecycle.addObserver(observer)
                if (lifecycle.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) runCatching { view?.javaClass?.getMethod("onResume")?.invoke(view) }
                onDispose { lifecycle.lifecycle.removeObserver(observer); vm.releaseNavigationView(runtime.generation) }
            }
            AndroidView(factory = { view ?: TextView(it).apply { text = "导航地图暂不可用，定位状态仍可查看。" } }, modifier = Modifier.fillMaxWidth().height(300.dp))
        }
        OutlinedButton(onClick = vm::cancelNavigation, enabled = !s.busy && session != null) { Text("停止当前导航") }
        OutlinedButton(onClick = vm::refreshLiveRoute, enabled = !s.busy && session != null) { Text("用已同步定位刷新路线") }
        Text("导航到达提示不会自动完成活动；到达与体验进度由你确认。", style = MaterialTheme.typography.bodySmall)
    }
}
