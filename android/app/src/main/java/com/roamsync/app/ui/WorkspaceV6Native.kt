package com.roamsync.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.roamsync.app.R

private val workspaceTabs = listOf(
    "chat" to "聊天",
    "explore" to "探索",
    "journeys" to "行程",
    "favorites" to "收藏",
    "mine" to "我的",
)

@Composable
internal fun V6WorkspaceNavigation(active: String, enabled: Boolean, onChange: (String) -> Unit) {
    Surface(color = Paper, contentColor = Ink) {
        Column(Modifier.navigationBarsPadding()) {
            HorizontalDivider(color = Color(0xFFD5E1E5))
            Row(Modifier.fillMaxWidth().selectableGroup().padding(horizontal = 4.dp, vertical = 4.dp)) {
                workspaceTabs.forEach { (id, label) ->
                    val selected = (if (active == "nearby") "explore" else active) == id
                    val fill = if (selected) Brush.horizontalGradient(listOf(Color(0xFFEEF5F7), Color(0xFFDDECEF)))
                                else Brush.horizontalGradient(listOf(Paper, Paper))
                    val color = if (selected) Teal else Ink
                    Column(
                        Modifier.weight(1f).heightIn(min = 48.dp).clip(RoundedCornerShape(10.dp))
                            .background(fill).selectable(selected, enabled = enabled, role = Role.Tab, onClick = { onChange(id) })
                            .padding(vertical = 5.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center,
                    ) {
                        V6Icon(id, color)
                        Spacer(Modifier.height(3.dp))
                        Text(label, color = color, fontSize = 11.sp, fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal)
                    }
                }
            }
        }
    }
}

@Composable
internal fun V6BrandMark(modifier: Modifier = Modifier.size(28.dp)) {
    Image(painterResource(R.drawable.account_mark), contentDescription = null, modifier.clip(CircleShape))
}

@Composable
internal fun V6RoundAction(icon: String, label: String, enabled: Boolean = true, onClick: () -> Unit) {
    IconButton(onClick = onClick, enabled = enabled, modifier = Modifier.size(48.dp).semantics { contentDescription = label }) {
        Box(Modifier.size(34.dp).clip(CircleShape).background(Color.White.copy(alpha = .62f)), contentAlignment = Alignment.Center) {
            V6Icon(icon, if (enabled) Ink else Ink.copy(alpha = .38f))
        }
    }
}

@Composable
internal fun V6Icon(icon: String, color: Color) {
    Canvas(Modifier.size(18.dp)) {
        scale(size.width / 24f, size.height / 24f, pivot = Offset.Zero) {
            val style = Stroke(width = 1.8f, cap = StrokeCap.Round, join = StrokeJoin.Round)
            fun line(x: Float, y: Float, x2: Float, y2: Float) =
                drawLine(color, Offset(x, y), Offset(x2, y2), strokeWidth = 1.8f, cap = StrokeCap.Round)
            fun path(draw: Path.() -> Unit) = drawPath(Path().apply(draw), color, style = style)
            when (icon) {
                "chat" -> path {
                    moveTo(3f, 10f); lineTo(12f, 3f); lineTo(21f, 10f); lineTo(21f, 20f)
                    lineTo(15f, 20f); lineTo(15f, 13f); lineTo(9f, 13f); lineTo(9f, 20f); lineTo(3f, 20f); close()
                }
                "explore", "nearby" -> {
                    drawCircle(color, radius = 9f, center = Offset(12f, 12f), style = style)
                    path {
                        moveTo(15.5f, 8.5f); lineTo(13.8f, 13.8f); lineTo(8.5f, 15.5f)
                        lineTo(10.2f, 10.2f); close()
                    }
                }
                "journeys" -> {
                    drawRoundRect(color, Offset(3f, 7f), Size(18f, 14f), CornerRadius(2f), style = style)
                    path { moveTo(8f, 21f); lineTo(8f, 5f); lineTo(9f, 3f); lineTo(15f, 3f); lineTo(16f, 5f); lineTo(16f, 21f) }
                }
                "favorites" -> path {
                    moveTo(12f, 20.4f); lineTo(4.7f, 12.9f)
                    cubicTo(0f, 7.2f, 7f, 2.1f, 12f, 7.5f)
                    cubicTo(17f, 2.1f, 24f, 7.2f, 19.3f, 12.9f); close()
                }
                "mine" -> {
                    line(3f, 6f, 21f, 6f); line(3f, 12f, 21f, 12f); line(3f, 18f, 21f, 18f)
                    line(8f, 3f, 8f, 9f); line(16f, 9f, 16f, 15f); line(10f, 15f, 10f, 21f)
                }
                "search" -> {
                    drawCircle(color, radius = 6.5f, center = Offset(10f, 10f), style = style)
                    line(15f, 15f, 21f, 21f)
                }
                "back" -> {
                    line(15f, 5f, 8f, 12f); line(8f, 12f, 15f, 19f)
                }
                "send" -> path {
                    moveTo(3f, 10f); lineTo(21f, 3f); lineTo(14f, 21f); lineTo(10f, 14f)
                    close(); moveTo(10f, 14f); lineTo(21f, 3f)
                }
                else -> path {
                    moveTo(12f, 3f); lineTo(14.6f, 9.4f); lineTo(21f, 12f); lineTo(14.6f, 14.6f)
                    lineTo(12f, 21f); lineTo(9.4f, 14.6f); lineTo(3f, 12f); lineTo(9.4f, 9.4f); close()
                }
            }
        }
    }
}

private data class ChatStarter(val label: String, val question: String, val photo: Int)

private val starterGroups = listOf(
    listOf(
        ChatStarter("去海边放松", "帮我找个适合放松的海边目的地。", R.drawable.v6_starter_sea),
        ChatStarter("探索古城", "有哪些适合慢慢逛的古城？", R.drawable.v6_starter_kyoto),
        ChatStarter("亲近大自然", "推荐几处适合周末去的自然景区。", R.drawable.v6_starter_nature),
    ),
    listOf(
        ChatStarter("周末两日游", "帮我规划一个轻松的周末两日游。", R.drawable.v6_starter_fuji),
        ChatStarter("寺院与园林", "想去看看寺院和园林，有什么好去处？", R.drawable.v6_starter_kyoto),
        ChatStarter("街头美食", "想安排一次以街头小吃为主的旅行。", R.drawable.v6_starter_osaka),
    ),
)

@Composable
private fun ChatStarterChip(starter: ChatStarter, modifier: Modifier = Modifier, onPrompt: (String) -> Unit) {
    Surface(
        modifier.clip(RoundedCornerShape(12.dp)).clickable { onPrompt(starter.question) },
        color = Color.White,
        border = BorderStroke(1.dp, Color(0xFFD8E2E6)),
        shape = RoundedCornerShape(12.dp),
    ) {
        Row(
            Modifier.heightIn(min = 49.dp).padding(horizontal = 8.dp, vertical = 7.dp),
            horizontalArrangement = Arrangement.spacedBy(7.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Image(painterResource(starter.photo), null, Modifier.size(26.dp).clip(RoundedCornerShape(4.dp)), contentScale = ContentScale.Crop)
            Text(starter.label, color = Ink, style = MaterialTheme.typography.labelMedium)
        }
    }
}

@Composable
internal fun V6ChatComposer(
    draft: String,
    busy: Boolean,
    onDraft: (String) -> Unit,
    onSubmit: () -> Unit,
    onStop: () -> Unit,
) {
    OutlinedTextField(
        value = draft,
        onValueChange = onDraft,
        modifier = Modifier.fillMaxWidth(),
        placeholder = { Text("输入你的旅行问题") },
        trailingIcon = {
            IconButton(
                onClick = if (busy) onStop else onSubmit,
                enabled = busy || draft.isNotBlank(),
                modifier = Modifier.size(48.dp).semantics { contentDescription = if (busy) "停止回答" else "发送" },
            ) {
                Box(
                    Modifier.size(34.dp).clip(RoundedCornerShape(11.dp))
                        .background(if (busy || draft.isNotBlank()) Teal else Color(0xFF9EBAB6)),
                    contentAlignment = Alignment.Center,
                ) {
                    if (busy) Box(Modifier.size(10.dp).clip(RoundedCornerShape(2.dp)).background(Color.White))
                    else V6Icon("send", Color.White)
                }
            }
        },
        shape = RoundedCornerShape(17.dp),
        colors = OutlinedTextFieldDefaults.colors(
            unfocusedContainerColor = Color(0xFFF5F8F6),
            focusedContainerColor = Color.White,
            unfocusedBorderColor = Color(0xFFD4E1E0),
            focusedBorderColor = Teal,
        ),
        maxLines = 4,
    )
}

@Composable
internal fun V6GuestChatWelcome(
    onExplore: () -> Unit,
    onExample: () -> Unit,
    onPrompt: (String) -> Unit,
    composer: @Composable () -> Unit,
) {
    var group by rememberSaveable { mutableStateOf(0) }
    Surface(
        color = Paper.copy(alpha = .97f),
        shape = RoundedCornerShape(24.dp),
        border = BorderStroke(1.dp, Color.White),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            Modifier.padding(horizontal = 16.dp, vertical = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("你好！\n想去哪儿玩？", color = Ink, style = MaterialTheme.typography.headlineSmall, textAlign = TextAlign.Center)
            Text("说说你的旅行想法，我来帮你规划行程。", color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                starterGroups[group].take(2).forEach { ChatStarterChip(it, Modifier.weight(1f), onPrompt) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                ChatStarterChip(starterGroups[group].last(), onPrompt = onPrompt)
                OutlinedButton(onClick = { group = (group + 1) % starterGroups.size },
                    modifier = Modifier.heightIn(min = 48.dp).semantics { contentDescription = "更多旅行灵感" },
                    contentPadding = PaddingValues(horizontal = 12.dp), border = BorderStroke(1.dp, Color(0xFFD8E2E6))) {
                    Text("›", fontSize = 20.sp)
                }
            }
            composer()
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                TextButton(onClick = onExample, modifier = Modifier.weight(1f), contentPadding = PaddingValues(0.dp)) {
                    V6Icon("journeys", Ink)
                    Spacer(Modifier.width(4.dp))
                    Text("查看示例行程")
                }
                TextButton(onClick = onExplore, modifier = Modifier.weight(1f), contentPadding = PaddingValues(0.dp)) {
                    V6Icon("explore", Ink)
                    Spacer(Modifier.width(4.dp))
                    Text("探索目的地")
                }
            }
        }
    }
}

@Composable
internal fun V6ChatWelcome(onExplore: () -> Unit, onPrompt: (String) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Box(Modifier.fillMaxWidth().height(218.dp).clip(RoundedCornerShape(22.dp))) {
            Image(painterResource(R.drawable.account_landscape), contentDescription = null,
                modifier = Modifier.matchParentSize(), contentScale = ContentScale.Crop)
            Column(
                Modifier.align(Alignment.BottomStart).fillMaxWidth()
                    .background(Brush.verticalGradient(listOf(Color.Transparent, Color(0xDB142B36))))
                    .padding(start = 18.dp, end = 18.dp, top = 32.dp, bottom = 17.dp),
            ) {
                Text("计划你的\n下一趟旅行", color = Color.White, style = MaterialTheme.typography.headlineLarge)
                Spacer(Modifier.height(5.dp))
                Text("你的 AI 旅行助手", color = Color.White, style = MaterialTheme.typography.bodyMedium)
            }
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("旅行灵感", modifier = Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, color = Ink)
            TextButton(onClick = onExplore) { Text("探索更多 ↗") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            ChatStarterChip(starterGroups[0][0], Modifier.weight(1f), onPrompt)
            ChatStarterChip(starterGroups[0][1], Modifier.weight(1f), onPrompt)
        }
    }
}
