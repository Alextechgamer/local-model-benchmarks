# Dot-source this before any Strata command for the Windows qwen4 server: keeps every Strata folder inside E:\qwen4-win\home,
# away from the old 0.1.58 install in %LOCALAPPDATA%\Strata (its updater state is found through LOCALAPPDATA, not STRATA_DATA_DIR).
$Q4W = 'E:\qwen4-win'
$Q4H = "$Q4W\home"
foreach ($d in "$Q4H\local", "$Q4H\roaming", "$Q4H\profile", "$Q4H\components") { New-Item -ItemType Directory -Force -Path $d | Out-Null }
$env:STRATA_DATA_DIR       = $Q4H
$env:STRATA_COMPONENTS_DIR = "$Q4H\components"
$env:LOCALAPPDATA          = "$Q4H\local"
$env:APPDATA               = "$Q4H\roaming"
$env:USERPROFILE           = "$Q4H\profile"
$env:HOME                  = "$Q4H\profile"
$env:STRATA_FEED           = 'https://github.com/Niko1221/Strata/releases/download/v0.2.28'
$env:PYTHONDONTWRITEBYTECODE = '1'
$Q4PY = "$Q4H\terminal\0.1.76\python\python.exe"
$Q4T  = "$Q4H\terminal\0.1.76"
