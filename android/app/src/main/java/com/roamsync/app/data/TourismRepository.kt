package com.roamsync.app.data

import android.content.Context
import com.roamsync.app.BuildConfig
import com.roamsync.app.data.remote.TravelPreferences
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.json.*
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

fun JsonObject.text(key: String): String = (get(key) as? JsonPrimitive)?.contentOrNull.orEmpty()
fun JsonObject.obj(key: String): JsonObject = get(key) as? JsonObject ?: buildJsonObject { }
fun JsonObject.rows(key: String): List<JsonObject> = (get(key) as? JsonArray)?.mapNotNull { it as? JsonObject }.orEmpty()
fun JsonObject.placeId() = obj("ref").text("place_id")

/** HTTP is permitted only over loopback/USB. Never stores a server access credential. */
fun normalizedTourismUrl(value: String, accountMode: Boolean = false): String {
    val url = value.trim().toHttpUrl()
    require(url.username.isEmpty() && url.password.isEmpty() && url.query == null && url.fragment == null) { "地址不能包含凭据或查询参数" }
    if (accountMode) {
        require(url.isHttps && url.encodedPath in setOf("/roamsync", "/roamsync/")) { "账号服务需要 HTTPS 和 /roamsync/ 路径" }
        return url.newBuilder().encodedPath("/roamsync/").build().toString()
    }
    require(url.encodedPath == "/") { "请输入服务根地址，例如 http://127.0.0.1:3000/" }
    require(url.isHttps || url.host in setOf("127.0.0.1", "localhost", "::1")) { "非本机调试服务必须使用 HTTPS" }
    return url.toString()
}

@Singleton class TourismEndpoint @Inject constructor(@ApplicationContext context: Context) {
    @Volatile var accessToken: String? = null
    val accountMode = BuildConfig.ACCOUNT_MODE
    private val prefs = context.getSharedPreferences("tourism_connection", Context.MODE_PRIVATE)
    private val accountToken = DeviceTokenStore(context)
    private val accountJournals by lazy {
        listOf("expense_journal", "trip_update_journal", "navigation_outbox")
            .map { context.getSharedPreferences(it, Context.MODE_PRIVATE) }
    }
    private val mutableAccount = MutableStateFlow(DeviceAccountState(restoring = accountMode))
    val account = mutableAccount.asStateFlow()
    private var tokenLoaded = false
    fun url() = if (accountMode) BuildConfig.API_BASE_URL else prefs.getString("base_url", null) ?: BuildConfig.API_BASE_URL
    fun scope() = if (accountMode) "${url()}|${account.value.account?.id ?: "guest"}" else url()
    @Synchronized internal fun requestIdentity() = ServiceRequestIdentity(url(), scope(), accessToken)

    @Synchronized fun loadAccountToken() {
        if (!accountMode || tokenLoaded) return
        tokenLoaded = true
        accessToken = accountToken.read(url())
    }

    @Synchronized fun applyAccountStatus(status: DeviceAccountState, expectedToken: String?) {
        if (accessToken != expectedToken) return
        if (status.account == null && accessToken != null) {
            accountToken.clear(url())
            accessToken = null
        }
        mutableAccount.value = status
    }

    @Synchronized fun saveAccount(token: String, status: DeviceAccountState) {
        check(accountMode && status.account != null && token.isNotBlank())
        accountToken.write(url(), token)
        tokenLoaded = true
        accessToken = token
        mutableAccount.value = status
    }

    @Synchronized fun expireAccount(token: String) {
        if (accountMode && accessToken == token) {
            applyAccountStatus(mutableAccount.value.copy(account = null, restoring = false, expired = true), token)
        }
    }

    @Synchronized fun discardAccount(expired: Boolean = false) {
        if (!accountMode) return
        accountToken.clear(url())
        tokenLoaded = true
        accessToken = null
        mutableAccount.value = mutableAccount.value.copy(account = null, restoring = false, expired = expired)
    }

    fun save(value: String) {
        check(!accountMode) { "当前安装包使用固定账号服务地址" }
        val normalized = normalizedTourismUrl(value)
        val changedServer = normalized != runCatching { normalizedTourismUrl(url()) }.getOrNull()
        accessToken = null
        val edit = prefs.edit().putString("base_url", normalized)
        // Re-pairing the same service must not discard the user's conversation.
        // The service still checks session ownership when it is read again.
        if (changedServer) edit.remove("assistant_id").remove("assistant_topic_id")
        edit.apply()
    }
    private fun privateKey(key: String) = if (accountMode) "${scope()}|$key" else key
    fun sessionId(): String? = prefs.getString(privateKey("assistant_id"), null)
    fun saveSession(value: String) { prefs.edit().putString(privateKey("assistant_id"), value).apply() }
    fun clearAssistantHistory() {
        prefs.edit().remove(privateKey("assistant_id")).remove(privateKey("assistant_topic_id")).apply()
    }
    fun clearAccountLocalData() {
        clearAssistantHistory()
        val prefix = "${scope()}|"
        for (journal in accountJournals) {
            val edit = journal.edit()
            journal.all.keys.filter { it.startsWith(prefix) || it.startsWith("unavailable:$prefix") }
                .forEach { edit.remove(it) }
            check(edit.commit()) { "服务端资料已清空，本机记录清理失败" }
        }
    }
    fun topicId(): String = prefs.getString(privateKey("assistant_topic_id"), null) ?: run {
        val created = "android-" + java.util.UUID.randomUUID().toString()
        prefs.edit().putString(privateKey("assistant_topic_id"), created).apply()
        created
    }
}

internal data class ServiceRequestIdentity(val url: String, val scope: String, val token: String?)

@Singleton class TourismRepository @Inject constructor(private val client: OkHttpClient, private val endpoint: TourismEndpoint) {
    private val json = Json { ignoreUnknownKeys = true }
    suspend fun answerImageBytes(photo: JsonObject): ByteArray {
        require(usableAnswerPhoto(photo)) { "照片来源或许可不完整" }
        val scope = endpoint.scope()
        val bytes = if (photo.text("usage_basis") == "reviewed_commons_license") reviewedImageBytes(photo.text("url"))
            else AnswerPhotoLoader.load(photo.text("url"))
        require(endpoint.scope() == scope) { "账号或服务已变化，请重新读取回答" }
        return bytes
    }
    suspend fun reviewedImageBytes(relativeUrl: String): ByteArray = withContext(Dispatchers.IO) {
        require(Regex("^/api/v1/media/place-images/[a-z0-9-]+\\.jpg$").matches(relativeUrl)) {
            "图片路径未经审核"
        }
        val scope = endpoint.scope()
        val request = Request.Builder().url(endpoint.url().trimEnd('/') + relativeUrl)
            .header("X-RoamSync-Expected-Endpoint", scope).build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful && response.header("Content-Type")?.startsWith("image/jpeg") == true) {
                "审核图片暂不可用"
            }
            val bytes = boundedPhotoBytes(response.body ?: error("审核图片为空"))
            require(endpoint.scope() == scope) { "账号或服务已变化，请重新读取地点" }
            bytes
        }
    }
    suspend fun request(path: String, method: String = "GET", body: JsonObject? = null): JsonElement = withContext(Dispatchers.IO) {
        val identity = endpoint.requestIdentity()
        val request = Request.Builder().url(identity.url.trimEnd('/') + "/api/v1/" + path)
            .header("X-RoamSync-Expected-Endpoint", identity.scope)
            .method(method, if (method in listOf("POST", "PUT")) (body?.toString() ?: "{}").toRequestBody("application/json".toMediaType()) else null).build()
        client.newCall(request).execute().use { response ->
            val raw = response.body?.string().orEmpty()
            val parsed = runCatching { json.parseToJsonElement(raw) }.getOrNull()
            if (!response.isSuccessful) {
                if (response.code == 401 && !endpoint.accountMode) { endpoint.accessToken = null; error("连接授权已过期，请到连接设置重新配对") }
                val detail = (parsed as? JsonObject)?.get("detail")
                val message = (detail as? JsonPrimitive)?.contentOrNull ?: (detail as? JsonObject)?.text("message")
                throw DeviceApiError(response.code, (detail as? JsonObject)?.text("code").orEmpty(),
                    (detail as? JsonObject)?.text("field")?.ifBlank { null },
                    message?.takeIf { it.isNotBlank() } ?: "服务暂不可用（${response.code}），请稍后重试")
            }
            require(endpoint.scope() == identity.scope) { "账号或服务已变化，请重新核对结果" }
            parsed ?: JsonNull
        }
    }

    private fun JsonObject.accountStatus(expired: Boolean = false): DeviceAccountState {
        val user = obj("user")
        val account = user.text("id").takeIf(String::isNotBlank)?.let { id ->
            DeviceAccount(id, user.text("kind"), user.text("identifier"), user["test_account"]?.jsonPrimitive?.booleanOrNull == true)
        }
        return DeviceAccountState(account = account, expired = expired || this["expired"]?.jsonPrimitive?.booleanOrNull == true,
            registrationEnabled = this["registration_enabled"]?.jsonPrimitive?.booleanOrNull == true,
            recoveryEnabled = this["recovery_enabled"]?.jsonPrimitive?.booleanOrNull == true,
            clearDataEnabled = this["clear_data_enabled"]?.jsonPrimitive?.booleanOrNull == true)
    }

    suspend fun refreshAccount() = withContext(Dispatchers.IO) {
        endpoint.loadAccountToken()
        val current = endpoint.requestIdentity()
        try {
            val status = request("auth/me").jsonObject.accountStatus()
            endpoint.applyAccountStatus(status.copy(expired = status.account == null &&
                (status.expired || current.token != null || endpoint.account.value.expired)), current.token)
        } catch (e: DeviceApiError) {
            if (e.status == 401 && current.token != null) endpoint.expireAccount(current.token) else throw e
        }
    }

    suspend fun requestAccountChallenge(kind: String, identifier: String): String =
        request("auth/challenges", "POST", buildJsonObject {
            put("kind", kind); put("identifier", identifier)
        }).jsonObject.text("challenge_id").also { check(it.isNotBlank()) { "未取得测试注册凭据，请重试" } }

    suspend fun signIn(kind: String, identifier: String, password: String) = withContext(Dispatchers.IO) {
        val result = request("auth/mobile/login", "POST", buildJsonObject {
            put("kind", kind); put("identifier", identifier); put("password", password)
        }).jsonObject
        endpoint.saveAccount(result.text("access_token"), result.accountStatus())
    }

    suspend fun registerAccount(kind: String, identifier: String, challenge: String, code: String, password: String) =
        withContext(Dispatchers.IO) {
            val result = request("auth/register", "POST", buildJsonObject {
                put("kind", kind); put("identifier", identifier); put("challenge_id", challenge)
                put("code", code); put("password", password); put("accepted_terms", true); put("channel", "mobile")
            }).jsonObject
            endpoint.saveAccount(result.text("access_token"), result.accountStatus())
        }

    suspend fun signOut() = withContext(Dispatchers.IO) {
        request("auth/logout", "POST", buildJsonObject {})
        endpoint.discardAccount()
    }

    suspend fun clearAccountData(password: String) = withContext(Dispatchers.IO) {
        request("auth/clear-data", "POST", buildJsonObject { put("password", password) })
        endpoint.clearAccountLocalData()
    }
    suspend fun pair(code: String) {
        check(!endpoint.accountMode) { "账号版请使用登录" }
        val response = request("device-sessions", "POST", buildJsonObject { put("pairing_code", code.trim()) }).jsonObject
        endpoint.accessToken = response.text("access_token").takeIf { it.isNotBlank() } ?: error("配对未返回临时授权")
    }
    suspend fun disconnect() { if (endpoint.accessToken != null) request("device-sessions/current", "DELETE"); endpoint.accessToken = null }
    suspend fun cities(query: String): List<JsonObject> {
        val params = "http://localhost/".toHttpUrl().newBuilder().addQueryParameter("keyword", query.trim()).build().encodedQuery
        return request("locations/cities?$params").jsonArray.map { it.jsonObject }
    }
    suspend fun search(city: String, query: String, category: String): List<JsonObject> {
        return searchPage(city, query, category, 1).rows("items")
    }
    suspend fun searchPage(city: String, query: String, category: String, page: Int): JsonObject {
        require(page in 1..100)
        val url = "http://localhost/".toHttpUrl().newBuilder().addQueryParameter("city", city)
            .addQueryParameter("query", query).addQueryParameter("page_size", "12")
            .addQueryParameter("page", page.toString())
        if (category.isNotBlank()) url.addQueryParameter("category", category)
        return request("places/search?" + url.build().encodedQuery).jsonObject
    }
    suspend fun detail(id: String) = request("places/$id").jsonObject
    suspend fun drafts() = request("drafts").jsonArray.map { it.jsonObject }
    suspend fun draft(id: String) = request("drafts/$id").jsonObject
    suspend fun draftRequirements(id: String) = request("drafts/$id/requirements").jsonObject
    suspend fun revokeDraftRequirement(value: JsonObject, requirementId: String, dayIndex: Int?) =
        request("drafts/${value.text("id")}/requirements/revoke", "POST", buildJsonObject {
            put("expected_version", value["version"] ?: error("草稿版本缺失，请刷新"))
            put("requirement_id", requirementId)
            put("day_index", dayIndex?.let(::JsonPrimitive) ?: JsonNull)
        }).jsonObject
    suspend fun editDraft(value: JsonObject, title: String, requirements: String, plan: JsonElement?) =
        request("drafts/${value.text("id")}/edit", "POST", buildJsonObject {
            put("expected_version", value["version"] ?: error("草稿版本缺失，请刷新"))
            put("title", title.trim()); put("requirements", requirements.trim())
            put("plan", plan ?: JsonNull)
        }).jsonObject
    suspend fun previewDraftPromotion(value: JsonObject, options: JsonObject) =
        request("drafts/${value.text("id")}/promotion-preview", "POST", buildJsonObject {
            put("expected_version", value["version"] ?: error("草稿版本缺失，请刷新"))
            options.forEach { (key, part) -> put(key, part) }
        }).jsonObject
    suspend fun draftPromotions(draftId: String) = request("drafts/$draftId/promotions").jsonArray.map { it.jsonObject }
    suspend fun draftPromotion(id: String) = request("draft-promotions/$id").jsonObject
    suspend fun confirmDraftPromotion(prepared: JsonObject, action: String, requestId: String) =
        request(prepared.text("operation_id").takeIf { it.isNotBlank() }
            ?.let { "draft-promotions/$it/review" } ?: "draft-promotions", "POST", buildJsonObject {
            put("request_id", requestId); put("prepared_id", prepared.text("id"))
            put("prepared_hash", prepared.text("prepared_hash")); put("action", action)
            put("confirmation", if (action == "create_only") "创建旅行" else "创建并采用当前方案")
        }).jsonObject
    suspend fun resumeDraftPromotion(id: String) = request("draft-promotions/$id/resume", "POST").jsonObject
    suspend fun createDraft(city: String, title: String, dayCount: Int, requirements: String) = request("drafts", "POST", buildJsonObject {
        put("city", city.trim()); put("title", title.trim()); put("day_count", dayCount); put("requirements", requirements)
    }).jsonObject
    suspend fun discover(city: String, query: String, category: String, center: JsonObject,
        radiusMeters: Int, minRating: Double?, maxFoodPriceYuan: Double?, includeUnknown: Boolean): List<JsonObject> {
        val response = request("places/discover", "POST", buildJsonObject {
            put("city", city.trim()); put("query", query.trim())
            put("category", category.takeIf(String::isNotBlank)?.let(::JsonPrimitive) ?: JsonNull)
            put("center", center); put("radius_meters", radiusMeters)
            put("min_rating", minRating?.let(::JsonPrimitive) ?: JsonNull)
            put("max_food_price_yuan", maxFoodPriceYuan?.let(::JsonPrimitive) ?: JsonNull)
            put("include_unknown", includeUnknown)
            put("use_preferences", !endpoint.accountMode || endpoint.account.value.account != null)
        }).jsonObject
        return response.rows("items").mapNotNull { item ->
            val place = item["place"] as? JsonObject ?: return@mapNotNull null
            JsonObject(place + ("recommendation_reasons" to (item["reasons"] ?: JsonArray(emptyList()))))
        }
    }
    suspend fun draftAction(value: JsonObject, action: String, requirements: String = "", requestId: String? = null) =
        request("drafts/${value.text("id")}/$action", "POST", buildJsonObject {
            put("expected_version", value["version"] ?: error("草稿版本缺失，请刷新"))
            if (action == "runs") { put("request_id", requestId ?: error("请求标识缺失")); put("requirements", requirements) }
        }).jsonObject
    suspend fun runDraft(value: JsonObject, requirements: String, dayIndex: Int?, requestId: String) =
        request("drafts/${value.text("id")}/runs", "POST", buildJsonObject {
            put("expected_version", value["version"] ?: error("草稿版本缺失，请刷新"))
            put("request_id", requestId); put("requirements", requirements.trim())
            put("target_day_indices", if (dayIndex == null) JsonArray(emptyList())
                else JsonArray(listOf(JsonPrimitive(dayIndex))))
        }).jsonObject
    suspend fun travelPreferences(): TravelPreferences = json.decodeFromString(
        TravelPreferences.serializer(), request("me/travel-preferences").toString(),
    )
    suspend fun saveTravelPreferences(value: TravelPreferences): TravelPreferences = json.decodeFromString(
        TravelPreferences.serializer(),
        request("me/travel-preferences", "PUT", buildJsonObject {
            put("version", value.version)
            put("preferred_categories", JsonArray(value.preferredCategories.map(::JsonPrimitive)))
            put("interests", JsonArray(value.interests.map(::JsonPrimitive)))
        }).toString(),
    )
    suspend fun favorites(offset: Int = 0) = request("me/favorites?limit=50&offset=$offset").jsonArray.map { it.jsonObject.obj("place") }
    suspend fun isFavorite(id: String) = request("me/favorites/$id").jsonObject["is_favorite"]?.jsonPrimitive?.booleanOrNull == true
    suspend fun favorite(id: String, save: Boolean) { request("me/favorites/$id", if (save) "PUT" else "DELETE") }
    suspend fun route(origin: JsonObject, destination: JsonObject, mode: String) =
        routePoints(origin.obj("location"), destination.obj("location"), mode)
    suspend fun routePoints(origin: JsonObject, destination: JsonObject, mode: String) = request("routes/query", "POST", buildJsonObject {
        put("origin", origin); put("destination", destination); put("mode", mode)
    }).jsonObject
    suspend fun session(): JsonObject {
        endpoint.sessionId()?.let { return readSession(it) }
        // Session POST is idempotent per legacy global owner; this does not create a Trip.
        val result = request("assistant/sessions", "POST", buildJsonObject { put("trip_id", JsonNull) }).jsonObject
        require(result["trip_id"] == null || result["trip_id"] == JsonNull) { "无 Trip 对话不能关联旅行" }
        endpoint.saveSession(result.text("id")); return result
    }
    suspend fun draftConversation(draftId: String, version: Int): JsonObject {
        require(version > 0 && runCatching { java.util.UUID.fromString(draftId) }.isSuccess)
        val result = request("assistant/candidate-drafts/$draftId/conversation?version=$version").jsonObject
        require(result.text("id").isNotBlank()) { "草稿所属会话缺失" }
        endpoint.saveSession(result.text("id"))
        return result
    }
    suspend fun readSession(id: String) = request("assistant/sessions/$id").jsonObject
    suspend fun cancelMessage(id: String, messageId: String) {
        request("assistant/sessions/$id/messages/$messageId/cancel", "POST")
    }
    suspend fun candidateAction(id: String, candidate: JsonObject, requestId: String, accept: Boolean?): JsonObject =
        request("assistant/sessions/$id/" + if (accept == null) "candidate-refresh" else "candidate-decision",
            "POST", candidateActionBody(candidate, requestId, accept)).jsonObject
    suspend fun message(id: String, text: String, messageId: String, city: String, place: JsonObject?,
        routeRequest: JsonObject? = null, readTripId: String? = null, readDraftId: String? = null,
        readDraftVersion: Int? = null, surface: String = "assistant",
        displayedCandidate: JsonObject? = null, topicId: String? = null, placeChoice: JsonObject? = null,
        onEvent: ((JsonObject) -> Unit)? = null): JsonObject {
        val body = buildJsonObject {
            put("message", text); put("message_id", messageId)
            put("context", buildJsonObject {
                tourismContext(city, place?.placeId(), readTripId, readDraftId, readDraftVersion, surface,
                    topicId?.takeIf { it.isNotBlank() } ?: endpoint.topicId())
                    .forEach { (key, value) -> put(key, value) }
                put("displayed_candidate", candidateBinding(displayedCandidate) ?: JsonNull)
                put("place_choice", placeChoice ?: JsonNull)
                if (routeRequest != null) put("route_request", routeRequest)
            })
        }
        if (onEvent == null) return request("assistant/sessions/$id/messages", "POST", body).jsonObject
        val scope = endpoint.scope()
        return suspendCancellableCoroutine { continuation ->
            val call = client.newCall(Request.Builder()
                .url(endpoint.url().trimEnd('/') + "/api/v1/assistant/sessions/$id/messages/stream")
                .header("X-RoamSync-Expected-Endpoint", scope)
                .header("Accept", "text/event-stream")
                .post(body.toString().toRequestBody("application/json".toMediaType())).build())
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : okhttp3.Callback {
                override fun onFailure(call: okhttp3.Call, e: java.io.IOException) {
                    if (continuation.isActive) continuation.resumeWithException(e)
                }
                override fun onResponse(call: okhttp3.Call, response: okhttp3.Response) {
                    try {
                        val result = response.use {
                            check(it.isSuccessful) { "服务暂不可用（${it.code}），请重新读取会话" }
                            val source = requireNotNull(it.body) { "回答内容为空" }
                            source.charStream().buffered().use { reader ->
                                readAssistantEvents(reader, id, messageId) { event ->
                                    require(endpoint.scope() == scope) { "账号或服务已变化，请返回原会话" }
                                    if (continuation.isActive) onEvent(event)
                                }
                            }
                        }
                        require(endpoint.scope() == scope) { "账号或服务已变化，请返回原会话" }
                        if (continuation.isActive) continuation.resume(result)
                    } catch (e: Exception) {
                        if (continuation.isActive) continuation.resumeWithException(e)
                    }
                }
            })
        }
    }
}

fun candidateBinding(candidate: JsonObject?): JsonObject? {
    if (candidate == null || candidate.isEmpty() || candidate.text("trip_id").isNotBlank()) return null
    val fields = listOf("draft_id", "draft_version", "prepared_id", "prepared_hash", "presentation_hash")
    if (fields.any { candidate[it] == null || candidate[it] == JsonNull }) return null
    return buildJsonObject { fields.forEach { put(it, candidate.getValue(it)) } }
}

fun candidateActionBody(candidate: JsonObject, requestId: String, accept: Boolean?): JsonObject {
    require(candidateBinding(candidate) != null) { "候选已保存或版本不完整，请重新读取" }
    require(accept != true || candidateSaveIssue(candidate) == null) { candidateSaveIssue(candidate) ?: "请重新核对候选" }
    return buildJsonObject {
        put("request_id", requestId)
        listOf("prepared_id", "prepared_hash", "presentation_hash").forEach { put(it, candidate.getValue(it)) }
        if (accept != null) { put("protocol_version", 2); put("accept", accept) }
    }
}

fun candidateSaveIssue(candidate: JsonObject, now: java.time.Instant = java.time.Instant.now()): String? {
    if (candidate.text("trip_id").isNotBlank()) return "这份行程已保存"
    if (candidateBinding(candidate) == null) return "候选版本不完整，请重新读取"
    if (candidate.text("stage") != "ready" || (candidate["blockers"] as? JsonArray)?.isNotEmpty() == true)
        return "候选仍有待解决问题，请继续调整"
    val deadline = runCatching { java.time.Instant.parse(candidate.text("evidence_expires_at")) }.getOrNull()
        ?: return "资料有效期暂不可核对，请重新读取"
    return if (!deadline.isAfter(now)) "地点与路线资料已过期，请重新核对后再确认" else null
}

fun tourismContext(city: String, placeId: String?, readTripId: String? = null,
    readDraftId: String? = null, readDraftVersion: Int? = null, surface: String = "assistant",
    topicId: String = "travel-main") = buildJsonObject {
    put("version", "assistant-context-v1"); put("topic_id", topicId)
    put("surface", if (placeId != null) "place" else surface); put("browsing_city", city)
    put("discussing_place_id", placeId?.let(::JsonPrimitive) ?: JsonNull)
    put("physical_location", JsonNull)
    put("read_trip_id", readTripId?.let(::JsonPrimitive) ?: JsonNull)
    put("read_draft_id", readDraftId?.let(::JsonPrimitive) ?: JsonNull)
    put("read_draft_version", readDraftVersion?.let(::JsonPrimitive) ?: JsonNull)
    put("action_target", JsonNull)
}
