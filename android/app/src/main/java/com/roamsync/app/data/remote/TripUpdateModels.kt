package com.roamsync.app.data.remote

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable data class TripUpdatesData(
    val policy: String, val policy_version: Int, val check_status: String, val check_message: String,
    val items: List<TripUpdate>, val authorized_at: String? = null,
    val last_checked_at: String? = null, val next_check_at: String,
    val pending_lookup: PendingUpdateLookup? = null,
    val opening_coverage: List<OpeningCoverage> = emptyList(),
)
@Serializable data class OpeningCoverage(val venue: String, val dates: String, val message: String)
@Serializable data class PendingUpdateLookup(val id: String, val status: String)
@Serializable data class TripUpdate(
    val id: String, val kind: String, val status: String, val reason: String,
    val base_trip_version: Int, val affected: List<UpdateAffected>, val auto_blockers: List<String>,
    val created_at: String, val authorization: JsonObject,
    val evidence_expires_at: String? = null, val accepted_trip_version: Int? = null,
    val presentation_hash: String? = null, val review: UpdateReview? = null,
    val run_status: String? = null, val preference_changes: JsonObject? = null,
)
@Serializable data class UpdateAffected(val id: String, val name: String, val date: String, val scheduled_time: String)
@Serializable data class UpdateReview(val complete: Boolean, val changes: List<UpdateChange>, val warnings: List<JsonObject>)
@Serializable data class UpdateChange(val kind: String, val before: UpdateStop? = null, val after: UpdateStop? = null)
@Serializable data class UpdateStop(val activity_id: String? = null, val place_id: String, val name: String,
    val date: String, val time: String, val duration_minutes: Int, val estimated_cost_fen: Long? = null, val locked: Boolean)
@Serializable data class UpdateDecisionRequest(val expected_trip_version: Int, val presentation_hash: String? = null)
@Serializable data class UpdatePolicyRequest(val policy: String, val expected_trip_version: Int,
    val expected_policy_version: Int, val confirm_scope: Boolean)
@Serializable data class UpdateCheckRequest(val refresh_expired: Boolean = false)
