# Exact clean checkout, synthetic data only. Requires Docker Compose and Node/npm.
# Never removes the existing demo database or volumes. No native Python/uv needed.
param(
    [string]$OutputDirectory = "",
    [int]$FrontendPort = 3100
)
$ErrorActionPreference = "Stop"
if (-not $PSBoundParameters.ContainsKey("FrontendPort") -and $env:FRONTEND_PORT) {
    if ($env:FRONTEND_PORT -notmatch '^[1-9][0-9]{0,4}$') { throw "Invalid FRONTEND_PORT: $($env:FRONTEND_PORT)" }
    $FrontendPort = [int]$env:FRONTEND_PORT
}
if ($FrontendPort -lt 1 -or $FrontendPort -gt 65535) { throw "Invalid FrontendPort: $FrontendPort" }
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
$project = "reconcileops_drill_" + ([Guid]::NewGuid().ToString("N").Substring(0,12))
$names = @("APP_ENV","POSTGRES_USER","POSTGRES_DB","POSTGRES_PASSWORD","DATABASE_URL",
"COMPOSE_DATABASE_URL","JWT_SECRET","CSRF_SECRET","FRONTEND_PORT","FRONTEND_ORIGIN","LIVE_ENABLED",
"NEXT_TELEMETRY_DISABLED","E2E_FIXTURE","E2E_OUTPUT","E2E_FALLBACK_CONTROL","COMPOSE_FILE","COMPOSE_PROJECT_NAME")
$saved = @{}
foreach ($name in $names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name,"Process") }
$argsList = $null
$fixtureDir = $null
$output = $null
function Check-Exit([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed with exit $LASTEXITCODE" }
}
function Invoke-Native([scriptblock]$Command, [string]$LogFile = "") {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if ($LogFile) {
            & $Command 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath $LogFile
        } else {
            & $Command 2>&1 | ForEach-Object { $_.ToString() }
        }
    } finally {
        $ErrorActionPreference = $prev
    }
}
try {
    $head = (git rev-parse HEAD).Trim()
    Check-Exit "git revision"
    $dirty = git status --porcelain --untracked-files=normal
    Check-Exit "git status"
    if ($dirty) { throw "Use a fresh clean checkout. No existing work will be modified." }
    if (!$OutputDirectory) { $OutputDirectory = Join-Path ([IO.Path]::GetTempPath()) $project }
    if (Test-Path $OutputDirectory) { throw "Refuse existing output directory" }
    $output = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
    if ($output.StartsWith((Resolve-Path $root).Path + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) {
        throw "Output must be outside the checkout"
    }
    $head | Set-Content (Join-Path $output "candidate-sha.txt")
    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (!$npm) { $npm = Get-Command npm -ErrorAction Stop }
    $node = (node --version).Trim()
    Check-Exit "Node version"
    if ($node -ne "v24.20.0") { throw "Expected tested Node v24.20.0; observed $node" }
    docker info --format '{{.ServerVersion}}' | Set-Content (Join-Path $output "docker-version.txt")
    Check-Exit "Docker daemon"
    # The frontend is loopback-only. Refuse an occupied port instead of stopping any service.
    $probe = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback,$FrontendPort)
    try { $probe.Start() } catch { throw "Port $FrontendPort is occupied; close your own service before this drill." } finally { $probe.Stop() }
    # Independent backend/ML run in its own isolated Compose network and volume.
    & (Join-Path $PSScriptRoot "local_backend_ci.ps1") -OutputDirectory (Join-Path $output "backend")
    $env:APP_ENV = "test"
    $env:POSTGRES_USER = "reconcileops"
    $env:POSTGRES_DB = "reconcileops_test_" + ([Guid]::NewGuid().ToString("N").Substring(0,12))
    $env:POSTGRES_PASSWORD = [Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N")
    $env:JWT_SECRET = [Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N")
    $env:CSRF_SECRET = [Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N")
    $env:COMPOSE_DATABASE_URL = "postgresql+psycopg://reconcileops:$($env:POSTGRES_PASSWORD)@db:5432/$($env:POSTGRES_DB)"
    $env:DATABASE_URL = $env:COMPOSE_DATABASE_URL
    $env:FRONTEND_PORT = "$FrontendPort"
    $env:FRONTEND_ORIGIN = "http://127.0.0.1:$FrontendPort"
    $env:LIVE_ENABLED = "false"
    $env:NEXT_TELEMETRY_DISABLED = "1"
    $env:E2E_FALLBACK_CONTROL = "false"
    $env:E2E_OUTPUT = Join-Path $output "browser"
    $argsList = @("-p",$project,"-f","docker-compose.yml","-f","docker-compose.app.yml","-f","docker-compose.local-app.yml")
    Invoke-Native { docker compose @argsList config --quiet }
    Check-Exit "Compose config"
    Invoke-Native { docker compose @argsList build } (Join-Path $output "compose-build.log")
    Check-Exit "Compose build"
    Invoke-Native { docker compose @argsList up -d --wait --wait-timeout 180 }
    Check-Exit "Four healthy services"
    docker compose @argsList ps --format json | Set-Content (Join-Path $output "compose-services.json")
    Check-Exit "Compose state"
    $rev = (docker compose @argsList exec -T db psql -U reconcileops -d $env:POSTGRES_DB -Atc "SELECT version_num FROM alembic_version").Trim()
    Check-Exit "DB revision"
    if ($rev -ne "0008_reset_scope") { throw "Unexpected migration revision: $rev" }
    $rev | Set-Content (Join-Path $output "migration.txt")
    Invoke-Native { docker compose @argsList exec -T worker python -m app.worker --healthcheck }
    Check-Exit "Worker heartbeat"
    # Create ephemeral credentials inside the disposable API container, copy only to a new temp folder.
    Invoke-Native { docker compose @argsList exec -T api mkdir -m 700 /tmp/reconcileops-fixture }
    Check-Exit "Fixture directory"
    Invoke-Native { docker compose @argsList exec -T api python -m scripts.browser_fixture create /tmp/reconcileops-fixture/fixture.json }
    Check-Exit "Synthetic fixture"
    $fixtureDir = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ($project + "_credentials"))).FullName
    Invoke-Native { docker compose @argsList cp api:/tmp/reconcileops-fixture/. $fixtureDir }
    Check-Exit "Copy synthetic fixture"
    $env:E2E_FIXTURE = Join-Path $fixtureDir "fixture.json"
    if (!(Test-Path $env:E2E_FIXTURE)) { throw "Fixture copy missing" }
    Push-Location (Join-Path $root "frontend")
    try {
        Invoke-Native { & $npm.Source ci }
        Check-Exit "Frontend exact lock"
        Invoke-Native { & $npm.Source run lint }
        Check-Exit "Frontend lint"
        Invoke-Native { & $npm.Source test }
        Check-Exit "Frontend unit tests"
        Invoke-Native { & $npm.Source run build }
        Check-Exit "Frontend build"
        Invoke-Native { & $npm.Source audit --audit-level=high }
        Check-Exit "Frontend dependency audit"
    } finally { Pop-Location }
    Push-Location (Join-Path $root "frontend/e2e")
    try {
        Invoke-Native { & $npm.Source ci }
        Check-Exit "Playwright exact lock"
        Invoke-Native { & $npm.Source exec -- playwright install chromium }
        Check-Exit "Chromium installation"
        Invoke-Native { & $npm.Source test } (Join-Path $output "browser.log")
        Check-Exit "Browser integration"
    } finally { Pop-Location }
    Invoke-Native { docker compose @argsList exec -T api python -m scripts.browser_fixture verify /tmp/reconcileops-fixture/fixture.json } (Join-Path $output "sql-verification.log")
    Check-Exit "Independent persisted SQL verification"
    $after = git status --porcelain --untracked-files=normal
    Check-Exit "Final git status"
    if ($after) { throw "Verification changed tracked or unignored files; inspect before acceptance." }
    "PASS" | Set-Content (Join-Path $output "drill-verdict.txt")
    Write-Host "Clean candidate drill PASS: $output"
    Write-Host "This is runtime evidence only; independent developer exercise and human review remain separate."
} finally {
    if ($argsList) { Invoke-Native { docker compose @argsList down } }
    if ($fixtureDir -and (Test-Path $fixtureDir)) {
        # Remove only the exact new synthetic credential directory created above.
        Remove-Item -LiteralPath $fixtureDir -Recurse -Force
    }
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$saved[$name],"Process") }
    Pop-Location
}
