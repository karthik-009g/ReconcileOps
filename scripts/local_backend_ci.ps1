# Run from a clean candidate checkout in PowerShell. Docker required.
# This is a local execution helper, not evidence of the developer's independent exercise.
param([string]$OutputDirectory = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
$names = @("POSTGRES_USER","POSTGRES_DB","POSTGRES_PASSWORD","LOCAL_CI_DATABASE_URL","LOCAL_CI_OUTPUT")
$saved = @{}
foreach ($name in $names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name,"Process") }
$project = "reconcileops_verify_" + ([Guid]::NewGuid().ToString("N").Substring(0,12))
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
    $dirty = git status --porcelain
    Check-Exit "git status"
    if ($dirty) { throw "Use a fresh clean checkout; existing changes are not modified." }
    if (!$OutputDirectory) { $OutputDirectory = Join-Path ([IO.Path]::GetTempPath()) $project }
    if (Test-Path $OutputDirectory) { throw "Refuse existing output directory" }
    $output = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
    $rootPath = (Resolve-Path $root).Path
    if ($output.StartsWith($rootPath + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) {
        throw "Output must be outside the candidate checkout"
    }
    $env:POSTGRES_USER = "reconcileops"
    $env:POSTGRES_DB = "reconcileops_test"
    $env:POSTGRES_PASSWORD = ([Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N"))
    $env:LOCAL_CI_DATABASE_URL = "postgresql+psycopg://reconcileops:$($env:POSTGRES_PASSWORD)@db:5432/reconcileops_test"
    $env:LOCAL_CI_OUTPUT = $output
    $argsList = @("-p",$project,"-f","docker-compose.yml","-f","docker-compose.local-ci.yml")
    $head | Set-Content (Join-Path $output "candidate-sha.txt")
    Invoke-Native { docker compose @argsList config --quiet }
    Check-Exit "Compose config"
    Invoke-Native { docker compose @argsList build checks }
    Check-Exit "Verification image build"
    Invoke-Native { docker compose @argsList up -d --wait --wait-timeout 120 db }
    Check-Exit "Isolated database"
    Invoke-Native { docker compose @argsList run --rm --no-deps checks } (Join-Path $output "backend.log")
    Check-Exit "Backend verification"
    Write-Host "Local backend evidence: $output"
    Write-Host "Independent developer exercise and browser/Compose verification remain separate."
} finally {
    if ($argsList) { Invoke-Native { docker compose @argsList down } }
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$saved[$name],"Process") }
    Pop-Location
}
