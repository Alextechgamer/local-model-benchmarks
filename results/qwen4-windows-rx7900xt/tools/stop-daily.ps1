# Stop the Windows Qwen4 server started by start-daily.ps1 (the server and its engine processes).
#   powershell -ExecutionPolicy Bypass -File E:\qwen4-win\stop-daily.ps1
$pidFile = 'E:\qwen4-win\logs\daily.pid'
$stopped = $false
if (Test-Path $pidFile) {
    $id = [int](Get-Content $pidFile)
    if (Get-Process -Id $id -ErrorAction SilentlyContinue) {
        taskkill /PID $id /T /F | Out-Null       # /T: the engine (strata.exe) and vision helper are its children
        Write-Host "Stopped server pid $id and its child processes."; $stopped = $true
    }
    Remove-Item $pidFile -ErrorAction SilentlyContinue
}
# An engine from this install left behind (e.g. the server was killed without /T): stop only engines that run from E:\qwen4-win.
Get-Process strata, strata-q4-lite, strata-vision, strata-vision-hip -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like 'E:\qwen4-win\*' } | ForEach-Object { Stop-Process -Id $_.Id -Force; Write-Host "Stopped leftover $($_.ProcessName) pid $($_.Id)."; $stopped = $true }
if (-not $stopped) { Write-Host 'No Windows qwen4 server was running.' }
