# SPDX-License-Identifier: Apache-2.0
<#
.SYNOPSIS
  HyperSpace Hub — Native Dockerless Launcher (Windows).
  Avvia Registry (:8086), Control Plane (:8085), Infra-UI (:8099) e
  Onboarding + Node Copilot (:8088) nel .venv locale senza Docker Desktop.
#>
param(
    [ValidateSet("start", "stop", "status")]
    [string]$Action = "start",
    [string]$BindHost = "127.0.0.1"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Py -PathType Leaf)) { $Py = "python" }
$RunDir = Join-Path $Root "data\runtime\native_hub"
$DataDir = Join-Path $RunDir "data"
$LogDir = Join-Path $Root "data\reports\native_hub"
New-Item -ItemType Directory -Path $RunDir,$DataDir,"$DataDir\typography-images","$DataDir\forge","$DataDir\websites","$DataDir\instagram-media",$LogDir -Force | Out-Null

$Services = @(
    @{ Name = "registry";      Cwd = "$Root\registry";      Port = 8086; Args = @("registry.py") },
    @{ Name = "control-plane"; Cwd = "$Root\control-plane"; Port = 8085; Args = @("main.py") },
    @{ Name = "infra-ui";      Cwd = "$Root\infra-ui";      Port = 8099; Args = @("-m", "uvicorn", "server:app", "--host", $BindHost, "--port", "8099", "--workers", "1") },
    @{ Name = "onboarding";    Cwd = "$Root\onboarding";    Port = 8088; Args = @("-m", "uvicorn", "server:app", "--host", $BindHost, "--port", "8088", "--workers", "1") }
)

if ($Action -eq "start") {
    $env:PYTHONPATH = "$Root;$Root\shared"
    $env:ENV_FILE_PATH = "$Root\.env"
    $env:ENV_EXAMPLE_PATH = "$Root\.env.example"
    $env:REGISTRY_URL = "http://127.0.0.1:8086"
    $env:CONTROL_PLANE_URL = "http://127.0.0.1:8085"
    $env:HYPERSPACE_DATA_DIR = $DataDir
    $env:MISSION_DATA_DIR = $DataDir
    $env:NIGHTLY_DEV_DATA_DIR = $DataDir
    $env:TYPOGRAPHY_IMAGES_DIR = "$DataDir\typography-images"
    $env:FORGE_DIR = "$DataDir\forge"
    $env:WEBSITE_PROJECT_DIR = "$DataDir\websites"
    $env:IMAGE_QUEUE_FILE = "$DataDir\image-jobs.json"
    $env:INSTAGRAM_MEDIA_DIR = "$DataDir\instagram-media"
    $env:INSTAGRAM_VIP_FILE = "$DataDir\instagram-vips.json"
    $env:INSTAGRAM_MEMORY_FILE = "$DataDir\instagram-memory.json"
    $env:INSTAGRAM_REPLY_OUTBOX_FILE = "$DataDir\instagram-replies.json"
    $env:ANNA_REVIEW_STATE_FILE = "$DataDir\anna-selection.json"
    $env:ANNA_SECOND_PASS_STATE_FILE = "$DataDir\anna-second-pass.json"
    $env:WEBUI_SHARE_DIR = "$Root\data"
    $env:WEBUI_ANNA_IMAGES_DIR = "$DataDir\anna-images"
    foreach ($s in $Services) {
        $pidFile = Join-Path $RunDir "$($s.Name).pid"
        $logOut = Join-Path $LogDir "$($s.Name).log"
        $logErr = Join-Path $LogDir "$($s.Name).err.log"
        if (Test-Path $pidFile) {
            $oldPid = [int](Get-Content $pidFile -ErrorAction SilentlyContinue)
            if ($oldPid -and (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) {
                Write-Host "[SKIP] $($s.Name) già attivo (PID $oldPid, :$($s.Port))" -ForegroundColor DarkGray
                continue
            }
        }
        $proc = Start-Process -FilePath $Py -ArgumentList $s.Args -WorkingDirectory $s.Cwd `
            -RedirectStandardOutput $logOut -RedirectStandardError $logErr -WindowStyle Hidden -PassThru
        Set-Content -Path $pidFile -Value $proc.Id -NoNewline
        Write-Host "[START] $($s.Name) -> http://${BindHost}:$($s.Port) (PID $($proc.Id))" -ForegroundColor Green
    }
} elseif ($Action -eq "stop") {
    foreach ($s in ($Services | Sort-Object { - $_.Port })) {
        $pidFile = Join-Path $RunDir "$($s.Name).pid"
        if (Test-Path $pidFile) {
            $oldPid = [int](Get-Content $pidFile -ErrorAction SilentlyContinue)
            if ($oldPid) { Stop-Process -Id $oldPid -Force -ErrorAction SilentlyContinue }
            Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
            Write-Host "[STOP] $($s.Name)" -ForegroundColor Yellow
        }
    }
} else {
    foreach ($s in $Services) {
        $pidFile = Join-Path $RunDir "$($s.Name).pid"
        $state = "STOPPED"
        if (Test-Path $pidFile) {
            $oldPid = [int](Get-Content $pidFile -ErrorAction SilentlyContinue)
            if ($oldPid -and (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) { $state = "RUNNING (PID $oldPid)" }
        }
        Write-Host ("  {0,-16} :{1,-5} {2}" -f $s.Name, $s.Port, $state)
    }
}
