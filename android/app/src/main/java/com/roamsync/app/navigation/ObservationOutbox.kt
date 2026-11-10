package com.roamsync.app.navigation

import com.roamsync.app.data.remote.NavigationObservationRequest
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

interface ObservationStore {
    fun read(key: String): String?
    fun write(key: String, value: String)
}
class MemoryObservationStore : ObservationStore {
    private val values = mutableMapOf<String, String>()
    override fun read(key: String) = values[key]
    override fun write(key: String, value: String) { values[key] = value }
}
@Serializable
private data class OutboxState(
    val nextSequence: Long = 1,
    val inFlight: NavigationObservationRequest? = null,
    val transitions: List<NavigationObservationRequest> = emptyList(),
    val latest: NavigationObservationRequest? = null,
    val retainedReason: String? = null,
)

/** Exact in-flight bytes survive retry/restart. Only acknowledged entries leave
 * the queue. Unsent ordinary telemetry coalesces; critical transitions do not. */
class ObservationOutbox(private val store: ObservationStore = MemoryObservationStore(),
    private val key: String = "memory", lastAcceptedSequence: Long = 0) {
    private var state = store.read(key)?.let { Json.decodeFromString<OutboxState>(it) } ?: OutboxState()
    init { state = state.copy(nextSequence = maxOf(state.nextSequence, lastAcceptedSequence + 1)) }
    private fun commit(next: OutboxState) {
        store.write(key, Json.encodeToString(next))
        state = next
    }
    @Synchronized fun offer(value: NavigationObservationRequest, transition: Boolean) {
        check(state.retainedReason == null) { "旧导航记录已保留，不能向已结束的队列添加定位" }
        val unassigned = value.copy(sequence = 0)
        if (transition) commit(state.copy(transitions = state.transitions + unassigned, latest = null))
        else commit(state.copy(latest = unassigned))
    }
    @Synchronized fun peek(): NavigationObservationRequest? {
        if (state.retainedReason != null) return null
        state.inFlight?.let { return it }
        val first = state.transitions.firstOrNull() ?: state.latest ?: return null
        val assigned = first.copy(sequence = state.nextSequence)
        commit(state.copy(inFlight = assigned, nextSequence = state.nextSequence + 1,
            transitions = if (state.transitions.isNotEmpty()) state.transitions.drop(1) else emptyList(),
            latest = if (state.transitions.isEmpty()) null else state.latest))
        return assigned
    }
    @Synchronized fun acknowledge(sequence: Long) {
        check(state.inFlight?.sequence == sequence) { "服务端确认序号与待同步事件不一致" }
        commit(state.copy(inFlight = null, nextSequence = maxOf(state.nextSequence, sequence + 1)))
    }
    @Synchronized fun size() = state.transitions.size + (if (state.latest == null) 0 else 1) + (if (state.inFlight == null) 0 else 1)
    // An authoritative terminal/superseded session cannot accept these events.
    // Retain every original payload, without claiming an acknowledgment.
    @Synchronized fun retainInactive(reason: String) { require(reason.isNotBlank()); commit(state.copy(retainedReason = reason)) }
    fun isRetained() = state.retainedReason != null
}

/** Explicit recovery before changing routes; SDK producers must already be stopped.
 * A failed read/upload keeps the exact pending command for the next user retry. */
suspend fun reconcileNavigationOutbox(store: ObservationStore, keys: List<String>,
    readSession: suspend (String) -> com.roamsync.app.data.remote.NavigationSession,
    upload: suspend (NavigationObservationRequest) -> com.roamsync.app.data.remote.NavigationObservationResponse) {
    for (key in keys) {
        val queue = ObservationOutbox(store,key)
        val first = queue.peek() ?: continue
        val original = readSession(first.sessionId)
        check(original.id == first.sessionId) { "导航读取结果与原始会话不一致" }
        if (original.status in setOf("completed","cancelled","superseded") ||
            original.itineraryVersion != first.itineraryVersion || original.routeRevision != first.routeRevision) {
            queue.retainInactive("服务端会话 ${original.status}，行程版本 ${original.itineraryVersion}，路线版本 ${original.routeRevision}")
            continue
        }
        while (true) {
            val item = queue.peek() ?: break
            val response = upload(item)
            check(response.acceptedSequence == item.sequence) { "导航确认序号不一致，原始记录已保留" }
            queue.acknowledge(response.acceptedSequence)
        }
    }
}
