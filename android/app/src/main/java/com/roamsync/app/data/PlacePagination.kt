package com.roamsync.app.data

import kotlinx.serialization.json.*

fun mergePlacePages(previous: List<JsonObject>, incoming: List<JsonObject>): List<JsonObject> {
    val byId = linkedMapOf<String, JsonObject>()
    (previous + incoming).forEach { place -> place.placeId().takeIf { it.isNotBlank() }?.let { byId[it] = place } }
    return byId.values.toList()
}

fun hasNextPlacePage(response: JsonObject): Boolean {
    val page = response["page"]?.jsonPrimitive?.intOrNull ?: return false
    val size = response["page_size"]?.jsonPrimitive?.intOrNull ?: return false
    if (page >= 100 || size <= 0) return false
    val total = response["total"]?.jsonPrimitive?.intOrNull
    if (total != null) return page * size < total
    val returned = response["provider_returned_count"]?.jsonPrimitive?.intOrNull ?: response.rows("items").size
    return returned >= size
}
