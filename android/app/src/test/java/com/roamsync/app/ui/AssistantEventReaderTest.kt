package com.roamsync.app.ui

import com.roamsync.app.data.readAssistantEvents
import com.roamsync.app.data.text
import java.io.StringReader
import org.junit.Assert.*
import org.junit.Test

class AssistantEventReaderTest {
    private val done = """data: {"type":"done","session_id":"s","message_id":"m","session":{"id":"s","messages":[{"id":"m"}]}}

"""
    @Test fun incrementAndHeartbeatAreFollowedByAuthoritativeResult() {
        val wire = ": keep-alive\n\n" + """data: {"type":"answer_delta","session_id":"s","message_id":"m","delta":"你好"}

""" + done
        val events = mutableListOf<String>()
        val result = readAssistantEvents(StringReader(wire).buffered(), "s", "m") { events.add(it.text("type")) }
        assertEquals(listOf("answer_delta", "done"), events)
        assertEquals("s", result.text("id"))
    }
    @Test fun eofAndMismatchedIdentityAreNotSuccessfulCompletion() {
        for (wire in listOf(": keep-alive\n\n", done.replace("\"s\"", "\"other\""))) {
            assertTrue(runCatching { readAssistantEvents(StringReader(wire).buffered(), "s", "m") {} }.isFailure)
        }
    }
    @Test fun multilineDataWorksWithCrLfFraming() {
        val wire = done.replace("\"session\":", "\n data: \"session\":").replace("\n data:", "\ndata:").replace("\n", "\r\n")
        assertEquals("s", readAssistantEvents(StringReader(wire).buffered(), "s", "m") {}.text("id"))
    }
}
