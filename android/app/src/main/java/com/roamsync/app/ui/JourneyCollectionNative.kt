package com.roamsync.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.roamsync.app.R
import com.roamsync.app.data.text
import com.roamsync.app.data.remote.TripResponse
import java.time.LocalDate
import java.time.ZoneId

private data class JourneyGroup(val id: String, val title: String, val detail: String)

private val journeyGroups = listOf(
    JourneyGroup("drafts", "正在筹划", "日期可以以后再定。先把想去的地方和旅行要求安排好。"),
    JourneyGroup("upcoming", "即将出发", "查看已经确认的安排，核对出发前需要的信息。"),
    JourneyGroup("active", "正在旅行", "继续当前活动，查看下一站和实际进度。"),
    JourneyGroup("history", "历史旅行", "回看过去保留的日程。"),
)

@Composable
internal fun JourneyCollectionNative(
    tourism: TourismState,
    journey: RoamSyncUiState,
    section: String,
    onSectionChange: (String) -> Unit,
    onCreateDraft: () -> Unit,
    onOpenDraft: (String) -> Unit,
    onOpenTrip: (String) -> Unit,
    onRefresh: () -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    val today = LocalDate.now(ZoneId.of("Asia/Shanghai")).toString()
    val group = journeyGroups.firstOrNull { it.id == section } ?: journeyGroups.first()
    val matches: (String) -> Boolean = { value ->
        query.isBlank() || value.contains(query.trim(), ignoreCase = true)
    }
    val drafts = tourism.travelDrafts.filter { draft ->
        matches("${draft.text("title")} ${draft.text("city")} ${draft.text("requirements")}")
    }
    val tripsInSection = journey.trips.filter { trip ->
        tripPhase(trip, today) == section && matches("${trip.title} ${trip.destination} ${trip.startDate} ${trip.endDate}")
    }.sortedWith(
        if (section == "history") compareByDescending<TripResponse> { it.endDate }
        else compareBy<TripResponse> { it.startDate },
    )

    LazyColumn(
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text("我的行程", Modifier.weight(1f), style = MaterialTheme.typography.headlineMedium, color = Ink)
                TextButton(onClick = onRefresh) { Text("刷新") }
            }
        }
        item {
            Button(onClick = onCreateDraft, modifier = Modifier.fillMaxWidth()) {
                Text("＋  新建行程")
            }
        }
        item {
            Row(
                modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(7.dp),
            ) {
                journeyGroups.forEach { option ->
                    val count = if (option.id == "drafts") tourism.travelDrafts.size
                    else journey.trips.count { tripPhase(it, today) == option.id }
                    FilterChip(
                        selected = section == option.id,
                        onClick = { onSectionChange(option.id) },
                        label = { Text("${option.title}  $count") },
                    )
                }
            }
        }
        item {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it.take(100) },
                placeholder = { Text("旅行名称、目的地或日期") },
                singleLine = true,
                shape = RoundedCornerShape(18.dp),
                modifier = Modifier.fillMaxWidth(),
            )
        }
        item {
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(group.title, style = MaterialTheme.typography.titleLarge, color = Ink)
                Text(group.detail, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            }
        }
        if (section == "drafts") {
            tourism.error?.let { error -> item { ErrorNotice(error, !tourism.busy, onRefresh) } }
            if (drafts.isEmpty() && !tourism.busy) {
                item {
                    if (query.isBlank()) QuietState("还没有旅行草稿", "新建行程，先把想去的地方和旅行要求记下来。")
                    else QuietState("没有匹配的草稿", "试试用旅行名称或目的地搜索。")
                }
            }
            items(drafts, key = { it.text("id") }) { draft ->
                val cancelled = draft.text("status") == "cancelled"
                JourneyListCard(
                    title = draft.text("title").ifBlank { "未命名旅行" },
                    metadata = listOf(
                        draft.text("city"),
                        draft.text("day_count").takeIf(String::isNotBlank)?.let { "$it 天" }.orEmpty(),
                        "日期未定",
                    ).filter(String::isNotBlank).joinToString(" · "),
                    detail = draft.text("requirements"),
                    action = if (cancelled) "查看并恢复" else "继续筹划",
                    onOpen = { onOpenDraft(draft.text("id")) },
                )
            }
        } else {
            if (!journey.loaded && journey.busy) {
                item { QuietState("正在读取旅程", "正在从 RoamSync 服务读取已经保存的安排。") }
            }
            journey.error?.let { error ->
                item { ErrorNotice(error, !journey.busy, onRefresh) }
            }
            if (tripsInSection.isEmpty() && !journey.busy && journey.error == null) {
                item {
                    if (query.isBlank()) QuietState("暂无${group.title}", "你保留的正式安排会显示在对应阶段。")
                    else QuietState("没有匹配的行程", "试试用旅行名称、目的地或日期搜索。")
                }
            }
            items(tripsInSection, key = { it.id }) { trip ->
                JourneyListCard(
                    title = trip.title,
                    metadata = journeyDateLabel(trip.destination, trip.startDate, trip.endDate),
                    action = when (section) {
                        "active" -> "继续今天的旅行"
                        "history" -> "回看日程"
                        else -> "查看出发安排"
                    },
                    onOpen = { onOpenTrip(trip.id) },
                )
            }
        }
    }
}

@Composable
private fun JourneyListCard(
    title: String,
    metadata: String,
    action: String,
    onOpen: () -> Unit,
    detail: String = "",
) {
    Surface(
        onClick = onOpen,
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = Paper,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text(title, style = MaterialTheme.typography.titleLarge, color = Ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(metadata, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            if (detail.isNotBlank()) {
                Text(detail, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
            Text("$action  →", Modifier.padding(top = 3.dp), color = Teal, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
        }
    }
}

@Composable
internal fun JourneyLandscapeHeader(title: String, subtitle: String) {
    Box(
        Modifier.fillMaxWidth().height(140.dp).clip(RoundedCornerShape(18.dp)),
        contentAlignment = Alignment.BottomStart,
    ) {
        Image(
            painterResource(R.drawable.account_landscape),
            contentDescription = null,
            contentScale = ContentScale.Crop,
            modifier = Modifier.fillMaxSize(),
        )
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(
            Color(0x23142B36), Color(0xE6142B36),
        ))))
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(title, style = MaterialTheme.typography.headlineSmall, color = Color.White, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = Color(0xFFE5EFED), maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
    }
}

internal fun journeyDateLabel(destination: String, startDate: String, endDate: String): String {
    val dates = if (startDate == endDate) startDate else "$startDate 至 $endDate"
    return listOf(destination, dates).filter(String::isNotBlank).joinToString(" · ")
}

@Composable
internal fun JourneyDraftCreationNative(
    s: TourismState,
    vm: TourismViewModel,
    onBack: () -> Unit,
) {
    var city by rememberSaveable { mutableStateOf(s.city) }
    var title by rememberSaveable { mutableStateOf("") }
    var days by rememberSaveable { mutableIntStateOf(3) }
    var requirements by rememberSaveable { mutableStateOf("") }

    LazyColumn(
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item { TextButtonWithBack(onClick = onBack) }
        item { JourneyLandscapeHeader("新建行程", "先记下想去的地方，日期可以以后再定。") }
        s.error?.let { error -> item { ErrorNotice(error, !s.busy, vm::retry) } }
        item {
            AppCard {
                OutlinedTextField(
                    value = city,
                    onValueChange = { city = it.take(100); vm.editCity(it.take(100)) },
                    label = { Text("想去哪里") },
                    placeholder = { Text("城市或目的地") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it.take(200) },
                    label = { Text("旅行名称") },
                    placeholder = { Text("可留空") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text("大约几天", color = Ink, fontWeight = FontWeight.SemiBold)
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedButton(onClick = { days = (days - 1).coerceAtLeast(1) }, enabled = days > 1) { Text("−") }
                    Text("$days 天", style = MaterialTheme.typography.titleMedium, color = Ink)
                    OutlinedButton(onClick = { days = (days + 1).coerceAtMost(14) }, enabled = days < 14) { Text("＋") }
                }
                OutlinedTextField(
                    value = requirements,
                    onValueChange = { requirements = it.take(3000) },
                    label = { Text("这次想怎么玩") },
                    placeholder = { Text("同行人、旅行节奏，或特别想去的地方") },
                    minLines = 3,
                    maxLines = 6,
                    modifier = Modifier.fillMaxWidth(),
                )
                Button(
                    onClick = { vm.editCity(city); vm.createDraft(title, days, requirements) },
                    enabled = !s.busy && city.isNotBlank(),
                    modifier = Modifier.fillMaxWidth(),
                ) { Text(if (s.busy) "正在创建…" else "开始筹划") }
            }
        }
    }
}

@Composable
private fun TextButtonWithBack(onClick: () -> Unit) {
    TextButton(onClick = onClick) {
        Text("‹  返回行程", color = Teal)
    }
}

private fun tripPhase(trip: TripResponse, today: String): String = when {
    trip.status in setOf("archived", "completed") || trip.endDate < today -> "history"
    trip.status == "active" || trip.startDate <= today -> "active"
    else -> "upcoming"
}
