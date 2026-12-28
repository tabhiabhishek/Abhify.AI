"""
launcher.pyw: Abhify.AI desktop launcher (what the Start Menu shortcut runs).

    pythonw launcher.pyw            start (or, if already running, just open the UI)
    pythonw launcher.pyw --stop     stop the running backend cleanly
    python  launcher.pyw --backup   back up user data (the installer runs this before an upgrade)
    python  launcher.pyw --status   print whether the backend is running

* Runs the FastAPI backend in-process with no console window and a tray icon
  (Open, Data folder, Knowledge folder, Quit).
* Single instance: a run file in <data root>/run/backend.json records pid and port;
  a second start only opens the browser.
* Listens on 127.0.0.1 (plain HTTP, this computer only). 10.1: when the owner has turned on Companion access AND
  allowed local-network access, a second server listens on the network ONLY over HTTPS (port 8443 or the next free
  one) with this PC's own certificate (backend/lan_tls.py). Plain HTTP is never served on the network.
* Port: the last port that worked, then ABHIFY_PORT or 8000, then 8001-8010 and three fallback
  ranges (18000, 28000, 38000), then any free port, because Hyper-V/WSL/Docker can reserve all of
  8000-8010. The working port is remembered in settings.json (desktop.last_port).
* Works from the source tree (desktop/ next to backend/) and from the installed
  layout (app/desktop/ next to app/backend/).
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent / "backend"
sys.path.insert(0, str(BACKEND))

import local_file_service as lfs  # noqa: E402  (needs the path above)

APP_URL = "http://127.0.0.1:{port}/"
# Loopback calls must never go through a system proxy: Windows proxy settings can capture
# 127.0.0.1 and make a running instance look dead (seen in Windows Sandbox).
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# --------------------------------------------------------------------------- helpers
def run_file() -> Path:
    return lfs.root() / "run" / "backend.json"


def read_run() -> dict | None:
    try:
        return json.loads(run_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return str(pid) in out.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def health(port: int, timeout: float = 2.0) -> dict | None:
    try:
        with _LOCAL.open(f"http://127.0.0.1:{port}/ping", timeout=timeout) as r:
            data = json.loads(r.read())
            return data if data.get("app") == "Abhify.AI" else None
    except Exception:
        return None


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


# Fallback ranges, far apart: Hyper-V / WSL2 / Docker / Windows Sandbox (WinNAT) reserve dynamic
# blocks of 100 ports that can cover all of 8000-8010 (seen on the dev PC: 7914-8213), and the
# launcher then could not start at all (D4, dev.4).
FALLBACK_PORTS = [*range(8001, 8011), *range(18000, 18011), *range(28000, 28011), *range(38000, 38011)]


def choose_port(preferred: int, host: str = "127.0.0.1") -> int:
    """The last port that worked first (same origin, so the browser keeps its saved settings and the
    installed PWA), then the preferred port, then the fallback ranges, then any free port from Windows."""
    try:
        last = int(lfs.load_settings().get("desktop", {}).get("last_port") or 0)
    except (TypeError, ValueError):
        last = 0
    for port in dict.fromkeys(p for p in (last, preferred, *FALLBACK_PORTS) if p):
        if port_free(port, host):
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:   # never refuse to start
        s.bind((host, 0))
        return s.getsockname()[1]


def remember_port(port: int) -> None:
    try:
        lfs.update_settings(desktop={"last_port": port})
    except OSError:
        pass


def bind_host() -> str:
    """Where the plain-HTTP server listens: always 127.0.0.1 (10.1, owner: no plain HTTP on the network). Tailscale
    Serve forwards to 127.0.0.1, so phones over Tailscale work as before."""
    return "127.0.0.1"


def lan_https_wanted() -> bool:
    """10.1: serve the local network over HTTPS? Only with Companion access on AND the owner's local-network opt-in."""
    try:
        comp = lfs.load_settings()["companion"]
        return bool(comp.get("enabled") and comp.get("lan_access"))
    except Exception:
        return False


def start_lan_https(app):
    """10.1: the HTTPS server for the local network, in a background thread, or None. If the certificate can't be made
    the network simply isn't served (and the reason is shown to the owner); there is never a plain-HTTP fallback."""
    if not lan_https_wanted():
        return None
    import uvicorn
    import companion
    import lan_tls
    try:
        tls = lan_tls.ensure(companion.lan_addresses())
    except Exception as e:                                   # noqa: BLE001
        os.environ["ABHIFY_LAN_ERROR"] = f"The local-network certificate couldn't be made ({type(e).__name__})."
        print(f"[launcher] local network not served: {os.environ['ABHIFY_LAN_ERROR']}")
        return None
    pref = int(os.environ.get("ABHIFY_LAN_PORT_PREF", lan_tls.DEFAULT_PORT))
    lan_port = next((p for p in range(pref, pref + 20) if port_free(p, "0.0.0.0")), None)
    if lan_port is None:
        os.environ["ABHIFY_LAN_ERROR"] = f"No free port for the local network ({pref}-{pref + 19})."
        print(f"[launcher] local network not served: {os.environ['ABHIFY_LAN_ERROR']}")
        return None
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=lan_port, ssl_keyfile=tls["key"], ssl_certfile=tls["cert"],
                                           log_level="info", access_log=False))
    os.environ.update(ABHIFY_LAN_PORT=str(lan_port), ABHIFY_LAN_FINGERPRINT=tls["fingerprint"])
    threading.Thread(target=server.run, daemon=True, name="abhify-lan-https").start()
    return server


def running_instance(wait: float = 15) -> dict | None:
    """The live instance from the run file, if any. If its process is alive but not answering yet
    (still starting, or busy), keep asking for up to `wait` seconds before treating it as dead."""
    info = read_run()
    if not info or not pid_alive(int(info.get("pid", 0))):
        return None
    end = time.time() + wait
    while True:
        if health(int(info["port"])):
            return info
        if time.time() >= end or not pid_alive(int(info.get("pid", 0))):
            return None
        time.sleep(1)


def app_window_browser() -> str | None:
    """7.1.0: a browser that can show Abhify.AI as its own app window: Microsoft Edge (part of Windows), else Chrome."""
    if os.name != "nt":
        return None
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            if base and (Path(base) / rel).is_file():
                return str(Path(base) / rel)
    return None


def window_mode() -> str:
    """'app' (default since 7.1.0: its own window, no tabs or address bar) or 'browser' (a normal browser tab)."""
    try:
        return "browser" if (lfs.load_settings().get("desktop") or {}).get("window") == "browser" else "app"
    except Exception:
        return "app"


def set_window_mode(mode: str) -> None:
    try:
        lfs.update_settings(desktop={"window": "browser" if mode == "browser" else "app"})
    except OSError:
        pass


def ui_command(url: str, mode: str, exe: str | None) -> list[str] | None:
    """The command that opens [url] as an app window, or None for the default browser. Pure (tested)."""
    if mode != "app" or not exe:
        return None
    return [exe, f"--app={url}", "--new-window"]


def open_ui(port: int) -> None:
    if os.environ.get("ABHIFY_NO_BROWSER"):
        return
    url = APP_URL.format(port=port)
    cmd = ui_command(url, window_mode(), app_window_browser())
    if cmd:
        try:
            subprocess.Popen(cmd, close_fds=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
            return
        except OSError:
            pass                                                  # fall back to the default browser
    webbrowser.open(url)


# --------------------------------------------------------------------------- commands
def cmd_stop(wait: float = 15) -> int:
    info = read_run()
    if not info:
        print("Abhify.AI is not running.")
        return 0
    port, pid = int(info["port"]), int(info.get("pid", 0))
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/system/shutdown", method="POST", data=b"")
        _LOCAL.open(req, timeout=5).read()
    except Exception:
        pass
    end = time.time() + wait
    while time.time() < end and pid_alive(pid):
        time.sleep(0.5)
    if pid_alive(pid) and os.name == "nt":                     # last resort, only our own recorded pid
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    run_file().unlink(missing_ok=True)
    print("Abhify.AI stopped.")
    return 0


def cmd_backup(label: str = "pre-upgrade") -> int:
    """Consistent backup of user data before an upgrade. No-op on a fresh machine.
    10.1 (owner decision): an encrypted safety copy for this Windows account (safety_copy.py), read back and checked.
    If it can't be made, nothing unencrypted is written and the exit code is 1."""
    if not lfs.db_path().exists():
        print("No existing data to back up.")
        return 0
    import database as db
    import safety_copy
    try:
        con = sqlite_conn()
        try:
            version = db.current_version(con)
        finally:
            con.close()
        out = safety_copy.create_full(label, schema_version=version)
    except Exception as e:
        print(f"Backup NOT written: the encrypted safety copy couldn't be made ({type(e).__name__}). "
              "Nothing unencrypted was saved.")
        return 1
    print(f"Backup written (encrypted for this Windows account): {out}")
    return 0


def sqlite_conn():
    import sqlite3
    return sqlite3.connect(lfs.db_path())


def cmd_status() -> int:
    info = running_instance()
    print(json.dumps({"running": bool(info), **(info or {})}))
    return 0


def cmd_start() -> int:
    lfs.ensure_layout()
    existing = running_instance()
    if existing:
        open_ui(int(existing["port"]))
        return 0

    host = bind_host()
    port = choose_port(int(os.environ.get("ABHIFY_PORT", "8000")), host)
    os.environ.update(ABHIFY_PORT=str(port), ABHIFY_BOUND_HOST=host)

    log_path = lfs.logs_dir() / "launcher.log"
    if sys.stdout is None or "pythonw" in Path(sys.executable).name.lower():   # no console: keep a log
        log = open(log_path, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log

    import uvicorn
    import main                                              # the FastAPI app
    server = uvicorn.Server(uvicorn.Config(main.app, host=host, port=port, log_level="info", access_log=False))
    lan_server = start_lan_https(main.app)                   # 10.1: the network only over HTTPS (or not at all)

    def stop_all():
        server.should_exit = True
        if lan_server:
            lan_server.should_exit = True
    main.SHUTDOWN_HOOK["fn"] = stop_all

    run_file().parent.mkdir(parents=True, exist_ok=True)
    run_file().write_text(json.dumps({"pid": os.getpid(), "port": port, "host": host, "started": time.time(),
                                      "version": __import__("version").__version__}), encoding="utf-8")

    def open_when_ready():
        for _ in range(120):
            if health(port, 1):
                remember_port(port)                          # it works: reuse it next time (same origin)
                if not os.environ.get("ABHIFY_NO_BROWSER"):
                    open_ui(port)
                return
            time.sleep(0.5)
    threading.Thread(target=open_when_ready, daemon=True).start()
    icon = start_tray(port, server)
    try:
        server.run()
    finally:
        run_file().unlink(missing_ok=True)
        if icon:
            icon.stop()
    return 0


def start_tray(port: int, server) -> object | None:
    """System-tray icon. Optional: the app works without it (e.g. if pystray is missing)."""
    if os.environ.get("ABHIFY_NO_TRAY"):
        return None
    try:
        import pystray
        from PIL import Image
    except ImportError:
        return None
    icon_path = HERE.parent / "frontend" / "icons" / "icon-192.png"
    image = Image.open(icon_path) if icon_path.exists() else Image.new("RGB", (64, 64), "#0f172a")

    def open_folder(p: Path):
        p.mkdir(parents=True, exist_ok=True)
        os.startfile(str(p)) if os.name == "nt" else subprocess.run(["xdg-open", str(p)])

    menu = pystray.Menu(
        pystray.MenuItem("Open Abhify.AI", lambda: open_ui(port), default=True),
        pystray.MenuItem("Open as an app window", lambda: set_window_mode("browser" if window_mode() == "app" else "app"),
                         checked=lambda item: window_mode() == "app"),
        pystray.MenuItem("Open data folder", lambda: open_folder(lfs.root())),
        pystray.MenuItem("Open knowledge folder", lambda: open_folder(lfs.knowledge_folder())),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit Abhify.AI", lambda: setattr(server, "should_exit", True)),
    )
    icon = pystray.Icon("Abhify.AI", image, f"Abhify.AI (port {port})", menu)
    icon.run_detached()
    return icon


def main_cli(argv: list[str]) -> int:
    if "--stop" in argv:
        return cmd_stop()
    if "--backup" in argv:
        i = argv.index("--backup")
        return cmd_backup(argv[i + 1] if len(argv) > i + 1 and not argv[i + 1].startswith("--") else "pre-upgrade")
    if "--status" in argv:
        return cmd_status()
    return cmd_start()


if __name__ == "__main__":
    sys.exit(main_cli(sys.argv[1:]))
