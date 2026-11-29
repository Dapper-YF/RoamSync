# RoamSync Windows Server 公网账号测试版

在 Windows Server 的 RDP 会话执行本手册。公网入口为 `https://<已批准的地址>/roamsync/`，路径小写。Nginx 沿用共享实例。Web 静态服务、API、PostgreSQL 分别使用 `127.0.0.1:3002`、`127.0.0.1:8002`、`127.0.0.1:5432`。公网 HTTPS 就绪前，旧系统继续使用原内网 HTTP 入口和 `roamsync` 数据库。切换后，复用的 3002 和 8002 端口由账号版接管，旧数据库与运行树用于回退。

账号版限于测试。注册支持邮箱及中国大陆手机号，Web 验证码框预填 `111111`，提交时自动获取服务器挑战。联系方式仍未验证。注册及 AI 默认关闭，公网账号暂不支持自助找回。验收一律使用合成资料。

## 1. 备份当前部署

在管理员 PowerShell 中核对共享 Nginx 的程序、`-p`、`-c`、绑定地址、当前 `/roamsync/` 配置和 `3002` 监听者。检查旧任务使用的运行账户及目录。如果旧任务也指向要更新的源码或虚拟环境，要保留旧运行树和依赖，或者将新版部署到独立的受审查版本目录并显式传入 `-SourceRoot`。先确认运行账户能读取新版文件、运行 Python 3.11 和 `uv.exe`。

```powershell
$Source = 'E:\projects\RoamSync'
$Runtime = 'E:\projects\RoamSync-runtime'
$Account = Join-Path $Runtime 'account'
$Deploy = Join-Path $Source 'deploy\windows-auth'
$Helper = Join-Path $Deploy 'Invoke-RoamSyncAccount.ps1'
$Profile = Join-Path $Account 'private\account.env'
$Backup = Join-Path $Runtime ("release-backup\" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $Backup -Force | Out-Null
# 收紧备份目录 ACL 后再保存文件。旧配置或数据可能含敏感信息。
$Legacy = foreach ($Name in @('RoamSync-API', 'RoamSync-Worker')) {
    $Task = Get-ScheduledTask -TaskName $Name -ErrorAction Stop
    if (@($Task).Count -ne 1) { throw "Task name is ambiguous: $Name" }
    Export-ScheduledTask -TaskName $Task.TaskName -TaskPath $Task.TaskPath |
        Out-File -LiteralPath (Join-Path $Backup "$Name.xml") -Encoding Unicode
    $Task
}
$Legacy | Select-Object TaskName, TaskPath, State
Get-NetTCPConnection -State Listen -LocalPort 80,443,3002,8002,5432 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
```

同时备份共享 Nginx 实际使用的主配置和相关 include、旧 Web 静态构建及版本标识。任务 XML 不保存运行账户密码。若旧任务以密码登录，恢复定义时由管理员提供原凭据。

## 2. 验证旧库备份，建立独立新库

以下命令用授权备份、建库的 PostgreSQL 管理账号执行。密码由 PostgreSQL 客户端交互询问，或从 ACL 受限的 `PGPASSFILE` 读取。

```powershell
$Pg = '<PostgreSQL bin 目录>'
$PgOperator = '<授权备份和建库的 PostgreSQL 角色>'
$DbOptions = @('-h', '127.0.0.1', '-p', '5432', '-U', $PgOperator)
$OldDump = Join-Path $Backup 'roamsync-before-accounts.dump'
& (Join-Path $Pg 'pg_dump.exe') @DbOptions -d roamsync -Fc -f $OldDump
if ($LASTEXITCODE -ne 0) { throw 'Legacy database backup failed' }
& (Join-Path $Pg 'pg_restore.exe') --list $OldDump | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Legacy archive cannot be read' }
Get-FileHash -LiteralPath $OldDump -Algorithm SHA256

$Scratch = 'roamsync_rehearsal_' + (Get-Date -Format 'yyyyMMddHHmmss')
& (Join-Path $Pg 'createdb.exe') @DbOptions $Scratch
if ($LASTEXITCODE -ne 0) { throw 'Scratch database must be new' }
& (Join-Path $Pg 'pg_restore.exe') @DbOptions --single-transaction --exit-on-error --no-owner --no-privileges -d $Scratch $OldDump
if ($LASTEXITCODE -ne 0) { throw 'Scratch restore failed' }
& (Join-Path $Pg 'psql.exe') @DbOptions -d $Scratch -v ON_ERROR_STOP=1 -c 'SELECT current_database(), (SELECT count(*) FROM trips) AS trips, (SELECT count(*) FROM assistant_sessions) AS chats;'
if ($LASTEXITCODE -ne 0) { throw 'Scratch backup verification failed' }
```

在管理账号的 `psql` 中创建角色和**空测试库**。为角色设置独立密码。确认它没有旧库的业务表权限，5432 仅监听本机。可调整新库名的后缀，保持 `roamsync_demo_` 前缀并同步设置脚本 `-DatabaseName`。

```sql
CREATE ROLE roamsync_demo_service LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
\password roamsync_demo_service
CREATE DATABASE roamsync_demo_public OWNER roamsync_demo_service;
```

## 3. 准备账号版

将 [account.env.example](account.env.example) 复制到 `E:\projects\RoamSync-runtime\account\private\account.env`。限制 ACL，使其只对管理员和账号服务运行账户可读。数据库 URI 密码按 URL 转义，`ROAMSYNC_AUTH_SECRET` 用至少 32 字节的独立随机秘密。`ROAMSYNC_AUTH_PUBLIC_ORIGIN` 写客户端实际访问的 HTTPS 源，例如 `https://<公网IPv4>`，不带路径。`LANGGRAPH_DATABASE_URL` 留空即可使用同库，显式填写时必须指向同一主机、端口、数据库和角色。

| 配置 | 现场准备 |
| --- | --- |
| `ROAMSYNC_AUTH_MODE`、`ROAMSYNC_AUTH_BASE_PATH` | `public_demo`、`/roamsync` |
| `ROAMSYNC_AUTH_REGISTRATION_ENABLED`、`ROAMSYNC_PUBLIC_AI_ENABLED` | 初始均为 `0`，通过各自验收后再打开 |
| `AMAP_REST_KEY` | 高德地图 Web 服务测试 Key。Web JS 和 Android SDK 分别使用对应的高德 Key 和限制 |
| `PLANNER_PROVIDER`、`PLANNER_BASE_URL`、`PLANNER_MODEL`、`PLANNER_API_KEY` | 使用已有 GLM 的 OpenAI 兼容接口时设 `PLANNER_PROVIDER=openai`，其余填批准的测试端点、模型实际名称与额度 |
| 事务邮件、短信与回调 | 目前尚未选择投递厂商。预留标准 SMTP、发件人 `no-reply@example.invalid`、大陆短信签名和模板 ID，以及正式 HTTPS 重置回跳 `/roamsync/password/reset`。这些变量仅记录在 [verification.future.env.example](verification.future.env.example)，测试程序不读取 |
| 第三方登录预留 | 若下一期采用微信开放平台，分别申请网站与 Android 应用标识。网站授权回调预留为 `https://<批准地址>/roamsync/api/v1/auth/oauth/wechat/callback`，变量见同一模板。当前测试版无第三方回调接口 |

```powershell
$Uv = (Get-Command uv.exe -CommandType Application).Source
$Launch = @{ SourceRoot = $Source; RuntimeRoot = $Runtime; EnvFile = $Profile; Uv = $Uv }
& $Helper @Launch -Action Sync
& $Helper @Launch -Action Preflight
& $Helper @Launch -Action Prepare
```

脚本创建独立 venv，不复用旧任务的运行环境。`Prepare` 依次执行 Alembic、测试库标记初始化和 LangGraph checkpoint 初始化。也可分别运行 `Migrate`、`Init`、`Checkpoints`，或用 `Prune` 清理过期验证与会话记录。每次数据库操作前确认实际的 PostgreSQL 与 LangGraph 连接，未初始化却含私人数据的目标会被拒绝。先解决报错再进行下一步。

## 4. 构建客户端、接入 HTTPS、切换任务

**Web。** 在构建机从锁文件安装并构建。需要高德底图时，按测试入口提供 `VITE_AMAP_WEB_KEY` 和 `VITE_AMAP_SECURITY_CODE`。将经过验证的 `dist` 内容发布到 `E:\projects\RoamSync-runtime\account\www\roamsync\`。已有站点在 3002 上时，在约定窗口更换静态目录和 SPA fallback，保留旧目录。没有监听时可用 [web-3002.conf](web-3002.conf) 启动单独静态实例。

```powershell
Push-Location (Join-Path $Source 'web')
try {
    $env:VITE_ROAMSYNC_ACCOUNTS = 'true'
    $env:VITE_ROAMSYNC_BASE = '/roamsync/'
    pnpm install --frozen-lockfile
    if ($LASTEXITCODE -ne 0) { throw 'Web dependency installation failed' }
    pnpm build
    if ($LASTEXITCODE -ne 0) { throw 'Web build failed' }
} finally {
    Pop-Location
    Remove-Item Env:VITE_ROAMSYNC_ACCOUNTS, Env:VITE_ROAMSYNC_BASE -ErrorAction SilentlyContinue
}
```

**Android。** 在受控构建机设置 `ANDROID_ACCOUNT_MODE=true`、`ANDROID_API_BASE_URL=https://<批准地址>/roamsync/`，从受控来源注入 `ANDROID_SIGNING_STORE_FILE`、`ANDROID_SIGNING_STORE_PASSWORD`、`ANDROID_SIGNING_KEY_ALIAS`、`ANDROID_SIGNING_KEY_PASSWORD`，再从 `android` 运行 `.\gradlew.bat assembleRelease`。高德平台配置应匹配 `com.roamsync.app.accounttest` 及实际签名指纹。用 SDK 的 `apksigner verify --print-certs` 验签并记录 APK SHA256。

**HTTPS。** 先确定外部入口及证书。如果已有得到批准且可验证的 HTTPS 站点，沿用其证书。裸 IP 首次配置时，由入口负责人确认外网 80 和 443 可达。为 80 的公网 server 配置 `/.well-known/acme-challenge/`，WebRoot 指向 `E:/projects/RoamSync-runtime/account/acme`。用同一 Posh-ACME 账户在 staging 验证签发，然后申请生产 IP 证书。

```powershell
$PublicIP = '<批准的公网 IP>'
$AcmeRoot = Join-Path $Account 'acme'
$PluginArgs = @{ WRPath = $AcmeRoot }
New-PACertificate $PublicIP -DirectoryUrl LE_STAGE -Profile shortlived -Plugin WebRoot -PluginArgs $PluginArgs -AcceptTOS
$ProductionCert = New-PACertificate $PublicIP -DirectoryUrl LE_PROD -Profile shortlived -Plugin WebRoot -PluginArgs $PluginArgs -AcceptTOS
```

配置 Nginx 证书链和私钥，私钥只允许管理员及 Nginx 读取。用相同 Posh-ACME 账户创建每 6 小时的续期任务，执行 `Set-PAServer LE_PROD` 与 `Submit-Renewal -MainDomain $PublicIP`。发现新证书后先检查 IP SAN 与有效期，保留上版证书及配置，执行 `nginx -t` 成功才 reload。续期失败告警，外部检查在证书剩余 48 小时时告警。现有内网 HTTP 继续按旧用途运行。 [Let’s Encrypt IP 证书](https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability) · [Posh-ACME WebRoot](https://poshac.me/docs/v4/Plugins/WebRoot/)

**Nginx。** 只在已批准的 HTTPS server 中加入 [roamsync.locations.conf](roamsync.locations.conf)。代理将 `/roamsync/api/` 交给本机 8002，转发实际的 `$scheme`，清除旧身份注入头。若另有上游 TLS 终止，先确认两层入口的信任配置，账号路由默认拒绝到达共享 Nginx 的 HTTP。切换后，旧 HTTP `/roamsync/` 只把 GET 和 HEAD 跳转到已批准的 HTTPS，其他方法返回 404。可参考 [roamsync.http-redirect.conf.example](roamsync.http-redirect.conf.example)，将其中的预留地址换成实际入口。删除旧 HTTP 中专用于 RoamSync 的 `/api/` 代理别名和 `X-RoamSync-Access` 注入，保留其他应用的路由。使用正在运行的 Nginx 程序与原 `-p`、`-c` 参数做 `-t` 和 reload。API 代理关闭原始请求和可能附带坐标的代理错误日志，以健康检查和汇总计数监控。

**计划任务。** 创建新版 `RoamSync-Account-API`、`RoamSync-Account-Worker`。分别运行下面脚本参数，换成绝对 `uv.exe` 路径。设置开机运行、失败重启、禁止并发并取消长任务执行时限。必要时用同样方式新增每日 `Prune`。运行账户须能写独立缓存目录、读取账号环境文件及执行 venv。

```text
-NoProfile -NonInteractive -File "E:\projects\RoamSync\deploy\windows-auth\Invoke-RoamSyncAccount.ps1" -Action Api -Uv "<uv.exe绝对路径>"
-NoProfile -NonInteractive -File "E:\projects\RoamSync\deploy\windows-auth\Invoke-RoamSyncAccount.ps1" -Action Worker -Uv "<uv.exe绝对路径>"
```

在切换窗口停止旧任务后启动新版。不停共享 PostgreSQL 和 Nginx 的其他站点。若 3002 使用同一监听者，此时切换静态路径和 HTTPS include。

```powershell
foreach ($Task in $Legacy) {
    Disable-ScheduledTask -TaskName $Task.TaskName -TaskPath $Task.TaskPath | Out-Null
    Stop-ScheduledTask -TaskName $Task.TaskName -TaskPath $Task.TaskPath
}
if (Get-NetTCPConnection -State Listen -LocalPort 8002 -ErrorAction SilentlyContinue) {
    throw 'Port 8002 is still in use. Identify the listener before continuing.'
}
Start-ScheduledTask -TaskName 'RoamSync-Account-API'
$Ready = $false
for ($Attempt = 0; $Attempt -lt 30 -and !$Ready; $Attempt++) {
    try {
        Invoke-RestMethod 'http://127.0.0.1:8002/health/ready' -TimeoutSec 2 -ErrorAction Stop | Out-Null
        $Ready = $true
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (!$Ready) { throw 'The account API did not become ready. Keep the endpoint in maintenance.' }
Start-ScheduledTask -TaskName 'RoamSync-Account-Worker'
# 检验共享 Nginx -t 成功后 reload。
```

## 5. 验收与回退

1. 从服务器检查 3002 的 `/roamsync/login` 与 8002 的 `/health/ready`。从外网 Web 和 Android 实机检查 HTTPS、深链接刷新、资源和 API。`https://<公网地址>/roamsync/api/v1/auth/me` 初始返回游客、注册关闭、找回关闭。
2. 游客能看探索、地图、路线和示例，个人行程返回 401。传入旧 `X-RoamSync-Access` 头仍是 401，旧 `device-pairing`、`device-sessions` 不可用。技术日志排除完整查询参数及密码、Cookie、Bearer、精确坐标和聊天正文。
3. 小范围验收时设置 `ROAMSYNC_AUTH_REGISTRATION_ENABLED=1` 并重启账号任务。测试邮箱和手机号注册、同账号 Web 与 Android 接续、A/B 不能互读互写，Cookie 含 `Secure`、`HttpOnly`、`SameSite`，路径 `/roamsync/`。注销后原 Cookie 或令牌失效，过期后回到正确页面。
4. 完成 P2 十二项留证，包括找回入口、回车、字段报错、账号保留、显隐、加载禁用、回来源、自动填充、移动键盘、日志脱敏、HTTPS、会话过期。公网找回限制和隔离环境重置分别记录。按需启用 AI 验证流式响应、配额与 Worker 重启，再开放公共注册。

回退第一步是在公网 HTTPS 站点把 RoamSync 路由换为 [维护配置](roamsync.https-maintenance.conf)，去除公网旧 `/api/` 别名。通过 `nginx -t`、reload 后，从外网确认 `/roamsync/` 和其 API 为 503，才允许旧进程重新监听 8002。关闭注册并停止账号任务。备份新测试库并保留两个数据库。恢复旧运行树和静态路径，确认 8002 已释放。需要恢复原系统时，只在原有访问限制的内网站点恢复旧配置。旧任务定义如被修改，用前面的 XML 恢复并核对运行账户。回退不需要 Alembic downgrade。

```powershell
foreach ($Name in @('RoamSync-Account-API', 'RoamSync-Account-Worker')) {
    Disable-ScheduledTask -TaskName $Name | Out-Null
    Stop-ScheduledTask -TaskName $Name
}
# 公网处于维护状态后，只恢复旧版的内网配置、静态路径和运行树。
foreach ($Task in $Legacy) {
    Enable-ScheduledTask -TaskName $Task.TaskName -TaskPath $Task.TaskPath | Out-Null
}
Start-ScheduledTask -TaskName 'RoamSync-API'
# 检查旧 API 就绪后。
Start-ScheduledTask -TaskName 'RoamSync-Worker'
```

## 6. 历史归属演练

只在先前恢复的 `roamsync_rehearsal_*` 副本运行。创建 ACL 受限的独立 `rehearsal.env`，其中 `DATABASE_URL` 指向该副本，使用已授权的演练角色。设置 `APP_ENV=test`，不填公网账号或投递配置。以下脚本先核对应用配置和 PostgreSQL 实际连接，再升级副本。使用本机已完成依赖安装的账号版 venv。副本不写账号测试库标记，也不启用公网服务。

```powershell
$RehearsalEnv = (Join-Path $Account 'private\rehearsal.env').Replace('\', '/')
$env:UV_PROJECT_ENVIRONMENT = Join-Path $Account 'venv'
Remove-Item Env:DATABASE_URL, Env:LANGGRAPH_DATABASE_URL -ErrorAction SilentlyContinue
$ReviewMigration = @'
import re
import sys
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.config import get_settings
name = sys.argv[1]
url = make_url(get_settings().database_url)
if not re.fullmatch(r"roamsync_rehearsal_[a-z0-9_]+", name) or url.database != name:
    raise SystemExit("Select the restored rehearsal database explicitly.")
with create_engine(url, hide_parameters=True).connect() as connection:
    if connection.scalar(text("SELECT current_database()")) != name:
        raise SystemExit("The server returned the wrong rehearsal database.")
command.upgrade(Config(str(Path("alembic.ini").resolve())), "head")
'@
Push-Location (Join-Path $Source 'backend')
try {
    $ReviewMigration | & $Uv run --no-sync --locked --env-file $RehearsalEnv python - $Scratch
    if ($LASTEXITCODE -ne 0) { throw 'Scratch migration failed' }
} finally { Pop-Location }
```

在副本内预建明确指定的占位账号。下面 SQL 通过 `psql -d $Scratch -v ON_ERROR_STOP=1` 运行，返回的 ID 填入 [ownership-manifest.example.json](ownership-manifest.example.json) 的副本。清单还须包含确认过的记录 ID、旧所有者标识和实际演练库名，存于受限目录。占位账号只用于验证数据归属。

```sql
DO $$
BEGIN
    IF current_database() !~ '^roamsync_rehearsal_[a-z0-9_]+$' THEN
        RAISE EXCEPTION 'Use the restored rehearsal database';
    END IF;
END $$;
INSERT INTO auth_accounts
    (id, kind, identifier, password_hash, verified, test_account, created_at, terms_accepted_at)
VALUES
    (gen_random_uuid(), 'email', 'rehearsal-owner@example.test', '!login-disabled', FALSE, TRUE, now(), now())
RETURNING id;
```

```powershell
Push-Location (Join-Path $Source 'backend')
try {
    & $Uv run --no-sync --locked --env-file $RehearsalEnv python -m app.account_rehearsal '<受限目录\ownership-manifest.json>'
    if ($LASTEXITCODE -ne 0) { throw 'Ownership review failed' }
    # 审核数量和行程组，确认仍连接副本后再演练写入。
    & $Uv run --no-sync --locked --env-file $RehearsalEnv python -m app.account_rehearsal '<受限目录\ownership-manifest.json>' --apply
    if ($LASTEXITCODE -ne 0) { throw 'Ownership rehearsal failed' }
} finally { Pop-Location }
```

重复运行并核对结果。母行程及其对话作为完整组确认，未确认的记录继续隔离。接入真实邮箱或手机号验证、找回渠道后，先让**经指定并确认拥有旧资料的正式账号**完成身份验证，再在单独发布中将核准记录归入该账号。公网测试账号和测试资料留在测试库。演练工具只允许操作恢复副本。
