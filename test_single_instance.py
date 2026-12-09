"""End-to-end test for Anemo's single-instance behavior (T5).

Scenarios:

1. Launch with file A -> one process, one tab.
2. Launch a second exe with file B -> the second process hands off and exits;
   still one process, tabs A+B, B active.
3. Launch without arguments -> no new tab, still one process, window not
   minimized (and focused).
4. Five rapid launches with the same and different files -> still one process,
   no duplicate tabs, no page exception.
5. Minimize, then launch a file -> the window is restored (not minimized) and
   the file opens as a tab.

All launches use the built Tauri exe. The first launch's server port is read
from ANEMO_TEST_PORT_FILE; the page is driven over CDP.
"""
import os
import sys
import tempfile
import time

from test_support import (FAILURES, anemo_pids, check, is_iconic, launch,
                          settings_backup, show_window, spawn_secondary,
                          wait_foreground, wait_iconic, write_settings,
                          SW_MINIMIZE)


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def wait_secondaries(procs, timeout=60):
    """Wait for every forwarded launch to exit on its own."""
    deadline = time.time() + timeout
    results = []
    for proc in procs:
        remaining = max(0.1, deadline - time.time())
        try:
            stdout, stderr = proc.communicate(timeout=remaining)
            results.append((proc.returncode,
                            stderr.decode("utf-8", "replace")))
        except Exception:  # noqa: BLE001 - timeout or pipe failure
            from test_support import kill_process_tree
            kill_process_tree(proc)
            results.append((None, "did not exit"))
    return results


def main():
    workdir = tempfile.mkdtemp(prefix="md-instance-")
    files = {name: os.path.join(workdir, f"catatan-{name}.md") for name in "abcde"}
    for name, path in files.items():
        write(path, f"# Dokumen {name.upper()}\n\nIsi dokumen {name.upper()}.\n")

    with settings_backup():
        write_settings({})
        app = launch([files["a"]])
        try:
            s = app.connect()
            hwnd = app.main_window()
            if not check("app becomes ready", s.reset_storage()):
                return 1

            print("\n== a single launch owns one process and one tab ==")
            check("exactly one Anemo process", len(anemo_pids()) == 1,
                  str(anemo_pids()))
            labels = s.wait_for_tabs(1)
            check("tab A is open", labels == ["catatan-a.md"], str(labels))

            print("\n== a second launch with another file hands off and exits ==")
            result = app.launch_secondary([files["b"]])
            check("second process exited by itself", result.returncode == 0, repr(result))
            labels = s.wait_for_tabs(2)
            check("file B opened as a new tab", labels == ["catatan-a.md", "catatan-b.md"],
                  str(labels))
            check("file B is the active document",
                  "Dokumen B" in (s.ev("getContent()") or ""))
            check("still exactly one process", len(anemo_pids()) == 1,
                  str(anemo_pids()))

            print("\n== a launch without arguments only focuses the window ==")
            before = s.tab_labels()
            result = app.launch_secondary()
            check("argument-less second process exited", result.returncode == 0,
                  repr(result))
            time.sleep(1.0)
            check("no tab was added", s.tab_labels() == before,
                  f"{before} -> {s.tab_labels()}")
            check("still exactly one process", len(anemo_pids()) == 1,
                  str(anemo_pids()))
            check("window is not minimized", is_iconic(hwnd) is False)
            check("window is focused", wait_foreground(hwnd, timeout=8))

            print("\n== five rapid launches, same and different files ==")
            exceptions_before = len(s.runtime_exceptions())
            launches = [
                [files["b"]],
                [files["c"]],
                [files["b"]],
                [files["d"]],
                [files["a"]],
            ]
            procs = [spawn_secondary(argument) for argument in launches]
            results = wait_secondaries(procs)
            check("every rapid launch exited by itself",
                  all(code == 0 for code, _stderr in results), repr(results))
            expected = {"catatan-a.md", "catatan-b.md", "catatan-c.md", "catatan-d.md"}
            deadline = time.time() + 25
            labels = s.tab_labels() or []
            while time.time() < deadline and set(labels) != expected:
                time.sleep(0.25)
                labels = s.tab_labels() or []
            check("all four distinct files are open", set(labels) == expected, str(labels))
            check("no duplicate tab for a file launched twice",
                  len(labels) == len(set(labels)), str(labels))
            check("still exactly one process", len(anemo_pids()) == 1,
                  str(anemo_pids()))
            check("no new page exception",
                  len(s.runtime_exceptions()) == exceptions_before,
                  str(s.runtime_exceptions()[exceptions_before:])[:300])

            print("\n== a launch restores a minimized window ==")
            show_window(hwnd, SW_MINIMIZE)
            check("window is minimized", wait_iconic(hwnd, True, timeout=8))
            result = app.launch_secondary([files["e"]])
            check("launch while minimized exited", result.returncode == 0, repr(result))
            check("window is restored, not minimized",
                  wait_iconic(hwnd, False, timeout=10))
            check("the new file opened as a tab",
                  s.wait_for("Array.from(document.querySelectorAll('#tabbar .tab'))"
                             ".some(t => t.textContent.includes('catatan-e.md'))", timeout=15))
            check("still exactly one process", len(anemo_pids()) == 1,
                  str(anemo_pids()))
            check("no page exception after restore",
                  len(s.runtime_exceptions()) == exceptions_before,
                  str(s.runtime_exceptions()[exceptions_before:])[:300])

            print()
            if FAILURES:
                print(f"RESULT: FAIL ({len(FAILURES)}): " + ", ".join(FAILURES))
                return 1
            print("RESULT: PASS (all checks)")
            return 0
        finally:
            app.close()


if __name__ == "__main__":
    sys.exit(main())
