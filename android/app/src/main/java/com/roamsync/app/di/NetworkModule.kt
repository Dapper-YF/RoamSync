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
            .addInterceptor { chain ->
                val old = chain.request()
                val endpointUrl = endpoint.url()
                val expected = old.header("X-RoamSync-Expected-Endpoint")
                if (expected != null && expected != endpointUrl) throw java.io.IOException("服务地址已变化，请返回原服务核对待完成操作")
                val base = endpointUrl.toHttpUrl()
                val request = old.newBuilder().removeHeader("X-RoamSync-Expected-Endpoint").url(old.url.newBuilder().scheme(base.scheme).host(base.host).port(base.port).build())
                endpoint.accessToken?.let { request.header("Authorization", "Bearer $it") }
                chain.proceed(request.build())
            }
            .connectTimeout(15, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(180, java.util.concurrent.TimeUnit.SECONDS)
            .writeTimeout(30, java.util.concurrent.TimeUnit.SECONDS)
        if (BuildConfig.DEBUG) {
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
