"""Minimal headless-Chrome driver over DevTools, used by web_update_check.py (no new dependency: websocket-client is in backend/.venv)."""
import base64
import os
import json
import subprocess
import time
import urllib.request

import websocket

CHROME = os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")


class Browser:
    def __init__(self, profile, port=9381, extra=(), size="1366,900"):
        self.proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}", "--user-data-dir=" + profile,
                                      f"--window-size={size}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                                      "--disable-sync", *extra, "about:blank"])
        self.errors, self.requests, self.console, self.sw_events = [], [], [], []
        for _ in range(60):
            try:
                pages = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2).read())
                page = next(p for p in pages if p["type"] == "page")
                break
            except Exception:
                time.sleep(0.3)
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=600, suppress_origin=True)
        self.n = 0
        for m in ("Runtime.enable", "Network.enable", "Page.enable", "Log.enable"):
            self.cdp(m)

    def cdp(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            meth = m.get("method")
            if meth == "Network.requestWillBeSent":
                self.requests.append(m["params"]["request"]["url"])
            elif meth == "ServiceWorker.workerErrorReported":
                e = m["params"]["errorMessage"]; self.sw_events.append(("ERROR", e.get("errorMessage"), e.get("sourceURL"), e.get("lineNumber")))
            elif meth == "ServiceWorker.workerVersionUpdated":
                self.sw_events.extend(("VERSION", v.get("scriptURL"), v.get("status"), v.get("runningStatus"), v.get("versionId"), v.get("registrationId"), round(time.time(),1)) for v in m["params"]["versions"])
            elif meth == "Runtime.exceptionThrown":
                self.errors.append(str(m["params"]["exceptionDetails"].get("exception", {}).get("description", m["params"]["exceptionDetails"]))[:300])
            elif meth == "Log.entryAdded":                  # 10.1 (D1/D2): a Content-Security-Policy violation fails the check
                e = m["params"]["entry"]; txt = str(e.get("text", ""))[:300]
                if e.get("source") == "security" or "Content Security Policy" in txt:
                    self.errors.append("CSP: " + txt)
                else:
                    self.console.append(f"log.{e.get('level')}: {txt}")
            elif meth == "Runtime.consoleAPICalled":
                txt = " ".join(str(a.get("value", a.get("description", ""))) for a in m["params"]["args"])[:300]
                self.console.append(f"{m['params']['type']}: {txt}")
                if m["params"]["type"] == "error":
                    self.errors.append("console.error: " + txt)
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m.get("result", {})

    def js(self, expr, wait=0.3):
        r = self.cdp("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        time.sleep(wait)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", r["exceptionDetails"]))
        return r.get("result", {}).get("value")

    def goto(self, url, wait=3):
        self.cdp("Page.navigate", url=url)
        time.sleep(wait)

    def shot(self, path):
        d = self.cdp("Page.captureScreenshot", format="png")["data"]
        open(path, "wb").write(base64.b64decode(d))

    def wait_for(self, expr, timeout=30, every=0.5):
        """Waits until [expr] is truthy. A DOM element comes back by value as {} (falsy in Python): wrap it to true."""
        end = time.time() + timeout
        wrapped = f"(() => {{ const __v = ({expr}); return (__v instanceof Node) ? true : __v; }})()"
        while time.time() < end:
            v = self.js(wrapped, 0)
            if v:
                return v
            time.sleep(every)
        return None

    def close(self):
        try:
            self.ws.close()
        finally:
            self.proc.kill()
