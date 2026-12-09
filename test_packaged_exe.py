"""Verify the *packaged* Tauri Anemo.exe serves a working rich preview.

Launches the exe itself (its server port is read from ANEMO_TEST_PORT_FILE, no
PowerShell port hunt, no separate browser), checks that the embedded assets are
served, then drives the real WebView2 window over CDP: rich editor mounts and
bold applies through a preview selection.
"""
import json
import sys
import time
import urllib.request

from test_support import (FAILURES, check, launch, settings_backup, write_settings)


def fetch_asset(port, asset):
    url = f"http://127.0.0.1:{port}/{asset}"
    with urllib.request.urlopen(url, timeout=15) as response:
        return response.status, response.headers.get("Content-Type", ""), response.read()


def main():
    with settings_backup():
        write_settings({})
        app = launch()
        try:
            print("packaged app serving on:", f"http://127.0.0.1:{app.port}/")

            # The packaged server must expose the real frontend and bundle.
            for asset in ("rich-editor.js", "rich-editor.css", "script.js", "style.css"):
                try:
                    status, content_type, body = fetch_asset(app.port, asset)
                    check(f"{asset} served", status == 200 and len(body) > 0,
                          f"status={status} size={len(body)}")
                    print(f"  [ok] {asset} ({len(body)} bytes, {content_type})")
                except Exception as exc:  # noqa: BLE001
                    check(f"{asset} served", False, repr(exc))
                    return 1

            s = app.connect()
            if not check("rich editor mounted in packaged app", s.reset_storage()):
                return 1
            time.sleep(0.6)

            s.ev("setContent('Halo dunia ini teks biasa.\\n')")
            time.sleep(0.9)
            s.ev("""
            (() => {
              const pm = document.querySelector('#richEditor .ProseMirror');
              const w = document.createTreeWalker(pm, NodeFilter.SHOW_TEXT);
              let n=null; while ((n=w.nextNode())) if (n.nodeValue.includes('dunia')) break;
              const s = n.nodeValue.indexOf('dunia');
              const r = document.createRange(); r.setStart(n,s); r.setEnd(n,s+5);
              const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
              pm.focus(); return true;
            })()
            """)
            time.sleep(0.4)
            s.ev("""
            (() => {
              const btn = document.querySelector('#toolbar button[data-cmd="bold"]');
              btn.dispatchEvent(new MouseEvent('mousedown', {bubbles:true, cancelable:true}));
              btn.click();
              return true;
            })()
            """)
            time.sleep(1.0)
            result = s.ev("getContent()")
            print("markdown after bold:", json.dumps(result))

            ok = isinstance(result, str) and "**dunia**" in result
            check("bold works in the packaged exe", ok, str(result)[:120])
            print("PACKAGED BOLD:", "PASS" if ok else "FAIL")

            if FAILURES:
                print(f"RESULT: FAIL ({len(FAILURES)}): " + ", ".join(FAILURES))
                return 1
            print("RESULT: PASS (all checks)")
            return 0
        finally:
            app.close()


if __name__ == "__main__":
    sys.exit(main())
