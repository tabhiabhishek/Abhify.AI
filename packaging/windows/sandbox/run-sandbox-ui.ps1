# =====================================================================
# Host side: Windows Sandbox UI validation of a RELEASED installer (10.4.0-dev.2 validation brief).
#   powershell -ExecutionPolicy Bypass -File packaging\windows\sandbox\run-sandbox-ui.ps1 -Version 10.4.0-dev.1 -Mode fresh
#   ... -Mode upgrade -PreviousVersion 10.3.0-dev.1
#   ... -Mode kit   (10.4.0-dev.3: Personal Recovery Kit made, app uninstalled and its Sandbox data wiped, reinstalled, restored)
# Installers are read from release\Abhify.AI-<v>\windows\installer\ (mapped read-only). Networking is disabled. Only
# synthetic data is created, inside the Sandbox. Results: build\sandbox-ui\<version>-<mode>\ (result.json, ui\*.json, shots).
# =====================================================================
param([Parameter(Mandatory = $true)][string]$Version, [ValidateSet("fresh", "upgrade", "kit")][string]$Mode = "fresh",
      [string]$PreviousVersion = "", [int]$TimeoutMinutes = 45)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..\..\..").Path
$rel = Join-Path $root "release"
$instDir = Join-Path $rel "Abhify.AI-$Version\windows\installer"
$installer = Join-Path $instDir "Abhify.AI-$Version-Setup.exe"
if (-not (Test-Path $installer)) { throw "Installer not found: $installer" }
$results = Join-Path $root "build\sandbox-ui\$Version-$Mode"
if (Test-Path $results) { throw "Results folder already exists: $results (move it away first; nothing is deleted here)" }
New-Item -ItemType Directory -Force $results | Out-Null
$prevMap = ""; $prev = ""; $prevSha = ""
if ($Mode -eq "upgrade") {
    if (-not $PreviousVersion) { throw "Give -PreviousVersion for an upgrade" }
    $prevDir = Join-Path $rel "Abhify.AI-$PreviousVersion\windows\installer"
    $prevExe = Join-Path $prevDir "Abhify.AI-$PreviousVersion-Setup.exe"
    if (-not (Test-Path $prevExe)) { throw "Previous installer not found: $prevExe" }
    $prev = "C:\abhify\prev\Abhify.AI-$PreviousVersion-Setup.exe"; $prevSha = (Get-FileHash $prevExe -Algorithm SHA256).Hash.ToLower()
    $prevMap = "    <MappedFolder><HostFolder>$prevDir</HostFolder><SandboxFolder>C:\abhify\prev</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>`r`n"
}
[ordered]@{ version = $Version; mode = $Mode; installer = "C:\abhify\inst\Abhify.AI-$Version-Setup.exe"
            installer_sha256 = (Get-FileHash $installer -Algorithm SHA256).Hash.ToLower()
            previous_version = $PreviousVersion; previous_installer = $prev; previous_sha256 = $prevSha } | ConvertTo-Json | Out-File -Encoding utf8 "$results\config.json"
$wsb = @"
<Configuration>
  <Networking>Disable</Networking>
  <vGPU>Disable</vGPU>
  <MemoryInMB>6144</MemoryInMB>
  <MappedFolders>
    <MappedFolder><HostFolder>$instDir</HostFolder><SandboxFolder>C:\abhify\inst</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$PSScriptRoot</HostFolder><SandboxFolder>C:\abhify\scripts</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$(Join-Path $root 'packaging\release')</HostFolder><SandboxFolder>C:\abhify\release</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$results</HostFolder><SandboxFolder>C:\abhify\results</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
$prevMap  </MappedFolders>
  <LogonCommand>
    <Command>powershell.exe -ExecutionPolicy Bypass -WindowStyle Minimized -File C:\abhify\scripts\sandbox-ui.ps1</Command>
  </LogonCommand>
</Configuration>
"@
$wsbPath = Join-Path $results "abhify-ui.wsb"
$wsb | Out-File -Encoding utf8 $wsbPath
Write-Host "Starting Windows Sandbox ($Mode, $Version$(if ($PreviousVersion) { " from $PreviousVersion" }); networking disabled)"
Start-Process $wsbPath
$deadline = (Get-Date).AddMinutes($TimeoutMinutes)
while (-not (Test-Path "$results\done.txt") -and (Get-Date) -lt $deadline) { Start-Sleep 10 }
if (Test-Path "$results\result.json") {
    $r = Get-Content "$results\result.json" -Raw | ConvertFrom-Json
    Write-Host ("Sandbox UI validation: {0}/{1} steps passed" -f $r.passed, $r.total)
    $r.steps.PSObject.Properties | ForEach-Object { Write-Host (" {0} {1}" -f ($(if ($_.Value.ok) { "PASS" } else { "FAIL" })), $_.Name) }
} else { Write-Host "No result after $TimeoutMinutes minutes. See $results\log.txt" }
Get-Process WindowsSandbox*, vmmemWindowsSandbox -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
