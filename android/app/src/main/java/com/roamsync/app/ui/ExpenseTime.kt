package com.roamsync.app.ui

import java.time.LocalDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.ResolverStyle

private val expenseTimeFormat = DateTimeFormatter.ofPattern("uuuu-MM-dd HH:mm").withResolverStyle(ResolverStyle.STRICT)
fun expenseLocalNow(): String = LocalDateTime.now().format(expenseTimeFormat)
fun expenseInstant(value: String, zone: ZoneId = ZoneId.systemDefault()): String? = runCatching {
    val local = LocalDateTime.parse(value, expenseTimeFormat)
    // Do not silently move a nonexistent clock time across a DST transition.
    val offsets = zone.rules.getValidOffsets(local)
    require(offsets.size == 1)
    local.toInstant(offsets.single()).toString()
}.getOrNull()
