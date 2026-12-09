"""End-to-end test for Anemo's window geometry persistence (T6).

Runs against the built Tauri exe and its real native window (no headless
browser). Settings are backed up byte-exactly and restored in the end.

Scenarios:

1. Move/resize to a normal rectangle, close with WM_CLOSE -> ``window`` in
   ``%APPDATA%\\Anemo\\settings.json`` matches; relaunch restores it.
2. Maximize, close -> ``maximized: true`` without destroying the normal size;
   relaunch is maximized; SW_RESTORE returns to the normal size.
3. A saved position far off-screen -> relaunch places the window on a monitor.
4. Old Python-style settings (theme + window) -> geometry is applied and the
   theme survives the close.
"""
import sys
import time

from test_support import (FAILURES, check, client_size, close_app_window,
                          dpi_scale, is_zoomed, launch, monitor_intersects,
                          read_settings, set_window_rect, settings_backup,
                          show_window, wait_settings_window, wait_zoomed,
                          window_rect, write_settings, SW_MAXIMIZE, SW_RESTORE)

TOLERANCE = 6  # physical pixels; absorbs DPI rounding and window borders


def geometry(hwnd):
    return {
        "scale": dpi_scale(hwnd),
        "outer": window_rect(hwnd),
        "client": client_size(hwnd),
    }


def check_window(prefix, saved, hwnd, expect_maximized):
    info = geometry(hwnd)
    scale = info["scale"]
    left, top, right, bottom = info["outer"]
    width, height = info["client"]
    ok = True
    ok &= check(f"{prefix}: not maximized", is_zoomed(hwnd) is expect_maximized,
                f"zoomed={is_zoomed(hwnd)}")
    ok &= check(f"{prefix}: x restored", abs(left - saved["x"] * scale) <= TOLERANCE,
                f"x={left} expected~{saved['x'] * scale:.0f}")
    ok &= check(f"{prefix}: y restored", abs(top - saved["y"] * scale) <= TOLERANCE,
                f"y={top} expected~{saved['y'] * scale:.0f}")
    ok &= check(f"{prefix}: width restored", abs(width - saved["width"] * scale) <= TOLERANCE,
                f"width={width} expected~{saved['width'] * scale:.0f}")
    ok &= check(f"{prefix}: height restored", abs(height - saved["height"] * scale) <= TOLERANCE,
                f"height={height} expected~{saved['height'] * scale:.0f}")
    return ok


def main():
    with settings_backup():
        print("\n== normal rectangle: move/resize, close, relaunch ==")
        write_settings({})
        app = launch()
        hwnd = app.main_window()
        scale = dpi_scale(hwnd)
        check("window starts unmaximized", is_zoomed(hwnd) is False)
        check("SetWindowPos succeeded", set_window_rect(hwnd, 300, 200, 1100, 760))
        time.sleep(0.8)

        before = geometry(hwnd)
        close_app_window(app, hwnd)
        saved = wait_settings_window(lambda window: "width" in window)
        check("window key was written on close", isinstance(saved, dict), str(saved))
        if not isinstance(saved, dict):
            return 1
        check("window key has the documented shape",
              set(saved) == {"maximized", "width", "height", "x", "y"}, str(saved))
        check("normal close stores maximized=false", saved.get("maximized") is False,
              str(saved))
        check("saved x matches the placed window",
              abs(saved["x"] - 300 / scale) <= 3,
              f"saved={saved['x']} expected~{300 / scale:.1f}")
        check("saved y matches the placed window",
              abs(saved["y"] - 200 / scale) <= 3,
              f"saved={saved['y']} expected~{200 / scale:.1f}")
        check("saved width is the inner width",
              abs(saved["width"] - before["client"][0] / before["scale"]) <= 2,
              f"saved={saved['width']} client={before['client'][0]}")
        check("saved height is the inner height",
              abs(saved["height"] - before["client"][1] / before["scale"]) <= 2,
              f"saved={saved['height']} client={before['client'][1]}")

        app2 = launch()
        try:
            hwnd2 = app2.main_window()
            time.sleep(0.8)
            check_window("relaunch", saved, hwnd2, expect_maximized=False)

            print("\n== maximized: close and relaunch, then restore ==")
            normal = saved
            show_window(hwnd2, SW_MAXIMIZE)
            check("window is maximized", wait_zoomed(hwnd2, True, timeout=10))
            close_app_window(app2, hwnd2)
            saved_max = wait_settings_window(lambda window: window.get("maximized") is True)
            check("maximized state was saved",
                  isinstance(saved_max, dict) and saved_max.get("maximized") is True,
                  str(saved_max))
            check("normal width survived maximizing",
                  isinstance(saved_max, dict) and
                  abs(saved_max.get("width", 0) - normal["width"]) <= 2,
                  f"{saved_max} vs {normal}")
            check("normal height survived maximizing",
                  isinstance(saved_max, dict) and
                  abs(saved_max.get("height", 0) - normal["height"]) <= 2,
                  f"{saved_max} vs {normal}")
        finally:
            app2.close()
            # close_app_window already closed the process; this is a no-op guard.

        app3 = launch()
        try:
            hwnd3 = app3.main_window()
            check("relaunch starts maximized", wait_zoomed(hwnd3, True, timeout=10))
            show_window(hwnd3, SW_RESTORE)
            check("SW_RESTORE leaves the maximized state",
                  wait_zoomed(hwnd3, False, timeout=10))
            time.sleep(0.6)
            check_window("restored", normal, hwnd3, expect_maximized=False)
        finally:
            app3.close()

        print("\n== an off-screen saved position is brought back ==")
        write_settings({"window": {"maximized": False, "width": 1000, "height": 700,
                                   "x": -50000, "y": -50000}})
        app4 = launch()
        try:
            hwnd4 = app4.main_window()
            time.sleep(0.8)
            rect = window_rect(hwnd4)
            check("window intersects a monitor", monitor_intersects(rect), str(rect))
            check("window is not left off-screen", rect[0] != -50000 and rect[1] != -50000,
                  str(rect))
        finally:
            app4.close()

        print("\n== legacy Python-style settings (theme + window) ==")
        write_settings({"theme": "dark",
                        "window": {"maximized": False, "width": 900, "height": 650,
                                   "x": 100, "y": 80}})
        app5 = launch()
        try:
            hwnd5 = app5.main_window()
            time.sleep(0.8)
            info = geometry(hwnd5)
            scale5 = info["scale"]
            width5, height5 = info["client"]
            left5, top5, _, _ = info["outer"]
            check("legacy width applied", abs(width5 - 900 * scale5) <= TOLERANCE,
                  f"width={width5} expected~{900 * scale5:.0f}")
            check("legacy height applied", abs(height5 - 650 * scale5) <= TOLERANCE,
                  f"height={height5} expected~{650 * scale5:.0f}")
            check("legacy position applied", abs(left5 - 100 * scale5) <= TOLERANCE and
                  abs(top5 - 80 * scale5) <= TOLERANCE,
                  f"pos=({left5},{top5}) expected~({100 * scale5:.0f},{80 * scale5:.0f})")

            s = app5.connect()
            check("legacy theme is applied", s.wait_for(
                "document.documentElement.getAttribute('data-theme') === 'dark'", timeout=20),
                str(s.ev("document.documentElement.getAttribute('data-theme')")))

            close_app_window(app5, hwnd5)
            after = wait_settings_window(lambda window: "width" in window)
            check("theme survived the close", read_settings().get("theme") == "dark",
                  str(read_settings()))
            check("window key was refreshed by the close",
                  isinstance(after, dict) and "maximized" in after, str(after))
        finally:
            app5.close()

        print()
        if FAILURES:
            print(f"RESULT: FAIL ({len(FAILURES)}): " + ", ".join(FAILURES))
            return 1
        print("RESULT: PASS (all checks)")
        return 0


if __name__ == "__main__":
    sys.exit(main())
