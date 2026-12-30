# =====================================================================
# Runs INSIDE Windows Sandbox (clean Windows: no Python, no Ollama, no network).
# 10.4.0-dev.2 validation: installs the RELEASED installer (fresh, or 10.3 first and then the upgrade), seeds SYNTHETIC
# data through the app's API, drives the installed app's UI in Edge headless (sandbox_ui_check.py, run with the app's own
# Python), restarts the app and checks the data again. Config: C:\abhify\results\config.json (run-sandbox-ui.ps1).
# =====================================================================
$ErrorActionPreference = "Continue"
$out = "C:\abhify\results"
$cfg = Get-Content "$out\config.json" -Raw | ConvertFrom-Json
$inst = "$env:LOCALAPPDATA\Programs\Abhify.AI"
$py = "$inst\runtime\python.exe"
$launcher = "$inst\app\desktop\launcher.pyw"
$check = "C:\abhify\scripts\sandbox_ui_check.py"
$env:ABHIFY_NO_BROWSER = "1"
$env:ABHIFY_CDPLIB = "C:\abhify\release"
$env:CHROME = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$env:PYTHONIOENCODING = "utf-8"
$res = [ordered]@{ mode = $cfg.mode; started = (Get-Date).ToString("s"); steps = [ordered]@{} }
function Log($m) { "$(Get-Date -Format HH:mm:ss) $m" | Out-File -Append "$out\log.txt" }
function Step($n, $ok, $d) { $res.steps[$n] = [ordered]@{ ok = [bool]$ok; detail = "$d" }; Log "$n : $ok : $d" }
function Health { try { Invoke-RestMethod "http://127.0.0.1:8000/health" -TimeoutSec 3 } catch { $null } }
function WaitHealth($s) { for ($i = 0; $i -lt $s; $i++) { $h = Health; if ($h) { return $h }; Start-Sleep 1 }; $null }
function StartApp { Start-Process "$inst\runtime\pythonw.exe" -ArgumentList "`"$launcher`""; WaitHealth 150 }
function StopApp { & $py $launcher --stop | Out-Null; Start-Sleep 3 }
function Phase($phase, $dir) {
    New-Item -ItemType Directory -Force $dir | Out-Null
    if ($phase -ne "seed" -and $phase -ne "verify" -and -not (Test-Path "$dir\seed_snapshot.json") -and (Test-Path "$out\ui\seed_snapshot.json")) {
        Copy-Item "$out\ui\seed_snapshot.json" $dir }
    if ($phase -eq "verify" -and $dir -ne "$out\ui") { Copy-Item "$out\ui\seed_snapshot.json" $dir -ErrorAction SilentlyContinue }
    & $py -I $check --phase $phase --out $dir *>> "$out\check_$phase.log"
    $j = Get-Content "$dir\$phase.json" -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json
    if ($j) { foreach ($p in $j.steps.PSObject.Properties) { Step "$($phase)_$($p.Name)" $p.Value.ok ($p.Value.detail | ConvertTo-Json -Compress -Depth 6) } }
    else { Step "$($phase)_ran" $false "no result file; see check_$phase.log" }
}
"--- sandbox UI validation $(Get-Date) mode=$($cfg.mode)" | Out-File "$out\log.txt"
Step "installer_checksum" ((Get-FileHash $cfg.installer -Algorithm SHA256).Hash.ToLower() -eq $cfg.installer_sha256) $cfg.installer_sha256
Step "edge_present" (Test-Path $env:CHROME) $env:CHROME

if ($cfg.mode -eq "upgrade") {
    Step "previous_installer_checksum" ((Get-FileHash $cfg.previous_installer -Algorithm SHA256).Hash.ToLower() -eq $cfg.previous_sha256) $cfg.previous_sha256
    Start-Process $cfg.previous_installer -ArgumentList "/S" -Wait
    $h0 = StartApp
    Step "old_version_runs" ($h0 -and $h0.version -eq $cfg.previous_version) "version=$($h0.version)"
    Phase "seed" "$out\ui"                                           # synthetic data, written by the OLD version
    $t = Measure-Command { Start-Process $cfg.installer -ArgumentList "/S" -Wait }      # upgrade while the old app runs
    $reg = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Abhify.AI" -ErrorAction SilentlyContinue
    Step "upgrade_installs_new_version" ($reg.DisplayVersion -eq $cfg.version) ("{0} -> {1} in {2:N0}s" -f $cfg.previous_version, $reg.DisplayVersion, $t.TotalSeconds)
    $h1 = StartApp
    Step "new_version_runs" ($h1 -and $h1.version -eq $cfg.version) "version=$($h1.version)"
    Phase "verify" "$out\ui"                                         # kept, no duplicates, nothing corrupted
} elseif ($cfg.mode -eq "kit") {
    # 10.4.0-dev.3: Personal Recovery Kit end to end: install, seed, make a kit on C:\kitusb, uninstall, wipe this Sandbox's
    # app data, reinstall, restore from the kit, restart (the restore applies), compare with the seed snapshot.
    Start-Process $cfg.installer -ArgumentList "/S" -Wait
    $h = StartApp
    Step "fresh_install_starts" ($h -and $h.version -eq $cfg.version) "version=$($h.version)"
    Phase "seed" "$out\ui"
    Phase "kitcreate" "$out\kit"
    StopApp
    $reg = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Abhify.AI" -ErrorAction SilentlyContinue
    $un = "$($reg.UninstallString)".Trim('"')
    if ($un -and (Test-Path $un)) { Start-Process $un -ArgumentList "/S" -Wait }
    for ($i = 0; $i -lt 120 -and (Test-Path "$inst\runtime\python.exe"); $i++) { Start-Sleep 1 }
    Step "uninstalled" (-not (Test-Path "$inst\runtime\python.exe")) $un
    if ($env:USERNAME -eq "WDAGUtilityAccount") {                    # only ever inside Windows Sandbox
        Remove-Item -Recurse -Force "$env:LOCALAPPDATA\AbhifyAI" -ErrorAction SilentlyContinue }
    Step "sandbox_app_data_wiped" (-not (Test-Path "$env:LOCALAPPDATA\AbhifyAI")) "user=$env:USERNAME"
    Start-Process $cfg.installer -ArgumentList "/S" -Wait
    $h = StartApp
    Step "reinstall_starts" ($h -and $h.version -eq $cfg.version) "version=$($h.version)"
    Phase "kitrestore" "$out\kit"
    StopApp
    $h = StartApp                                                    # the staged restore is applied at this start
    Step "restart_applies_restore" ($h -and $h.version -eq $cfg.version) "version=$($h.version)"
    Phase "verify" "$out\kit"
    Phase "kitafter" "$out\kit"
    StopApp
    Copy-Item "$env:LOCALAPPDATA\AbhifyAI\logs\*.log" $out -ErrorAction SilentlyContinue
    $res.finished = (Get-Date).ToString("s")
    $res.passed = @($res.steps.Values | Where-Object { $_.ok }).Count
    $res.total = $res.steps.Count
    $res | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 "$out\result.json"
    "DONE" | Out-File "$out\done.txt"
    return
} else {
    Start-Process $cfg.installer -ArgumentList "/S" -Wait
    $h = StartApp
    Step "fresh_install_starts" ($h -and $h.version -eq $cfg.version) "version=$($h.version) status=$($h.status)"
    Phase "empty" "$out\ui"                                          # a new user: the empty states
    Phase "seed" "$out\ui"
}
Phase "ui" "$out\ui"                                                 # items 3-11 of the brief, on the installed app
StopApp
Step "clean_stop" ($null -eq (Health)) ""
$h2 = StartApp                                                       # shutdown and restart
Step "restart" ($h2 -and $h2.version -eq $cfg.version) "version=$($h2.version)"
Phase "verify" "$out\after_restart"
StopApp
Copy-Item "$env:LOCALAPPDATA\AbhifyAI\logs\*.log" $out -ErrorAction SilentlyContinue
$res.finished = (Get-Date).ToString("s")
$res.passed = @($res.steps.Values | Where-Object { $_.ok }).Count
$res.total = $res.steps.Count
$res | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 "$out\result.json"
"DONE" | Out-File "$out\done.txt"
