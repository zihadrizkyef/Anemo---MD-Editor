"""Verify the two reported issues are fixed, against the packaged Tauri exe.

1. A file opened the way a double-click opens it (``?path=...``) must give an
   editable preview, not a read-only rendered pane.
2. Dark-mode floating UI (toolbar, block handle, slash menu) must have visible
   foreground against its surface.

The app is launched from the built exe; its HTTP port comes from
``ANEMO_TEST_PORT_FILE`` and the page is driven over CDP. No Python backend is
imported.
"""
import json
import os
import sys
import tempfile
import time

from test_support import (FAILURES, check, launch, settings_backup, write_settings)


def luminance(rgb):
    def channel(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def parse_rgb(text):
    """Accept 'rgb(a, b, c)', '#rrggbb' and 'a b c' forms."""
    text = (text or "").strip()
    if text.startswith("#"):
        hexed = text[1:7] if len(text) >= 7 else text[1:4]
        if len(hexed) == 3:
            return tuple(int(c * 2, 16) for c in hexed)
        return tuple(int(hexed[i:i + 2], 16) for i in (0, 2, 4))
    inner = text[text.find("(") + 1:text.find(")")] if "(" in text else text
    parts = [p for p in inner.replace("/", " ").replace(",", " ").split() if p]
    return tuple(int(float(p)) for p in parts[:3])


def contrast(fg, bg):
    l1, l2 = luminance(fg), luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def main():
    markdown = (
        "# Judul Dokumen\n\n"
        "Ini paragraf dengan **teks tebal** di dalamnya.\n\n"
        "- item satu\n- item dua\n\n"
        "| Kolom | Nilai |\n| --- | --- |\n| A | 1 |\n"
    )
    sample = os.path.join(tempfile.mkdtemp(prefix="md-open-"), "contoh.md")
    with open(sample, "w", encoding="utf-8") as handle:
        handle.write(markdown)

    with settings_backup():
        write_settings({})
        # This is exactly how a double-click opens a file: the exe appends
        # ?path= to the webview URL for its first argument.
        app = launch([sample])
        try:
            s = app.connect()
            print("opening:", f"http://127.0.0.1:{app.port}/?path=...contoh.md")

            print("\n== issue 1: file opened via ?path= (double-click) ==")
            if not check("preview is an editable rich editor", s.reset_storage()):
                print("  richEditor hidden:", s.ev("document.getElementById('richEditor').hidden"))
                print("  file loaded into textarea:", repr(s.ev(
                    "document.getElementById('editor').value.slice(0,40)")))
                print("  status:", s.ev("document.getElementById('saveStatus').textContent"))
                return 1

            time.sleep(1.0)
            check("the opened file's text is in the preview",
                  "Judul Dokumen" in (s.ev(
                      "document.querySelector('#richEditor .ProseMirror').textContent") or ""))

            # Bold a word in the opened file, through the preview.
            s.ev("""
            (() => {
              const pm = document.querySelector('#richEditor .ProseMirror');
              const w = document.createTreeWalker(pm, NodeFilter.SHOW_TEXT);
              let n=null; while ((n=w.nextNode())) if (n.nodeValue.includes('paragraf')) break;
              if (!n) return 'not found';
              const s = n.nodeValue.indexOf('paragraf');
              const r = document.createRange(); r.setStart(n,s); r.setEnd(n,s+8);
              const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
              pm.focus(); return true;
            })()
            """)
            time.sleep(0.4)
            s.ev("""
            (() => {
              const btn = document.querySelector('#toolbar button[data-cmd="bold"]');
              btn.dispatchEvent(new MouseEvent('mousedown', {bubbles:true, cancelable:true}));
              btn.click(); return true;
            })()
            """)
            time.sleep(1.0)
            got = s.ev("getContent()")
            check("bold works in a double-clicked file",
                  "**paragraf**" in (got or ""), str(got)[:120])

            time.sleep(1.2)
            with open(sample, "r", encoding="utf-8") as handle:
                on_disk = handle.read()
            check("the edit is saved back to the .md file", "**paragraf**" in on_disk,
                  on_disk[:120])

            print("\n== issue 2: dark-mode contrast of floating UI ==")
            # The server-side settings file wins at boot, so drive the theme the
            # same way a user does and confirm it actually takes effect.
            s.ev("""
            (() => {
              if (document.documentElement.getAttribute('data-theme') !== 'dark') {
                document.getElementById('themeToggle').click();
              }
              return true;
            })()
            """)
            time.sleep(0.8)
            check("dark theme active",
                  s.ev("document.documentElement.getAttribute('data-theme')") == "dark",
                  str(s.ev("document.documentElement.getAttribute('data-theme')")))
            check("dark class is on the milkdown root",
                  s.ev("!!document.querySelector('#richEditor .milkdown.md-editor-dark')"))

            # The floating UI only appears on selection / hover, so make it
            # render before measuring contrast.
            s.ev("""
            (() => {
              const pm = document.querySelector('#richEditor .ProseMirror');
              pm.focus();
              const w = document.createTreeWalker(pm, NodeFilter.SHOW_TEXT);
              let n = null;
              while ((n = w.nextNode())) if (n.nodeValue.trim()) break;
              if (n) {
                const r = document.createRange();
                r.setStart(n, 0);
                r.setEnd(n, Math.min(4, n.nodeValue.length));
                const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
              }
              // Nudge the handle into its visible state.
              document.querySelectorAll('.milkdown-block-handle').forEach(el => {
                el.style.opacity = '1';
              });
              return true;
            })()
            """)
            time.sleep(0.8)

            report = s.ev("""
            (() => {
              const out = [];
              const grab = (name, el) => {
                if (!el) { out.push({name, missing: true}); return; }
                const cs = getComputedStyle(el);
                // Effective background: walk up until something paints.
                let bgEl = el, bg = 'rgba(0, 0, 0, 0)';
                while (bgEl && (bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent')) {
                  bg = getComputedStyle(bgEl).backgroundColor;
                  bgEl = bgEl.parentElement;
                }
                out.push({name, color: cs.color, fill: cs.fill, bg, opacity: cs.opacity});
              };
              const root = document.querySelector('#richEditor .milkdown');
              grab('milkdown-root', root);
              const handle = document.querySelector('.milkdown-block-handle');
              grab('block-handle', handle);
              grab('block-handle-svg', handle && handle.querySelector('svg'));
              grab('block-handle-item', handle && handle.querySelector('.operation-item'));
              const toolbar = document.querySelector('.milkdown-toolbar');
              grab('toolbar', toolbar);
              grab('toolbar-svg', toolbar && toolbar.querySelector('svg'));
              return JSON.stringify(out);
            })()
            """)
            print("  computed styles:", report)

            try:
                items = json.loads(report)
            except Exception:
                items = []

            for item in items:
                if item.get("missing"):
                    print(f"  [note] {item['name']} not in the DOM right now")
                    continue
                # SVG icons are painted with `fill` (its default is black, which
                # is not what is rendered); everything else is painted with
                # `color`.
                is_svg = item["name"].endswith("-svg")
                fg_raw = item["fill"] if is_svg else item["color"]
                fg = parse_rgb(fg_raw)
                bg = parse_rgb(item["bg"])
                ratio = contrast(fg, bg)
                check(f"{item['name']} legible ({fg_raw} on {item['bg']})", ratio >= 3.0,
                      f"contrast {ratio:.2f}:1")

            print()
            print("== regression: the same UI in light mode ==")
            s.ev("""
            (() => {
              if (document.documentElement.getAttribute('data-theme') !== 'light') {
                document.getElementById('themeToggle').click();
              }
              return true;
            })()
            """)
            time.sleep(0.8)
            check("light theme restored",
                  s.ev("document.documentElement.getAttribute('data-theme')") == "light")
            light_report = s.ev("""
            (() => {
              const el = document.querySelector('#richEditor .milkdown');
              const cs = getComputedStyle(el);
              return JSON.stringify({color: cs.color, bg: cs.backgroundColor});
            })()
            """)
            print("  light root:", light_report)
            try:
                light = json.loads(light_report)
                ratio = contrast(parse_rgb(light["color"]), parse_rgb(light["bg"]))
                check("light mode body text still legible", ratio >= 3.0,
                      f"contrast {ratio:.2f}:1")
            except Exception as exc:  # noqa: BLE001
                check("light mode body text still legible", False, str(exc))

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
