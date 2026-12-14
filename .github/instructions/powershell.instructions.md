---
name: powershell
description: "Engineering-Standard f\u00fcr powershell"
applyTo: "**/*.ps1"
---
# powershell

PowerShell 7 bevorzugt, param/ValidateSet, Set-StrictMode und ErrorActionPreference Stop; prüfe LASTEXITCODE bei nativen Befehlen. LiteralPath, Join-Path, keine Invoke-Expression, keine Tokens in Transcript. PAC-Ziel als exakte normalisierte URL validieren. Staging-Exports, keine stillen Overwrites; Write-Host nur redigierte Statusdaten.
