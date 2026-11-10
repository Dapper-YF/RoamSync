package com.roamsync.app.navigation

import com.roamsync.app.data.remote.NavigationObservationResponse
import com.roamsync.app.data.remote.RecoveryReference
import com.roamsync.app.ui.shouldAcceptExecutionProgress
import java.time.Instant
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class NavigationObservationCoreTest {
    private val binding = NavigationBinding("trip", "execution", "session-a", 7, "from", "to", 5, "gcj02")
    private fun state(lifecycle: NavigationLifecycle = NavigationLifecycle.NAVIGATING) = NavigationRuntimeState(
        binding = binding, lifecycle = lifecycle, generation = 3,
        remainingDistanceMeters = 1200, remainingDurationSeconds = 600,
        etaEpochMillis = Instant.parse("2026-09-20T02:10:00Z").toEpochMilli(),
        longitude = 120.1, latitude = 30.2, locationAccuracyMeters = 8f,
    )

    @Test fun mapperUsesRuntimeFactsAndServerFences() {
        val value = requireNotNull(NavigationObservationMapper().map(state(), 12, Instant.parse("2026-09-20T02:00:00Z")))
        assertEquals("session-a", value.sessionId); assertEquals(7, value.itineraryVersion)
        assertEquals(12, value.sequence); assertEquals(5, value.routeRevision)
        assertEquals("navigating", value.navigationStatus); assertEquals(1200, value.remainingDistanceMeters)
    }

    @Test fun wirePayloadIncludesBackendRequiredSource() {
        val value = requireNotNull(NavigationObservationMapper().map(state(), 12, Instant.parse("2026-09-20T02:00:00Z")))
        val json = Json.encodeToString(value)
        assertTrue(json.contains("\"source\":\"simulation\""))
    }

    @Test fun gpsUsesObservedFixTimeAndNeverInventsPrecisionOrAppliesSimulationDelay() {
        val now = Instant.parse("2026-09-20T02:00:00Z")
        val gps = state().copy(observationSource = "real_gps", locationObservedAtMillis = now.minusSeconds(2).toEpochMilli())
        val value = requireNotNull(NavigationObservationMapper().map(gps, 1, now))
        assertEquals("real_gps", value.source)
        assertEquals(now.minusSeconds(2).toString(), value.observedAt)
        assertEquals(value, DelayScenario.MAJOR.decorate(value))
        listOf(gps.copy(locationAccuracyMeters = null), gps.copy(locationAccuracyMeters = Float.NaN),
            gps.copy(locationAccuracyMeters = 150f), gps.copy(locationObservedAtMillis = null),
            gps.copy(locationObservedAtMillis = now.minusSeconds(121).toEpochMilli()),
            gps.copy(locationObservedAtMillis = now.plusSeconds(10).toEpochMilli()),
            gps.copy(longitude = Double.NaN)).forEach { assertNull(NavigationObservationMapper().map(it, 1, now)) }
    }

    @Test fun currentLocationStartWireDeclaresSourceAndCoordinateSystemAndDecodesNoFormalOrigin() {
        val request = com.roamsync.app.data.remote.NavigationStartRequest(7,"first",
            com.roamsync.app.data.remote.NavigationOriginFix(com.roamsync.app.data.remote.NavigationCoordinate(120.0,30.0),
                observedAt = "2026-11-08T00:00:00Z", accuracyMeters = 8f),"walk")
        val encoded = Json.encodeToString(request)
        assertTrue(encoded.contains("\"coordinate_system\":\"gcj02\""))
        assertTrue(encoded.contains("\"source\":\"real_gps\""))
        val session = Json { ignoreUnknownKeys = true }.decodeFromString<com.roamsync.app.data.remote.NavigationSession>(
            """{"id":"session","trip_id":"trip","trip_execution_id":"execution","from_activity_id":null,"to_activity_id":"first","itinerary_version":7,"travel_mode":"walk","status":"active","planned_departure_at":"2026-11-08T00:00:00Z","planned_arrival_at":"2026-11-08T00:10:00Z","origin":{"longitude":120,"latitude":30},"destination":{"longitude":121,"latitude":31}}""")
        assertNull(session.fromActivityId)
        assertEquals(120.0, session.origin!!.longitude, 0.0)
    }

    @Test fun sequenceBootstrapsAndSwitchesSessionWithoutLeakage() {
        val sequence = ObservationSequence()
        sequence.bind("a", 7, 11); assertEquals(12, sequence.next("a", 7))
        sequence.accepted(12); assertEquals(13, sequence.next("a", 7))
        sequence.bind("b", 1, 3); assertEquals(4, sequence.next("b", 1))
        assertThrows(IllegalStateException::class.java) { sequence.next("a", 7) }

        val recreated = ObservationSequence()
        recreated.bind("b", 1, 4)
        assertEquals(5, recreated.next("b", 1))
    }

    @Test fun delayScenariosOnlyChangeEtaAndDuration() {
        val base = requireNotNull(NavigationObservationMapper().map(state(), 4, Instant.parse("2026-09-20T02:00:00Z")))
        assertEquals(base, DelayScenario.NORMAL.decorate(base))
        listOf(DelayScenario.MINOR to 480, DelayScenario.MAJOR to 1800).forEach { (scenario, seconds) ->
            val changed = scenario.decorate(base)
            assertEquals(base.remainingDurationSeconds + seconds, changed.remainingDurationSeconds)
            assertEquals(Instant.parse(base.eta).plusSeconds(seconds.toLong()).toString(), changed.eta)
            assertEquals(base.copy(remainingDurationSeconds = changed.remainingDurationSeconds, eta = changed.eta), changed)
        }
    }

    @Test fun uploadPolicyThrottlesTelemetryAndLetsTransitionsThrough() {
        val policy = ObservationUploadPolicy()
        val now = Instant.parse("2026-09-20T02:00:00Z")
        val first = requireNotNull(NavigationObservationMapper().map(state(), 1, now))
        assertTrue(policy.shouldUpload(null, first, now))
        val close = first.copy(sequence = 2, observedAt = now.plusSeconds(2).toString(), remainingDistanceMeters = 1150, remainingDurationSeconds = 570)
        assertFalse(policy.shouldUpload(first, close, now.plusSeconds(2)))
        assertTrue(policy.shouldUpload(first, close.copy(remainingDistanceMeters = 1100), now.plusSeconds(2)))
        assertTrue(policy.shouldUpload(first, close.copy(navigationStatus = "arrived"), now.plusSeconds(2)))
        assertTrue(policy.shouldUpload(first, close, now.plusSeconds(6)))
    }

    @Test fun arrivedMapsWithoutAdvancingExecutionDomain() {
        val arrived = requireNotNull(NavigationObservationMapper().map(state(NavigationLifecycle.ARRIVED), 9))
        assertEquals("arrived", arrived.navigationStatus)
        assertEquals("to", binding.toActivityId)
    }

    @Test fun outboxCoalescesTelemetryButPreservesTransition() {
        val mapper = NavigationObservationMapper(); val now = Instant.parse("2026-09-20T02:00:00Z")
        val one = requireNotNull(mapper.map(state(), 1, now)); val two = one.copy(sequence = 2, remainingDistanceMeters = 900)
        val arrived = one.copy(sequence = 3, navigationStatus = "arrived")
        val box = ObservationOutbox()
        box.offer(one, false); box.offer(two, false); assertEquals(1, box.size())
        box.offer(arrived, true); assertEquals(1, box.size())
        // Obsolete unsent telemetry must not follow an arrival backwards in time.
        assertEquals("arrived", box.peek()?.navigationStatus)
        box.acknowledge(requireNotNull(box.peek()).sequence)
        assertNull(box.peek())
    }

    @Test fun outboxKeepsAllTransitionsAndExactInflightAcrossRestart() {
        val one = requireNotNull(NavigationObservationMapper().map(state(), 1))
        val store = MemoryObservationStore()
        val box = ObservationOutbox(store, "server-a/session-a/v7", 10)
        repeat(20) { box.offer(one.copy(remainingDistanceMeters = 1000 - it), true) }
        val inFlight = requireNotNull(box.peek())
        assertEquals(11L, inFlight.sequence); assertEquals(20, box.size())
        val restored = ObservationOutbox(store, "server-a/session-a/v7", 11)
        assertEquals(inFlight, restored.peek())
        assertThrows(IllegalStateException::class.java) { restored.acknowledge(12) }
        assertEquals(20, restored.size())
        repeat(20) {
            val next = requireNotNull(restored.peek())
            assertEquals(1000 - it, next.remainingDistanceMeters)
            restored.acknowledge(next.sequence)
        }
        assertEquals(0, ObservationOutbox(store, "server-a/session-a/v7", 30).size())
        assertEquals(0, ObservationOutbox(store, "server-b/session-a/v7").size())
    }

    @Test fun telemetryCannotOverwriteInflightOrLaterTransition() {
        val one = requireNotNull(NavigationObservationMapper().map(state(), 1))
        val box = ObservationOutbox()
        box.offer(one, false)
        val sent = requireNotNull(box.peek())
        box.offer(one.copy(remainingDistanceMeters = 500), false)
        box.offer(one.copy(navigationStatus = "arrived", remainingDistanceMeters = 0), true)
        assertEquals(sent, box.peek())
        box.acknowledge(sent.sequence)
        assertEquals("arrived", box.peek()?.navigationStatus)
        assertEquals(2L, box.peek()?.sequence)
    }

    @Test fun failedPersistenceNeverAllowsAnUnrecordedCommandToBeSent() {
        val store = object : ObservationStore {
            override fun read(key: String): String? = null
            override fun write(key: String, value: String) { throw java.io.IOException("disk full") }
        }
        val box = ObservationOutbox(store)
        val one = requireNotNull(NavigationObservationMapper().map(state(), 1))
        assertThrows(java.io.IOException::class.java) { box.offer(one, true) }
        assertNull(box.peek())
    }

    @Test fun httpFailureClassificationStops409AndDoesNotRetryInvalidContract() {
        assertEquals(UploadFailureAction.STOP_STALE_SESSION, classifyUploadFailure(409))
        assertEquals(UploadFailureAction.PRESERVE_INVALID_PAYLOAD, classifyUploadFailure(422))
        assertEquals(UploadFailureAction.RETRY_LATEST, classifyUploadFailure(429))
        assertEquals(UploadFailureAction.RETRY_LATEST, classifyUploadFailure(503))
    }

    @Test fun observationResponseUpdatesOnlyServerProjection() {
        val response = NavigationObservationResponse(
            acceptedSequence = 17, replayed = false, sessionStatus = "active",
            currentEta = "2026-09-20T03:00:00Z", remainingDistanceMeters = 700,
            remainingDurationSeconds = 360, riskLevel = "infeasible",
            minimumDownstreamSlackMinutes = -9,
            activeDisruption = RecoveryReference("disruption", "active", "itinerary_infeasible"),
            recoveryPlanning = RecoveryReference("run", "queued"),
        )
        val value = ServerExecutionState(syncDelayed = true).withResponse(response)
        assertEquals(17, value.acceptedSequence)
        assertEquals("2026-09-20T03:00:00Z", value.currentEta)
        assertEquals(700, value.remainingDistanceMeters)
        assertEquals(-9, value.slackMinutes)
        assertEquals("disruption", value.disruptionId)
        assertEquals("queued", value.recoveryStatus)
        assertFalse(value.syncDelayed)
    }

    private fun originalSession(status: String = "active") = com.roamsync.app.data.remote.NavigationSession(
        "session-a","trip","execution",null,"to",7,"walk","2026-09-20T02:00:00Z","2026-09-20T02:10:00Z",
        status = status,routeRevision = 5)
    private fun acknowledgment(sequence: Long) = NavigationObservationResponse(sequence,false,"active","2026-09-20T02:10:00Z",500,300,"normal")

    @Test fun routeChangeRecoveryReplaysLostResponseAndDrainsEveryOriginalTransition() = runBlocking {
        val store = MemoryObservationStore()
        val queue = ObservationOutbox(store,"server-a/session-a",10)
        val first = requireNotNull(NavigationObservationMapper().map(state(),0))
        queue.offer(first,true); queue.offer(first.copy(navigationStatus = "arrived"),true)
        val sent = mutableListOf<com.roamsync.app.data.remote.NavigationObservationRequest>()
        try {
            reconcileNavigationOutbox(store,listOf("server-a/session-a"),{ originalSession() },{
                sent += it; throw java.io.IOException("response lost")
            })
            fail("lost acknowledgment must stay pending")
        } catch (_: java.io.IOException) { }
        assertEquals(2,ObservationOutbox(store,"server-a/session-a").size())
        reconcileNavigationOutbox(store,listOf("server-a/session-a"),{ originalSession() },{
            sent += it; acknowledgment(it.sequence)
        })
        assertEquals(sent[0],sent[1])
        assertEquals(listOf(11L,11L,12L),sent.map { it.sequence })
        assertEquals("arrived",sent.last().navigationStatus)
        assertEquals(0,ObservationOutbox(store,"server-a/session-a").size())
    }

    @Test fun endedSessionRetainsOriginalUnacknowledgedEventsWithoutUploadingToNewRoute() = runBlocking {
        val store = MemoryObservationStore()
        val queue = ObservationOutbox(store,"old",10)
        queue.offer(requireNotNull(NavigationObservationMapper().map(state(),0)),true)
        val original = requireNotNull(queue.peek())
        reconcileNavigationOutbox(store,listOf("old"),{ originalSession("cancelled") },{ error("terminal session must not receive observations") })
        val restored = ObservationOutbox(store,"old")
        assertTrue(restored.isRetained()); assertEquals(1,restored.size()); assertNull(restored.peek())
        assertTrue(requireNotNull(store.read("old")).contains(Json.encodeToString(original)))
    }

    @Test fun missingOrUnverifiableServerReceiptKeepsQueueAndEmptyStartupNeedsNoNetwork() = runBlocking {
        val store = MemoryObservationStore()
        reconcileNavigationOutbox(store,emptyList(),{ error("no session yet") },{ error("no events yet") })
        ObservationOutbox(store,"old").offer(requireNotNull(NavigationObservationMapper().map(state(),0)),true)
        try {
            reconcileNavigationOutbox(store,listOf("old"),{ originalSession() },{ acknowledgment(it.sequence+1) })
            fail("wrong acknowledgment must not clear events")
        } catch (_: IllegalStateException) { }
        assertEquals(1,ObservationOutbox(store,"old").size())
        assertFalse(ObservationOutbox(store,"old").isRetained())
    }

    @Test fun pollingAndGenerationFencesRejectOlderFacts() {
        assertFalse(shouldAcceptExecutionProgress(11, 12))
        assertTrue(shouldAcceptExecutionProgress(12, 12))
        assertTrue(shouldAcceptExecutionProgress(null, 12))
        assertFalse(acceptsRuntimeGeneration(4, 5))
        assertTrue(acceptsRuntimeGeneration(5, 5))
    }
}
