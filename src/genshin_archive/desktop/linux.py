"""Linux: a small status window (Tk, bundled with Python). The web interface opens in the browser; closing this
window stops the app. Start-up notices show in the same window."""

from __future__ import annotations

import logging
import os
import queue
import threading
import tkinter as tk
import webbrowser
from collections.abc import Callable
from importlib import resources
from tkinter import ttk

from ..i18n import translate
from .flow import Flow, Quit
from .server import Server
from .state import DesktopState

log = logging.getLogger("genshin_archive.desktop")

BG, PANEL, TEXT, MUTED, GOLD = "#12141c", "#1d2130", "#e8e6df", "#9a9cab", "#e0b04a"


class StatusUI:
    def __init__(self, state: DesktopState):
        self.state = state
        self.lang = state.lang or ""
        self.root = tk.Tk()
        self.root.title("Genshin Archive")
        self.root.configure(bg=BG)
        self.root.minsize(460, 240)
        self._scale()
        self._set_icon()
        self.root.protocol("WM_DELETE_WINDOW", self._closed)
        self._calls: queue.Queue[Callable[[], None]] = queue.Queue()
        self._choice: str | None = None
        self._event = threading.Event()
        self._server: Server | None = None
        self.body = tk.Frame(self.root, bg=PANEL, padx=24, pady=20)
        self.body.pack(fill="both", expand=True, padx=14, pady=14)
        self.root.after(50, self._pump)

    def _scale(self) -> None:
        """Tk doesn't follow the desktop's scale factor; size fonts from the screen's real DPI."""
        dpi = self.root.winfo_fpixels("1i")
        self.root.tk.call("tk", "scaling", max(1.0, dpi / 72))

    def _set_icon(self) -> None:
        try:
            path = resources.files("genshin_archive.desktop").joinpath("icon.png")
            self._icon = tk.PhotoImage(file=str(path)).subsample(4)  # 512 px source, 128 px window icon
            self.root.iconphoto(True, self._icon)
        except (tk.TclError, OSError):
            log.debug("window icon not set", exc_info=True)

    # --- thread hand-off: the flow runs in a worker thread, Tk only in the main one ----------------------

    def _pump(self) -> None:
        while not self._calls.empty():
            self._calls.get_nowait()()
        self.root.after(50, self._pump)

    def _later(self, fn: Callable[[], None]) -> None:
        self._calls.put(fn)

    def _closed(self) -> None:
        self._choice = "closed"
        self._event.set()
        self.root.destroy()

    def _clear(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()

    def _label(self, text: str, size: int = 10, color: str = TEXT, bold: bool = False) -> tk.Label:
        label = tk.Label(self.body, text=text, bg=PANEL, fg=color, justify="left", anchor="w", wraplength=520,
                         font=("TkDefaultFont", size, "bold" if bold else "normal"))
        label.pack(fill="x", pady=(0, 6))
        return label

    def _link(self, text: str, url: str) -> None:
        label = self._label(text, color=GOLD)
        label.configure(cursor="hand2")
        label.bind("<Button-1>", lambda _e: webbrowser.open(url))

    def _button(self, frame: tk.Frame, text: str, command: Callable[[], None], primary: bool = False) -> None:
        tk.Button(frame, text=text, command=command, bg=GOLD if primary else "#262b40",
                  fg=BG if primary else TEXT, activebackground=GOLD, relief="flat", padx=14, pady=5,
                  highlightthickness=0, borderwidth=0).pack(side="left", padx=(0, 8))

    # --- UI protocol ---------------------------------------------------------------------------------------

    def progress(self, title: str, detail: str, fraction: float | None) -> None:
        def draw() -> None:
            self._clear()
            self._label(title, 13, bold=True)
            bar = ttk.Progressbar(self.body, mode="indeterminate" if fraction is None else "determinate",
                                  maximum=1.0, length=420)
            bar.pack(fill="x", pady=8)
            if fraction is None:
                bar.start(12)
            else:
                bar["value"] = fraction
            self._label(detail, 9, MUTED)
        self._later(draw)

    def message(self, title: str, body: str, link: tuple[str, str] | None, buttons: list[tuple[str, str]]) -> str:
        def draw() -> None:
            self._clear()
            self._label(title, 13, bold=True)
            self._label(body)
            if link:
                self._link(*link)
            row = tk.Frame(self.body, bg=PANEL)
            row.pack(fill="x", pady=(12, 0))
            for i, (bid, label) in enumerate(buttons):
                self._button(row, label, lambda b=bid: self._choose(b), primary=i == 0)
        self._event.clear()
        self._later(draw)
        self._event.wait()
        return self._choice or "closed"

    def _choose(self, choice: str) -> None:
        self._choice = choice
        self._event.set()

    def hide(self) -> None:
        self._later(self.root.withdraw)

    def show(self) -> None:
        self._later(self.root.deiconify)

    def open_app(self, server: Server) -> None:
        self._server = server
        self._later(self._status)
        webbrowser.open(server.local_url)

    def _status(self) -> None:
        """The window while the app runs: what it is, where the interface is, and the language switch."""
        server = self._server
        if not server:
            return

        def t(key: str, **kw: object) -> str:
            return translate(self.lang, f"desktop.{key}", **kw)

        self._clear()
        top = tk.Frame(self.body, bg=PANEL)
        top.pack(fill="x")
        tk.Label(top, text=t("running"), bg=PANEL, fg=TEXT, font=("TkDefaultFont", 13, "bold")).pack(side="left")
        langs = tk.Frame(top, bg=PANEL)
        langs.pack(side="right")
        for code in ("en", "tr"):
            tk.Button(langs, text=code.upper(), command=lambda c=code: self._set_lang(c), relief="flat",
                      bg=PANEL, fg=GOLD if code == self.lang else MUTED, activebackground=PANEL,
                      highlightthickness=0, borderwidth=0, padx=4).pack(side="left")
        self._label("")
        self._label(t("running_hint"))
        self._label(server.local_url, color=MUTED)
        self._label(t("mcp_address", mcp=server.mcp_url), 9, MUTED)
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(fill="x", pady=(12, 0))
        self._button(row, t("open"), lambda: webbrowser.open(server.local_url), primary=True)

    def _set_lang(self, code: str) -> None:
        self.lang = code
        self.state.lang = code
        self.state.save()
        self._status()

    def mainloop(self) -> None:
        self.root.mainloop()


def run() -> None:
    state = DesktopState.load()
    ui = StatusUI(state)
    flow = Flow(ui, state)
    failed: list[BaseException] = []

    def start() -> None:
        try:
            flow.run()
        except Quit:
            ui._later(ui.root.destroy)
        except Exception as exc:
            log.exception("start-up failed")
            failed.append(exc)
            ui._later(ui.root.destroy)

    threading.Thread(target=start, name="startup", daemon=True).start()
    ui.mainloop()
    flow.stop()
    if failed:
        raise RuntimeError("start-up failed") from failed[0]  # main() shows the error dialog
    os._exit(0)
