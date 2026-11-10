package com.roamsync.app.ui

import com.roamsync.app.data.candidateBinding
import com.roamsync.app.data.candidateActionBody
import com.roamsync.app.data.candidateSaveIssue
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

class CandidateBindingTest {
    private fun candidate() = buildJsonObject {
        put("draft_id", "draft"); put("draft_version", 3)
        put("prepared_id", "prepared"); put("prepared_hash", "hash")
        put("presentation_hash", "visible"); put("trip_id", JsonNull)
        put("evidence_expires_at", "2099-01-01T00:00:00Z")
        put("summary", "This is display content, not authority")
    }

    @Test fun bindsOnlyExactVersionAndHashes() {
        val result = candidateBinding(candidate())!!
        assertEquals(5, result.size)
        assertEquals(3, result.getValue("draft_version").jsonPrimitive.int)
        assertFalse(result.containsKey("summary"))
    }

    @Test fun absentIncompleteAndSavedCandidatesDoNotAuthorizeEdits() {
        assertNull(candidateBinding(null))
        assertNull(candidateBinding(JsonObject(candidate() - "prepared_hash")))
        assertNull(candidateBinding(JsonObject(candidate() + ("trip_id" to JsonPrimitive("saved")))))
    }
    @Test fun confirmationAndRefreshUseSeparateExistingContracts() {
        val ready = JsonObject(candidate() + ("stage" to JsonPrimitive("ready")))
        val confirm = candidateActionBody(ready, "stable-id", true)
        assertTrue(confirm.getValue("accept").jsonPrimitive.boolean)
        assertEquals(2, confirm.getValue("protocol_version").jsonPrimitive.int)
        val refresh = candidateActionBody(ready, "refresh-id", null)
        assertFalse(refresh.containsKey("accept"))
        assertFalse(refresh.containsKey("protocol_version"))
        assertTrue(runCatching { candidateActionBody(candidate(), "id", true) }.isFailure)
    }
    @Test fun expiredBlockedAndUnverifiableCandidatesCannotBeConfirmedButCanRefresh() {
        val ready = JsonObject(candidate() + ("stage" to JsonPrimitive("ready")))
        val now = java.time.Instant.now()
        assertNull(candidateSaveIssue(ready, now))
        val bad = listOf(JsonObject(ready + ("evidence_expires_at" to JsonPrimitive(now.toString()))),
            JsonObject(ready - "evidence_expires_at"),
            JsonObject(ready + ("blockers" to JsonArray(listOf(JsonPrimitive("时间冲突"))))))
        bad.forEach { value ->
            assertNotNull(candidateSaveIssue(value, now))
            assertTrue(runCatching { candidateActionBody(value, "confirm", true) }.isFailure)
            assertFalse(candidateActionBody(value, "refresh", null).containsKey("accept"))
        }
    }
    @Test fun timelineKeepsOptionalUnscheduledAndPreservesOriginalStops() {
        val value = Json.parseToJsonElement("""{"stops":[
            {"ref":"next","name":"第二天","day_date":"2026-12-02","start_time":"09:00"},
            {"ref":"first","name":"第一站","day_date":"2026-12-01","start_time":"10:00","duration_minutes":60}],
            "windows":[{"ref":"backup","kind":"optional","label":"备选公园","day_date":"2026-12-01","start_time":null},
            {"ref":"lunch","kind":"meal","label":"午餐","day_date":"2026-12-01","start_time":"12:00"}]}""").jsonObject
        val rows = candidateTimeline(value)
        assertEquals(listOf("first","lunch","backup","next"), rows.map { it.getValue("ref").jsonPrimitive.content })
        assertEquals("optional", rows[2].getValue("kind").jsonPrimitive.content)
        assertEquals(JsonNull, rows[2]["start_time"])
        assertEquals(60, rows[0].getValue("duration_minutes").jsonPrimitive.int)
        assertFalse(value.getValue("stops").jsonArray[0].jsonObject.containsKey("kind"))
    }
}
