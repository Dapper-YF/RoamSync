package com.roamsync.app.ui

import com.roamsync.app.data.*
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import okhttp3.ResponseBody
import okhttp3.MediaType.Companion.toMediaType
import okio.Buffer

class AssistantAnswerMediaTest {
    private fun photo() = buildJsonObject {
        put("url", "https://upload.wikimedia.org/wikipedia/commons/a/a1/Fixture.jpg")
        put("source_url", "https://commons.wikimedia.org/wiki/File:Fixture.jpg")
        put("usage_basis", "commons_metadata_checked"); put("attribution", "Fixture author")
        put("license_url", "https://creativecommons.org/licenses/by-sa/4.0/"); put("license_name", "CC BY-SA 4.0")
        put("file_id", "123"); put("sha1", "a".repeat(40))
    }
    @Test fun onlyAdmittedCommonsOrReviewedLocalImagesCanLoad() {
        assertTrue(usableAnswerPhoto(photo()))
        listOf("https://example.com/photo.jpg", "http://upload.wikimedia.org/wikipedia/commons/a.jpg",
            "https://upload.wikimedia.org.evil.test/wikipedia/commons/a.jpg", "https://upload.wikimedia.org:8443/wikipedia/commons/a.jpg",
            "https://user:pass@upload.wikimedia.org/wikipedia/commons/a.jpg", "https://upload.wikimedia.org/wikipedia/commons/a.jpg?token=1",
            "https://upload.wikimedia.org/wikipedia/commons/a.jpg#ref", "https://upload.wikimedia.org/other/a.jpg",
            "https://127.0.0.1/photo.jpg").forEach { url -> assertFalse(url, usableAnswerPhoto(JsonObject(photo() + ("url" to JsonPrimitive(url))))) }
        listOf("license_url", "license_name", "attribution", "file_id", "sha1").forEach { assertFalse(it, usableAnswerPhoto(JsonObject(photo() - it))) }
        val local = JsonObject(photo() + mapOf("usage_basis" to JsonPrimitive("reviewed_commons_license"), "url" to JsonPrimitive("/api/v1/media/place-images/fixture.jpg")) - "sha1" - "file_id")
        assertTrue(usableAnswerPhoto(local))
        assertTrue(usableAnswerPhoto(JsonObject(local + ("license_url" to JsonPrimitive("https://creativecommons.org/publicdomain/zero/1.0/deed.en")))))
        assertFalse(usableAnswerPhoto(JsonObject(local + ("url" to JsonPrimitive("/api/v1/media/place-images/../private.jpg")))))
        assertFalse(usableAnswerPhoto(JsonObject(photo() + ("usage_basis" to JsonPrimitive("search_reference")))))
    }
    @Test fun referenceLinksRejectPrivateAndCredentialUrls() {
        assertTrue(safeAnswerLink("https://museum.example.org/opening"))
        listOf("javascript:alert(1)", "http://museum.example.org", "https://localhost/", "https://127.0.0.1/",
            "https://192.168.1.10/", "https://2130706433/", "https://[::1]/", "https://service.local/",
            "https://user:pass@example.org/").forEach { assertFalse(it, safeAnswerLink(it)) }
    }
    @Test fun unknownOrIncorrectContentLengthCannotBypassPhotoSizeLimit() {
        fun body(bytes: Int, declared: Long) = object : ResponseBody() {
            private val data = Buffer().write(ByteArray(bytes))
            override fun contentType() = "image/jpeg".toMediaType()
            override fun contentLength() = declared
            override fun source() = data
        }
        assertEquals(30, boundedPhotoBytes(body(30, -1)).size)
        assertTrue(runCatching { boundedPhotoBytes(body(5_000_001, -1)) }.isFailure)
        assertTrue(runCatching { boundedPhotoBytes(body(5_000_001, 100)) }.isFailure)
        assertTrue(runCatching { boundedPhotoBytes(body(0, -1)) }.isFailure)
    }
    private fun place() = buildJsonObject {
        put("place_id", "00000000-0000-4000-8000-000000000002"); put("name", "测试地点")
        put("coordinate_system", "gcj02"); put("longitude", 120); put("latitude", 30)
    }
    private fun map(place: JsonObject, reason: String = "retrieved_reference", semantics: String = "positions_only") = buildJsonObject {
        put("semantics", semantics); put("cards", buildJsonArray { add(buildJsonObject { put("place", place); put("reason_kind", reason) }) })
    }
    @Test fun pointMapsRequireRealIdentityFiniteCoordinatesAndPositionSemantics() {
        assertEquals(1, answerMapPlaces(map(place())).size)
        assertTrue(answerMapPlaces(map(place(), reason = "assistant_proposal")).isEmpty())
        assertTrue(answerMapPlaces(map(place(), semantics = "verified_route")).isEmpty())
        listOf("place_id" to JsonPrimitive("made-up"), "coordinate_system" to JsonPrimitive("wgs84"),
            "longitude" to JsonPrimitive("NaN"), "latitude" to JsonPrimitive(91), "name" to JsonPrimitive("")).forEach {
            assertTrue(answerMapPlaces(map(JsonObject(place() + it))).isEmpty())
        }
    }
    @Test fun persistedBlocksKeepOrderAndInvalidPresentationFallsBackToCompleteText() {
        val body = "正文一。\n\n正文二。"
        val presentation = buildJsonObject {
            put("version", 1); put("text_sha256", "saved")
            put("text_blocks", buildJsonArray {
                add(buildJsonObject { put("id", "b0"); put("markdown", "正文一。") })
                add(buildJsonObject { put("id", "b1"); put("markdown", "正文二。") })
            })
        }
        val message = buildJsonObject { put("assistant", body); put("presentation", presentation) }
        assertEquals(listOf("正文一。", "正文二。"), answerBlocks(message).map { it.text("markdown") })
        val bad = JsonObject(presentation + ("version" to JsonPrimitive(2)))
        assertEquals(body, answerBlocks(JsonObject(message + ("presentation" to bad))).single().text("markdown"))
        assertEquals(body, answerBlocks(JsonObject(message - "presentation")).single().text("markdown"))
        val duplicate = JsonObject(presentation + ("text_blocks" to JsonArray(listOf(presentation.rows("text_blocks")[0], presentation.rows("text_blocks")[0]))))
        assertEquals(body, answerBlocks(JsonObject(message + ("presentation" to duplicate))).single().text("markdown"))
    }
}
