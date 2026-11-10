package com.roamsync.app.ui

import com.roamsync.app.data.PendingTripUpdate
import com.roamsync.app.data.remote.*
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime

fun checkedTripUpdates(data: TripUpdatesData): TripUpdatesData {
    require(data.policy in setOf("suggest", "low_risk_auto") && data.policy_version > 0)
    Instant.parse(data.next_check_at)
    data.last_checked_at?.let(Instant::parse); data.authorized_at?.let(Instant::parse)
    require(data.items.map { it.id }.distinct().size == data.items.size)
    data.pending_lookup?.let { lookup ->
        require(lookup.id.isNotBlank() && lookup.status in setOf("found", "not_found"))
        require((lookup.status == "found") == data.items.any { it.id == lookup.id })
    }
    data.items.forEach { item ->
        require(item.id.isNotBlank() && item.base_trip_version > 0 && item.kind in setOf("weather", "preferences"))
        Instant.parse(item.created_at); item.evidence_expires_at?.let(Instant::parse)
        require(item.presentation_hash == null || item.presentation_hash.matches(Regex("[a-f0-9]{64}")))
        item.affected.forEach { LocalDate.parse(it.date); LocalTime.parse(it.scheduled_time) }
        item.review?.changes?.forEach { change -> listOfNotNull(change.before, change.after).forEach {
            LocalDate.parse(it.date); LocalTime.parse(it.time)
            require(it.name.isNotBlank() && it.place_id.isNotBlank() && it.duration_minutes > 0 && (it.estimated_cost_fen == null || it.estimated_cost_fen >= 0))
        } }
    }
    return data
}
fun updateEvidenceExpired(item: TripUpdate, now: Instant = Instant.now()): Boolean =
    item.evidence_expires_at?.let { runCatching { !Instant.parse(it).isAfter(now) }.getOrDefault(true) } ?: false

fun updateActionAllowed(item: TripUpdate, action: String, version: Int, reviewedHash: String? = null): Boolean {
    val done = item.status in setOf("accepted", "dismissed", "undone", "unchanged")
    val current = item.base_trip_version == version && !updateEvidenceExpired(item)
    return when (action) {
        "preview" -> !done && current && item.status != "planning" && item.review == null
        "accept" -> current && item.status == "ready" && item.review?.complete == true && item.review.changes.isNotEmpty() &&
            item.presentation_hash != null && item.presentation_hash == reviewedHash
        "dismiss" -> !done
        "undo" -> item.status == "accepted" && item.accepted_trip_version == version
        else -> false
    }
}

enum class UpdateRecovery { APPLIED, RETRY_ALLOWED, CHANGED, MISSING, UNAVAILABLE }
fun updateRecovery(command: PendingTripUpdate, data: TripUpdatesData, version: Int): UpdateRecovery {
    if (command.action == "policy") {
        if (data.policy == command.policy && data.policy_version > requireNotNull(command.policyVersion)) return UpdateRecovery.APPLIED
        return if (version == command.tripVersion && data.policy_version == command.policyVersion) UpdateRecovery.RETRY_ALLOWED else UpdateRecovery.CHANGED
    }
    val item = data.items.find { it.id == command.updateId } ?: return if (
        data.pending_lookup?.id == command.updateId && data.pending_lookup?.status == "not_found"
    ) UpdateRecovery.UNAVAILABLE else UpdateRecovery.MISSING
    val applied = when (command.action) {
        "accept" -> item.status in setOf("accepted", "undone")
        "undo" -> item.status == "undone"
        "dismiss" -> item.status == "dismissed"
        "preview" -> item.review != null || item.run_status != null || item.status == "planning"
        else -> false
    }
    if (applied) return UpdateRecovery.APPLIED
    return if (version == command.tripVersion && updateActionAllowed(item, command.action, version, command.presentationHash)) UpdateRecovery.RETRY_ALLOWED else UpdateRecovery.CHANGED
}
