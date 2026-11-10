package com.roamsync.app.data.remote

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.PUT
import retrofit2.http.Query
import retrofit2.http.Header
import kotlinx.serialization.json.JsonObject

interface RoamSyncApi {
    @GET("api/v1/trips/{id}/arrangement-items") suspend fun arrangementItems(@Path("id") id: String,
        @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null): ArrangementSnapshot
    @GET("api/v1/trips/{id}/updates") suspend fun tripUpdates(@Path("id") id: String,
        @Query("pending_update_id") pendingUpdateId: String? = null,
        @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null): TripUpdatesData
    @POST("api/v1/trips/{id}/updates/check") suspend fun checkTripUpdates(@Path("id") id: String,
        @Body body: UpdateCheckRequest, @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null): JsonObject
    @PUT("api/v1/trips/{id}/updates/policy") suspend fun tripUpdatePolicy(@Path("id") id: String,
        @Body body: UpdatePolicyRequest, @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null): JsonObject
    @POST("api/v1/trips/{id}/updates/{updateId}/{action}") suspend fun decideTripUpdate(@Path("id") id: String,
        @Path("updateId") updateId: String, @Path("action") action: String, @Body body: UpdateDecisionRequest,
        @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null): JsonObject
    @GET("api/v1/trips") suspend fun trips(): List<TripResponse>
    @GET("api/v1/trips/{id}/days") suspend fun days(@Path("id") id: String): List<DayPlan>
    @GET("api/v1/trips/{id}/candidates") suspend fun candidates(@Path("id") id: String): List<PlaceCandidate>
    @GET("api/v1/trips/{id}/planning-runs") suspend fun runs(@Path("id") id: String): List<PlanningRun>
    @GET("api/v1/trips/{id}/requirements") suspend fun tripRequirements(@Path("id") id: String): JsonObject
    @POST("api/v1/trips/{id}/requirements/revoke") suspend fun revokeTripRequirement(@Path("id") id: String, @Body body: JsonObject): JsonObject
    @POST("api/v1/trips/{id}/planning-runs") suspend fun createPlanningRun(@Path("id") id: String, @Body body: JsonObject): PlanningRun
    @GET("api/v1/planning-runs/{id}") suspend fun run(@Path("id") id: String): PlanningRun
    @GET("api/v1/planning-runs/{id}/revision") suspend fun revision(@Path("id") id: String): PlanRevision
    @POST("api/v1/planning-runs/{id}/decision") suspend fun decideRun(@Path("id") id: String, @Body body: JsonObject): RunDecision
    @POST("api/v1/assistant/sessions") suspend fun session(@Body body: JsonObject): AssistantSession
    @POST("api/v1/assistant/sessions/{id}/messages") suspend fun message(@Path("id") id: String, @Body body: JsonObject): AssistantSession
    @POST("api/v1/assistant/sessions/{id}/decision") suspend fun decideAction(@Path("id") id: String, @Body body: JsonObject): AssistantSession
    @PUT("api/v1/activities/{id}") suspend fun updateActivity(@Path("id") id: String, @Body body: JsonObject): PlanActivity
    @POST("api/v1/day-plans/{id}/route") suspend fun route(@Path("id") id: String, @Body body: JsonObject): DayPlan
    @GET("api/v1/locations/cities") suspend fun cities(@Query("keyword") query: String): List<JsonObject>
    @POST("api/v1/trips") suspend fun createFullTrip(@Body body: JsonObject): TripResponse
    @GET("health/ready")
    suspend fun ready(): HealthResponse

    @POST("api/v1/trips")
    suspend fun createTrip(@Body request: TripCreateRequest): TripResponse

    @GET("api/v1/trips/{tripId}")
    suspend fun getTrip(@Path("tripId") tripId: String): TripResponse

    @GET("api/v1/trips/{tripId}/budget")
    suspend fun getBudget(@Path("tripId") tripId: String): BudgetResponse

    @POST("api/v1/trips/{tripId}/navigation/start")
    suspend fun startNavigation(@Path("tripId") tripId: String, @Body request: NavigationStartRequest,
        @Header("X-RoamSync-Expected-Endpoint") endpoint: String? = null): NavigationStartResponse

    @POST("api/v1/navigation-sessions/{sessionId}/route-refresh")
    suspend fun refreshNavigationRoute(@Path("sessionId") sessionId: String,
        @Header("X-RoamSync-Expected-Endpoint") endpoint: String? = null): NavigationSession

    @POST("api/v1/trips/{tripId}/execution/start")
    suspend fun startExecution(@Path("tripId") tripId: String, @Body request: TripExecutionStartRequest): TripExecution

    @POST("api/v1/trip-executions/{executionId}/actions")
    suspend fun tripExecutionAction(@Path("executionId") executionId: String, @Body request: TripExecutionActionRequest,
        @Header("X-RoamSync-Expected-Endpoint") endpoint: String? = null): TripExecution

    @POST("api/v1/activity-executions/{activityExecutionId}/extend-stay")
    suspend fun extendStay(@Path("activityExecutionId") activityExecutionId: String, @Body request: ExtendStayRequest): ExtendStayResponse

    @POST("api/v1/routes/query")
    suspend fun routeFromCurrentLocation(@Body request: RouteQuery): RouteResult

    @GET("api/v1/trips/{tripId}/execution-progress")
    suspend fun executionProgress(@Path("tripId") tripId: String,
        @Header("X-RoamSync-Expected-Endpoint") endpoint: String? = null): ExecutionProgress

    @POST("api/v1/navigation-sessions/{sessionId}/actions")
    suspend fun navigationAction(@Path("sessionId") sessionId: String, @Body request: NavigationSessionActionRequest,
        @Header("X-RoamSync-Expected-Endpoint") endpoint: String? = null): NavigationSession

    @GET("api/v1/navigation-sessions/{sessionId}")
    suspend fun navigationSession(@Path("sessionId") sessionId: String,
        @Header("X-RoamSync-Expected-Endpoint") endpoint: String? = null): NavigationSession

    @POST("api/v1/navigation-observations")
    suspend fun observeNavigation(@Body request: NavigationObservationRequest,
        @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null): NavigationObservationResponse

    @POST("api/v1/trips/{tripId}/expenses")
    suspend fun createExpense(
        @Path("tripId") tripId: String,
        @Body request: ExpenseCreateRequest,
        @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null,
    ): ExpenseResponse

    @GET("api/v1/trips/{tripId}/expenses")
    suspend fun expenses(@Path("tripId") tripId: String, @Query("offset") offset: Int = 0,
        @Query("limit") limit: Int = 20): List<ExpenseResponse>

    @PUT("api/v1/trips/{tripId}/expenses/{expenseId}/void")
    suspend fun voidExpense(@Path("tripId") tripId: String, @Path("expenseId") expenseId: String,
        @Body request: ExpenseVoidRequest, @Header("X-RoamSync-Expected-Endpoint") expectedEndpoint: String? = null): ExpenseResponse
}
