# T01: read-only checkout proof with an explicitly opted-in disposable tool container.
# Run from the clean local engineering checkout. Does not pull, change host Python,
# mount host directories, touch application databases, or install host packages.
param(
    [string]$ToolImage = 'python:3.12-slim',
    [switch]$InstallUvInContainer
)
$ErrorActionPreference = 'Stop'
$script:Failures = 0
function Check-Native {
    param([string]$Exe, [string[]]$Argv)
    Write-Output ("CHECK: {0} {1}" -f $Exe, ($Argv -join ' '))
    if (-not (Get-Command $Exe -ErrorAction SilentlyContinue)) {
        Write-Output 'EXIT: 127 (not found)'
        $script:Failures++
        return
    }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Exe @Argv 2>&1 | ForEach-Object { $_.ToString() }
        $code = $LASTEXITCODE
        Write-Output "EXIT: $code"
        if ($code -ne 0) { $script:Failures++ }
    } catch {
        Write-Output 'EXIT: 1 (command failed)'
        $script:Failures++
    } finally {
        $ErrorActionPreference = $prevEap
    }
}
function Check-Clean {
    param([string]$Phase)
    $rows = @(git status --porcelain --untracked-files=normal)
    $code = $LASTEXITCODE
    Write-Output "GIT_STATUS_$Phase EXIT: $code; changed/untracked entries: $($rows.Count)"
    if ($code -ne 0 -or $rows.Count -ne 0) { $script:Failures++ }
}
Write-Output ("UTC_START: " + [DateTime]::UtcNow.ToString('o'))
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Write-Output 'Git missing'; exit 1 }
$root = git rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0) { Write-Output 'Not a Git checkout'; exit 1 }
if ([IO.Path]::GetFullPath((Get-Location).Path) -ne [IO.Path]::GetFullPath($root)) {
    Write-Output 'Run from the repository root'; exit 1
}
$head = git rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $head -notmatch '^[0-9a-f]{40}$') { exit 1 }
Write-Output "HEAD: $head"
Check-Native -Exe git -Argv @('branch','--show-current')
Check-Clean -Phase BEFORE
foreach ($name in @('.env','.env.local','.venv/example','artifacts/private/example','private.key')) {
    Check-Native -Exe git -Argv @('check-ignore','--no-index','--',$name)
}
Check-Native -Exe git -Argv @('--version')
Check-Native -Exe node -Argv @('--version')
Check-Native -Exe npm.cmd -Argv @('--version')
Check-Native -Exe docker -Argv @('--version')
Check-Native -Exe docker -Argv @('compose','version')
Check-Native -Exe docker -Argv @('info','--format','{{.ServerVersion}}')
$drive = Get-PSDrive -Name ((Get-Location).Drive.Name)
Write-Output ("Disk free GiB: {0:N2}" -f ($drive.Free / 1GB))
if ($InstallUvInContainer) {
    # Explicit opt-in: install pinned uv only inside a disposable container.
    # Image must already exist locally; package download may need network.
    Check-Native -Exe docker -Argv @('image','inspect','--format','{{.Id}} {{json .RepoDigests}}',$ToolImage)
    Check-Native -Exe docker -Argv @('run','--rm','--pull=never','--entrypoint','sh',$ToolImage,
        '-ec',"python --version; python -c 'import sys; assert sys.version_info[:2] == (3, 12)'; pip install --no-cache-dir uv==0.13.10; uv --version")
} else {
    Write-Output 'Container toolchain not checked: use -InstallUvInContainer to explicitly permit a disposable package install.'
    $script:Failures++
}
Check-Clean -Phase AFTER
$after = git rev-parse HEAD
$code = $LASTEXITCODE
Write-Output "HEAD_UNCHANGED: $($code -eq 0 -and $after -eq $head)"
if ($code -ne 0 -or $after -ne $head) { $script:Failures++ }
Write-Output ("UTC_END: " + [DateTime]::UtcNow.ToString('o'))
Write-Output "Failed prerequisite checks: $script:Failures"
if ($script:Failures -ne 0) { Write-Output 'FINAL_EXIT: 1'; exit 1 }
Write-Output 'FINAL_EXIT: 0'
exit 0
