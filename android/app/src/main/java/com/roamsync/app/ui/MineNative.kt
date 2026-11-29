package com.roamsync.app.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Button
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.roamsync.app.R
import com.roamsync.app.data.DeviceAccountState

@Composable
internal fun MineNative(s: TourismState, vm: TourismViewModel, onJourneys: () -> Unit,
    account: DeviceAccountState, onTestDataCleared: () -> Unit) {
    var confirmClear by remember { mutableStateOf(false) }
    var password by remember { mutableStateOf("") }
    if (confirmClear && account.account != null) {
        AlertDialog(onDismissRequest = { if (!s.authBusy) { confirmClear = false; password = "" } },
            title = { Text("清空测试资料？") }, text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("将删除此账号的测试行程、聊天与收藏，保留登录账号。")
                    OutlinedTextField(password, { password = it }, label = { Text("输入当前密码") },
                        singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !s.authBusy)
                    s.authError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
            }, confirmButton = {
                TextButton(enabled = password.isNotEmpty() && !s.authBusy,
                    onClick = { vm.clearTestData(password) { confirmClear = false; password = ""; onTestDataCleared() } }) {
                    Text(if (s.authBusy) "正在清理" else "清空")
                }
            }, dismissButton = {
                TextButton(enabled = !s.authBusy, onClick = { confirmClear = false; password = "" }) { Text("取消") }
            })
    }
    LazyColumn(contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { Text("我的", style = MaterialTheme.typography.headlineMedium, modifier = Modifier.padding(start = 4.dp)) }
        if (vm.accountMode) item {
            AppCard {
                val user = account.account
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Image(painterResource(R.drawable.account_mark), contentDescription = null,
                        modifier = Modifier.size(44.dp).clip(CircleShape))
                    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text("账号与安全", style = MaterialTheme.typography.titleLarge, color = Ink)
                        Text(user?.identifier ?: if (account.expired) "登录已过期，重新登录后继续。" else "登录后同步行程与收藏。",
                            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 2, overflow = TextOverflow.Ellipsis)
                        if (user?.testAccount == true) Text("测试账号 · 联系方式未验证", style = MaterialTheme.typography.bodySmall)
                    }
                }
                if (user == null) {
                    Button(onClick = { vm.requireAccount("登录后继续你的旅行计划。") },
                        modifier = Modifier.fillMaxWidth()) { Text("登录 / 注册") }
                } else {
                    OutlinedButton(onClick = vm::signOut, enabled = !s.authBusy,
                        modifier = Modifier.fillMaxWidth()) { Text(if (s.authBusy && !confirmClear) "正在处理" else "退出登录") }
                    if (account.clearDataEnabled) OutlinedButton(
                        onClick = { vm.resetAuthInput(); confirmClear = true },
                        enabled = !s.authBusy, modifier = Modifier.fillMaxWidth()) { Text("清空我的测试资料") }
                    if (!confirmClear) s.authError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
            }
        }
        item {
            AppCard {
                ProfileLink("我的旅程", "查看行程与旅途进度", !s.busy, onJourneys)
                HorizontalDivider()
                ProfileLink("收藏的地点", "查看已保存的地点", !s.busy, vm::favorites)
                HorizontalDivider()
                ProfileLink("旅行偏好", "${s.preferences.preferredCategories.size} 个类别 · ${s.preferences.interests.size} 项兴趣",
                    !s.busy, vm::openPreferences)
                if (!vm.accountMode) {
                    HorizontalDivider()
                    ProfileLink("连接与隐私", if (s.connection.isBlank()) "尚未设置服务地址" else "管理服务连接与临时授权", !s.busy) {
                        vm.go("settings")
                    }
                }
            }
        }
        if (!s.notice.isNullOrBlank()) item { Text(s.notice, color = DeepTeal, modifier = Modifier.padding(horizontal = 4.dp)) }
        item { Text("位置只在你主动使用相关功能时读取。", style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(horizontal = 4.dp)) }
    }
}

@Composable
private fun ProfileLink(title: String, detail: String, enabled: Boolean, onClick: () -> Unit) {
    val color = if (enabled) Ink else MaterialTheme.colorScheme.onSurfaceVariant
    ListItem(
        modifier = Modifier.fillMaxWidth().clickable(enabled = enabled, role = Role.Button, onClick = onClick),
        headlineContent = { Text(title, color = color) },
        supportingContent = { Text(detail) },
        trailingContent = { Text("›", style = MaterialTheme.typography.titleMedium, color = color) },
        colors = ListItemDefaults.colors(containerColor = Color.Transparent),
    )
}
