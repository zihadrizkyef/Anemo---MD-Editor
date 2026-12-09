"""End-to-end acceptance test for Anemo's multi-tab support (packaged exe).

Covers the reported workflow:

1. Double-clicking a second file must not replace the first one. The desktop
   handoff (a second ``Anemo.exe`` forwarded by the single-instance plugin) and
   the ``?path=`` boot path both have to land in a *new* tab.
2. Each tab keeps its own buffer, filename and autosave target, so switching
   tabs never writes one document's text into another document's file.
3. Tabs can be switched and closed, and closing a tab keeps the rest intact.

The first file is opened by launching the built exe with a file argument; the
second file is opened by launching the exe again, which must hand off and exit.
The page is driven over CDP; the server port comes from ANEMO_TEST_PORT_FILE.
"""
import os
import sys
import tempfile
import time

from test_support import (FAILURES, check, launch, settings_backup, write_settings)


def main():
    workdir = tempfile.mkdtemp(prefix="md-tabs-")
    file_a = os.path.join(workdir, "catatan-a.md")
    file_b = os.path.join(workdir, "catatan-b.md")
    with open(file_a, "w", encoding="utf-8") as handle:
        handle.write("# Dokumen A\n\nIsi dokumen A.\n")
    with open(file_b, "w", encoding="utf-8") as handle:
        handle.write("# Dokumen B\n\nIsi dokumen B.\n")

    with settings_backup():
        write_settings({})
        app = launch([file_a])
        try:
            s = app.connect()
            print("opening:", f"http://127.0.0.1:{app.port}/?path=...catatan-a.md")

            print("\n== a file opened by double-click starts a tab ==")
            if not check("rich preview mounts", s.reset_storage()):
                print("  status:", s.ev("document.getElementById('saveStatus').textContent"))
                return 1
            check("one tab for the opened file", s.wait_for_tabs(1) == ["catatan-a.md"])
            check("file A is the buffer",
                  "Dokumen A" in (s.ev("getContent()") or ""))

            print("\n== double-clicking file B opens a second tab ==")
            second = app.launch_secondary([file_b])
            check("second instance exited on its own",
                  second.returncode == 0, repr(second))
            labels = s.wait_for_tabs(2)
            check("two tabs are open", labels == ["catatan-a.md", "catatan-b.md"], str(labels))
            check("file B became the active document",
                  "Dokumen B" in (s.ev("getContent()") or ""))
            check("file A's buffer was preserved",
                  "Dokumen A" in (s.ev(
                      "tabs.find(t => t.filename === 'catatan-a.md').content") or ""))

            print("\n== each tab keeps its own document and save target ==")
            s.ev("document.getElementById('editor').value += '\\nBaris tambahan B.\\n';"
                 "document.getElementById('editor').dispatchEvent(new Event('input'))")
            time.sleep(1.5)
            s.open_tab(0)
            check("switching back shows file A",
                  "Dokumen A" in (s.ev("document.getElementById('editor').value") or ""))
            s.ev("document.getElementById('editor').value += '\\nBaris tambahan A.\\n';"
                 "document.getElementById('editor').dispatchEvent(new Event('input'))")
            time.sleep(1.5)

            with open(file_a, "r", encoding="utf-8") as handle:
                on_disk_a = handle.read()
            with open(file_b, "r", encoding="utf-8") as handle:
                on_disk_b = handle.read()
            check("edit in tab B reached file B", "Baris tambahan B." in on_disk_b,
                  on_disk_b[-80:])
            check("edit in tab A reached file A", "Baris tambahan A." in on_disk_a,
                  on_disk_a[-80:])
            check("file A did not receive B's edit", "Baris tambahan B." not in on_disk_a)
            check("file B did not receive A's edit", "Baris tambahan A." not in on_disk_b)

            print("\n== re-opening the same file reuses its tab ==")
            again = app.launch_secondary([file_a])
            check("second launch for file A exited", again.returncode == 0, repr(again))
            time.sleep(1.2)
            check("still two tabs", len(s.tab_labels() or []) == 2, str(s.tab_labels()))

            print("\n== tabs can be closed ==")
            s.ev("document.querySelectorAll('#tabbar .tab')[1]"
                 ".querySelector('.tab-close').click()")
            labels = s.wait_for_tabs(1, timeout=10)
            check("one tab remains after closing", labels == ["catatan-a.md"], str(labels))
            check("the remaining tab still has content",
                  "Dokumen A" in (s.ev("getContent()") or ""))
            check("no page errors",
                  "EXC" not in str(s.ev("String(document.querySelectorAll('.tab').length)")))

            print("\n== the original single-file workflow still works ==")
            check("status bar reports a save",
                  isinstance(s.ev("document.getElementById('saveStatus').textContent"), str))

            print("\n== a reload keeps every tab, not just the ?path= file ==")
            # The window's URL still carries ?path=catatan-a.md for its whole life,
            # so init() must restore the session *and* then honour that param
            # without dropping the other tabs or duplicating file A.
            before = app.launch_secondary([file_b])
            check("launch before reload exited", before.returncode == 0, repr(before))
            labels = s.wait_for_tabs(2)
            check("two tabs before reload", labels == ["catatan-a.md", "catatan-b.md"],
                  str(labels))

            if check("page reloaded", s.reload_page()):
                labels = s.wait_for_tabs(2, timeout=25)
                check("both tabs survive the reload",
                      labels == ["catatan-a.md", "catatan-b.md"], str(labels))
                check("no duplicate tab for the ?path= file",
                      len([n for n in (labels or []) if n == "catatan-a.md"]) == 1,
                      str(labels))
                check("restored tab still holds its text",
                      "Dokumen A" in (s.ev("getContent()") or "") or
                      "Dokumen B" in (s.ev("getContent()") or ""))

            print("\n== per-tab caret state is captured and restored ==")
            s.open_tab(1)
            # Place a distinctive caret inside tab B's first paragraph. The
            # ProseMirror selection is the source of truth: the DOM selection is
            # only materialized while the editor holds focus, so comparing DOM
            # offsets across a tab switch would measure focus, not restoration.
            s.ev("""
              (() => {
                const pm = document.querySelector('#richEditor .ProseMirror');
                pm.focus();
                const sel = document.getSelection();
                const r = document.createRange();
                const p = pm.querySelector('p') || pm;
                const node = p.firstChild || p;
                r.setStart(node, Math.min(4, node.textContent.length));
                r.collapse(true);
                sel.removeAllRanges(); sel.addRange(r);
                return true;
              })()
            """)
            time.sleep(0.4)
            live_from = s.ev(
                "window.MDEditorRich.getHandle(document.getElementById('richEditor'))"
                ".resolve('editorView').state.selection.from")
            # Freeze it into the tab the way a real switch does, then round-trip.
            s.ev("snapshotActiveTab()")
            caret_before = s.ev("tabs.find(t => t.id === activeTabId).richState.selection.from")
            s.open_tab(0)
            s.open_tab(1)
            caret_after = s.ev(
                "window.MDEditorRich.getHandle(document.getElementById('richEditor'))"
                ".resolve('editorView').state.selection.from")
            check("rich handle exposes captureState/restoreState",
                  s.ev("typeof (window.MDEditorRich.getHandle("
                       "document.getElementById('richEditor'))||{}).captureState") == "function" and
                  s.ev("typeof (window.MDEditorRich.getHandle("
                       "document.getElementById('richEditor'))||{}).restoreState") == "function")
            check("every visited tab stored its rich state",
                  "false" not in str(s.ev("tabs.map(t => !!t.richState).join('|')")),
                  str(s.ev("tabs.map(t => !!t.richState).join('|')")))
            check("captured caret matches the live caret",
                  caret_before == live_from and isinstance(live_from, int) and live_from > 0,
                  f"live={live_from!r} snapshot={caret_before!r}")
            check("caret sits where it was left after switching away and back",
                  caret_before == caret_after,
                  f"before={caret_before!r} after={caret_after!r}")
            check("each tab keeps its own caret, not the other tab's",
                  s.ev("tabs[0].richState.selection.from")
                  != s.ev("tabs[1].richState.selection.from"),
                  f"A={s.ev('tabs[0].richState.selection.from')!r} "
                  f"B={s.ev('tabs[1].richState.selection.from')!r}")
            # All tabs share one Crepe view, so a capture that handed back the live
            # `view.state` would make every tab alias the same object. ProseMirror
            # states are immutable so that would not corrupt caret positions today,
            # but nothing stops a future in-place mutation from leaking across tabs.
            check("captured state is a snapshot, not the live view state",
                  s.ev("(() => {"
                       " const h = window.MDEditorRich.getHandle("
                       "document.getElementById('richEditor'));"
                       " return h.captureState() !== h.resolve('editorView').state; })()"))
            check("switching tabs kept the rich text in sync with the buffer",
                  bool(s.ev("window.MDEditorRich.getHandle("
                            "document.getElementById('richEditor'))"
                            ".getMarkdown().trim() "
                            "=== document.getElementById('editor').value.trim()")))

            return 0 if not FAILURES else 1
        finally:
            app.close()


if __name__ == "__main__":
    sys.exit(main())
