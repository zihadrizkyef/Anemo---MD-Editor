"""Headless acceptance test for the external-change / reload flow.

Covers the reported workflow:

1. A file is open while another program rewrites it. The user must see a
   warning *in every view mode*, including the default preview-only mode where
   the editor pane is hidden.
2. "Muat ulang dari disk" replaces the buffer and the rich preview with the
   disk version, then re-enables autosave without writing anything back.
3. "Pertahankan versi saya" keeps the on-screen document and saves it over the
   external version.
4. Dismissing the banner must not remove the reload affordance: the toolbar
   reload button stays highlighted and usable.
5. A rewrite with identical bytes is treated as "already in sync" and does
   not nag the user.

Serves the real app backend from the source tree and drives the page in a
headless browser over the DevTools protocol.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
DEBUG_PORT = 9380

FAILURES = []


def serve_source_tree():
    """Serve the app exactly the way app.py does, /api endpoints included."""
    sys.path.insert(0, ROOT)
    import app as app_module

    httpd = app_module.ReusableServer(("127.0.0.1", 0), app_module.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def targets():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json") as fh:
            return json.load(fh)
    except urllib.error.URLError:
        return []


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}" +
          (f"  ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)
    return condition


class Session:
    def __init__(self):
        import websocket
        self.id = 0
        deadline = time.time() + 30
        page = None
        while time.time() < deadline and page is None:
            page = next((t for t in targets() if t["type"] == "page"), None)
            time.sleep(0.2)
        if page is None:
            raise RuntimeError("no page target")
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=30)
        self.send("Runtime.enable")

    def send(self, method, **params):
        self.id += 1
        self.ws.send(json.dumps({"id": self.id, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.id:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def ev(self, expr):
        r = self.send("Runtime.evaluate", expression=expr,
                      returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            return f"<EXC {d.get('text')} {(d.get('exception') or {}).get('description', '')[:200]}>"
        return r["result"].get("value")

    def wait_ready(self, timeout=45):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.ev("!!document.querySelector('#richEditor .ProseMirror')"):
                time.sleep(0.6)
                return True
            time.sleep(0.25)
        return False

    def wait_for(self, expr, timeout=10, interval=0.25):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.ev(expr):
                return True
            time.sleep(interval)
        return False

    def type_in_source(self, text):
        """Edit through the textarea path, the way the source pane does."""
        escaped = json.dumps(text)
        self.ev("(() => { const ed = document.getElementById('editor');"
                f" ed.value += {escaped};"
                " ed.dispatchEvent(new Event('input')); return ed.value; })()")


def write_file(path, text):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def main():
    httpd, port = serve_source_tree()

    workdir = tempfile.mkdtemp(prefix="md-external-")
    sample = os.path.join(workdir, "sinkron.md")
    write_file(sample, "# Versi awal\n\nIsi pertama dari disk.\n")

    url = f"http://127.0.0.1:{port}/?path={urllib.parse.quote(os.path.abspath(sample))}"
    print("opening:", url)

    profile = tempfile.mkdtemp(prefix="md-external-profile-")
    proc = subprocess.Popen([
        EDGE, "--headless=new", "--disable-gpu", "--no-first-run",
        f"--remote-debugging-port={DEBUG_PORT}", "--remote-allow-origins=*",
        f"--user-data-dir={profile}", url,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    try:
        s = Session()
        print("\n== the editor starts from the file on disk ==")
        if not check("rich preview mounts", s.wait_ready()):
            print("  status:", s.ev("document.getElementById('saveStatus').textContent"))
            return 1
        check("opened file is in the buffer",
              "Versi awal" in (s.ev("getContent()") or ""))
        check("preview-only is the default view",
              s.ev("document.getElementById('workspace').classList.contains('view-preview')") is True)
        check("editor pane is hidden in this view",
              s.ev("getComputedStyle(document.getElementById('editorPane')).display") == "none")
        check("no warning before anything changes on disk",
              s.ev("document.getElementById('fileAlert').hidden") is True)
        check("toolbar reload is available for a real file",
              s.ev("document.getElementById('reloadBtn').disabled") is False)

        print("\n== a local edit is autosaved, then the file changes externally ==")
        s.type_in_source("\nCatatan lokal sebelum perubahan luar.\n")
        time.sleep(1.5)
        with open(sample, "r", encoding="utf-8") as fh:
            check("local edit reached the file", "Catatan lokal" in fh.read())

        external_one = ("# Versi eksternal\n\n"
                        "Perubahan dari luar Anemo yang harus bisa dimuat ulang.\n")
        write_file(sample, external_one)
        warned = s.wait_for("externalChange === true", timeout=10)
        check("external change is detected", warned)
        check("warning banner is rendered in preview-only mode",
              s.ev("(() => { const el = document.getElementById('fileAlert');"
                   " return !el.hidden && el.getClientRects().length > 0; })()") is True)
        check("banner sits outside the hidden editor pane",
              s.ev("document.getElementById('fileAlert').closest('.editor-pane') === null") is True)
        check("banner explains the external change",
              "berubah di luar Anemo" in (s.ev(
                  "document.getElementById('fileAlertText').textContent") or ""))
        check("toolbar reload lights up",
              s.ev("document.getElementById('reloadBtn').classList.contains('reload-attention')")
              is True)
        check("local buffer is not silently replaced",
              "Catatan lokal" in (s.ev("getContent()") or ""))

        print("\n== 'Muat ulang dari disk' syncs both surfaces ==")
        s.ev("document.getElementById('fileAlertPrimary').click()")
        synced = s.wait_for("externalChange === false && "
                            "(getContent() || '').includes('Versi eksternal')", timeout=10)
        check("reload pulls the external content into the buffer", synced,
              str(s.ev("getContent()"))[:120])
        check("rich preview shows the reloaded text",
              "Perubahan dari luar Anemo" in (s.ev(
                  "document.querySelector('#richEditor .ProseMirror').textContent") or ""))
        check("banner disappears after reload",
              s.ev("document.getElementById('fileAlert').hidden") is True)
        check("reload attention clears",
              s.ev("document.getElementById('reloadBtn').classList.contains('reload-attention')")
              is False)
        with open(sample, "r", encoding="utf-8") as fh:
            check("reloading did not write the old buffer back",
                  "Catatan lokal" not in fh.read())

        print("\n== 'Pertahankan versi saya' keeps and saves the screen version ==")
        s.type_in_source("\nEdit lokal kedua.\n")
        time.sleep(1.5)
        write_file(sample, "# Versi eksternal 2\n\nHarus dikalahkan versi lokal.\n")
        check("second external change is detected",
              s.wait_for("externalChange === true", timeout=10))
        s.ev("document.getElementById('fileAlertSecondary').click()")
        check("screen version survives 'keep mine'",
              "Edit lokal kedua" in (s.ev("getContent()") or ""))
        check("banner closes after choosing the screen version",
              s.ev("document.getElementById('fileAlert').hidden") is True)
        time.sleep(1.5)
        with open(sample, "r", encoding="utf-8") as fh:
            check("screen version is written over the external one",
                  "Edit lokal kedua" in fh.read())

        print("\n== dismissing the banner keeps the reload flow reachable ==")
        write_file(sample, "# Versi eksternal 3\n\nKonten ketiga dari luar.\n")
        check("third external change is detected",
              s.wait_for("externalChange === true", timeout=10))
        s.ev("document.getElementById('fileAlertDismiss').click()")
        check("banner is dismissed", s.ev("document.getElementById('fileAlert').hidden") is True)
        check("toolbar reload stays highlighted after dismiss",
              s.ev("document.getElementById('reloadBtn').classList.contains('reload-attention')")
              is True)
        check("tab is clean, so toolbar reload needs no confirm",
              s.ev("!!activeTab() && activeTab().dirty === false") is True)
        s.ev("document.getElementById('reloadBtn').click()")
        check("toolbar reload syncs the dismissed change",
              s.wait_for("(getContent() || '').includes('Versi eksternal 3')", timeout=10),
              str(s.ev("getContent()"))[:120])

        print("\n== an identical rewrite does not nag ==")
        with open(sample, "r", encoding="utf-8") as fh:
            same = fh.read()
        write_file(sample, same)
        time.sleep(3.0)
        check("same bytes on disk keep the editor in sync",
              s.ev("externalChange === false") is True)
        check("same-bytes rewrite shows no banner",
              s.ev("document.getElementById('fileAlert').hidden") is True)

        print()
        if FAILURES:
            print(f"RESULT: FAIL ({len(FAILURES)}): " + ", ".join(FAILURES))
            return 1
        print("RESULT: PASS (all checks)")
        return 0
    finally:
        proc.terminate()
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    sys.exit(main())
