package com.roamsync.app.di

import com.roamsync.app.BuildConfig
import com.roamsync.app.data.TourismEndpoint
import com.roamsync.app.data.ExpenseJournal
import com.roamsync.app.data.PreferenceExpenseJournal
import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import okhttp3.HttpUrl.Companion.toHttpUrl
import com.roamsync.app.data.remote.RoamSyncApi
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {
    @Provides @Singleton
    fun provideTripUpdateJournal(@ApplicationContext context: Context): com.roamsync.app.data.TripUpdateJournal =
        com.roamsync.app.data.PreferenceTripUpdateJournal(context)

    @Provides @Singleton
    fun provideExpenseJournal(@ApplicationContext context: Context, endpoint: TourismEndpoint): ExpenseJournal =
        PreferenceExpenseJournal(context, endpoint)

    @Provides
    @Singleton
    fun provideJson(): Json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    @Provides
    @Singleton
    fun provideHttpClient(endpoint: TourismEndpoint): OkHttpClient {
        val builder = OkHttpClient.Builder()
            .followRedirects(!endpoint.accountMode)
            .followSslRedirects(!endpoint.accountMode)
            .addInterceptor { chain ->
                val old = chain.request()
                val identity = endpoint.requestIdentity()
                val expected = old.header("X-RoamSync-Expected-Endpoint")
                if (expected != null && expected != identity.scope) throw java.io.IOException("账号或服务已变化，请返回原账号核对待完成操作")
                val base = identity.url.toHttpUrl()
                val target = if (endpoint.accountMode) {
                    if (old.url.scheme != base.scheme || old.url.host != base.host || old.url.port != base.port ||
                        !old.url.encodedPath.startsWith(base.encodedPath)) {
                        throw java.io.IOException("请求不属于当前账号服务")
                    }
                    old.url
                } else old.url.newBuilder().scheme(base.scheme).host(base.host).port(base.port).build()
                val request = old.newBuilder().removeHeader("X-RoamSync-Expected-Endpoint")
                    .removeHeader("Authorization").url(target)
                val anonymousAuthCall = target.encodedPath.substringAfter("/api/v1/auth/", "") in
                    setOf("challenges", "register", "login", "mobile/login", "password/forgot", "password/reset")
                val token = identity.token?.takeUnless { endpoint.accountMode && anonymousAuthCall }
                token?.let { request.header("Authorization", "Bearer $it") }
                val response = chain.proceed(request.build())
                if (endpoint.accountMode && endpoint.requestIdentity() != identity) {
                    response.close()
                    throw java.io.IOException("账号已变化，请重新核对结果")
                }
                if (response.code == 401 && token != null) endpoint.expireAccount(token)
                response
            }
            .connectTimeout(15, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(180, java.util.concurrent.TimeUnit.SECONDS)
            .writeTimeout(30, java.util.concurrent.TimeUnit.SECONDS)
        if (BuildConfig.DEBUG && !endpoint.accountMode) {
            builder.addInterceptor(
                HttpLoggingInterceptor().apply {
                    level = HttpLoggingInterceptor.Level.BASIC
                },
            )
        }
        return builder.build()
    }

    @Provides
    @Singleton
    fun provideApi(json: Json, client: OkHttpClient): RoamSyncApi = Retrofit.Builder()
        .baseUrl(BuildConfig.API_BASE_URL)
        .client(client)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build()
        .create(RoamSyncApi::class.java)
}
