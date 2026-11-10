package com.roamsync.app.data

import java.io.BufferedReader
import kotlinx.serialization.json.*

/** SSE framing is independent of socket packet boundaries. */
fun readAssistantEvents(reader: BufferedReader, sessionId: String, messageId: String,
    onEvent: (JsonObject) -> Unit): JsonObject {
    val json = Json { ignoreUnknownKeys = true }
    val data = StringBuilder()
    while (true) {
        val line = reader.readLine() ?: error("连接已结束，请重新读取会话以确认操作结果")
        require(line.length <= 2_000_000 && data.length + line.length <= 2_000_000) { "回答事件过大，请重新读取会话" }
        if (line.isEmpty()) {
            if (data.isEmpty()) continue
            val event = json.parseToJsonElement(data.toString()).jsonObject
            data.clear()
            require(event.text("session_id") == sessionId && event.text("message_id") == messageId) { "回答关联不匹配，请重新读取会话" }
            val type = event.text("type")
            if (type == "error") error(event.text("message").ifBlank { "本轮未完成，请重新读取会话" })
            if (type in setOf("session_update", "done")) {
                val session = event.obj("session")
                require(session.text("id") == sessionId) { "会话结果不匹配" }
                require(session.rows("messages").any { it.text("id") == messageId }) { "会话缺少本轮结果" }
            }
            onEvent(event)
            if (type == "done") return event.obj("session")
        } else if (line.startsWith("data:")) {
            if (data.isNotEmpty()) data.append('\n')
            data.append(line.removePrefix("data:").removePrefix(" "))
        }
    }
}
