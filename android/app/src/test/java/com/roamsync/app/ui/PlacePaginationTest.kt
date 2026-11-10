package com.roamsync.app.ui

import com.roamsync.app.data.*
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

class PlacePaginationTest {
    private fun place(id: String, name: String = id) = buildJsonObject {
        put("ref", buildJsonObject { put("place_id", id) }); put("name", name)
    }
    @Test fun overlappingPagesKeepStableIdsAndRefreshDetails() {
        val result = mergePlacePages(listOf(place("a"), place("b")), listOf(place("b", "fresh"), place("c")))
        assertEquals(listOf("a", "b", "c"), result.map { it.placeId() })
        assertEquals("fresh", result[1].text("name"))
    }
    @Test fun filteredPageDoesNotHideLaterProviderResults() {
        val page = buildJsonObject {
            put("page", 1); put("page_size", 12); put("provider_returned_count", 12)
            put("items", JsonArray(listOf(place("only-matching-place"))))
        }
        assertTrue(hasNextPlacePage(page))
        assertFalse(hasNextPlacePage(JsonObject(page + ("provider_returned_count" to JsonPrimitive(3)))))
    }
    @Test fun knownTotalAndApiPageLimitEndPagination() {
        val page = buildJsonObject { put("page", 2); put("page_size", 12); put("total", 24) }
        assertFalse(hasNextPlacePage(page))
        assertTrue(hasNextPlacePage(JsonObject(page + ("total" to JsonPrimitive(25)))))
        assertFalse(hasNextPlacePage(JsonObject(page + ("page" to JsonPrimitive(100)))))
    }
}
