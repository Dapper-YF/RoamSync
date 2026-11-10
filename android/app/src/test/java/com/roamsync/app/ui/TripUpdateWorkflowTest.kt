package com.roamsync.app.ui

import androidx.lifecycle.SavedStateHandle
import com.roamsync.app.data.remote.*
import java.io.IOException
import java.lang.reflect.Proxy
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import kotlinx.serialization.json.*
import org.junit.*
import org.junit.Assert.*

@OptIn(ExperimentalCoroutinesApi::class)
class TripUpdateWorkflowTest {
    @Test fun optionalReadPreservesIntentAndRejectsDifferentTripVersion() {
        val vm = ready()
        val item = ArrangementItem("choice", "optional", "备选公园", place_id="place", day_date="2099-11-07",
            intent_metadata=buildJsonObject { put("preferred_start","15:00:00"); put("preferred_end","15:45:00"); put("duration_minutes",45) })
        handlers["arrangementItems"] = { ArrangementSnapshot("trip",7,listOf(item)) }
        assertTrue(vm.loadArrangement()); tick()
        assertEquals(item, vm.state.value.arrangement?.items?.single())
        assertNull(vm.state.value.arrangement?.items?.single()?.activity_id)
        assertTrue(arrangementTiming(item).contains("尚未排程"))
        assertTrue(arrangementTiming(item).contains("15:00—15:45"))
        handlers["arrangementItems"] = { ArrangementSnapshot("trip",8,listOf(item)) }
        vm.loadArrangement(); tick()
        assertNull(vm.state.value.arrangement)
        assertNotNull(vm.state.value.arrangementError)
    }
    private val dispatcher = StandardTestDispatcher()
    private val handlers = mutableMapOf<String, (Array<out Any?>) -> Any?>()
    private val api = Proxy.newProxyInstance(RoamSyncApi::class.java.classLoader, arrayOf(RoamSyncApi::class.java)) { _, method, args ->
        handlers[method.name]?.invoke(args ?: emptyArray()) ?: error("Unexpected API call: ${method.name}")
    } as RoamSyncApi
    private var trip = TripResponse("trip", "杭州", "2099-11-07", "2099-11-08", 100000, 50000, "CNY", "Asia/Shanghai", version = 7)
    private val hash = "a".repeat(64)
    private val stop = UpdateStop("activity", "place", "博物馆", "2099-11-07", "10:00", 90, 0, false)
    private val readyItem = TripUpdate("update", "weather", "ready", "下午降雨，建议上午参观", 7,
        listOf(UpdateAffected("activity", "博物馆", "2099-11-07", "10:00")), emptyList(), "2026-11-07T00:00:00Z", JsonObject(emptyMap()),
        evidence_expires_at = "2099-11-07T00:00:00Z", presentation_hash = hash,
        review = UpdateReview(true, listOf(UpdateChange("move", stop, stop.copy(time = "09:00"))), emptyList()))
    private var data = TripUpdatesData("suggest", 1, "available", "检查完成", listOf(readyItem), next_check_at = "2099-11-07T00:00:00Z")
    @Before fun setup() {
        Dispatchers.setMain(dispatcher)
        handlers["trips"] = { listOf(trip) }; handlers["getTrip"] = { trip.copy(id = it[0] as String) }
        handlers["days"] = { emptyList<DayPlan>() }; handlers["runs"] = { emptyList<PlanningRun>() }
        handlers["getBudget"] = { BudgetResponse(it[0] as String, "CNY", 100000, 0, 100000, 50000, 0, 50000, "2026-11-07") }
        handlers["executionProgress"] = { ExecutionProgress(it[0] as String, 1, TripExecution(status = "not_started"), riskLevel = "unknown") }
        handlers["tripRequirements"] = { buildJsonObject { put("version", 1); put("records", JsonArray(emptyList())) } }
        handlers["tripUpdates"] = { data }
    }
    @After fun tearDown() { Dispatchers.resetMain() }
    private fun tick() = dispatcher.scheduler.runCurrent()
    private fun ready(saved: SavedStateHandle = SavedStateHandle()): RoamSyncViewModel {
        val vm = RoamSyncViewModel(api, saved); tick(); vm.openTrip("trip"); tick(); vm.loadTripUpdates(); tick(); return vm
    }
    @Test fun acceptanceSendsReviewedHashAndVersionThenReloadsFormalTrip() {
        val vm = ready(); val bodies = mutableListOf<UpdateDecisionRequest>()
        handlers["decideTripUpdate"] = {
            bodies += it[3] as UpdateDecisionRequest
            assertEquals("accept", it[2]); assertEquals("saved-state", it[4])
            trip = trip.copy(version = 8)
            data = data.copy(items = listOf(readyItem.copy(status = "accepted", accepted_trip_version = 8)))
            buildJsonObject { put("status", "accept") }
        }
        vm.decideTripUpdate("update", "accept", 7, "b".repeat(64)); tick(); assertTrue(bodies.isEmpty())
        vm.decideTripUpdate("update", "accept", 7, hash); tick()
        assertEquals(listOf(UpdateDecisionRequest(7, hash)), bodies)
        assertEquals(8, vm.state.value.trip?.version); assertNull(vm.state.value.pendingUpdate)
        assertEquals("accepted", vm.state.value.tripUpdates?.items?.single()?.status)
    }
    @Test fun noChangePreviewCannotBeAdoptedAndSettledResultCannotRestart() {
        val noop = readyItem.copy(review = UpdateReview(true, emptyList(), emptyList()))
        data = data.copy(items = listOf(noop))
        val vm = ready()
        assertFalse(updateActionAllowed(noop, "accept", 7, hash))
        vm.decideTripUpdate("update", "accept", 7, hash); tick()
        assertNull(vm.state.value.pendingUpdate)
        val settled = noop.copy(status = "unchanged", run_status = "answered")
        assertFalse(updateActionAllowed(settled, "preview", 7))
        assertFalse(updateActionAllowed(settled, "accept", 7, hash))
        assertFalse(updateActionAllowed(settled, "dismiss", 7))
    }
    @Test fun lostAcceptanceResponseRecoversAcrossRecreationWithoutSecondMutation() {
        val saved = SavedStateHandle(); val vm = ready(saved); var posts = 0
        handlers["decideTripUpdate"] = {
            posts++; trip = trip.copy(version = 8)
            data = data.copy(items = listOf(readyItem.copy(status = "accepted", accepted_trip_version = 8)))
            handlers["tripUpdates"] = { throw IOException("offline") }
            throw IOException("response lost")
        }
        vm.decideTripUpdate("update", "accept", 7, hash); tick()
        assertNotNull(vm.state.value.pendingUpdate); assertFalse(vm.state.value.updateRetryAllowed)
        vm.retryTripUpdate(); tick(); assertEquals(1, posts)
        handlers["tripUpdates"] = { assertEquals("update", it[1]); data }
        val restored = ready(saved)
        assertNull(restored.state.value.pendingUpdate); assertEquals(1, posts)
        assertEquals(8, restored.state.value.trip?.version)
    }
    @Test fun unresolvedDecisionCanRetryOnlySameHashAndNeverAfterReplacement() {
        val vm = ready(); val sent = mutableListOf<UpdateDecisionRequest>()
        handlers["decideTripUpdate"] = { sent += it[3] as UpdateDecisionRequest; throw IOException("offline") }
        vm.decideTripUpdate("update", "accept", 7, hash); tick(); assertTrue(vm.state.value.updateRetryAllowed)
        vm.retryTripUpdate(); tick(); assertEquals(listOf(UpdateDecisionRequest(7, hash), UpdateDecisionRequest(7, hash)), sent)
        data = data.copy(items = listOf(readyItem.copy(presentation_hash = "b".repeat(64))))
        vm.retryTripUpdate(); tick()
        assertEquals(2, sent.size); assertNull(vm.state.value.pendingUpdate); assertFalse(vm.state.value.updateRetryAllowed)
    }
    @Test fun missingRecordRequiresMatchingServerLookupAndRetainsOriginalBeforeUnblocking() {
        val saved = SavedStateHandle(); val vm = ready(saved); var posts = 0
        handlers["decideTripUpdate"] = { posts++; throw IOException("response lost") }
        vm.decideTripUpdate("update","accept",7,hash); tick()
        val original = requireNotNull(vm.state.value.pendingUpdate)
        data = data.copy(items = emptyList())
        vm.loadTripUpdates(); tick()
        assertNotNull(vm.state.value.pendingUpdate); assertFalse(vm.state.value.updateRetryAllowed)
        data = data.copy(pending_lookup = PendingUpdateLookup("different","not_found"))
        vm.loadTripUpdates(); tick(); assertNotNull(vm.state.value.pendingUpdate)
        data = data.copy(pending_lookup = PendingUpdateLookup("update","not_found"))
        vm.loadTripUpdates(); tick()
        assertNull(vm.state.value.pendingUpdate); assertEquals(1,posts)
        assertEquals(original,Json.decodeFromString<com.roamsync.app.data.PendingTripUpdate>(requireNotNull(saved.get<String>("unavailable:saved-state:trip:update"))))
        assertTrue(vm.state.value.notice.orEmpty().contains("无法核实"))
        val restored = ready(saved); assertNull(restored.state.value.pendingUpdate)
        data = data.copy(items = listOf(readyItem.copy(id = "new")),pending_lookup = null)
        restored.loadTripUpdates(); tick()
        restored.decideTripUpdate("new","accept",7,hash); tick()
        assertEquals(2,posts)
        assertEquals("new",restored.state.value.pendingUpdate?.updateId)
    }

    @Test fun failedLocalRetentionDoesNotClearPendingCommandOrAuthorizeAnotherWrite() {
        val saved = SavedStateHandle()
        val journal = object : com.roamsync.app.data.TripUpdateJournal by com.roamsync.app.data.SavedTripUpdateJournal(saved) {
            override fun retainUnavailable(scope: String,tripId: String,command: com.roamsync.app.data.PendingTripUpdate) { throw IOException("disk unavailable") }
        }
        val vm = RoamSyncViewModel(api,saved,updateJournal = journal); tick(); vm.openTrip("trip"); tick(); vm.loadTripUpdates(); tick()
        var posts = 0
        handlers["decideTripUpdate"] = { posts++; throw IOException("lost") }
        vm.decideTripUpdate("update","accept",7,hash); tick()
        data = data.copy(items = emptyList(),pending_lookup = PendingUpdateLookup("update","not_found"))
        vm.loadTripUpdates(); tick()
        assertNotNull(journal.read("saved-state","trip")); assertNotNull(vm.state.value.pendingUpdate)
        assertNotNull(vm.state.value.updatesError)
        vm.retryTripUpdate(); tick(); assertEquals(1,posts)
    }
    @Test fun explicitPolicyConsentAndBothVersionsAreRequiredAndLostResponseReconciles() {
        val vm = ready(); val requests = mutableListOf<UpdatePolicyRequest>()
        handlers["tripUpdatePolicy"] = {
            val body = it[1] as UpdatePolicyRequest; requests += body
            data = data.copy(policy = body.policy, policy_version = 2)
            throw IOException("response lost")
        }
        vm.setTripUpdatePolicy("low_risk_auto", 7, 1, false); tick(); assertTrue(requests.isEmpty())
        vm.setTripUpdatePolicy("low_risk_auto", 7, 2, true); tick(); assertTrue(requests.isEmpty())
        vm.setTripUpdatePolicy("low_risk_auto", 7, 1, true); tick()
        assertEquals(UpdatePolicyRequest("low_risk_auto", 7, 1, true), requests.single())
        assertEquals("low_risk_auto", vm.state.value.tripUpdates?.policy); assertNull(vm.state.value.pendingUpdate)
    }
    @Test fun undoNeverOverwritesALaterTripVersionAndDismissRecoversFromLoss() {
        data = data.copy(items = listOf(readyItem.copy(status = "accepted", accepted_trip_version = 6)))
        val vm = ready(); var posts = 0
        handlers["decideTripUpdate"] = {
            posts++; assertEquals("dismiss", it[2]); data = data.copy(items = listOf(readyItem.copy(status = "dismissed")))
            throw IOException("response lost")
        }
        vm.decideTripUpdate("update", "undo", 7); tick(); assertEquals(0, posts)
        data = data.copy(items = listOf(readyItem)); vm.loadTripUpdates(); tick()
        vm.decideTripUpdate("update", "dismiss", 7); tick()
        assertEquals(1, posts); assertNull(vm.state.value.pendingUpdate); assertEquals("dismissed", vm.state.value.tripUpdates?.items?.single()?.status)
    }
    @Test fun switchingTripDoesNotCarryPendingAuthorizationOrReview() {
        val vm = ready()
        handlers["decideTripUpdate"] = { throw IOException("lost") }
        vm.decideTripUpdate("update", "accept", 7, hash); tick(); assertNotNull(vm.state.value.pendingUpdate)
        vm.openTrip("other"); tick(); assertNull(vm.state.value.tripUpdates); assertNull(vm.state.value.pendingUpdate)
        vm.openTrip("trip"); tick(); assertNotNull(vm.state.value.pendingUpdate)
    }
    @Test fun expiredIncompleteOrChangedReviewsCannotAuthorizeAcceptance() {
        assertFalse(updateActionAllowed(readyItem.copy(evidence_expires_at = "2000-01-01T00:00:00Z"), "accept", 7, hash))
        assertFalse(updateActionAllowed(readyItem.copy(review = readyItem.review?.copy(complete = false)), "accept", 7, hash))
        assertFalse(updateActionAllowed(readyItem, "accept", 8, hash))
        assertFalse(updateActionAllowed(readyItem, "accept", 7))
        assertThrows(IllegalArgumentException::class.java) { checkedTripUpdates(data.copy(policy = "unrestricted")) }
    }
    @Test fun previewThenAcceptThenUndoUsesEachCurrentVersionAndReloadsServerResult() {
        data = data.copy(items = listOf(readyItem.copy(status = "suggested", presentation_hash = null, review = null)))
        val vm = ready(); val actions = mutableListOf<String>()
        handlers["decideTripUpdate"] = {
            val action = it[2] as String; val request = it[3] as UpdateDecisionRequest; actions += action
            when (action) {
                "preview" -> { assertEquals(7, request.expected_trip_version); data = data.copy(items = listOf(readyItem)) }
                "accept" -> { assertEquals(hash, request.presentation_hash); trip = trip.copy(version = 8); data = data.copy(items = listOf(readyItem.copy(status = "accepted", accepted_trip_version = 8))) }
                "undo" -> { assertEquals(8, request.expected_trip_version); trip = trip.copy(version = 9); data = data.copy(items = listOf(readyItem.copy(status = "undone", accepted_trip_version = 8))) }
            }
            buildJsonObject { put("status", action) }
        }
        vm.decideTripUpdate("update", "preview", 7); tick(); assertNull(vm.state.value.pendingUpdate)
        vm.decideTripUpdate("update", "accept", 7, hash); tick()
        vm.decideTripUpdate("update", "undo", 8); tick()
        assertEquals(listOf("preview", "accept", "undo"), actions)
        assertEquals(9, vm.state.value.trip?.version); assertEquals("undone", vm.state.value.tripUpdates?.items?.single()?.status)
        assertNull(vm.state.value.pendingUpdate)
    }
}
