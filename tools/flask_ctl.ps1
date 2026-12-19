[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "stop", "restart", "status")]
    [string]$Action = "status"
)

$ErrorActionPreference = "SilentlyContinue"
$repo = Split-Path -Parent $PSScriptRoot
$cloud = Join-Path $repo "cloud"
$python = Join-Path $cloud ".venv\Scripts\python.exe"
$outLog = Join-Path $env:TEMP "flask_out.log"
$errLog = Join-Path $env:TEMP "flask_err.log"

function Get-FlaskPids {
    $conns = Get-NetTCPConnection -LocalPort 5000 -State Listen -ErrorAction SilentlyContinue
    if ($null -eq $conns) { return @() }
    return @($conns | Select-Object -ExpandProperty OwningProcess -Unique)
}

function Test-Health {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:5000/api/health" -TimeoutSec 3
        return $r.StatusCode -eq 200
    } catch { return $false }
}

if ($Action -eq "status") {
    $pids = Get-FlaskPids
    if ($pids.Count -gt 0) {
        Write-Output ("RUNNING pids=" + ($pids -join ",") + " health=" + (Test-Health))
    } else {
        Write-Output "STOPPED"
    }
    exit 0
}

if ($Action -eq "stop" -or $Action -eq "restart") {
    $pids = Get-FlaskPids
    foreach ($pidValue in $pids) {
        Stop-Process -Id $pidValue -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 800
    Write-Output ("STOPPED pids=" + ($pids -join ","))
}

if ($Action -eq "start" -or $Action -eq "restart") {
    if ((Get-FlaskPids).Count -gt 0) {
        Write-Output "ALREADY_RUNNING"
        exit 0
    }
    Start-Process -FilePath $python -ArgumentList "app.py" -WorkingDirectory $cloud -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    Start-Sleep -Seconds 3
    if (Test-Health) {
        Write-Output ("STARTED health=True pid=" + ((Get-FlaskPids) -join ","))
    } else {
        Write-Output "START_FAILED"
        exit 1
    }
}
