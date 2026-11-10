package com.roamsync.app.navigation

import com.roamsync.app.data.remote.NavigationCoordinate
import com.roamsync.app.data.remote.NavigationObservationRequest
import java.time.Instant

/** Converts RoamSync runtime facts, never AMap DTOs, to the backend contract. */
class NavigationObservationMapper {
    fun map(state: NavigationRuntimeState, sequence: Long, now: Instant = Instant.now()): NavigationObservationRequest? {
        val binding = state.binding ?: return null
        val status = when (state.lifecycle) {
            NavigationLifecycle.NAVIGATING -> "navigating"
            NavigationLifecycle.REROUTING -> "rerouting"
            NavigationLifecycle.ARRIVED -> "arrived"
            else -> return null
        }
        val longitude = state.longitude ?: return null
        val latitude = state.latitude ?: return null
        if (!longitude.isFinite() || longitude !in -180.0..180.0 || !latitude.isFinite() || latitude !in -90.0..90.0) return null
        if (state.observationSource !in setOf("real_gps", "simulation")) return null
        val observed = if (state.observationSource == "real_gps") {
            val captured = state.locationObservedAtMillis ?: return null
            if (now.toEpochMilli()-captured !in -5_000L..120_000L) return null
            val accuracy = state.locationAccuracyMeters ?: return null
            if (!accuracy.isFinite() || accuracy !in 0.1f..100f) return null
            Instant.ofEpochMilli(captured)
        } else now
        val seconds = state.remainingDurationSeconds ?: return null
        val distance = state.remainingDistanceMeters ?: return null
        return NavigationObservationRequest(
            sessionId = binding.sessionId, itineraryVersion = binding.itineraryVersion,
            sequence = sequence, observedAt = observed.toString(),
            position = NavigationCoordinate(longitude, latitude), coordinateSystem = binding.coordinateSystem,
            locationAccuracyMeters = (state.locationAccuracyMeters ?: 50f).coerceAtLeast(0f),
            remainingDistanceMeters = distance.coerceAtLeast(0), remainingDurationSeconds = seconds.coerceAtLeast(0),
            eta = Instant.ofEpochMilli(state.etaEpochMillis ?: now.plusSeconds(seconds.toLong()).toEpochMilli()).toString(),
            routeRevision = binding.routeRevision.toInt(), navigationStatus = status,
            source = state.observationSource,
        )
    }
}

class ObservationSequence {
    private var sessionKey: Pair<String, Int>? = null
    private var nextValue: Long = 1
    fun bind(sessionId: String, itineraryVersion: Int, lastAccepted: Long) {
        sessionKey = sessionId to itineraryVersion
        nextValue = lastAccepted + 1
    }
    fun next(sessionId: String, itineraryVersion: Int): Long {
        check(sessionKey == sessionId to itineraryVersion) { "observation sequence belongs to another session" }
        return nextValue
    }
    fun accepted(value: Long) { if (value >= nextValue) nextValue = value + 1 }
}
