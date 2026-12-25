"""Last-resort native error box, for when the window itself can't open (for example WebView2 missing)."""

from __future__ import annotations

import subprocess
import sys

from ..i18n import translate
from .state import DesktopState, log_path, system_lang


def fatal() -> None:
    lang = DesktopState.load().lang or system_lang()
    title = translate(lang, "desktop.start_failed_title")
    body = translate(lang, "desktop.start_failed", log=log_path())
    try:
        if sys.platform == "win32":
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, body, title, 0x10)  # MB_ICONERROR
        elif sys.platform == "darwin":
            script = f"display alert {_quote(title)} message {_quote(body)} as critical"
            subprocess.run(["osascript", "-e", script], check=False, timeout=600)
        else:
            from tkinter import Tk, messagebox

            root = Tk()
            root.withdraw()
            messagebox.showerror(title, body)
            root.destroy()
    except Exception:
        print(f"{title}: {body}", file=sys.stderr)


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
