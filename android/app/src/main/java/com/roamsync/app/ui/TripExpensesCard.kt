package com.roamsync.app.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private val expenseCategories = linkedMapOf("food" to "餐饮", "transport" to "交通", "ticket" to "门票", "lodging" to "住宿", "shopping" to "购物", "other" to "其他")

@Composable
internal fun TripExpensesCard(s: RoamSyncUiState, vm: RoamSyncViewModel) {
    val trip = s.trip ?: return
    var open by rememberSaveable(trip.id) { mutableStateOf(s.pendingExpense != null) }
    var amount by rememberSaveable(trip.id) { mutableStateOf("") }
    var category by rememberSaveable(trip.id) { mutableStateOf("food") }
    var description by rememberSaveable(trip.id) { mutableStateOf("") }
    var spentAt by rememberSaveable(trip.id) { mutableStateOf(expenseLocalNow()) }
    var voidId by rememberSaveable(trip.id) { mutableStateOf<String?>(null) }
    var reason by rememberSaveable(trip.id) { mutableStateOf("") }
    LaunchedEffect(open, s.busy, s.expensesLoaded, s.expenseError) {
        if (open && !s.busy && !s.expensesLoaded && s.expenseError == null) vm.loadExpenses()
    }
    LaunchedEffect(s.notice) {
        if (s.notice == "费用已记账") { amount = ""; description = ""; spentAt = expenseLocalNow() }
        if (s.notice == "费用已作废，原记录保留供核对") { voidId = null; reason = "" }
    }
    AppCard {
        Text("预算与记账", style = MaterialTheme.typography.titleLarge)
        s.budget?.let { Text("总预算 ${formatFen(it.totalBudgetFen)} · 已记账 ${formatFen(it.totalSpentFen)} · 余额 ${formatFen(it.totalRemainingFen)}") }
            ?: Text("费用余额尚未读取，请刷新核对。")
        Text("余额按已记账费用计算，不含未记账支出和未确认的报价。")
        TextButton(onClick = { open = !open }) { Text(if (open) "收起费用明细" else "费用明细与记账") }
        if (open) {
            val pending = s.pendingExpense
            if (pending != null) {
                Text(pending.create?.let { "待核对记账：${formatFen(it.amountFen)} · ${it.description}" } ?: "待核对作废：${pending.reason}")
                Text("重试会核对上次同一笔操作，请确认结果后再记新费用。")
                Button(onClick = vm::retryExpense, enabled = !s.busy) { Text("重试同一笔操作") }
            } else {
                OutlinedTextField(amount, { amount = it.take(20) }, label = { Text("消费金额（元）") }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), modifier = Modifier.fillMaxWidth(), enabled = !s.busy)
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    expenseCategories.forEach { (id, label) -> FilterChip(category == id, { category = id }, label = { Text(label) }, enabled = !s.busy) }
                }
                OutlinedTextField(description, { description = it.take(500) }, label = { Text("消费说明") }, modifier = Modifier.fillMaxWidth(), enabled = !s.busy)
                OutlinedTextField(spentAt, { spentAt = it.take(16) }, label = { Text("发生时间（本机时间）") }, supportingText = { Text("格式：2026-11-07 18:30") }, modifier = Modifier.fillMaxWidth(), enabled = !s.busy)
                Button(onClick = { vm.addExpense(amount, category, description, requireNotNull(expenseInstant(spentAt))) }, enabled = !s.busy && yuanTextToFen(amount) != null && description.isNotBlank() && expenseInstant(spentAt) != null) { Text("记一笔费用") }
            }
            s.expenseError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            TextButton(onClick = { vm.loadExpenses() }, enabled = !s.busy) { Text("刷新费用明细和余额") }
            if (s.expensesLoaded && s.expenses.isEmpty()) Text("还没有费用记录。")
            s.expenses.forEach { expense ->
                HorizontalDivider()
                Text("${formatFen(expense.amountFen)} · ${expenseCategories[expense.category] ?: expense.category} · ${expense.description}")
                Text(runCatching { DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm").withZone(ZoneId.of(trip.timezone)).format(Instant.parse(expense.spentAt)) }.getOrDefault(expense.spentAt))
                if (expense.voidedAt != null) Text("已作废：${expense.voidReason}（不计入余额）")
                else TextButton(onClick = { voidId = expense.id; reason = "" }, enabled = !s.busy && pending == null) { Text("作废这笔费用") }
                if (voidId == expense.id && pending == null && expense.voidedAt == null) {
                    Text("作废后不计入余额，原记录会保留。需要更正金额时，请另记正确费用。")
                    OutlinedTextField(reason, { reason = it.take(500) }, label = { Text("作废原因") }, modifier = Modifier.fillMaxWidth(), enabled = !s.busy)
                    Button(onClick = { vm.voidExpense(expense.id, reason) }, enabled = !s.busy && reason.isNotBlank()) { Text("确认作废这笔费用") }
                    TextButton(onClick = { voidId = null }, enabled = !s.busy) { Text("保留费用") }
                }
            }
            if (s.expensesMore) TextButton(onClick = { vm.loadExpenses(more = true) }, enabled = !s.busy) { Text("加载更多费用") }
        }
    }
}
