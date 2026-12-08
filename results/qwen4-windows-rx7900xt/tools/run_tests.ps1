param([string[]]$Names)
$ErrorActionPreference = 'Continue'
. E:\qwen4-win\env.ps1
$Names = @($Names | ForEach-Object { $_ -split "," } | Where-Object { $_ })
foreach ($n in $Names) {
  $cfg = "E:\qwen4-win\configs\$n.json"
  $os = Get-CimInstance Win32_OperatingSystem
  $vram = (Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage').CounterSamples | Where-Object InstanceName -match '18def' | ForEach-Object { [int]($_.CookedValue/1MB) }
  "=== $n  start $(Get-Date -f HH:mm:ss)  freeRAM {0:N1} GB  7900XT used $vram MB" -f ($os.FreePhysicalMemory/1MB)
  if ($vram -gt 600) { "SKIP $n : 7900 XT busy"; continue }
  & E:\qwen4-win\start-daily.ps1 -Config $cfg -Wait
  if (-not $?) { "START FAILED $n"; & E:\qwen4-win\stop-daily.ps1; continue }
  & $Q4PY -B E:\qwen4-win\tools\probe.py "$n-a" 2>&1 | Select-String PROBE_SUMMARY
  & $Q4PY -B E:\qwen4-win\tools\probe.py "$n-b" 2>&1 | Select-String PROBE_SUMMARY
  & $Q4PY -B E:\qwen4-win\tools\longread.py "$n-lr" 2>&1 | Select-String 'longread '
  $log = (Get-Content $cfg -Raw | ConvertFrom-Json).log
  Select-String -Path $log -Pattern 'prompt chunk auto|prompt path borrows|VRAM free with everything|expert cache [0-9]+ slots|commit:|non-finite|error' | ForEach-Object { "  log: " + $_.Line.Substring(0,[Math]::Min(220,$_.Line.Length)) }
  Select-String -Path $log -Pattern 'prompt (9[0-9]{4}) tokens' | ForEach-Object { "  log: " + $_.Line }
  $c = (Get-Counter '\Memory\Committed Bytes').CounterSamples[0].CookedValue/1GB; "  commit now {0:N1} GB" -f $c
  & E:\qwen4-win\stop-daily.ps1
  Start-Sleep 5
}
"=== ALL DONE $(Get-Date -f HH:mm:ss)"
