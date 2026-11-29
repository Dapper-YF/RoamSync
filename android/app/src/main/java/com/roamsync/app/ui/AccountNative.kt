package com.roamsync.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.autofill.ContentType
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentType
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.roamsync.app.R
import com.roamsync.app.data.DeviceAccountState
import kotlinx.coroutines.delay

private val AccountInk = Color(0xff102832)
private val AccountGlass = Color(0xedfcfdfd)
private val AccountInputShape = RoundedCornerShape(13.dp)

@Composable
internal fun AccountNative(s: TourismState, account: DeviceAccountState, vm: TourismViewModel) {
    var mode by remember { mutableStateOf("login") }
    var kind by remember { mutableStateOf("email") }
    var identifier by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var visible by remember { mutableStateOf(false) }
    var accepted by remember { mutableStateOf(false) }
    var seconds by remember { mutableIntStateOf(0) }
    var sheet by remember { mutableStateOf<String?>(null) }
    val focus = LocalFocusManager.current
    val registration = mode == "register"
    val isEmail = kind == "email"
    val input = identifier.trim()
    val validIdentity = if (isEmail) input.length <= 254 &&
        Regex("[^\\s@]+@[^\\s@]+\\.[^\\s@]+").matches(input) else Regex("1[0-9]{10}").matches(input)
    val normalizedInput = if (isEmail) input else "+86$input"
    val passwordLength = password.codePointCount(0, password.length)
    val canSubmit = validIdentity && password.isNotEmpty() && !s.authBusy &&
        (!registration || (account.registrationEnabled && accepted && code.length == 6 &&
            s.authChallenge != null && passwordLength >= 15))

    fun changeMode(value: String) {
        mode = value
        password = ""
        code = ""
        visible = false
        accepted = false
        vm.resetAuthInput()
    }

    fun submit() {
        if (!canSubmit) return
        focus.clearFocus()
        if (registration) vm.register(kind, normalizedInput, code, password)
        else vm.signIn(kind, normalizedInput, password)
    }

    LaunchedEffect(s.authChallenge) {
        if (s.authChallenge != null) {
            seconds = 45
            while (seconds > 0) { delay(1000); seconds-- }
        } else seconds = 0
    }
    BackHandler {
        if (!s.authBusy) {
            if (mode == "login") vm.closeAccountPrompt() else changeMode("login")
        }
    }

    Box(Modifier.fillMaxSize().background(Color(0xffabc4cc))) {
        Image(painterResource(R.drawable.account_landscape), null,
            Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(
            listOf(Color(0x69eef7fb), Color(0xd6e7f4f3), Color(0xf0eef6f9)))))
        Column(
            Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding()
                .verticalScroll(rememberScrollState()).padding(18.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Surface(
                Modifier.widthIn(max = 460.dp).fillMaxWidth(),
                shape = RoundedCornerShape(16.dp),
                color = Paper.copy(alpha = .74f),
                border = BorderStroke(1.dp, Color.White.copy(alpha = .8f)),
            ) {
                Row(Modifier.padding(start = 12.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Image(painterResource(R.drawable.account_mark), null, Modifier.size(31.dp).clip(RoundedCornerShape(18.dp)))
                    Text("RoamSync", Modifier.padding(start = 8.dp).weight(1f), color = AccountInk,
                        style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    TextButton(onClick = vm::closeAccountPrompt, enabled = !s.authBusy) { Text("继续探索", color = AccountInk) }
                }
            }
            Surface(Modifier.widthIn(max = 460.dp).fillMaxWidth(), color = AccountGlass,
                shape = RoundedCornerShape(26.dp), shadowElevation = 3.dp,
                border = BorderStroke(1.dp, Color.White),
            ) {
                Column(Modifier.padding(21.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    Text(when (mode) {
                        "register" -> "创建账号"
                        "forgot" -> "找回密码"
                        else -> "欢迎回来"
                    }, color = AccountInk, style = MaterialTheme.typography.headlineMedium,
                        fontFamily = FontFamily.Serif, fontWeight = FontWeight.Bold)
                    Text(if (mode == "register") "保存行程，在电脑与手机上接续。" else s.authPrompt.orEmpty(),
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (mode == "forgot") {
                        Text("公网测试账号暂不支持自助找回。请返回登录；如无法登录，可创建新的测试账号。")
                        TextButton(onClick = { changeMode("login") }) { Text("返回登录") }
                    } else {
                        AccountMethodSelector(kind = kind, enabled = !s.authBusy) { option ->
                            kind = option
                            identifier = ""
                            code = ""
                            vm.resetAuthInput()
                        }
                        OutlinedTextField(value = identifier, onValueChange = {
                            identifier = if (isEmail) it.take(254)
                                else it.trimStart().removePrefix("+86").filter { c -> c in '0'..'9' }.take(11)
                            vm.resetAuthInput()
                        }, modifier = Modifier.fillMaxWidth().semantics {
                            contentType = if (isEmail) ContentType.EmailAddress + ContentType.Username
                                else ContentType.PhoneNumber + ContentType.Username
                        }, label = { Text(if (isEmail) "邮箱地址" else "手机号") }, singleLine = true,
                            enabled = !s.authBusy, isError = s.authField == "identifier", shape = AccountInputShape,
                            supportingText = if (s.authField == "identifier") ({ Text(s.authError.orEmpty()) }) else null,
                            prefix = if (isEmail) null else ({ Text("+86 ") }),
                            keyboardOptions = KeyboardOptions(
                                keyboardType = if (isEmail) KeyboardType.Email else KeyboardType.Phone,
                                imeAction = ImeAction.Next),
                            keyboardActions = KeyboardActions(onNext = { focus.moveFocus(FocusDirection.Down) }))
                        if (registration) {
                            Text("请使用测试联系方式。测试码为 111111，无需接收邮件或短信。",
                                style = MaterialTheme.typography.bodySmall)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                OutlinedTextField(value = code, onValueChange = { code = it.filter { c -> c in '0'..'9' }.take(6) },
                                    modifier = Modifier.weight(1f), label = { Text("测试验证码") }, singleLine = true,
                                    enabled = !s.authBusy, isError = s.authField == "code", shape = AccountInputShape,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Next),
                                    keyboardActions = KeyboardActions(onNext = { focus.moveFocus(FocusDirection.Down) }))
                                OutlinedButton(onClick = { vm.requestTestCode(kind, normalizedInput) },
                                    enabled = validIdentity && account.registrationEnabled && !s.authBusy && seconds == 0) {
                                    Text(if (seconds > 0) "重试 ${seconds}s" else "获取测试码")
                                }
                            }
                            if (s.authField == "code") Text(s.authError.orEmpty(), color = MaterialTheme.colorScheme.error)
                        }
                        OutlinedTextField(value = password, onValueChange = { password = it.take(256) },
                            modifier = Modifier.fillMaxWidth().semantics {
                                contentType = if (registration) ContentType.NewPassword else ContentType.Password
                            }, label = { Text(if (registration) "设置密码" else "密码") }, singleLine = true,
                            visualTransformation = if (visible) VisualTransformation.None else PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                            keyboardActions = KeyboardActions(onDone = { submit() }),
                            trailingIcon = { TextButton(onClick = { visible = !visible }, enabled = !s.authBusy) {
                                Text(if (visible) "隐藏" else "显示")
                            } }, enabled = !s.authBusy,
                            isError = s.authField == "password", shape = AccountInputShape, supportingText = when {
                                s.authField == "password" -> ({ Text(s.authError.orEmpty()) })
                                registration -> ({ Text("至少 15 个字符") })
                                else -> null
                            })
                        if (registration) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Checkbox(checked = accepted, onCheckedChange = { accepted = it }, enabled = !s.authBusy)
                                Text("我已阅读并同意", style = MaterialTheme.typography.bodySmall)
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                TextButton(onClick = { sheet = "用户协议" }) { Text("用户协议") }
                                TextButton(onClick = { sheet = "隐私说明" }) { Text("隐私说明") }
                            }
                        } else {
                            TextButton(onClick = { changeMode("forgot") }, enabled = !s.authBusy,
                                modifier = Modifier.align(Alignment.End)) { Text("忘记密码？") }
                        }
                        if (s.authField !in setOf("identifier", "password", "code")) {
                            s.authError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                        }
                        Button(onClick = ::submit, enabled = canSubmit, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = AccountInk)) {
                            if (s.authBusy) CircularProgressIndicator(Modifier.size(17.dp), strokeWidth = 2.dp,
                                color = MaterialTheme.colorScheme.onPrimary)
                            else Text(if (registration) "创建账号" else "登录")
                        }
                        if (registration || account.registrationEnabled) {
                            TextButton(onClick = { changeMode(if (registration) "login" else "register") },
                                enabled = !s.authBusy, modifier = Modifier.align(Alignment.CenterHorizontally)) {
                                Text(if (registration) "已有账号？去登录" else "还没有账号？创建账号")
                            }
                        }
                        if (account.restoring && s.authError != null) {
                            TextButton(onClick = vm::refreshAccount) { Text("重新检查服务") }
                        }
                    }
                }
            }
        }
    }
    sheet?.let { title ->
        AlertDialog(onDismissRequest = { sheet = null }, title = { Text(title) }, text = {
            Text(if (title == "用户协议") "此版本用于公开测试。请使用虚构的联系方式和旅行内容。"
                else "测试标识、行程与收藏用于提供当前功能。位置仅在主动使用时请求，可在账号页清空测试资料。")
        }, confirmButton = { TextButton(onClick = { sheet = null }) { Text("关闭") } })
    }
}

@Composable
private fun AccountMethodSelector(kind: String, enabled: Boolean, onSelect: (String) -> Unit) {
    val shape = RoundedCornerShape(24.dp)
    Row(
        modifier = Modifier.fillMaxWidth().selectableGroup()
            .clip(shape).background(Color(0xffe9eff1)).padding(4.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        for ((option, label) in listOf("email" to "邮箱", "phone" to "手机号")) {
            val selected = option == kind
            Box(
                modifier = Modifier.weight(1f).heightIn(min = 44.dp).clip(shape)
                    .background(if (selected) Color.White else Color.Transparent)
                    .selectable(selected = selected, enabled = enabled, role = Role.RadioButton,
                        onClick = { if (!selected) onSelect(option) }),
                contentAlignment = Alignment.Center,
            ) {
                Text(label, color = if (enabled) AccountInk else MaterialTheme.colorScheme.onSurfaceVariant,
                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium)
            }
        }
    }
}

@Composable
internal fun GuestTripExample(onClose: () -> Unit) {
    BackHandler(onBack = onClose)
    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().verticalScroll(rememberScrollState())
        .padding(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        TextButton(onClick = onClose) { Text("返回探索") }
        Text("杭州 · 示例行程", color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
        Text("周末两天，慢走杭州", style = MaterialTheme.typography.headlineMedium, fontFamily = FontFamily.Serif)
        AppCard {
            Text("第 1 天 · 沿湖慢走", style = MaterialTheme.typography.titleMedium)
            Text("上午 · 湖滨步行街")
            Text("下午 · 杭州植物园")
            Text("傍晚 · 湖边休息")
        }
        AppCard {
            Text("第 2 天 · 茶园与古街", style = MaterialTheme.typography.titleMedium)
            Text("上午 · 龙井村")
            Text("下午 · 河坊街")
            Text("傍晚 · 自由安排")
        }
    }
}
