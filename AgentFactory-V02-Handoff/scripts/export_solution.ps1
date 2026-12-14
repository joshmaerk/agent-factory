param([Parameter(Mandatory=$true)][string]$Environment)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$org = (& pac org who | Out-String)
if ($LASTEXITCODE -ne 0 -or $org -notmatch [regex]::Escape($Environment.TrimEnd('/'))) { throw 'Active PAC environment mismatch' }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$target = Join-Path $root "dist\$stamp"
New-Item -ItemType Directory -Path $target | Out-Null
$zip = Join-Path $target 'AgentFactory.zip'
& pac solution export --name AgentFactory --path $zip --managed false --environment $Environment
if ($LASTEXITCODE -ne 0 -or !(Test-Path $zip)) { throw 'Export failed' }
& pac solution unpack --zipfile $zip --folder (Join-Path $target 'src') --packagetype Unmanaged
if ($LASTEXITCODE -ne 0) { throw 'Unpack failed' }
Write-Host "Review export at $target before merging into existing AgentFactory/src; no automatic overwrite."
