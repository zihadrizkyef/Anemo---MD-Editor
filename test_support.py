"""Shared helpers for Anemo's end-to-end tests.

Every test launches the *packaged* Tauri ``Anemo.exe`` and drives the real
WebView2 window over the Chrome DevTools Protocol (CDP). There is no
``import app`` and no separate headless browser.

How the server port is found
----------------------------
The Rust server binds ``127.0.0.1:0`` (a random port). When the environment
variable ``ANEMO_TEST_PORT_FILE`` is set, the exe writes the bound port (as
text) to that file right after listening, before the window exists. This module
sets that variable to a unique file in a temporary directory and polls for it,
so tests never guess or scan ports. The hook is inert in normal runs.

Remote debugging
----------------
``WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=<port>``
makes WebView2 expose CDP on ``http://127.0.0.1:<port>/json`` (verified while
building the single-instance work). Tests select the page whose URL points at
the app's own HTTP port.
"""
import contextlib
import csv
import ctypes
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from ctypes import wintypes

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_EXE = os.path.join(ROOT, "src-tauri", "target", "release", "Anemo.exe")
EXE = os.path.abspath(os.environ.get("ANEMO_EXE") or DEFAULT_EXE)

if not os.path.isfile(EXE):
    raise SystemExit(
        f"Anemo.exe not found: {EXE}\n"
        "Build the Tauri release first (see README, 'Test') or set ANEMO_EXE "
        "to the built executable."
    )

FAILURES = []


# ---------------------------------------------------------------------------
# PASS / FAIL output (kept identical to the previous tests)
# ---------------------------------------------------------------------------

def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"  [{status}] {label}" + (f"  ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)
    return bool(condition)


def exit_code():
    return 0 if not FAILURES else 1


# ---------------------------------------------------------------------------
# Processes
# ---------------------------------------------------------------------------

def anemo_pids():
    """PIDs of running Anemo.exe processes (tasklist, no extra dependency)."""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Anemo.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    pids = []
    for row in csv.reader(io.StringIO(out.stdout)):
        if len(row) >= 2 and row[0].lower() == "anemo.exe":
            try:
                pids.append(int(row[1]))
            except ValueError:
                pass
    return pids


def kill_all_anemo(timeout=25):
    """Kill every Anemo.exe (and its child tree, including WebView2)."""
    try:
        subprocess.run(["taskkill", "/F", "/T", "/IM", "Anemo.exe"],
                       capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not anemo_pids():
            return True
        time.sleep(0.1)
    return not anemo_pids()


def kill_process_tree(proc, timeout=25):
    """Force-kill ``proc`` and everything it started, then reap it."""
    if proc is None:
        return
    if proc.poll() is None:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass


def webview2_pids_for_debug_port(debug_port):
    """WebView2 browser processes still carrying our debugging flag."""
    command = (
        "Get-CimInstance Win32_Process -Filter \"name='msedgewebview2.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*--remote-debugging-port={debug_port}*' }} | "
        "Select-Object -ExpandProperty ProcessId"
    )
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                             capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [int(line) for line in out.stdout.split() if line.strip().isdigit()]


def kill_webview2_for_debug_port(debug_port):
    for pid in webview2_pids_for_debug_port(debug_port):
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass


def wait_port_free(port, timeout=20):
    """Wait until nothing listens on 127.0.0.1:<port>."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as sock:
            sock.settimeout(0.3)
            if sock.connect_ex(("127.0.0.1", int(port))) != 0:
                return True
        time.sleep(0.1)
    return False


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# ---------------------------------------------------------------------------
# HTTP / port discovery
# ---------------------------------------------------------------------------

def http_ready(port, timeout=45):
    url = f"http://127.0.0.1:{int(port)}/"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(0.1)
    return False


def wait_port_file(path, timeout=45):
    """Poll for the port file, ignoring the empty/partial state."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with open(path, "r", encoding="ascii") as handle:
                text = handle.read().strip()
            if text:
                port = int(text)
                if 0 < port < 65536:
                    return port
        except (OSError, ValueError):
            pass
        time.sleep(0.05)
    raise RuntimeError(f"ANEMO_TEST_PORT_FILE was not written: {path}")


def cdp_targets(debug_port, timeout=1.0):
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{int(debug_port)}/json", timeout=timeout) as response:
            return json.load(response)
    except (urllib.error.URLError, OSError, ValueError):
        return []


def wait_cdp_page(debug_port, app_port, timeout=45):
    deadline = time.time() + timeout
    prefix = f"127.0.0.1:{int(app_port)}"
    while time.time() < deadline:
        for target in cdp_targets(debug_port):
            if (target.get("type") == "page"
                    and prefix in str(target.get("url", ""))
                    and target.get("webSocketDebuggerUrl")):
                return target
        time.sleep(0.1)
    raise RuntimeError(
        f"no CDP page target for 127.0.0.1:{app_port} on port {debug_port}")


# ---------------------------------------------------------------------------
# Launching the app
# ---------------------------------------------------------------------------

class App:
    """A launched Anemo process plus the context needed to talk to it."""

    def __init__(self, proc, port, debug_port, tempdir, port_file):
        self.proc = proc
        self.port = port
        self.debug_port = debug_port
        self.tempdir = tempdir
        self.port_file = port_file
        self.session = None
        self._closed = False

    def connect(self, timeout=45):
        if self.session is None:
            self.session = Session(self.debug_port, self.port, timeout=timeout)
        return self.session

    def launch_secondary(self, files=(), timeout=90):
        """Start a second Anemo.exe and wait for it to hand off and exit.

        The single-instance plugin forwards argv to the running process and
        terminates the new process, so this must return on its own.
        """
        proc = spawn_secondary(files)
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_process_tree(proc)
            raise RuntimeError(
                "a second Anemo.exe did not exit after forwarding its arguments")
        return SecondaryResult(proc.returncode, stdout or b"", stderr or b"")

    def main_window(self, timeout=40):
        return find_main_window(self.proc.pid, timeout=timeout)

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            if self.session is not None:
                self.session.close()
        finally:
            kill_process_tree(self.proc)
            kill_webview2_for_debug_port(self.debug_port)
            wait_port_free(self.debug_port, timeout=20)
            shutil.rmtree(self.tempdir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


class SecondaryResult:
    def __init__(self, returncode, stdout, stderr):
        self.returncode = returncode
        self.stdout = stdout.decode("utf-8", "replace")
        self.stderr = stderr.decode("utf-8", "replace")

    def __repr__(self):
        return (f"SecondaryResult(returncode={self.returncode}, "
                f"stderr={self.stderr[:200]!r})")


def _browser_arguments(existing, debug_port):
    flag = f"--remote-debugging-port={int(debug_port)}"
    existing = (existing or "").strip()
    return f"{existing} {flag}".strip() if existing else flag


def spawn_secondary(files=()):
    """Start Anemo.exe without the test port hook (it must exit by itself)."""
    env = os.environ.copy()
    env.pop("ANEMO_TEST_PORT_FILE", None)
    env.pop("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", None)
    args = [EXE] + [os.path.abspath(path) for path in files]
    return subprocess.Popen(args, env=env, cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def launch(files=(), debug_port=None):
    """Start Anemo.exe, wait for its server and webview, return an ``App``.

    `files` are passed as command-line arguments, so the first one is opened
    through the same ``?path=`` boot path a double-click uses.
    """
    kill_all_anemo()
    debug_port = int(debug_port) if debug_port else free_port()
    if not wait_port_free(debug_port, timeout=10):
        raise RuntimeError(f"debug port {debug_port} is already in use")
    tempdir = tempfile.mkdtemp(prefix="anemo-test-")
    port_file = os.path.join(tempdir, "port.txt")

    env = os.environ.copy()
    env["ANEMO_TEST_PORT_FILE"] = port_file
    env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = _browser_arguments(
        env.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"), debug_port)

    args = [EXE] + [os.path.abspath(path) for path in files]
    proc = subprocess.Popen(args, env=env, cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    app = App(proc, 0, debug_port, tempdir, port_file)
    try:
        app.port = wait_port_file(port_file)
        if not http_ready(app.port):
            raise RuntimeError(f"Anemo server on 127.0.0.1:{app.port} did not answer")
        wait_cdp_page(debug_port, app.port)
    except Exception:
        app.close()
        raise
    return app


# ---------------------------------------------------------------------------
# Settings (%APPDATA%\Anemo\settings.json)
# ---------------------------------------------------------------------------

def settings_path():
    root = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(root, "Anemo", "settings.json")


class SettingsBackup:
    """Byte-exact backup of the user's settings file."""

    def __init__(self):
        self.path = settings_path()
        self.existed = os.path.isfile(self.path)
        self.data = None
        if self.existed:
            with open(self.path, "rb") as handle:
                self.data = handle.read()

    def restore(self):
        directory = os.path.dirname(self.path)
        if self.existed:
            os.makedirs(directory, exist_ok=True)
            with open(self.path, "wb") as handle:
                handle.write(self.data)
        else:
            try:
                os.remove(self.path)
            except OSError:
                pass


@contextlib.contextmanager
def settings_backup():
    """Backup before touching settings; restore byte-exactly in the end.

    Any Anemo process still running at exit is killed first so its window-close
    handler cannot overwrite the restored file.
    """
    backup = SettingsBackup()
    try:
        yield backup
    finally:
        kill_all_anemo()
        backup.restore()


def read_settings():
    try:
        with open(settings_path(), "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def write_settings(value):
    """Write settings deterministically (dict or raw bytes/str)."""
    path = settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(value, (dict, list)):
        data = json.dumps(value).encode("utf-8")
    elif isinstance(value, str):
        data = value.encode("utf-8")
    else:
        data = bytes(value)
    with open(path, "wb") as handle:
        handle.write(data)


def wait_settings_window(predicate, timeout=20):
    """Poll the ``window`` key until ``predicate(window)`` holds (or timeout)."""
    deadline = time.time() + timeout
    window = None
    while time.time() < deadline:
        settings = read_settings()
        window = settings.get("window")
        if isinstance(window, dict) and predicate(window):
            return window
        time.sleep(0.1)
    return window


# ---------------------------------------------------------------------------
# CDP session
# ---------------------------------------------------------------------------

class Session:
    """A CDP session to the app's own WebView2 page."""

    def __init__(self, debug_port, app_port, timeout=45):
        import websocket  # websocket-client

        self.debug_port = int(debug_port)
        self.app_port = int(app_port)
        self.id = 0
        self.events = []
        target = wait_cdp_page(self.debug_port, self.app_port, timeout=timeout)
        self.ws = websocket.create_connection(
            target["webSocketDebuggerUrl"], timeout=60)
        self.send("Runtime.enable")
        self.send("Page.enable")

    def close(self):
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001 - closing must never mask a failure
            pass

    def send(self, method, **params):
        self.id += 1
        message_id = self.id
        self.ws.send(json.dumps({"id": message_id, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})
            if "method" in message:
                self.events.append(message)
                if len(self.events) > 4000:
                    del self.events[:2000]

    def ev(self, expr):
        result = self.send("Runtime.evaluate", expression=expr,
                           returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            details = result["exceptionDetails"]
            description = (details.get("exception") or {}).get("description", "")
            return f"<EXC {details.get('text')} {description[:200]}>"
        return result["result"].get("value")

    def wait_ready(self, timeout=60):
        """True once the page and the rich preview are fully up."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.ev("document.readyState === 'complete' && "
                           "!!document.querySelector('#richEditor .ProseMirror')"):
                    time.sleep(0.4)
                    return True
            except Exception:  # noqa: BLE001 - the context dies during a reload
                pass
            time.sleep(0.2)
        return False

    def wait_for(self, expr, timeout=15, interval=0.2):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.ev(expr):
                    return True
            except Exception:  # noqa: BLE001
                pass
            time.sleep(interval)
        return False

    def reload_page(self, timeout=60):
        """Reload in place and wait for the app to be ready again."""
        try:
            self.ev("window.__anemoReloadMark = true")
            self.send("Page.reload")
        except Exception:  # noqa: BLE001 - the old document may vanish mid-call
            pass
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if (self.ev("typeof window.__anemoReloadMark === 'undefined'")
                        and self.ev("document.readyState === 'complete' && "
                                    "!!document.querySelector('#richEditor .ProseMirror')")):
                    time.sleep(0.6)
                    return True
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.25)
        return False

    def reset_storage(self, timeout=60):
        """Forget tabs/theme from previous runs, then reload into a clean app.

        WebView2 keeps its profile between launches, so without this a test
        would inherit the previous test's tabs. Settings (server side) are
        handled separately by ``settings_backup``.
        """
        if not self.wait_ready(timeout=timeout):
            return False
        self.ev("(() => { try { localStorage.clear(); } catch (e) {} return true; })()")
        return self.reload_page(timeout=timeout)

    def tab_labels(self):
        return self.ev("Array.from(document.querySelectorAll('#tabbar .tab')).map(t => "
                       "t.querySelector('.tab-label').textContent.trim())")

    def wait_for_tabs(self, count, timeout=25):
        deadline = time.time() + timeout
        labels = None
        while time.time() < deadline:
            labels = self.tab_labels()
            if isinstance(labels, list) and len(labels) == count:
                time.sleep(0.4)
                return labels
            time.sleep(0.2)
        return labels

    def open_tab(self, index):
        self.ev(f"document.querySelectorAll('#tabbar .tab .tab-label')[{index}].click()")
        time.sleep(0.6)

    def runtime_exceptions(self):
        """Uncaught page exceptions collected since the session started."""
        found = []
        for event in self.events:
            if event.get("method") == "Runtime.exceptionThrown":
                details = event.get("params", {}).get("exceptionDetails", {})
                found.append(details.get("text")
                             or (details.get("exception") or {}).get("description", ""))
        return found


# ---------------------------------------------------------------------------
# Win32 window helpers (ctypes)
# ---------------------------------------------------------------------------

if sys.platform == "win32":
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:  # noqa: BLE001 - older Windows
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass

user32 = ctypes.WinDLL("user32", use_last_error=True)

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
user32.GetDpiForWindow.restype = wintypes.UINT
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsZoomed.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
user32.MonitorFromRect.restype = ctypes.c_void_p

SW_MAXIMIZE = 3
SW_MINIMIZE = 6
SW_RESTORE = 9
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
WM_CLOSE = 0x0010
MONITOR_DEFAULTTONULL = 0
GW_OWNER = 4
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND


def _windows_of_pid(pid):
    found = []

    @EnumWindowsProc
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == int(pid):
            found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    return found


def window_class(hwnd):
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


def window_title(hwnd):
    buffer = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buffer, 512)
    return buffer.value


def find_main_window(pid, timeout=40):
    """The visible top-level Tauri window owned by ``pid``."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for hwnd in _windows_of_pid(pid):
            if not user32.IsWindowVisible(hwnd):
                continue
            if user32.GetWindow(hwnd, GW_OWNER):
                continue
            left, top, right, bottom = window_rect(hwnd)
            if window_class(hwnd) == "Tauri Window" or (right - left > 200 and bottom - top > 100):
                return hwnd
        time.sleep(0.1)
    raise RuntimeError(f"no visible Anemo window for pid {pid}")


def window_rect(hwnd):
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    return (rect.left, rect.top, rect.right, rect.bottom)


def client_size(hwnd):
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    return (rect.right, rect.bottom)


def client_origin(hwnd):
    point = wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(point)):
        raise ctypes.WinError(ctypes.get_last_error())
    return (point.x, point.y)


def dpi_scale(hwnd):
    dpi = user32.GetDpiForWindow(hwnd) or 96
    return dpi / 96.0


def set_window_rect(hwnd, x, y, width, height):
    return bool(user32.SetWindowPos(hwnd, None, int(x), int(y), int(width), int(height),
                                    SWP_NOZORDER | SWP_NOACTIVATE))


def show_window(hwnd, command):
    return bool(user32.ShowWindow(hwnd, int(command)))


def is_zoomed(hwnd):
    return bool(user32.IsZoomed(hwnd))


def is_iconic(hwnd):
    return bool(user32.IsIconic(hwnd))


def post_close(hwnd):
    return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


def is_foreground(hwnd):
    return user32.GetForegroundWindow() == hwnd


def wait_foreground(hwnd, timeout=8):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_foreground(hwnd):
            return True
        time.sleep(0.1)
    return is_foreground(hwnd)


def wait_zoomed(hwnd, expected, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_zoomed(hwnd) == expected:
            return True
        time.sleep(0.1)
    return is_zoomed(hwnd) == expected


def wait_iconic(hwnd, expected, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_iconic(hwnd) == expected:
            return True
        time.sleep(0.1)
    return is_iconic(hwnd) == expected


def monitor_intersects(rect):
    left, top, right, bottom = rect
    win_rect = wintypes.RECT(left, top, right, bottom)
    return bool(user32.MonitorFromRect(ctypes.byref(win_rect), MONITOR_DEFAULTTONULL))


# ---------------------------------------------------------------------------
# Small test conveniences
# ---------------------------------------------------------------------------

def close_app_window(app, hwnd=None, timeout=30):
    """Ask the real window to close (WM_CLOSE) and wait for the process."""
    hwnd = hwnd or app.main_window()
    if not post_close(hwnd):
        raise RuntimeError("PostMessage(WM_CLOSE) failed")
    try:
        app.proc.wait(timeout=timeout)
    finally:
        app.close()
