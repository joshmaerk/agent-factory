param([ValidateSet("run","install","start")][string]$Action = "run")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3.12 scripts/native.py $Action }
else { & python scripts/native.py $Action }
exit $LASTEXITCODE
