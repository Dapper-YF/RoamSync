package com.roamsync.app.ui

import android.annotation.SuppressLint
import android.graphics.BitmapFactory
import android.webkit.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.ClickableText
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.*
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.roamsync.app.BuildConfig
import com.roamsync.app.data.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*

@Composable internal fun AssistantAnswerNative(
    message: JsonObject,
    loadPhoto: suspend (JsonObject) -> ByteArray,
    onOpenPlace: (String) -> Unit,
    busy: Boolean,
) {
    val blocks = remember(message) { answerBlocks(message) }
    val presentation = message.obj("presentation").takeIf { it.text("version") == "1" && blocks.firstOrNull()?.text("id") != "body" }
    val search = message.obj("read_tools").obj("web_search")
    val sources = search.rows("sources").takeIf { search.text("status") == "available" }.orEmpty()
    val delivery = presentation?.obj("image_delivery")
    val feedback = if (delivery?.text("requested") == "true") when (delivery.text("status")) {
        "subject_unclear" -> "想看哪个地点或食物的照片？请补充名称和城市。"
        "no_resource" -> "暂时没找到来源和许可都能确认的参考照片。"
        "unavailable" -> "本次照片暂时无法获取，文字内容仍可阅读。"
        else -> null
    } else null
    feedback?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
    blocks.forEach { block ->
        key(message.text("id"), presentation?.text("text_sha256"), block.text("id")) {
            AnswerMarkdown(block.text("markdown"), sources)
            presentation?.rows("inserts")?.filter { it.text("after") == block.text("id") }?.forEach { insert ->
                val resource = presentation.obj("resources").obj(insert.text("ref"))
                when (insert.text("type")) {
                    "image" -> AnswerPhoto(resource, loadPhoto)
                    "map" -> AnswerPointMap(resource, onOpenPlace, busy)
                }
            }
        }
    }
    if (presentation == null) {
        val visuals = message.obj("read_tools").obj("visuals")
        (search.rows("images") + visuals.rows("images")).distinctBy { it.text("url") }
            .filter { usableAnswerPhoto(it) && (it.text("topic").isBlank() || message.text("assistant").contains(it.text("topic"))) }
            .take(3).forEach { AnswerPhoto(it, loadPhoto) }
        if (visuals.text("requested") == "true" && visuals.text("status") == "unavailable")
            Text("暂无适合展示的参考图片，文字内容已保留。", style = MaterialTheme.typography.bodySmall)
    }
    if (sources.isNotEmpty()) {
        var expanded by remember(message.text("id")) { mutableStateOf(false) }
        TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "收起参考链接" else "参考链接") }
        if (expanded) sources.forEachIndexed { index, source ->
            if (safeAnswerLink(source.text("url"))) {
                val label = when (source.text("read_level")) {
                    "page_text" -> "已读取正文"
                    "provider_reference" -> "高德参考信息"
                    else -> "仅搜索摘要"
                }
                AnswerLink("[${index+1}] ${source.text("title").ifBlank { "查看来源" }} · $label", source.text("url"))
            }
        }
    }
    if (search.text("status") == "unavailable") Text("这次联网搜索暂不可用，可以稍后重试。", style = MaterialTheme.typography.bodySmall)
}

@Composable private fun AnswerLink(label: String, url: String) {
    val handler = LocalUriHandler.current
    TextButton(onClick = { if (safeAnswerLink(url)) runCatching { handler.openUri(url) } }, contentPadding = PaddingValues(0.dp)) {
        Text(label, fontSize = 12.sp)
    }
}

@Composable private fun AnswerInline(text: String, sources: List<JsonObject>, style: TextStyle = MaterialTheme.typography.bodyMedium) {
    val handler = LocalUriHandler.current
    val content = buildAnnotatedString {
        var cursor = 0
        Regex("\\*\\*[^*]+\\*\\*|\\[\\d+\\]").findAll(text).forEach { match ->
            append(text.substring(cursor, match.range.first))
            if (match.value.startsWith("**")) withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(match.value.removeSurrounding("**")) }
            else {
                val source = match.value.removeSurrounding("[", "]").toIntOrNull()?.let { sources.getOrNull(it-1) }
                if (source != null && source.text("source_id").isNotBlank() && safeAnswerLink(source.text("url"))) {
                    pushStringAnnotation("source", source.text("url"))
                    withStyle(SpanStyle(color = Teal)) { append(match.value) }
                    pop()
                } else append(match.value)
            }
            cursor = match.range.last+1
        }
        append(text.substring(cursor))
    }
    ClickableText(content, style = style.copy(color = Ink), onClick = { offset ->
        content.getStringAnnotations("source", offset, offset).firstOrNull()?.let { runCatching { handler.openUri(it.item) } }
    })
}

@Composable private fun AnswerMarkdown(markdown: String, sources: List<JsonObject>) {
    val lines = markdown.lines()
    if (markdown.trimStart().startsWith("```") || markdown.trimStart().startsWith("~~~")) {
        Text(lines.drop(1).dropLastWhile { it.trim().startsWith("```") || it.trim().startsWith("~~~") }.joinToString("\n"),
            Modifier.fillMaxWidth().background(Mist).padding(12.dp).horizontalScroll(rememberScrollState()), fontFamily = FontFamily.Monospace)
        return
    }
    if (lines.size >= 2 && lines[0].contains('|') && Regex("^\\s*\\|?\\s*:?-{3,}").containsMatchIn(lines[1])) {
        Column(Modifier.horizontalScroll(rememberScrollState()).background(Mist).padding(8.dp)) {
            lines.filterIndexed { index, _ -> index != 1 }.forEachIndexed { row, line ->
                Row { line.trim().trim('|').split('|').forEach { cell ->
                    Box(Modifier.width(160.dp).padding(6.dp)) { AnswerInline(cell.trim(), sources,
                        MaterialTheme.typography.bodyMedium.copy(fontWeight = if (row == 0) FontWeight.Bold else FontWeight.Normal)) }
                } }
            }
        }
        return
    }
    lines.forEach { line ->
        val heading = Regex("^#{1,6}\\s+(.+)$").matchEntire(line)
        val text = if (heading != null) heading.groupValues[1] else line.replace(Regex("^\\s*[-*]\\s+"), "• ").replace(Regex("^\\s*>\\s?"), "│ ")
        if (text.isNotBlank()) AnswerInline(text, sources, if (heading != null) MaterialTheme.typography.titleMedium else MaterialTheme.typography.bodyMedium)
    }
}

@Composable private fun AnswerPhoto(photo: JsonObject, load: suspend (JsonObject) -> ByteArray) {
    var retry by remember(photo) { mutableIntStateOf(0) }
    var bitmap by remember(photo, retry) { mutableStateOf<ImageBitmap?>(null) }
    var failed by remember(photo, retry) { mutableStateOf(false) }
    val usable = usableAnswerPhoto(photo)
    LaunchedEffect(photo, retry) {
        if (!usable) { failed = true; return@LaunchedEffect }
        try {
            val bytes = load(photo)
            bitmap = withContext(Dispatchers.IO) {
                val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
                require(bounds.outWidth > 0 && bounds.outHeight > 0 && bounds.outWidth.toLong()*bounds.outHeight <= 40_000_000L)
                val options = BitmapFactory.Options().apply { inSampleSize = 1 }
                while (bounds.outWidth/options.inSampleSize > 2048 || bounds.outHeight/options.inSampleSize > 2048) options.inSampleSize *= 2
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options)?.asImageBitmap() ?: error("无法解码图片")
            }
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (_: Exception) { failed = true }
    }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        bitmap?.let { Image(it, photo.text("description"), Modifier.fillMaxWidth().height(220.dp), contentScale = ContentScale.Fit) }
            ?: Text(if (failed) "照片未能加载，文字内容仍可阅读。" else "照片加载中…", style = MaterialTheme.typography.bodySmall)
        if (failed && usable) TextButton(onClick = { retry++ }) { Text("重试照片") }
        if (usable && bitmap != null) {
            Text(photo.text("topic").ifBlank { photo.text("description") }, style = MaterialTheme.typography.bodySmall)
            AnswerLink("${photo.text("attribution")} · 图片来源", photo.text("source_url"))
            AnswerLink(photo.text("license_name"), photo.text("license_url"))
            if (photo.text("changes").isNotBlank()) Text(photo.text("changes"), style = MaterialTheme.typography.labelSmall)
            Text((if (photo.text("usage_basis") == "commons_metadata_checked") "来源元数据校验" else "本地审核素材") + " · 参考照片，不代表当前现场状态。", style = MaterialTheme.typography.labelSmall)
        }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable private fun AnswerPointMap(resource: JsonObject, onOpenPlace: (String) -> Unit, busy: Boolean) {
    val places = remember(resource) { answerMapPlaces(resource) }
    if (places.isEmpty()) return
    var expanded by remember(resource) { mutableStateOf(false) }
    var failed by remember(resource) { mutableStateOf(false) }
    TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "收起点位图" else "展开地点点位图") }
    if (expanded) {
        val data = remember(places) { buildJsonObject {
            put("center", buildJsonArray { add(places[0]["longitude"]!!); add(places[0]["latitude"]!!) })
            put("points", buildJsonArray { places.forEach { place -> add(buildJsonObject {
                put("name",place.text("name")); put("lng",place["longitude"]!!); put("lat",place["latitude"]!!)
            }) } }); put("paths",JsonArray(emptyList()))
        }.toString() }
        when {
            BuildConfig.AMAP_WEB_KEY.isBlank() -> Text("地图服务尚未配置，可以打开下方地点详情。", style = MaterialTheme.typography.bodySmall)
            failed -> { Text("点位图暂时无法加载。"); TextButton(onClick = { failed = false }) { Text("重新加载地图") } }
            else -> AndroidView(factory = { context -> WebView(context).apply {
                settings.javaScriptEnabled = true; settings.domStorageEnabled = true
                settings.allowFileAccess = false; settings.allowContentAccess = false
                webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean = true
                    override fun onReceivedError(view: WebView?, request: WebResourceRequest?, error: WebResourceError?) { if (request?.isForMainFrame == true) failed = true }
                    override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean { failed = true; return true }
                }
                loadDataWithBaseURL("https://roamsync.local/", mapDocument(data), "text/html", "UTF-8", null)
            } }, onRelease = { it.stopLoading(); it.destroy() }, modifier = Modifier.fillMaxWidth().height(220.dp))
        }
    }
    Text("地点位置参考；点位图不代表路线或耗时已核实。", style = MaterialTheme.typography.labelSmall)
    places.forEach { place -> OutlinedButton(onClick = { onOpenPlace(place.text("place_id")) }, enabled = !busy) { Text(place.text("name")) } }
}
