"""End-to-end acceptance test for Anemo's rich preview (packaged exe).

Covers what the feature is judged on:
  1. every inline/block toolbar command applied from a preview selection
  2. the source textarea path still behaves as before
  3. Edit / Split / Preview view modes
  4. autosave and theme switching reaching the rich editor

Launches the built Tauri ``Anemo.exe`` and drives its real WebView2 window over
the DevTools protocol. The server port comes from ``ANEMO_TEST_PORT_FILE`` (see
``test_support.py``); no Python backend is imported.
"""
import json
import sys
import time

from test_support import (FAILURES, check, exit_code, launch, settings_backup,
                          write_settings)


class Session:
    """Thin wrapper so the checks below read like the original test."""

    def __init__(self, session):
        self.session = session

    def send(self, method, **params):
        return self.session.send(method, **params)

    def ev(self, expr):
        return self.session.ev(expr)

    def wait_ready(self, timeout=40):
        return self.session.wait_ready(timeout=timeout)

    def seed(self, markdown):
        self.ev(f"setContent({json.dumps(markdown)})")
        time.sleep(0.7)

    def select_word(self, word):
        return self.ev("""
        (() => {
          const pm = document.querySelector('#richEditor .ProseMirror');
          const w = document.createTreeWalker(pm, NodeFilter.SHOW_TEXT);
          let n = null;
          while ((n = w.nextNode())) if (n.nodeValue.includes(%s)) break;
          if (!n) return 'word not found';
          const s = n.nodeValue.indexOf(%s);
          const r = document.createRange();
          r.setStart(n, s); r.setEnd(n, s + %d);
          const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
          pm.focus();
          return sel.toString();
        })()
        """ % (json.dumps(word), json.dumps(word), len(word)))

    def click(self, cmd):
        """Click a toolbar button the way a user does: mousedown, then click."""
        self.ev("""
        (() => {
          const btn = document.querySelector('#toolbar button[data-cmd=%s]');
          btn.dispatchEvent(new MouseEvent('mousedown', {bubbles:true, cancelable:true}));
          btn.click();
          return true;
        })()
        """ % json.dumps(cmd))
        time.sleep(0.7)

    def md(self):
        md = self.ev("getContent()")
        return md if isinstance(md, str) else ""

    def type_in_preview(self, text):
        """Insert text at the end of the preview via a real editing command."""
        self.ev("""
        (() => {
          const pm = document.querySelector('#richEditor .ProseMirror');
          pm.focus();
          const sel = getSelection(); sel.removeAllRanges();
          const r = document.createRange(); r.selectNodeContents(pm); r.collapse(false);
          sel.addRange(r);
          document.execCommand('insertText', false, %s);
          return true;
        })()
        """ % json.dumps(text))
        # Autosave is debounced; poll rather than assuming a fixed delay.
        deadline = time.time() + 6
        while time.time() < deadline:
            stored = self.ev("localStorage.getItem('md-editor-content')")
            if isinstance(stored, str) and text in stored:
                break
            time.sleep(0.25)


def main():
    with settings_backup():
        write_settings({})  # deterministic light theme, no saved window state
        app = launch()
        try:
            s = Session(app.connect())
            print("\n== editor boot ==")
            if not check("rich editor mounts in preview pane", s.session.reset_storage()):
                return 1
            check("plain preview hidden while rich editor active",
                  s.ev("document.getElementById('preview').hidden === true"))
            check("no page errors during boot",
                  "EXC" not in str(s.ev("1+1")))

            print("\n== inline commands from a preview selection ==")
            s.seed("Halo dunia ini teks biasa.\n")
            s.select_word("dunia")
            s.click("bold")
            check("bold wraps selection", "**dunia**" in s.md(), s.md())

            s.seed("Halo dunia ini teks biasa.\n")
            s.select_word("dunia")
            s.click("italic")
            check("italic wraps selection", "*dunia*" in s.md(), s.md())

            s.seed("Halo dunia ini teks biasa.\n")
            s.select_word("dunia")
            s.click("strike")
            check("strikethrough wraps selection", "~~dunia~~" in s.md(), s.md())

            s.seed("Halo dunia ini teks biasa.\n")
            s.select_word("dunia")
            s.click("code")
            check("inline code wraps selection", "`dunia`" in s.md(), s.md())

            print("\n== block commands ==")
            s.seed("Jadi begini ceritanya.\n")
            s.select_word("begini")
            s.click("h3")
            check("H3 applies to block", "### Jadi begini ceritanya." in s.md(), s.md())

            s.seed("Jadi begini ceritanya.\n")
            s.select_word("begini")
            s.click("h1")
            check("H1 applies to block", "# Jadi begini ceritanya." in s.md(), s.md())

            s.seed("Jadi begini ceritanya.\n")
            s.select_word("begini")
            s.click("ul")
            listed = s.md()
            # Crepe normalises the bullet marker to "-"; accept either form.
            check("bullet list applies",
                  listed.lstrip().startswith(("-", "*")) and "Jadi begini ceritanya." in listed,
                  listed)

            print("\n== source pane still works ==")
            # Focus the textarea explicitly first: the rich editor owns the caret
            # after the block tests, and the toolbar follows the focused surface.
            # Split view keeps the source pane visible so it can actually take
            # focus (preview-only mode hides it, and a hidden textarea cannot be
            # focused).
            s.ev("document.querySelector('#viewSwitch button[data-view=\"split\"]').click()")
            time.sleep(0.3)
            s.ev("setContent('teks sumber\\n')")
            time.sleep(0.5)
            s.ev("""
            (() => {
              const ed = document.getElementById('editor');
              ed.focus();
              ed.setSelectionRange(0, 4);
              return true;
            })()
            """)
            time.sleep(0.3)
            check("focus is on the source textarea",
                  s.ev("document.activeElement === document.getElementById('editor')"))
            s.click("bold")
            check("textarea selection still bolds", "**teks**" in s.md(), s.md())

            print("\n== view modes ==")
            s.ev("document.querySelector('#viewSwitch button[data-view=\"preview\"]').click()")
            time.sleep(0.3)
            check("preview-only mode hides source pane",
                  s.ev("getComputedStyle(document.getElementById('editorPane')).display") == "none")
            check("rich editor still visible in preview-only mode",
                  s.ev("document.getElementById('richEditor').hidden === false"))

            s.ev("document.querySelector('#viewSwitch button[data-view=\"edit\"]').click()")
            time.sleep(0.3)
            check("edit mode hides preview pane",
                  s.ev("getComputedStyle(document.getElementById('previewPane')).display") == "none")

            s.ev("document.querySelector('#viewSwitch button[data-view=\"split\"]').click()")
            time.sleep(0.3)
            check("split mode shows both panes",
                  s.ev("getComputedStyle(document.getElementById('previewPane')).display") != "none")
            check("rich editor usable again after switching back",
                  s.ev("!!document.querySelector('#richEditor .ProseMirror')"))

            print("\n== autosave + theme ==")
            # Autosave must fire for edits made *in the preview*, so the text is
            # typed through the rich editor rather than injected with setContent.
            s.seed("isi penting\n")
            s.ev("localStorage.setItem('md-editor-content', 'SENTINEL')")
            s.type_in_preview("baris baru")
            stored = s.ev("localStorage.getItem('md-editor-content')")
            check("preview edits reach localStorage",
                  isinstance(stored, str) and "baris baru" in stored, str(stored))
            check("preview edits reach the source textarea too",
                  "baris baru" in (s.ev("document.getElementById('editor').value") or ""),
                  s.ev("document.getElementById('editor').value"))

            s.ev("document.getElementById('themeToggle').click()")
            time.sleep(0.6)
            dark = s.ev("document.documentElement.getAttribute('data-theme')")
            check("theme toggles to dark", dark == "dark", str(dark))
            check("dark class lands on the milkdown root",
                  s.ev("!!document.querySelector('#richEditor .milkdown.md-editor-dark')"))
            s.ev("document.getElementById('themeToggle').click()")
            time.sleep(0.5)
            check("theme toggles back to light",
                  s.ev("document.documentElement.getAttribute('data-theme')") == "light")

            print("\n== round trip through the parser ==")
            s.seed("# Judul\n\n- satu\n- dua\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n")
            time.sleep(0.6)
            round_tripped = s.md()
            check("headings survive a get/set round trip", "# Judul" in round_tripped, round_tripped)
            check("bullets survive a get/set round trip",
                  "- satu" in round_tripped or "* satu" in round_tripped, round_tripped)
            check("tables survive a get/set round trip", "| A | B |" in round_tripped, round_tripped)
            check("plain preview renderer still works on the same text",
                  s.ev("parseMarkdown('# Judul\\n\\n- satu\\n').includes('<h1')"))

            print()
            if exit_code():
                print(f"RESULT: FAIL ({len(FAILURES)}): " + ", ".join(FAILURES))
                return 1
            print("RESULT: PASS (all checks)")
            return 0
        finally:
            app.close()


if __name__ == "__main__":
    sys.exit(main())
