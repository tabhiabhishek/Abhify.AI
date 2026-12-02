# desktop/: the Windows app launcher

`launcher.pyw` starts and stops the Windows desktop app (part of every Windows release, including 8.2.0):

- starts the local backend (`backend/`) with the bundled Python runtime and opens the app window (Edge app mode), with a
  tray icon to show, hide or quit it;
- remembers the last port per data folder, and stops cleanly (`--stop`) for updates and the installer;
- `--backup <label>`: the installer runs `--backup pre-upgrade` before every update, so your data is backed up first
  (8.2.1 shows which backup that was the first time the app opens after an update).

The code here did not need changes between 7.2.1 and 8.2.0; GitHub shows, next to each folder, the last commit that changed
a file in it. The installer and portable package for 8.2.0 are built from this same file (`packaging/windows/build.py`).
