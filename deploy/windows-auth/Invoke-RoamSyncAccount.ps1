[CmdletBinding()]
param(
    [ValidateSet('Sync', 'Preflight', 'Migrate', 'Init', 'Checkpoints', 'Prepare', 'Api', 'Worker', 'Prune')]
    [string]$Action = 'Preflight',
    [string]$SourceRoot = 'E:\projects\RoamSync',
    [string]$RuntimeRoot = 'E:\projects\RoamSync-runtime',
    [string]$EnvFile,
    [string]$Uv = 'uv.exe',
    [string]$Python = '3.11',
    [ValidatePattern('^roamsync_demo_[a-z0-9_]{1,49}$')]
    [string]$DatabaseName = 'roamsync_demo_public',
    [ValidateRange(1, 65535)]
    [int]$PostgresPort = 5432,
    [ValidateRange(1024, 65535)]
    [int]$ApiPort = 8002
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$source = (Resolve-Path -LiteralPath $SourceRoot).ProviderPath.TrimEnd('\', '/')
$runtime = (Resolve-Path -LiteralPath $RuntimeRoot).ProviderPath.TrimEnd('\', '/')
$backend = Join-Path $source 'backend'
$accountRoot = Join-Path $runtime 'account'
$work = Join-Path $accountRoot 'work'
if (!$EnvFile) {
    $EnvFile = Join-Path $accountRoot 'private\account.env'
}
$envPath = (Resolve-Path -LiteralPath $EnvFile).ProviderPath
# uv's dotenv filename expansion treats backslashes as escapes on Windows.
$dotenvPath = $envPath.Replace('\', '/')
$separator = [IO.Path]::DirectorySeparatorChar
if ($runtime.Equals($source, [StringComparison]::OrdinalIgnoreCase) -or
    $runtime.StartsWith($source + $separator, [StringComparison]::OrdinalIgnoreCase) -or
    $envPath.StartsWith($source + $separator, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Runtime and account.env must be outside the source directory.'
}
if (!(Test-Path -LiteralPath (Join-Path $backend 'uv.lock') -PathType Leaf) -or
    !(Test-Path -LiteralPath (Join-Path $backend 'app\account_windows.py') -PathType Leaf)) {
    throw 'SourceRoot must point to the reviewed RoamSync account release.'
}

$uvPath = (Get-Command $Uv -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$environmentNames = '^(APP_ENV$|DATABASE_URL$|LANGGRAPH_DATABASE_URL$|ROAMSYNC_|PG[A-Z_]|UV_|PYTHONPATH$|PYTHONHOME$|VIRTUAL_ENV$|AMAP_|PLANNER_|TAVILY_|ALLOW_MAP_ESTIMATES$)'
$previousEnvironment = @{}
$environment = [Environment]::GetEnvironmentVariables('Process')
foreach ($name in $environment.Keys) {
    if ($name -match $environmentNames) {
        $previousEnvironment[$name] = [string]$environment[$name]
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
}

function Invoke-CheckedUv {
    param([string[]]$Arguments)
    & $uvPath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "RoamSync account step failed (uv exit $LASTEXITCODE)."
    }
}

function Invoke-AccountCommand {
    param([string[]]$Arguments)
    $uvArgs = @('run', '--project', $backend, '--directory', $work, '--env-file', $dotenvPath, '--locked', '--no-sync')
    Invoke-CheckedUv ($uvArgs + $Arguments)
}

function Invoke-DatabasePreflight {
    param([bool]$RequireActiveMarker)
    $marker = if ($RequireActiveMarker) { 'yes' } else { 'no' }
    Invoke-AccountCommand @('python', (Join-Path $PSScriptRoot 'verify-demo-database.py'),
        $DatabaseName, $PostgresPort.ToString(), $marker)
}

function Invoke-AccountMigration {
    Invoke-AccountCommand @('python', (Join-Path $PSScriptRoot 'verify-demo-database.py'),
        $DatabaseName, $PostgresPort.ToString(), 'no', $backend)
}

try {
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $accountRoot 'venv'
    $env:UV_CACHE_DIR = Join-Path $accountRoot 'uv-cache'
    $env:PYTHONPATH = $backend
    if ($Action -eq 'Sync') {
        New-Item -Path $work -ItemType Directory -Force | Out-Null
        Invoke-CheckedUv @('sync', '--project', $backend, '--directory', $work,
            '--locked', '--no-dev', '--no-python-downloads', '--python', $Python)
        return
    }

    if (!(Test-Path -LiteralPath $work -PathType Container) -or
        !(Test-Path -LiteralPath (Join-Path $env:UV_PROJECT_ENVIRONMENT 'Scripts\python.exe') -PathType Leaf)) {
        throw 'Run the Sync step first to prepare the isolated account runtime.'
    }
    if (Test-Path -LiteralPath (Join-Path $work '.env')) {
        throw 'Remove the unintended .env from the dedicated working directory before continuing.'
    }

    Invoke-AccountCommand @('python', '-m', 'app.account_windows', 'preflight')
    Invoke-DatabasePreflight ($Action -in @('Checkpoints', 'Api', 'Worker', 'Prune'))
    switch ($Action) {
        'Preflight' { }
        'Migrate' { Invoke-AccountMigration }
        'Init' { Invoke-AccountCommand @('python', '-m', 'app.auth', 'init-db') }
        'Checkpoints' { Invoke-AccountCommand @('python', '-m', 'app.account_windows', 'checkpoints') }
        'Prepare' {
            Invoke-AccountMigration
            Invoke-AccountCommand @('python', '-m', 'app.auth', 'init-db')
            Invoke-AccountCommand @('python', '-m', 'app.account_windows', 'checkpoints')
        }
        'Api' { Invoke-AccountCommand @('python', '-m', 'app.account_windows', 'api', '--port', $ApiPort.ToString()) }
        'Worker' { Invoke-AccountCommand @('python', '-m', 'app.account_windows', 'worker') }
        'Prune' { Invoke-AccountCommand @('python', '-m', 'app.auth', 'prune') }
    }
} finally {
    foreach ($name in @('UV_PROJECT_ENVIRONMENT', 'UV_CACHE_DIR', 'PYTHONPATH')) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    foreach ($name in $previousEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name], 'Process')
    }
}
