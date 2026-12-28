# Windows Sandbox install checks for a built installer: a FRESH install, then an UPGRADE over an earlier released installer.
# Uses packaging\windows\sandbox\run-sandbox-test.ps1 (the installer must be under dist\windows). Needs Windows Sandbox enabled.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File packaging\release\sandbox_checks.ps1 -Version 9.2.0-dev.6 `
#       -UpgradeFromVersion 9.0.0 -UpgradeFromPath release\Abhify.AI-9.0.0\windows\installer\Abhify.AI-9.0.0-Setup.exe
#
# Logs go to build\release-checks\<version>\ (git-ignored). Exit code 1 when either run fails.
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$UpgradeFromVersion = "9.0.0",
    [string]$UpgradeFromPath = "",
    [string]$OutDir = ""
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not $OutDir) { $OutDir = Join-Path $Root "build\release-checks\$Version" }
New-Item -ItemType Directory -Force $OutDir | Out-Null
if (-not $UpgradeFromPath) { $UpgradeFromPath = Join-Path $Root "release\Abhify.AI-$UpgradeFromVersion\windows\installer\Abhify.AI-$UpgradeFromVersion-Setup.exe" }
$Installer = Join-Path $Root "dist\windows\$Version\Abhify.AI-Setup-$Version.exe"
if (-not (Test-Path $Installer)) { throw "Installer not found: $Installer (run packaging\windows\build.py first)" }
if (-not (Test-Path $UpgradeFromPath)) { throw "Earlier installer not found: $UpgradeFromPath" }
$Test = Join-Path $Root "packaging\windows\sandbox\run-sandbox-test.ps1"
Set-Location $Root
& powershell -NoProfile -ExecutionPolicy Bypass -File $Test -Version $Version -InstallerPath $Installer *> (Join-Path $OutDir "sandbox_fresh.log")
$fresh = $LASTEXITCODE; "fresh install exit $fresh"
& powershell -NoProfile -ExecutionPolicy Bypass -File $Test -Version $Version -InstallerPath $Installer `
    -UpgradeFromPath $UpgradeFromPath -UpgradeFromVersion $UpgradeFromVersion *> (Join-Path $OutDir "sandbox_upgrade.log")
$upg = $LASTEXITCODE; "upgrade from $UpgradeFromVersion exit $upg"
if ($fresh -ne 0 -or $upg -ne 0) { exit 1 }
