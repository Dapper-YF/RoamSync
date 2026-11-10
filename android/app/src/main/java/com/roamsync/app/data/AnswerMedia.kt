package com.roamsync.app.data

import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.json.*
import okhttp3.*
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

private val localPhoto = Regex("^/api/v1/media/place-images/[a-z0-9-]+\\.jpg$")
private val photoLicense = Regex("^https://creativecommons\\.org/(?:licenses/(?:by|by-sa)/(?:1\\.0|2\\.0|2\\.5|3\\.0|4\\.0)|publicdomain/zero/1\\.0(?:/deed\\.en)?)/?$")

internal fun safeAnswerLink(value: String): Boolean {
    val url = value.toHttpUrlOrNull() ?: return false
    val host = url.host.lowercase()
    return url.isHttps && url.username.isEmpty() && url.password.isEmpty() && url.port == 443 &&
        host.contains('.') && !host.endsWith(".local") && !host.endsWith(".localhost") &&
        host != "localhost" && !host.matches(Regex("[0-9.]+")) && ':' !in host
}

internal fun commonsPhotoUrl(value: String): Boolean {
    val url = value.toHttpUrlOrNull() ?: return false
    return url.isHttps && url.host in setOf("upload.wikimedia.org", "thumb.wikimedia.org") &&
        url.port == 443 && url.username.isEmpty() && url.password.isEmpty() && url.query == null &&
        url.fragment == null && url.encodedPath.startsWith("/wikipedia/commons/")
}

internal fun usableAnswerPhoto(photo: JsonObject): Boolean {
    val source = photo.text("source_url").toHttpUrlOrNull() ?: return false
    if (!safeAnswerLink(photo.text("source_url")) || source.host != "commons.wikimedia.org" ||
        !source.encodedPath.startsWith("/wiki/File:") || !photoLicense.matches(photo.text("license_url")) ||
        photo.text("attribution").isBlank() || photo.text("license_name").isBlank()) return false
    return when (photo.text("usage_basis")) {
        "reviewed_commons_license" -> localPhoto.matches(photo.text("url"))
        "commons_metadata_checked" -> commonsPhotoUrl(photo.text("url")) &&
            photo.text("file_id").matches(Regex("[0-9]+")) &&
            photo.text("sha1").matches(Regex("[a-z0-9]{31}|[a-f0-9]{40}"))
        else -> false
    }
}

internal fun answerMapPlaces(resource: JsonObject): List<JsonObject> {
    if (resource.text("semantics") != "positions_only") return emptyList()
    return resource.rows("cards").filter { it.text("reason_kind") == "retrieved_reference" }
        .map { it.obj("place") }.filter {
            val lng = it.text("longitude").toDoubleOrNull()
            val lat = it.text("latitude").toDoubleOrNull()
            it.text("place_id").matches(Regex("[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")) &&
                it.text("name").isNotBlank() && it.text("coordinate_system") == "gcj02" &&
                lng != null && lng.isFinite() && lng in -180.0..180.0 &&
                lat != null && lat.isFinite() && lat in -90.0..90.0
        }.distinctBy { it.text("place_id") }.take(3)
}

internal fun answerBlocks(message: JsonObject): List<JsonObject> {
    val presentation = message.obj("presentation")
    val blocks = presentation.rows("text_blocks")
    if (presentation.text("version") != "1" || blocks.isEmpty() || blocks.any {
        it.text("id").isBlank() || it.text("markdown").isBlank()
    } || blocks.map { it.text("id") }.distinct().size != blocks.size) {
        return listOf(buildJsonObject { put("id", "body"); put("markdown", message.text("assistant")) })
    }
    return blocks
}

internal fun boundedPhotoBytes(body: ResponseBody): ByteArray {
    require(body.contentLength() == -1L || body.contentLength() in 1..5_000_000L) { "照片大小无效" }
    val output = ByteArrayOutputStream()
    body.byteStream().use { input ->
        val buffer = ByteArray(8192)
        while (true) {
            val size = input.read(buffer)
            if (size < 0) break
            require(output.size() + size <= 5_000_000) { "照片过大" }
            output.write(buffer, 0, size)
        }
    }
    return output.toByteArray().also { require(it.isNotEmpty()) { "照片为空" } }
}

/** Deliberately separate from the API client: no bearer token or endpoint rewrite. */
internal object AnswerPhotoLoader {
    private val client = OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
        .connectTimeout(15, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS)
        .callTimeout(45, TimeUnit.SECONDS).build()

    suspend fun load(url: String): ByteArray = suspendCancellableCoroutine { continuation ->
        require(commonsPhotoUrl(url)) { "图片地址未经来源校验" }
        val call = client.newCall(Request.Builder().url(url).build())
        continuation.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                if (continuation.isActive) continuation.resumeWithException(e)
            }
            override fun onResponse(call: Call, response: Response) {
                val result = runCatching { response.use {
                    require(it.isSuccessful) { "照片暂时无法加载" }
                    val body = it.body ?: error("照片为空")
                    require(body.contentType()?.toString()?.substringBefore(';') in setOf("image/jpeg", "image/png", "image/webp")) { "照片格式不支持" }
                    boundedPhotoBytes(body)
                } }
                if (continuation.isActive) result.fold(continuation::resume, continuation::resumeWithException)
            }
        })
    }
}
