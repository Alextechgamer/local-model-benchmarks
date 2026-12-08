# Start the Windows Qwen4-35B-A3B server (Windows copy of Linux daily-v2) on the RX 7900 XT, port 18082. Stop it with stop-daily.ps1.
#   powershell -ExecutionPolicy Bypass -File E:\qwen4-win\start-daily.ps1 [-Config E:\qwen4-win\configs\daily-v2-win.json] [-Port 18082] [-Wait]
# Separate from the old Terminal 0.1.58 in %LOCALAPPDATA%\Strata: env.ps1 points every Strata folder at E:\qwen4-win\home.
param(
    [string]$Config = 'E:\qwen4-win\configs\daily-v2-win.json',
    [int]$Port = 18082,
    [switch]$Wait      # wait until the server answers /v1/models (up to 15 min) before returning
)
$ErrorActionPreference = 'Stop'
# env.ps1 changes process-wide variables (USERPROFILE, APPDATA, ...): keep the caller's values and put them back once the server is started,
# so a PowerShell window that ran this script keeps its own git/ssh/npm settings.
$saved = @{}
foreach ($n in 'STRATA_DATA_DIR','STRATA_COMPONENTS_DIR','LOCALAPPDATA','APPDATA','USERPROFILE','HOME','STRATA_FEED','PYTHONDONTWRITEBYTECODE','HIP_VISIBLE_DEVICES') {
    $saved[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }
function Restore-CallerEnv { foreach ($n in $saved.Keys) { [Environment]::SetEnvironmentVariable($n, $saved[$n], 'Process') } }
$pidFile = 'E:\qwen4-win\logs\daily.pid'

# One server at a time, and only on a free card.
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    Write-Error "Port $Port is already in use (server already running? check $pidFile, or run stop-daily.ps1)."; exit 1 }
$busy = Get-Process strata, strata-q4-lite -ErrorAction SilentlyContinue
if ($busy) { Write-Error "A Strata engine is already running (pid $($busy.Id -join ', ')). Stop it first."; exit 1 }

. 'E:\qwen4-win\env.ps1'

# Pin the RX 7900 XT. Windows can number the GPUs differently after a restart (the RX 6600 was device 0 after the 2026-12-07 reboot),
# so the HIP index is looked up on every start with the engine's own device list, never hard-coded. The user env has
# HIP_VISIBLE_DEVICES=-1 on purpose (Ollama on Vulkan); it is cleared only for this lookup and then set to the 7900 XT's index.
$cfgJson = Get-Content $Config -Raw | ConvertFrom-Json
$devExe = Join-Path (Split-Path $cfgJson.exe) 'strata-device.exe'
$env:HIP_VISIBLE_DEVICES = $null
$list = & $devExe --list-devices 2>&1 | ForEach-Object { "$_" }
$hit = $list | Select-String '^device (\d+): .*RX 7900 XT' | Select-Object -First 1
if (-not $hit) { Restore-CallerEnv; Write-Error ("No RX 7900 XT in the HIP device list:`n" + ($list -join "`n")); exit 1 }
$env:HIP_VISIBLE_DEVICES = $hit.Matches[0].Groups[1].Value
Write-Host "RX 7900 XT is HIP device $($env:HIP_VISIBLE_DEVICES) (HIP_VISIBLE_DEVICES set for this server only)"

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$out = "$Q4W\logs\server-$stamp.log"
$sargs = @('-B', "$Q4T\serve\server.py", '--engine', 'strata', '--config', $Config, '--port', "$Port", '--no-api-key')
$p = Start-Process -FilePath $Q4PY -ArgumentList $sargs -WorkingDirectory $Q4T -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError "$out.err"
Restore-CallerEnv      # the server already has its copy of the environment
Set-Content -Path $pidFile -Value $p.Id -Encoding ascii
Write-Host "Started server pid $($p.Id) on http://127.0.0.1:$Port  (config $Config)"
Write-Host "  server log: $out   engine log: see the config's ""log"""

if ($Wait) {
    $deadline = (Get-Date).AddMinutes(15)
    while ((Get-Date) -lt $deadline) {
        if ($p.HasExited) { Write-Error "Server exited (code $($p.ExitCode)); see $out and $out.err"; exit 1 }
        try { Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 5 | Out-Null; Write-Host 'Ready.'; exit 0 } catch { Start-Sleep 5 }
    }
    Write-Error 'Not ready after 15 min; still starting or stuck. See the logs.'; exit 1
}
