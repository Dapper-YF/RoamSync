package com.roamsync.app.ui

import androidx.lifecycle.SavedStateHandle
import com.roamsync.app.data.remote.*
import java.io.IOException
import java.lang.reflect.Proxy
import java.time.ZoneId
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import kotlinx.serialization.json.*
import org.junit.*
import org.junit.Assert.*

@OptIn(ExperimentalCoroutinesApi::class)
class ExpenseWorkflowTest {
    private val dispatcher = StandardTestDispatcher()
    private val handlers = mutableMapOf<String, (Array<out Any?>) -> Any?>()
    private val api = Proxy.newProxyInstance(RoamSyncApi::class.java.classLoader, arrayOf(RoamSyncApi::class.java)) { _, method, args ->
        handlers[method.name]?.invoke(args ?: emptyArray()) ?: error("Unexpected API call: ${method.name}")
    } as RoamSyncApi
    private val trip = TripResponse("trip", "杭州", "2026-11-07", "2026-11-08", 100000, 50000, "CNY", "Asia/Shanghai")
    private val budget = BudgetResponse("trip", "CNY", 100000, 1234, 98766, 50000, 1234, 48766, "2026-11-07")
    private val row = ExpenseResponse("expense", "trip", amountFen = 1234, category = "food", description = "午饭", spentAt = "2026-11-07T04:00:00Z")
    @Before fun setup() {
        Dispatchers.setMain(dispatcher)
        handlers["trips"] = { listOf(trip) }
        handlers["getTrip"] = { trip.copy(id = it[0] as String) }
        handlers["days"] = { emptyList<DayPlan>() }
        handlers["getBudget"] = { budget.copy(tripId = it[0] as String) }
        handlers["executionProgress"] = { ExecutionProgress(it[0] as String, 1, TripExecution(status = "not_started"), riskLevel = "unknown") }
        handlers["runs"] = { emptyList<PlanningRun>() }
        handlers["tripRequirements"] = { buildJsonObject { put("version", 1); put("records", JsonArray(emptyList())) } }
        handlers["expenses"] = { listOf(row) }
    }
    @After fun tearDown() { Dispatchers.resetMain() }
    private fun tick() = dispatcher.scheduler.runCurrent()
    private fun ready(saved: SavedStateHandle = SavedStateHandle()): RoamSyncViewModel {
        val vm = RoamSyncViewModel(api, saved); tick(); vm.openTrip("trip"); tick(); return vm
    }
    @Test fun lostResponseRestoresExactCommandAndPreventsNewExpenseUntilResolved() {
        val saved = SavedStateHandle(); val vm = ready(saved); val sent = mutableListOf<ExpenseCreateRequest>()
        handlers["createExpense"] = { sent += it[1] as ExpenseCreateRequest; throw IOException("response lost") }
        vm.addExpense("12.34", "food", "午饭", "2026-11-07T04:00:00Z"); tick()
        assertNotNull(vm.state.value.pendingExpense); assertTrue(vm.state.value.expenseError.orEmpty().contains("结果尚未确认"))
        vm.addExpense("99", "other", "不能覆盖待核对记录"); tick(); assertEquals(1, sent.size)
        val restored = ready(saved)
        assertEquals(sent.single(), restored.state.value.pendingExpense?.create)
        handlers["createExpense"] = { sent += it[1] as ExpenseCreateRequest; row.copy(duplicate = true) }
        restored.retryExpense(); tick()
        assertEquals(sent[0], sent[1]); assertNull(restored.state.value.pendingExpense)
        assertEquals(1234L, restored.state.value.budget?.totalSpentFen)
        assertEquals(1, restored.state.value.expenses.size)
    }
    @Test fun readFailureAfterCommitDoesNotLeaveCommandPendingOrClaimUnsaved() {
        val vm = ready(); var creates = 0
        handlers["createExpense"] = { creates++; row }
        handlers["expenses"] = { throw IOException("offline") }
        vm.addExpense("12.34", "food", "午饭"); tick()
        assertNull(vm.state.value.pendingExpense); assertNull(vm.state.value.budget)
        assertEquals("费用已记账", vm.state.value.notice)
        assertTrue(vm.state.value.expenseError.orEmpty().contains("已保存"))
        handlers["expenses"] = { listOf(row) }; vm.loadExpenses(); tick()
        assertEquals(1, creates); assertEquals(1234L, vm.state.value.budget?.totalSpentFen)
    }
    @Test fun voidRetryRetainsOriginalReasonAndRefreshesBudget() {
        val saved = SavedStateHandle(); val vm = ready(saved); val reasons = mutableListOf<ExpenseVoidRequest>()
        handlers["voidExpense"] = { reasons += it[2] as ExpenseVoidRequest; throw IOException("lost") }
        vm.voidExpense("expense", "误记"); tick()
        val restored = ready(saved)
        handlers["voidExpense"] = { reasons += it[2] as ExpenseVoidRequest; row.copy(voidedAt = "2026-11-07T05:00:00Z", voidReason = "误记") }
        handlers["expenses"] = { listOf(row.copy(voidedAt = "2026-11-07T05:00:00Z", voidReason = "误记")) }
        handlers["getBudget"] = { budget.copy(totalSpentFen = 0, totalRemainingFen = 100000) }
        restored.retryExpense(); tick()
        assertEquals(reasons[0], reasons[1]); assertEquals("误记", restored.state.value.expenses.single().voidReason)
        assertEquals(0L, restored.state.value.budget?.totalSpentFen); assertNull(restored.state.value.pendingExpense)
    }
    @Test fun failedPageRetriesSameOffsetAndSwitchingTripClearsOldRowsAndPendingCommand() {
        val vm = ready(); val offsets = mutableListOf<Int>(); var fail = true
        handlers["expenses"] = {
            val offset = it[1] as Int; offsets += offset
            if (offset == 0) (0 until 20).map { index -> row.copy(id = "$index") }
            else if (fail) throw IOException("offline") else listOf(row.copy(id = "20"))
        }
        vm.loadExpenses(); tick(); vm.loadExpenses(more = true); tick()
        assertEquals(20, vm.state.value.expenses.size); assertEquals(20, vm.state.value.expenseOffset)
        fail = false; vm.loadExpenses(more = true); tick()
        assertEquals(listOf(0, 20, 20), offsets); assertEquals(21, vm.state.value.expenses.size); assertFalse(vm.state.value.expensesMore)
        handlers["createExpense"] = { throw IOException("lost") }
        vm.addExpense("12.34", "food", "午饭"); tick()
        vm.openTrip("other"); tick(); assertTrue(vm.state.value.expenses.isEmpty()); assertNull(vm.state.value.pendingExpense)
        vm.openTrip("trip"); tick(); assertNotNull(vm.state.value.pendingExpense)
    }
    @Test fun expenseTimeHasExplicitZoneAndRejectsImpossibleCalendarOrDstTimes() {
        assertEquals("2026-11-06T16:01:00Z", expenseInstant("2026-11-07 00:01", ZoneId.of("Asia/Shanghai")))
        assertNull(expenseInstant("2026-02-30 12:00"))
        assertNull(expenseInstant("2026-03-08 02:30", ZoneId.of("America/New_York")))
        assertNull(expenseInstant("2026-11-01 01:30", ZoneId.of("America/New_York")))
    }
}
