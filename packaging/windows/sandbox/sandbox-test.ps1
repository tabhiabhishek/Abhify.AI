# =====================================================================
# Runs INSIDE Windows Sandbox (a clean Windows: no Python, no Ollama, no network).
# Installs Abhify.AI silently, exercises it, uninstalls, and writes results to
# C:\abhify\results\result.json (mapped to build\sandbox-results on the host).
# C:\abhify\results\config.json (written by run-sandbox-test.ps1) names the installer
# and, optionally, an earlier installer to upgrade from first.
# =====================================================================
$ErrorActionPreference = "Continue"
$results = [ordered]@{ started = (Get-Date).ToString("s"); steps = [ordered]@{} }
$out = "C:\abhify\results"
function Step($name, $ok, $detail) {
    $results.steps[$name] = [ordered]@{ ok = [bool]$ok; detail = "$detail" }
    "$name : $ok : $detail" | Out-File -Append "$out\log.txt"
}
function Save { $results | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 "$out\result.json" }
function Health($headers = @{}) { try { Invoke-RestMethod "http://127.0.0.1:8000/health" -Headers $headers -TimeoutSec 3 } catch { $null } }
function WaitHealth($sec) { for ($i = 0; $i -lt $sec; $i++) { $h = Health; if ($h) { return $h }; Start-Sleep 1 }; return $null }
function Status($url, $headers = @{}) {
    try { (Invoke-WebRequest $url -Headers $headers -UseBasicParsing -TimeoutSec 20).StatusCode }
    catch { [int]$_.Exception.Response.StatusCode.value__ }
}

"--- Abhify.AI sandbox test $(Get-Date)" | Out-File "$out\log.txt"
$cfg = Get-Content "$out\config.json" -Raw | ConvertFrom-Json
$results.config = $cfg
$results.os = (Get-CimInstance Win32_OperatingSystem).Caption + " " + [Environment]::OSVersion.Version
$results.python_preinstalled = [bool](Get-Command python -ErrorAction SilentlyContinue)
$results.ollama_preinstalled = [bool](Get-Command ollama -ErrorAction SilentlyContinue)

$setup = Get-Item $cfg.installer
$inst = "$env:LOCALAPPDATA\Programs\Abhify.AI"
$data = "$env:LOCALAPPDATA\AbhifyAI"
$py = "$inst\runtime\python.exe"
$launcher = "$inst\app\desktop\launcher.pyw"
$env:ABHIFY_NO_BROWSER = "1"
Step "installer_checksum" ((Get-FileHash $setup.FullName -Algorithm SHA256).Hash.ToLower() -eq $cfg.installer_sha256) $cfg.installer_sha256

# 0. optional: real upgrade from an earlier version (N-1 -> N) while the old app is running
if ($cfg.previous_installer) {
    Start-Process $cfg.previous_installer -ArgumentList "/S" -Wait
    Start-Process "$inst\runtime\pythonw.exe" -ArgumentList "`"$launcher`""
    $h0 = WaitHealth 120
    Step "upgrade_old_version_runs" ($h0 -and $h0.version -eq $cfg.upgrade_from) "version=$($h0.version) expected=$($cfg.upgrade_from)"
    Invoke-RestMethod "http://127.0.0.1:8000/memory" -Method Post -ContentType "application/json" -Body '{"content":"memory from the previous version","category":"fact"}' | Out-Null
    # 8.0.1-dev.1: more of the user's data from the previous version: a conversation (the app's own identity answer, no model
    # needed), a setting, a goal, a calendar event and a document file; all checked after the upgrade
    # Each item is seeded on its own: an older version may not have the feature yet (goals 7.5+, calendar 7.4+); only what the
    # previous version could store is checked afterwards, and the detail line says which items were seeded.
    $seed = @{ items = @() }
    try { Invoke-RestMethod "http://127.0.0.1:8000/chat" -Method Post -ContentType "application/json" -Body '{"message":"what is your name?"}' -TimeoutSec 30 | Out-Null
          $seed.conversations = @((Invoke-RestMethod "http://127.0.0.1:8000/conversations").conversations).Count; if ($seed.conversations -ge 1) { $seed.items += "conversation" } } catch { $seed.err += " chat: $($_.Exception.Message)" }
    try { Invoke-RestMethod "http://127.0.0.1:8000/preferences" -Method Put -ContentType "application/json" -Body '{"answer_detail":"concise"}' | Out-Null; $seed.items += "setting" } catch { $seed.err += " prefs: $($_.Exception.Message)" }
    try { Invoke-RestMethod "http://127.0.0.1:8000/goals" -Method Post -ContentType "application/json" -Body '{"title":"upgrade: goal from the previous version"}' | Out-Null; $seed.items += "goal" } catch { $seed.err += " goals: n/a in $($cfg.upgrade_from)" }
    try { $ics = "BEGIN:VCALENDAR`r`nVERSION:2.0`r`nBEGIN:VEVENT`r`nUID:upgrade-1`r`nSUMMARY:event from the previous version`r`nDTSTART:20991201T090000`r`nDTEND:20991201T100000`r`nEND:VEVENT`r`nEND:VCALENDAR`r`n"
          Invoke-RestMethod "http://127.0.0.1:8000/calendar/import" -Method Post -ContentType "application/json" -Body (@{ text = $ics; keys = @("uid:upgrade-1") } | ConvertTo-Json) | Out-Null; $seed.items += "event" } catch { $seed.err += " calendar: n/a in $($cfg.upgrade_from)" }
    try { New-Item -ItemType Directory -Force "$data\data\documents" | Out-Null
          Set-Content -Path "$data\data\documents\document-from-previous-version.txt" -Value "kept across the upgrade" -Encoding ascii; $seed.items += "document" } catch { $seed.err += " document: $($_.Exception.Message)" }
    # 9.0.0 (release audit): a project too, checked by name after the upgrade (older versions without projects just skip it)
    try { Invoke-RestMethod "http://127.0.0.1:8000/projects" -Method Post -ContentType "application/json" -Body '{"name":"upgrade project from the previous version"}' | Out-Null; $seed.items += "project" } catch { $seed.err += " projects: n/a in $($cfg.upgrade_from)" }
    # 8.0.0 and later must seed everything (no feature is missing there)
    $seed.ok = ($seed.items -contains "conversation") -and ($seed.items -contains "setting") -and ($seed.items -contains "document") -and
               (-not ([version](($cfg.upgrade_from -split '-')[0]) -ge [version]"7.5.0") -or (($seed.items -contains "goal") -and ($seed.items -contains "event")))
    # 7.2.1-dev.2: a stray process from the install folder that the run file doesn't know (seen on a real laptop:
    # "Error opening file for writing: ...\runtime\_asyncio.pyd"); it keeps the runtime's files locked
    $stray = Start-Process "$inst\runtime\pythonw.exe" -ArgumentList '-c "import asyncio, time; time.sleep(900)"' -PassThru
    Start-Sleep 2
    $t = Measure-Command { Start-Process $setup.FullName -ArgumentList "/S" -Wait }      # app still running
    Step "upgrade_clears_stray_process" (-not (Get-Process -Id $stray.Id -ErrorAction SilentlyContinue)) "stray pid $($stray.Id)"
    $reg = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Abhify.AI" -ErrorAction SilentlyContinue
    Step "upgrade_installs_new_version" ($reg.DisplayVersion -eq $cfg.version) ("{0} -> {1} in {2:N0}s" -f $cfg.upgrade_from, $reg.DisplayVersion, $t.TotalSeconds)
    # the installer makes this copy with the OLD version's code: a plain .zip up to 10.0.0, an encrypted .abz from 10.1 on
    $pre = @(Get-ChildItem "$data\data\backups\abhify-backup-pre-upgrade-*" -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '\.(zip|abz)$' })
    Step "upgrade_backup_created" ($pre.Count -ge 1) (($pre | ForEach-Object { $_.Name }) -join ",")
    Step "upgrade_old_guide_removed" (-not (Test-Path "$inst\INSTALL.md")) ""
    Start-Process "$inst\runtime\pythonw.exe" -ArgumentList "`"$launcher`""
    $h1 = WaitHealth 120
    Step "upgrade_new_version_runs" ($h1 -and $h1.version -eq $cfg.version) "version=$($h1.version)"
    try {
        $m = Invoke-RestMethod "http://127.0.0.1:8000/memory" -TimeoutSec 10
        Step "upgrade_preserves_memory" (@($m.memories | Where-Object { $_.content -eq "memory from the previous version" }).Count -eq 1) "memories=$($m.memories.Count)"
    } catch { Step "upgrade_preserves_memory" $false $_.Exception.Message }
    try {   # 8.0.1-dev.1: conversation, setting, goal, calendar event and document kept
        $cv1 = @((Invoke-RestMethod "http://127.0.0.1:8000/conversations").conversations).Count
        $pf = Invoke-RestMethod "http://127.0.0.1:8000/preferences"
        $gl = @((Invoke-RestMethod "http://127.0.0.1:8000/goals").goals | Where-Object { $_.title -eq "upgrade: goal from the previous version" }).Count
        $ev = @((Invoke-RestMethod "http://127.0.0.1:8000/calendar/events").events | Where-Object { $_.title -eq "event from the previous version" }).Count
        $doc = Test-Path "$data\data\documents\document-from-previous-version.txt"
        $pj = @((Invoke-RestMethod "http://127.0.0.1:8000/projects").projects | Where-Object { $_.name -eq "upgrade project from the previous version" }).Count
        $okd = $seed.ok -and ($cv1 -eq $seed.conversations) -and ($pf.answer_detail -eq "concise") -and $doc -and
               ((-not ($seed.items -contains "goal")) -or ($gl -eq 1)) -and ((-not ($seed.items -contains "event")) -or ($ev -eq 1)) -and
               ((-not ($seed.items -contains "project")) -or ($pj -eq 1))
        Step "upgrade_preserves_user_data" $okd ("seeded=[{0}] conversations {1}->{2} setting={3} goal={4} event={5} document={6} project={7}{8}" -f ($seed.items -join ','), $seed.conversations, $cv1, $pf.answer_detail, $gl, $ev, $doc, $pj, $seed.err)
    } catch { Step "upgrade_preserves_user_data" $false $_.Exception.Message }
    & $py $launcher --stop | Out-Null
    Start-Sleep 3
}

# 1. silent install (per-user, no admin prompt)
$t = Measure-Command { Start-Process $setup.FullName -ArgumentList "/S" -Wait }
Step "install_silent" (Test-Path "$inst\runtime\pythonw.exe") ("{0:N0}s, installer {1:N0} MB" -f $t.TotalSeconds, ($setup.Length / 1MB))
Step "start_menu_shortcut" (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Abhify.AI\Abhify.AI.lnk") ""
Step "desktop_shortcut" (Test-Path "$env:USERPROFILE\Desktop\Abhify.AI.lnk") ""
$reg = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Abhify.AI" -ErrorAction SilentlyContinue
Step "uninstall_entry" ($null -ne $reg -and $reg.DisplayVersion -eq $cfg.version) ("DisplayVersion=" + $reg.DisplayVersion)
Step "install_guide_html" ((Test-Path "$inst\INSTALL.html") -and -not (Test-Path "$inst\INSTALL.md")) ""

# 2. bundled runtime works on a machine without Python
$imp = & $py -I -c "import fastapi, chromadb, langgraph, faster_whisper, watchdog, pystray; print('imports ok')" 2>&1
Step "runtime_imports" ($LASTEXITCODE -eq 0) ($imp | Out-String).Trim()
# native code paths that need the Visual C++ runtime: ChromaDB's Rust core and CTranslate2 (Whisper)
$nat = & $py -I -c "import chromadb, tempfile, ctranslate2; c = chromadb.PersistentClient(path=tempfile.mkdtemp()); col = c.create_collection('abhify_test'); col.add(ids=['1'], embeddings=[[0.1, 0.2, 0.3]], documents=['x']); print('chroma rows', col.count(), '| ctranslate2', ctranslate2.__version__, '| cpu devices ok')" 2>&1
Step "native_libs_work" ($LASTEXITCODE -eq 0) ($nat | Out-String).Trim()
# 9.9: Windows' own text recognition through the bundled pywinrt packages (no model download)
$ocrPy = @'
import asyncio, io
from PIL import Image, ImageDraw, ImageFont
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
img = Image.new("RGB", (900, 160), "white")
ImageDraw.Draw(img).text((20, 40), "Sandbox text check", fill="black", font=ImageFont.truetype("arial.ttf", 48))
buf = io.BytesIO(); img.save(buf, "PNG")
async def main():
    s = InMemoryRandomAccessStream(); w = DataWriter(s); w.write_bytes(buf.getvalue()); await w.store_async(); await w.flush_async(); w.detach_stream(); s.seek(0)
    bmp = await (await BitmapDecoder.create_async(s)).get_software_bitmap_async()
    eng = OcrEngine.try_create_from_user_profile_languages()
    r = await eng.recognize_async(bmp)
    print("ocr ok" if "Sandbox text check" in " ".join(l.text for l in r.lines) else "ocr misread", [l.language_tag for l in OcrEngine.available_recognizer_languages])
asyncio.run(main())
'@
Set-Content -Path "$env:TEMP\abhify_ocr_check.py" -Value $ocrPy -Encoding utf8
$ocr = & $py -I "$env:TEMP\abhify_ocr_check.py" 2>&1
Step "windows_ocr_works" (($LASTEXITCODE -eq 0) -and (($ocr | Out-String) -match "ocr ok")) ($ocr | Out-String).Trim()
# F1: packaged bytecode must not contain the build machine's paths
$scan = & $py -I -B -c "import pathlib,sys; r=pathlib.Path(sys.argv[1]); m=[b'D:\\Abhify.AI', b'd:\\abhify.ai', b'ai_tech_pulse', b'Abhify.AI\\backend\\.venv', b'build\\windows\\staging']; f=list(r.rglob('*.pyc')); bad=[str(p) for p in f if any(x in p.read_bytes() for x in m)]; print(len(f), 'pyc,', len(bad), 'with build paths', bad[:3])" "$inst\runtime" 2>&1
Step "no_build_paths_in_bytecode" (($LASTEXITCODE -eq 0) -and (($scan | Out-String) -match ", 0 with build paths")) ($scan | Out-String).Trim()

# 3. start the app the way the shortcut does (no browser in the sandbox test)
Start-Process "$inst\runtime\pythonw.exe" -ArgumentList "`"$launcher`""
$h = WaitHealth 120
Step "app_starts" ($null -ne $h -and $h.version -eq $cfg.version) ($h | ConvertTo-Json -Compress)
Step "missing_ollama_reported" ($h -and $h.ollama -eq $false -and $h.status -eq "degraded") "health.status=$($h.status)"
$results.health = $h

# 4. data separate from program files, diagnostics on unknown hardware
Step "data_dir_outside_install" ((Test-Path "$data\data\abhify.db") -and -not (Test-Path "$inst\backend\data")) $data
try {
    $d = Invoke-RestMethod "http://127.0.0.1:8000/system/diagnostics" -TimeoutSec 20
    Step "diagnostics" $true ("gpus=$($d.gpus.Count) ram=$($d.ram.total_gb)GB recommended=$($d.recommended_profile.profile) schema=$($d.app.schema_version)")
    Step "diagnostics_no_token_hash" (-not (($d | ConvertTo-Json -Depth 8) -match "token_sha256")) ""
} catch { Step "diagnostics" $false $_.Exception.Message }
try {
    Invoke-RestMethod "http://127.0.0.1:8000/setup/models/pull" -Method Post -ContentType "application/json" -Body '{"model":"qwen2.5:1.5b"}' | Out-Null
    Step "no_download_without_consent" $false "pull accepted without confirm!"
} catch { Step "no_download_without_consent" ($_.Exception.Response.StatusCode.value__ -eq 400) "HTTP $($_.Exception.Response.StatusCode.value__)" }
try {
    $r = Invoke-WebRequest "http://127.0.0.1:8000/" -UseBasicParsing -TimeoutSec 10
    Step "pwa_served" ($r.Content -match "<title>Abhify.AI</title>") "HTTP $($r.StatusCode)"
} catch { Step "pwa_served" $false $_.Exception.Message }

# 4b. companion privacy on the installed build. A request relayed through a tunnel (forwarding header)
#     counts as a phone; companion is off by default, then on with a real token.
$tunnel = @{ "X-Forwarded-For" = "100.64.0.7" }
$hr = Health $tunnel
# 7.3 M1: the first 7.3 start decides once: an upgraded install keeps its 7.2.1 behaviour, a new one is asked about memories
try {
    $cv = Invoke-RestMethod "http://127.0.0.1:8000/privacy/consent" -TimeoutSec 10
    # 8.0.1-dev.1: upgrading from a version that already had the Privacy Center (7.3+) must keep its consent state exactly:
    # the previous version was a fresh install in the Sandbox, so its state is the new-install list. From 7.2.1 (no consent
    # yet) the upgraded install keeps its 7.2.1 behaviour, as before.
    $fromConsent = $cfg.upgrade_from -and ([version](($cfg.upgrade_from -split '-')[0]) -ge [version]"7.3.0")
    $expectUp = if ($fromConsent) { "assistant.memories.local,providers.access.online,search.semantic.local,actions.propose.local,actions.suggest.local,media.ocr.local,media.transcripts.local,search.transcripts.local,search.image_text.local,search.video_scenes.local" } else { "search.semantic.local,actions.propose.local,actions.suggest.local,media.ocr.local,media.transcripts.local,search.transcripts.local,search.image_text.local,search.video_scenes.local" }
    if ($cfg.previous_installer) { Step "consent_upgrade_keeps_previous_behaviour" ($cv.status -eq "ok" -and (@($cv.undecided) -join ',') -eq $expectUp) "from=$($cfg.upgrade_from) undecided=$(@($cv.undecided) -join ',')" }   # 7.4.0: only the new opt-in search cell
    else { Step "consent_new_install_asks_about_memories" ($cv.status -eq "ok" -and (@($cv.undecided) -join ',') -eq "assistant.memories.local,providers.access.online,search.semantic.local,actions.propose.local,actions.suggest.local,media.ocr.local,media.transcripts.local,search.transcripts.local,search.image_text.local,search.video_scenes.local") "undecided=$(@($cv.undecided) -join ',')" }
} catch { Step "consent_view" $false $_.Exception.Message }
# 9.9 dev.3: a saved transcript keeps text and times only (after the consent checks above, which expect it undecided)
try {
    Invoke-RestMethod "http://127.0.0.1:8000/privacy/consent" -Method Put -ContentType "application/json" -Body '{"cell":"media.transcripts.local","value":true}' | Out-Null
    $trPy = @'
import json, urllib.request, uuid
srt = "1\n00:00:01,000 --> 00:00:03,000\nSandbox transcript check\n\n2\n00:01:30,000 --> 00:01:33,000\nsecond line\n".encode()
b = uuid.uuid4().hex
body = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sandbox.srt\"\r\nContent-Type: text/plain\r\n\r\n").encode() + srt + f"\r\n--{b}--\r\n".encode()
req = urllib.request.Request("http://127.0.0.1:8000/transcripts/import", data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}"})
s = json.load(urllib.request.urlopen(req, timeout=30))
vtt = urllib.request.urlopen(f"http://127.0.0.1:8000/transcripts/{s['id']}/export?fmt=vtt", timeout=30).read().decode()
print("transcript ok" if s["segments"] == 2 and s["timed"] and vtt.startswith("WEBVTT") and "00:01:30.000" in vtt else "transcript wrong", s["id"])
'@
    Set-Content -Path "$env:TEMP\abhify_transcript_check.py" -Value $trPy -Encoding utf8
    $tr = & $py -I "$env:TEMP\abhify_transcript_check.py" 2>&1
    $files = @(Get-ChildItem "$env:LOCALAPPDATA\AbhifyAI\data\transcripts" -File -ErrorAction SilentlyContinue)
    $onlyJson = ($files.Count -eq 1) -and (@($files | Where-Object { $_.Extension -ne ".json" }).Count -eq 0)
    Step "transcripts_keep_text_only" (($LASTEXITCODE -eq 0) -and (($tr | Out-String) -match "transcript ok") -and $onlyJson) ((($tr | Out-String).Trim()) + " files=" + (($files | ForEach-Object Name) -join ","))
} catch { Step "transcripts_keep_text_only" $false $_.Exception.Message }
Step "remote_unpaired_health_minimal" ($hr -and $hr.authorized -eq $false -and $null -eq $hr.llm_model -and $null -eq $hr.knowledge_chunks) ($hr | ConvertTo-Json -Compress)
$en = Invoke-RestMethod "http://127.0.0.1:8000/companion/enable" -Method Post
# 10.1: turning access on gives a one-time pairing code; the phone redeems it for its own key.
$en = Invoke-RestMethod "http://127.0.0.1:8000/companion/redeem" -Method Post -ContentType "application/json" -Headers @{ "X-Forwarded-For" = "100.64.0.7" } -Body (@{ code = $en.pair_code; device_name = "Sandbox phone" } | ConvertTo-Json)
$auth = @{ "X-Forwarded-For" = "100.64.0.7"; "Authorization" = "Bearer $($en.token)" }
$codes = @{}
foreach ($p in "/system/diagnostics", "/backup", "/setup/profiles", "/setup/models/pull", "/system/update-check", "/docs") { $codes[$p] = Status "http://127.0.0.1:8000$p" $auth }
Step "remote_token_cannot_read_system" (@($codes.Values | Where-Object { $_ -ne 403 }).Count -eq 0) (($codes.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join " ")
Step "remote_token_can_use_memory" ((Status "http://127.0.0.1:8000/memory" $auth) -eq 200) ""
Step "remote_wrong_token_rejected" ((Status "http://127.0.0.1:8000/memory" @{ "X-Forwarded-For" = "100.64.0.7"; "Authorization" = "Bearer wrong-token-000000" }) -eq 401) ""
Status "http://127.0.0.1:8000/memory?token=SANDBOX-SECRET-QUERY-VALUE" $tunnel | Out-Null
Invoke-RestMethod "http://127.0.0.1:8000/companion/disable" -Method Post | Out-Null
Start-Sleep 1
$logText = (Get-ChildItem "$data\logs\*.log*" -ErrorAction SilentlyContinue | Get-Content -Raw) -join "`n"
Step "logs_contain_no_tokens" (-not ($logText -match "SANDBOX-SECRET-QUERY-VALUE") -and -not ($logText -match [regex]::Escape($en.token))) ""

# 5. personal data written, single instance, clean stop
Invoke-RestMethod "http://127.0.0.1:8000/memory" -Method Post -ContentType "application/json" -Body '{"content":"sandbox memory must survive reinstall","category":"fact"}' | Out-Null
# 7.5: goals and habits on the installed build (JSON files on this computer, in backups)
try {
    $g = Invoke-RestMethod "http://127.0.0.1:8000/goals" -Method Post -ContentType "application/json" -Body '{"title":"sandbox goal","milestones":[{"title":"one","done":true},{"title":"two"}]}'
    $h = Invoke-RestMethod "http://127.0.0.1:8000/habits" -Method Post -ContentType "application/json" -Body '{"title":"sandbox habit"}'
    Invoke-RestMethod "http://127.0.0.1:8000/habits/$($h.id)/check" -Method Post -ContentType "application/json" -Body '{}' | Out-Null
    $t = Invoke-RestMethod "http://127.0.0.1:8000/hub/today" -TimeoutSec 10
    Step "hub_goals_and_habits" ($g.progress_pct -eq 50 -and $t.goals[0].title -eq "sandbox goal" -and $t.habits[0].stats.done_today) ("goal={0}% habits={1}" -f $g.progress_pct, @($t.habits).Count)
} catch { Step "hub_goals_and_habits" $false $_.Exception.Message }
# 7.6-7.8: saved job + skill match, research notebook, Abhi actions off by default (all JSON files on this computer)
try {
    $j = Invoke-RestMethod "http://127.0.0.1:8000/career/jobs" -Method Post -ContentType "application/json" -Body '{"title":"sandbox job","text":"Requirements:\n- Python and SQL"}'
    $m = Invoke-RestMethod "http://127.0.0.1:8000/career/jobs/$($j.id)/match" -TimeoutSec 10
    $nb = Invoke-RestMethod "http://127.0.0.1:8000/research/notebooks" -Method Post -ContentType "application/json" -Body '{"title":"sandbox notebook","question":"q"}'
    $nb2 = Invoke-RestMethod "http://127.0.0.1:8000/research/notebooks/$($nb.id)/pins" -Method Post -ContentType "application/json" -Body '{"kind":"note","ref":"n1","title":"t","excerpt":"e"}'
    $as = Invoke-RestMethod "http://127.0.0.1:8000/actions/settings" -TimeoutSec 10
    $pr = Invoke-RestMethod "http://127.0.0.1:8000/actions/propose" -Method Post -ContentType "application/json" -Body '{"text":"add goal sandbox"}'
    $off = (-not $as.permission) -and (@($as.enabled.PSObject.Properties | Where-Object { $_.Value }).Count -eq 0) -and ($null -eq $pr.proposal)
    Invoke-RestMethod "http://127.0.0.1:8000/actions/settings" -Method Put -ContentType "application/json" -Body '{"enabled":{"goal.create":false}}' | Out-Null
    Step "intel_jobs_research_actions" ((@($m.required).Count -eq 2) -and (@($nb2.pins).Count -eq 1) -and $off) ("required={0} pins={1} actions_off={2}" -f @($m.required).Count, @($nb2.pins).Count, $off)
} catch { Step "intel_jobs_research_actions" $false $_.Exception.Message }
# 8.0 / 7.9: Abhi overview + monthly review, plans and AI suggestions off by default, a habit reminder time, image models not installed
try {
    $ov = Invoke-RestMethod "http://127.0.0.1:8000/os/overview" -TimeoutSec 20
    $pl = Invoke-RestMethod "http://127.0.0.1:8000/actions/plan" -Method Post -ContentType "application/json" -Body '{"text":"plan my week"}'
    $sg = Invoke-RestMethod "http://127.0.0.1:8000/actions/suggest" -Method Post -ContentType "application/json" -Body '{"text":"remind me to call the dentist tomorrow"}' -TimeoutSec 30
    $hr = Invoke-RestMethod "http://127.0.0.1:8000/habits" -Method Post -ContentType "application/json" -Body '{"title":"sandbox reminder","remind":"7:05"}'
    $vs = Invoke-RestMethod "http://127.0.0.1:8000/vision/status" -TimeoutSec 20
    $ok80 = ($ov.monthly.highlights.Count -ge 1) -and ($null -eq $pl.plan) -and ($null -eq $sg.proposal) -and (-not $ov.actions.suggest) -and ($hr.remind -eq "07:05") -and (@($vs.models).Count -eq 4) -and (@($vs.installed).Count -eq 0)
    Step "personal_ai_os_80" $ok80 ("highlights={0} plan_off={1} suggest_off={2} remind={3} vision_models={4} installed={5}" -f $ov.monthly.highlights.Count, ($null -eq $pl.plan), ($null -eq $sg.proposal), $hr.remind, @($vs.models).Count, @($vs.installed).Count)
} catch { Step "personal_ai_os_80" $false $_.Exception.Message }
$procs = (Get-Process pythonw -ErrorAction SilentlyContinue).Count
Start-Process "$inst\runtime\pythonw.exe" -ArgumentList "`"$launcher`""; Start-Sleep 8
Step "single_instance" ((Get-Process pythonw -ErrorAction SilentlyContinue).Count -eq $procs) "pythonw processes before=$procs after=$((Get-Process pythonw -ErrorAction SilentlyContinue).Count)"
& $py $launcher --stop | Out-Null
Start-Sleep 3
Step "clean_stop" ($null -eq (Health)) ""

# 6. backup command used by upgrades. 10.1 (owner decision): an encrypted safety copy for this Windows account (.abz),
#    never a plain .zip; opened here the way the app opens it (this account, no passphrase) to check what it holds.
$b = & $py $launcher --backup sandbox 2>&1
$sc = Get-ChildItem "$data\data\backups\abhify-backup-sandbox-*.abz" -ErrorAction SilentlyContinue | Select-Object -First 1
Step "backup_command" ($null -ne $sc) ($b | Out-String).Trim()
$plainLeft = @(Get-ChildItem "$data\data\backups\abhify-backup-sandbox-*" -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch '\.abz$' })
$magic = if ($sc) { [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($sc.FullName)[0..10]) } else { "" }
Step "backup_command_encrypted" ($sc -and $magic -eq "ABHIFY-ABZ1" -and $plainLeft.Count -eq 0) "magic=$magic plain_files=$($plainLeft.Count)"
function SafetyNames($f) {
    $code = "import sys, tempfile, zipfile, pathlib; sys.path.insert(0, r'$inst\app\backend'); import safety_copy; t = pathlib.Path(tempfile.mkdtemp()) / 'c.zip'; safety_copy.open_to_zip(pathlib.Path(sys.argv[1]), t); print(chr(10).join(zipfile.ZipFile(t).namelist())); t.unlink()"
    @(& $py -c $code $f)
}
try {   # 7.5: the new files are in the backup
    $names = SafetyNames $sc.FullName
    Step "backup_includes_goals_habits" (($names -contains "data/goals.json") -and ($names -contains "data/habits.json")) ""
} catch { Step "backup_includes_goals_habits" $false $_.Exception.Message }
try {   # 7.6-7.8: the new files are in the backup
    $names2 = SafetyNames $sc.FullName
    Step "backup_includes_jobs_notebooks_actions" (($names2 -contains "data/jobs.json") -and ($names2 -contains "data/notebooks.json") -and ($names2 -contains "data/actions.json")) ""
} catch { Step "backup_includes_jobs_notebooks_actions" $false $_.Exception.Message }

# 7. silent uninstall keeps user data
Start-Process "$inst\Uninstall.exe" -ArgumentList "/S", "_?=$inst" -Wait
Start-Sleep 2
Step "uninstall_removes_program" (-not (Test-Path "$inst\runtime")) ""
Step "uninstall_keeps_data" (Test-Path "$data\data\abhify.db") ""
Step "uninstall_removes_entry" (-not (Test-Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Abhify.AI")) ""

# 8. reinstall picks the data up again
Start-Process $setup.FullName -ArgumentList "/S" -Wait
Start-Process "$inst\runtime\pythonw.exe" -ArgumentList "`"$launcher`""
$h2 = WaitHealth 120
try {
    $m = Invoke-RestMethod "http://127.0.0.1:8000/memory" -TimeoutSec 10
    Step "reinstall_preserves_memory" (@($m.memories | Where-Object { $_.content -like "sandbox memory*" }).Count -eq 1) "memories=$($m.memories.Count)"
} catch { Step "reinstall_preserves_memory" $false $_.Exception.Message }
& $py $launcher --stop | Out-Null

Copy-Item "$data\logs\*.log" $out -ErrorAction SilentlyContinue
$results.finished = (Get-Date).ToString("s")
$results.passed = @($results.steps.Values | Where-Object { $_.ok }).Count
$results.total = $results.steps.Count
Save
"DONE" | Out-File "$out\done.txt"
