package com.roamsync.app.navigation

import android.view.View
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.Job
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import javax.inject.Inject
import javax.inject.Singleton
import com.roamsync.app.data.remote.NavigationObservationResponse

data class ServerExecutionState(
    val acceptedSequence: Long = 0,
    val currentEta: String? = null,
    val remainingDistanceMeters: Int? = null,
    val remainingDurationSeconds: Int? = null,
    val riskLevel: String = "unknown",
    val slackMinutes: Int? = null,
    val disruptionId: String? = null,
    val recoveryStatus: String? = null,
    val syncDelayed: Boolean = false,
    val backendSessionOutdated: Boolean = false,
    val retainedInactiveCount: Int = 0,
)

enum class UploadFailureAction { RETRY_LATEST, STOP_STALE_SESSION, PRESERVE_INVALID_PAYLOAD }

fun classifyUploadFailure(statusCode: Int): UploadFailureAction = when {
    statusCode == 409 -> UploadFailureAction.STOP_STALE_SESSION
    statusCode in 400..499 && statusCode !in setOf(408, 429) -> UploadFailureAction.PRESERVE_INVALID_PAYLOAD
    else -> UploadFailureAction.RETRY_LATEST
}

fun ServerExecutionState.withResponse(response: NavigationObservationResponse) = copy(
    acceptedSequence = response.acceptedSequence,
    currentEta = response.currentEta,
    remainingDistanceMeters = response.remainingDistanceMeters,
    remainingDurationSeconds = response.remainingDurationSeconds,
    riskLevel = response.riskLevel,
    slackMinutes = response.minimumDownstreamSlackMinutes,
    disruptionId = response.activeDisruption?.id,
    recoveryStatus = response.recoveryPlanning?.status,
    syncDelayed = false,
    backendSessionOutdated = false,
)

fun acceptsRuntimeGeneration(callbackGeneration: Long, currentGeneration: Long): Boolean =
    callbackGeneration == currentGeneration

@Singleton class NavigationRuntime @Inject constructor(private val source: NavigationSource, private val privacy: AmapPrivacyGate, private val observations: NavigationObservationRepository,
    private val observationStore: PreferenceObservationStore) {
    private val mutable = MutableStateFlow(NavigationRuntimeState())
    val state: StateFlow<NavigationRuntimeState> = mutable.asStateFlow()
    private val serverMutable = MutableStateFlow(ServerExecutionState())
    val serverState: StateFlow<ServerExecutionState> = serverMutable.asStateFlow()
    private var input: NavigationRouteInput? = null
    private var generation = 0L
    private var lastQueued: com.roamsync.app.data.remote.NavigationObservationRequest? = null
    private var outbox: ObservationOutbox? = null
    private var uploadJob: Job? = null
    private var boundEndpoint: String? = null
    private var uploadBlocked = false
    private var scenario = DelayScenario.NORMAL
    private val mapper = NavigationObservationMapper()
    private val policy = ObservationUploadPolicy()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    init { scope.launch { source.state.collect { if (acceptsRuntimeGeneration(it.generation, generation)) { mutable.value = it; enqueueObservation(it) } } } }
    suspend fun bind(route: NavigationRouteInput, lastAcceptedSequence: Long = 0, routeRevision: Long = 0) {
        generation++; uploadJob?.cancelAndJoin(); uploadBlocked = false
        input = route; lastQueued = null; boundEndpoint = observationStore.endpointScope()
        val key = "$boundEndpoint|${route.binding.sessionId}|${route.binding.itineraryVersion}|$routeRevision"
        outbox = ObservationOutbox(observationStore, key, lastAcceptedSequence)
        serverMutable.value = ServerExecutionState(acceptedSequence = lastAcceptedSequence, syncDelayed = requireNotNull(outbox).size() > 0,
            retainedInactiveCount = observationStore.retainedCount(requireNotNull(boundEndpoint)))
        mutable.value = NavigationRuntimeState(route.binding, if (privacy.accepted) NavigationLifecycle.CALCULATING else NavigationLifecycle.PRIVACY_REQUIRED, generation, routeRevision = routeRevision)
        startDrain()
        if (privacy.accepted) source.calculate(route, generation)
    }
    suspend fun acceptPrivacyAndCalculate() { privacy.accept(); input?.let { source.calculate(it, generation) } }
    suspend fun startSimulation() { source.startSimulation(generation) }
    suspend fun startGps() { source.startGps(generation) }
    suspend fun prepareRouteChange() {
        source.stop(generation)
        uploadJob?.cancelAndJoin()
        val endpoint = observationStore.endpointScope()
        // Enumerating this endpoint's persisted queues also recovers a terminal
        // session after process death, when execution-progress no longer lists it.
        outbox = null; input = null
        reconcileNavigationOutbox(observationStore,observationStore.pendingKeys(endpoint),
            readSession = { id ->
                val original = observations.session(id,endpoint)
                check(endpoint == observationStore.endpointScope()) { "服务地址已变化，旧导航记录已保留" }
                original
            }, upload = { item -> observations.upload(item,endpoint) })
        check(endpoint == observationStore.endpointScope()) { "服务地址已变化，请重新核对导航" }
        uploadBlocked = false
        serverMutable.value = serverMutable.value.copy(syncDelayed = false,
            retainedInactiveCount = observationStore.retainedCount(endpoint))
    }
    fun stopInBackground(expectedGeneration: Long) { scope.launch {
        if (generation == expectedGeneration) {
            // Stop SDK location collection, but keep draining already persisted
            // arrival/transition facts after the foreground service goes away.
            source.stop(generation)
        }
    } }
    suspend fun stop() { generation++; uploadJob?.cancelAndJoin(); mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.STOPPING, generation = generation); source.stop(generation) }
    suspend fun clearAccountState() {
        generation++
        boundEndpoint = null
        input = null
        lastQueued = null
        outbox = null
        uploadBlocked = true
        uploadJob?.cancelAndJoin()
        source.stop(generation)
        mutable.value = NavigationRuntimeState(generation = generation)
        serverMutable.value = ServerExecutionState()
    }
    fun setDelayScenario(value: DelayScenario) { scenario = value; mutable.value.let { enqueueObservation(it, force = true) } }
    fun delayScenario(): DelayScenario = scenario
    private fun enqueueObservation(local: NavigationRuntimeState, force: Boolean = false) {
        if (local.generation != generation || serverMutable.value.backendSessionOutdated || boundEndpoint != observationStore.endpointScope()) return
        val raw = mapper.map(local, 0) ?: return
        val current = scenario.decorate(raw)
        if (!force && !policy.shouldUpload(lastQueued, current, java.time.Instant.now())) return
        val transition = force || lastQueued?.navigationStatus != current.navigationStatus
        try {
            outbox?.offer(current, transition) ?: return
            lastQueued = current
            startDrain()
        } catch (e: Exception) {
            serverMutable.value = serverMutable.value.copy(syncDelayed = true)
            mutable.value = mutable.value.copy(error = e.message ?: "导航事件未能保存，请重试同步")
        }
    }
    private fun startDrain() {
        if (uploadBlocked || uploadJob?.isActive == true || boundEndpoint != observationStore.endpointScope()) return
        val pending = outbox ?: return
        val token = generation
        uploadJob = scope.launch { drain(pending, token) }
    }
    private suspend fun drain(pending: ObservationOutbox, token: Long) {
        var retries = 0
        while (currentCoroutineContext().isActive && token == generation && boundEndpoint == observationStore.endpointScope()) {
            try {
                val item = pending.peek() ?: break
                val response = observations.upload(item, requireNotNull(boundEndpoint))
                if (response.acceptedSequence != item.sequence) {
                    if (token == generation) {
                        uploadBlocked = true
                        serverMutable.value = serverMutable.value.copy(backendSessionOutdated = true, syncDelayed = true)
                    }
                    break
                }
                pending.acknowledge(response.acceptedSequence)
                if (token != generation || boundEndpoint != observationStore.endpointScope()) return
                serverMutable.value = serverMutable.value.withResponse(response)
                retries = 0
            } catch (e: CancellationException) { throw e
            } catch (e: retrofit2.HttpException) {
                if (token != generation) return
                when (classifyUploadFailure(e.code())) {
                    UploadFailureAction.STOP_STALE_SESSION -> {
                        uploadBlocked = true
                        serverMutable.value = serverMutable.value.copy(backendSessionOutdated = true, syncDelayed = true)
                        break
                    }
                    UploadFailureAction.PRESERVE_INVALID_PAYLOAD -> {
                        uploadBlocked = true
                        serverMutable.value = serverMutable.value.copy(syncDelayed = true)
                        mutable.value = mutable.value.copy(error = "导航事件尚未同步（HTTP ${e.code()}），请检查连接并重新读取导航。")
                        break
                    }
                    UploadFailureAction.RETRY_LATEST -> Unit
                }
                serverMutable.value = serverMutable.value.copy(syncDelayed = true)
                delay(minOf(30_000L, 1000L shl minOf(retries++, 5)))
            } catch (_: Exception) {
                if (token != generation) return
                serverMutable.value = serverMutable.value.copy(syncDelayed = true)
                delay(minOf(30_000L, 1000L shl minOf(retries++, 5)))
            }
        }
    }
    fun createNavigationView(): View? = source.createNavigationView()
    fun releaseNavigationView(expectedGeneration: Long? = null) {
        if (expectedGeneration == null || expectedGeneration == generation) source.releaseNavigationView()
    }
}
