[CmdletBinding()]
param([switch]$Recreate, [string]$ReleaseRef, [switch]$WebOnly, [switch]$NoBuild)

$ErrorActionPreference = 'Stop'
$sourceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($sourceRoot.TrimEnd('\') -ine 'E:\Study\RoamSync') {
    throw 'Official deployment must run from E:\Study\RoamSync.'
}
$composePath = Join-Path $sourceRoot 'compose.yaml'
$settingsPath = Join-Path $sourceRoot '.env'
if (-not (Test-Path -LiteralPath $settingsPath)) { throw 'Missing official .env file.' }
$settings = [IO.File]::ReadAllText($settingsPath)
$secretLine = '(?m)^[ \t]*ROAMSYNC_AUTH_SECRET=[^\r\n]*'
$secretIsBlank = '(?m)^[ \t]*ROAMSYNC_AUTH_SECRET=[ \t]*(?:""|''''|#[^\r\n]*)?\r?$'
if ($settings -notmatch $secretLine -or $settings -match $secretIsBlank) {
    $secretBytes = New-Object byte[] 32
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $random.GetBytes($secretBytes) } finally { $random.Dispose() }
    $secret = [Convert]::ToBase64String($secretBytes)
    if ($settings -match $secretLine) {
        $settings = $settings -replace $secretLine, "ROAMSYNC_AUTH_SECRET=$secret"
        [IO.File]::WriteAllText($settingsPath, $settings, [Text.UTF8Encoding]::new($false))
    } else {
        [IO.File]::AppendAllText($settingsPath, "`nROAMSYNC_AUTH_SECRET=$secret`n", [Text.UTF8Encoding]::new($false))
    }
}
# Prevent inherited app settings from silently overriding the official .env.
foreach ($line in [IO.File]::ReadAllLines($settingsPath)) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=') {
        Remove-Item -LiteralPath ('Env:' + $Matches[1]) -ErrorAction SilentlyContinue
    }
}
$composeArgs = @('compose', '--project-directory', $sourceRoot, '--env-file', $settingsPath,
    '-p', 'roamsync', '-f', $composePath)
& docker @composeArgs config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Official Compose configuration is invalid.' }
Write-Output 'Building and starting the official source. Existing database data is preserved.'
$upArgs = @('up', '-d', '--build', '--wait', '--wait-timeout', '180')
if ($NoBuild) { $upArgs = @('up', '-d', '--no-build', '--wait', '--wait-timeout', '180') }
if ($WebOnly -and $ReleaseRef) { throw 'WebOnly cannot be combined with ReleaseRef.' }
if ($ReleaseRef) {
    $commit = (& git -C $sourceRoot rev-parse --verify ($ReleaseRef + '^{commit}')).Trim()
    if ($LASTEXITCODE -ne 0 -or $commit -notmatch '^[a-f0-9]{40}$') { throw 'Invalid release commit.' }
    $suffix = $commit.Substring(0, 12)
    foreach ($component in @('api', 'web')) {
        & docker image inspect --format '{{.Id}}' "roamsync-${component}:$suffix"
        if ($LASTEXITCODE -ne 0) { throw 'Build the fixed release images before deployment.' }
    }
    foreach ($service in @('api', 'agent-worker', 'agent-checkpoint-init')) {
        & docker image tag "roamsync-api:$suffix" "roamsync-${service}:latest"
        if ($LASTEXITCODE -ne 0) { throw 'Failed to bind fixed backend release image.' }
    }
    & docker image tag "roamsync-web:$suffix" 'roamsync-web:latest'
    if ($LASTEXITCODE -ne 0) { throw 'Failed to bind fixed Web release image.' }
    $upArgs = @('up', '-d', '--no-build', '--wait', '--wait-timeout', '180')
}
if ($Recreate) { $upArgs += '--force-recreate' }
if ($WebOnly) { $upArgs += @('--no-deps', 'web') }
& docker @composeArgs @upArgs
if ($LASTEXITCODE -ne 0) { throw 'Docker build or startup failed.' }
if (-not $WebOnly) { & (Join-Path $PSScriptRoot 'verify-roamsync.ps1') -SourceRef $ReleaseRef }
Write-Output 'Ready: http://127.0.0.1:3000'
