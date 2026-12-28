# Installing Abhify.AI on Windows

## Requirements

| | Minimum | Notes |
|---|---|---|
| Windows | 10 or 11, 64-bit | The installer refuses older or 32-bit Windows |
| Disk | ~1.5 GB for the app | Plus 1.3–9 GB for AI models, chosen later in the app |
| RAM | 8 GB | 16 GB recommended for the Balanced profile on CPU |
| GPU | **Not required** | An NVIDIA GPU makes answers much faster (see below) |
| Admin rights | **Not needed** | Installs for the current user only |
| Ollama | Required for AI features | Free; the app's setup wizard links to the official installer |

## Install

1. Run **`Abhify.AI-Setup-<version>.exe`**.
   - Windows SmartScreen may warn "Windows protected your PC", because the installer is not code-signed yet. Click **More info → Run anyway** only if you got the file from a source you trust.
   - Check its SHA-256 against `SHA256SUMS.txt` first: in PowerShell, run `Get-FileHash .\Abhify.AI-Setup-<version>.exe`.
2. Choose whether you want a desktop shortcut, then click **Install**.
   - Default location: `%LOCALAPPDATA%\Programs\Abhify.AI`.
3. Click **Finish** with "Start Abhify.AI now" ticked. Your browser opens the app, and a tray icon appears near the clock.
4. The **setup wizard**:
   - checks your PC (RAM, GPU, disk, Ollama)
   - helps you install Ollama if it's missing
   - recommends a model profile
   - downloads models **only after you confirm** (sizes are shown first)
   - runs a quick test

You can skip it and use limited mode.

### CPU or GPU?

- **CPU only:** works. Pick **Minimal** (~1.3 GB) on laptops, or **Balanced** with 16 GB RAM. Answers take several seconds to a minute.
- **NVIDIA GPU (6 GB+ VRAM):** Ollama uses it automatically, and answers take seconds. No particular CUDA version is needed; Ollama brings its own.
- Voice transcription (Faster-Whisper) uses the GPU when available and falls back to the CPU automatically.

## Using the app

| Action | How |
|---|---|
| Start | Start Menu → **Abhify.AI** (or the desktop shortcut). If it's already running, this just opens the window |
| Stop | Tray icon → **Quit Abhify.AI**, or Start Menu → **Stop Abhify.AI** |
| Open data / knowledge folder | Tray icon menu |
| Port | 8000 normally. If it is busy or reserved by Windows (Hyper-V, WSL or Docker can reserve whole port ranges), the next free port in 8001–8010, then 18000, 28000 or 38000, then any free port. The port that works is remembered, so the app keeps the same address |

The app listens on **127.0.0.1 only**. Other devices can reach it only if you turn on **Companion access** (see MOBILE_INSTALLATION.md).

## Where things are

| What | Where | Removed by uninstall? |
|---|---|---|
| Program files | `%LOCALAPPDATA%\Programs\Abhify.AI` | Yes |
| Your data (chats, memories, progress, settings, document index, backups, logs) | `%LOCALAPPDATA%\AbhifyAI` | **Only if you say Yes** when asked |
| Your knowledge folder | `%USERPROFILE%\Abhify_Knowledge` (or the folder you chose) | **Never** |
| AI models | Ollama's folder (`%USERPROFILE%\.ollama\models`) | **Never** (uninstall Ollama separately) |

## Upgrade

Run the newer installer. It:
1. stops Abhify.AI if it's running
2. **backs up your data** to `%LOCALAPPDATA%\AbhifyAI\data\backups\abhify-backup-pre-upgrade-<time>.abz` (encrypted for your Windows account; `.zip` when updating from 10.0.0 or earlier, because the old version makes this copy)
3. replaces only the program files

On the next start, any database migration also takes its own automatic, encrypted copy of the database (`abhify-pre-schema-vN-*.abz`); if that copy can't be made, the database isn't upgraded. Models and settings are never overwritten.

**If an upgrade goes wrong:**
1. Reinstall the previous version's installer. Your data folder is untouched.
2. If the database was already migrated by the newer version, the older app refuses to open it (by design). In the newer version, restore the pre-upgrade copy first: Settings → System & data → **Check & restore…** next to `abhify-backup-pre-upgrade-*`, then restart, then install the older version.
3. Before a restore is applied, your current data is saved as an encrypted safety copy (`abhify-backup-pre-restore-<time>.abz`); it is never deleted automatically.

**Safety copies (10.1, owner decision).** The pre-upgrade, pre-schema and pre-restore copies are made automatically, stay
on this computer, and are **encrypted with a key Windows protects for your account** (no passphrase; they open only on this
PC under the same Windows account). If one can't be encrypted, the step that needed it stops; nothing is saved
unencrypted. Copies made by earlier versions stay as they were and are labelled "not encrypted". Backups you make yourself
are encrypted with your passphrase (`.abz`). Nothing is ever deleted automatically.
See [ABHIFY_RECOVERY_PROCEDURE.md](ABHIFY_RECOVERY_PROCEDURE.md).

## Uninstall

Settings → Apps → **Abhify.AI** → Uninstall, or Start Menu → **Uninstall Abhify.AI**.
- You'll be asked whether to also delete your personal data. The default is **No** (keep it).
- A silent uninstall (`Uninstall.exe /S`) always keeps your data.
- Reinstalling later picks your data up again automatically.

## Troubleshooting

| Problem | Fix |
|---|---|
| Nothing opens after starting | Wait 10–20 s on the first start. Check the tray icon, or open `http://127.0.0.1:8000` yourself. The log is in `%LOCALAPPDATA%\AbhifyAI\logs\launcher.log` |
| "Backend up · Ollama offline" | Start Ollama (Start Menu → Ollama) |
| Antivirus quarantines `pythonw.exe` | Restore it and allow `%LOCALAPPDATA%\Programs\Abhify.AI`. This happens because the installer isn't signed yet |
| Port conflict | Abhify.AI picks another port automatically and keeps using it. The tray tooltip shows the port. Check reserved ranges with `netsh interface ipv4 show excludedportrange protocol=tcp` |

## Clean-machine test procedure (for releases)

Windows Sandbox (Windows 10/11 Pro, "Windows Sandbox" feature) gives a fresh Windows with no Python and no Ollama:

1. Run `powershell -ExecutionPolicy Bypass -File packaging\windows\sandbox\run-sandbox-test.ps1`. It writes a `.wsb` file that maps `dist\windows` (read-only) and an output folder, then starts Sandbox.
2. Inside Sandbox, `sandbox-test.ps1` runs automatically. It:
   - installs silently
   - checks the files, shortcuts and uninstall registry entry
   - starts the app and checks `/health` (expected: `ollama: false`, because Ollama isn't installed)
   - checks that the data folder is outside the install folder, and runs the backup command
   - uninstalls silently and checks that the data was **kept**
3. Results are written to `build\sandbox-results\result.json`.

Manual checks still needed on real hardware:
- install with an NVIDIA GPU and with CPU only
- download a model through the wizard
- install while a previous version is running (upgrade)
- SmartScreen and antivirus behaviour on an unsigned build
