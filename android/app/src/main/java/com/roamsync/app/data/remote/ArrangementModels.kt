package com.roamsync.app.data.remote

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable data class ArrangementSnapshot(val trip_id: String, val version: Int, val items: List<ArrangementItem>)
@Serializable data class ArrangementItem(val id: String, val kind: String, val label: String,
    val place_id: String? = null, val day_date: String? = null, val start: String? = null,
    val end: String? = null, val activity_id: String? = null,
    val intent_metadata: JsonObject = JsonObject(emptyMap()))
