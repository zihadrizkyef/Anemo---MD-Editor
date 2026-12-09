"""End-to-end acceptance test for the external-change / reload flow.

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

Runs against the built Tauri exe (real window, CDP); the server port comes from
``ANEMO_TEST_PORT_FILE`` and no Python backend is imported.
"""
import os
import sys
import tempfile
import time

from test_support import (FAILURES, check, launch, settings_backup, write_settings)


def write_file(path, text):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def main():
    workdir = tempfile.mkdtemp(prefix="md-external-")
    sample = os.path.join(workdir, "sinkron.md")
    write_file(sample, "# Versi awal\n\nIsi pertama dari disk.\n")

    with settings_backup():
        write_settings({})
        app = launch([sample])
        try:
            s = app.connect()
            print("\n== the editor starts from the file on disk ==")
            if not check("rich preview mounts", s.reset_storage()):
                print("  status:", s.ev("document.getElementById('saveStatus').textContent"))
                return 1
            check("opened file is in the buffer",
                  "Versi awal" in (s.ev("getContent()") or ""))
            check("preview-only is the default view",
                  s.ev("document.getElementById('workspace').classList"
                       ".contains('view-preview')") is True)
            check("editor pane is hidden in this view",
                  s.ev("getComputedStyle(document.getElementById('editorPane')).display") == "none")
            check("no warning before anything changes on disk",
                  s.ev("document.getElementById('fileAlert').hidden") is True)
            check("toolbar reload is available for a real file",
                  s.ev("document.getElementById('reloadBtn').disabled") is False)

            print("\n== a local edit is autosaved, then the file changes externally ==")
            s.ev("(() => { const ed = document.getElementById('editor');"
                 " ed.value += '\\nCatatan lokal sebelum perubahan luar.\\n';"
                 " ed.dispatchEvent(new Event('input')); return ed.value; })()")
            time.sleep(1.5)
            with open(sample, "r", encoding="utf-8") as handle:
                check("local edit reached the file", "Catatan lokal" in handle.read())

            external_one = ("# Versi eksternal\n\n"
                            "Perubahan dari luar Anemo yang harus bisa dimuat ulang.\n")
            write_file(sample, external_one)
            warned = s.wait_for("externalChange === true", timeout=10)
            check("external change is detected", warned)
            check("warning banner is rendered in preview-only mode",
                  s.ev("(() => { const el = document.getElementById('fileAlert');"
                       " return !el.hidden && el.getClientRects().length > 0; })()") is True)
            check("banner sits outside the hidden editor pane",
                  s.ev("document.getElementById('fileAlert').closest('.editor-pane') === null")
                  is True)
            check("banner explains the external change",
                  "berubah di luar Anemo" in (s.ev(
                      "document.getElementById('fileAlertText').textContent") or ""))
            check("toolbar reload lights up",
                  s.ev("document.getElementById('reloadBtn').classList"
                       ".contains('reload-attention')") is True)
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
                  s.ev("document.getElementById('reloadBtn').classList"
                       ".contains('reload-attention')") is False)
            with open(sample, "r", encoding="utf-8") as handle:
                check("reloading did not write the old buffer back",
                      "Catatan lokal" not in handle.read())

            print("\n== 'Pertahankan versi saya' keeps and saves the screen version ==")
            s.ev("(() => { const ed = document.getElementById('editor');"
                 " ed.value += '\\nEdit lokal kedua.\\n';"
                 " ed.dispatchEvent(new Event('input')); return ed.value; })()")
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
            with open(sample, "r", encoding="utf-8") as handle:
                check("screen version is written over the external one",
                      "Edit lokal kedua" in handle.read())

            print("\n== dismissing the banner keeps the reload flow reachable ==")
            write_file(sample, "# Versi eksternal 3\n\nKonten ketiga dari luar.\n")
            check("third external change is detected",
                  s.wait_for("externalChange === true", timeout=10))
            s.ev("document.getElementById('fileAlertDismiss').click()")
            check("banner is dismissed",
                  s.ev("document.getElementById('fileAlert').hidden") is True)
            check("toolbar reload stays highlighted after dismiss",
                  s.ev("document.getElementById('reloadBtn').classList"
                       ".contains('reload-attention')") is True)
            check("tab is clean, so toolbar reload needs no confirm",
                  s.ev("!!activeTab() && activeTab().dirty === false") is True)
            s.ev("document.getElementById('reloadBtn').click()")
            check("toolbar reload syncs the dismissed change",
                  s.wait_for("(getContent() || '').includes('Versi eksternal 3')", timeout=10),
                  str(s.ev("getContent()"))[:120])

            print("\n== an identical rewrite does not nag ==")
            with open(sample, "r", encoding="utf-8") as handle:
                same = handle.read()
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
            app.close()


if __name__ == "__main__":
    sys.exit(main())
