# T01 local preflight, read-only. Execute from repository root.
$ErrorActionPreference = 'Stop'
$checks = @(
    @{Exe='git'; Args=@('--version')},
    @{Exe='py'; Args=@('-3.12','--version')},
    @{Exe='node'; Args=@('--version')},
    @{Exe='npm.cmd'; Args=@('--version')},
    @{Exe='uv'; Args=@('--version')},
    @{Exe='docker'; Args=@('--version')},
    @{Exe='docker'; Args=@('compose','version')},
    @{Exe='docker'; Args=@('info','--format','{{.ServerVersion}}')}
)
$failed = 0
foreach ($check in $checks) {
    $exe = $check.Exe
    $argv = $check.Args
    Write-Output ("CHECK: {0} {1}" -f $exe, ($argv -join ' '))
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) {
        Write-Output 'EXIT: 127 (not found)'; $failed++; continue
    }
    try {
        & $exe @argv
        $code = $LASTEXITCODE
        Write-Output "EXIT: $code"
        if ($code -ne 0) { $failed++ }
    } catch {
        Write-Output 'EXIT: 1 (command failed)'; $failed++
    }
}
$drive = Get-PSDrive -Name ((Get-Location).Drive.Name)
Write-Output ("Disk free GiB: {0:N2}" -f ($drive.Free / 1GB))
Write-Output "Failed prerequisite checks: $failed"
if ($failed -ne 0) { exit 1 }
exit 0
