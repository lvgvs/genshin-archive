"""Windows and macOS: one native window (WebView2 / WKWebView). Start-up screens are small local pages; after
that the window shows the regular web interface, the same one the Docker image serves."""

from __future__ import annotations

import html
import json
import logging
import os
import threading
import webbrowser

from .flow import Flow, Quit
from .server import Server
from .state import data_dir

log = logging.getLogger("genshin_archive.desktop")

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
:root {{ color-scheme: dark; }}
body {{ margin: 0; height: 100vh; display: flex; align-items: center; justify-content: center;
  background: radial-gradient(1200px 600px at 80% -10%, #262b40 0%, #12141c 60%) fixed, #12141c;
  color: #e8e6df; font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif; }}
main {{ max-width: 560px; padding: 2rem 2.2rem; background: #1d2130; border: 1px solid #2d3246; border-radius: 14px; }}
h1 {{ font-size: 1.35rem; margin: 0 0 .6rem; font-weight: 650; }}
p {{ margin: .4rem 0; color: #c9c7c0; white-space: pre-line; }}
a {{ color: #e0b04a; text-decoration: none; cursor: pointer; }}
.bar {{ height: 8px; background: #12141c; border-radius: 4px; overflow: hidden; margin: 1rem 0 .4rem; }}
.bar div {{ height: 100%; width: 0; background: #e0b04a; transition: width .2s; }}
.bar.busy div {{ width: 30%; animation: slide 1.2s infinite ease-in-out; }}
@keyframes slide {{ from {{ margin-left: -30%; }} to {{ margin-left: 100%; }} }}
.buttons {{ display: flex; gap: .6rem; margin-top: 1.3rem; }}
button {{ font: inherit; padding: .5rem 1rem; border-radius: 8px; border: 1px solid #2d3246; background: #262b40;
  color: #e8e6df; cursor: pointer; }}
button.primary {{ background: #e0b04a; border-color: #e0b04a; color: #12141c; font-weight: 600; }}
.muted {{ color: #9a9cab; font-size: .88rem; }}
</style></head><body><main>{content}</main></body></html>"""


class Api:
    """Called from the start-up pages."""

    def __init__(self, ui: WindowUI):
        self._ui = ui

    def choose(self, choice: str) -> None:
        self._ui.chosen(choice)

    def open_url(self, url: str) -> None:
        webbrowser.open(url)


class WindowUI:
    def __init__(self, lang: str | None = None):
        import webview

        self.webview = webview
        self.lang = lang or ""
        self._choice: str | None = None
        self._event = threading.Event()
        self._progress_shown = False
        self.window = webview.create_window("Genshin Archive", html=PAGE.format(content=""), js_api=Api(self),
                                            width=1280, height=860, min_size=(720, 520))
        self.window.events.closed += lambda: self.chosen("closed")

    def chosen(self, choice: str) -> None:
        self._choice = choice
        self._event.set()

    def progress(self, title: str, detail: str, fraction: float | None) -> None:
        if not self._progress_shown:
            self._progress_shown = True
            busy = " busy" if fraction is None else ""
            self.window.load_html(PAGE.format(content=f"<h1>{html.escape(title)}</h1>"
                                                      f'<div class="bar{busy}" id="bar"><div></div></div>'
                                                      f'<p class="muted" id="detail"></p>'))
        if fraction is not None:
            self.window.evaluate_js(
                f"(()=>{{const b=document.getElementById('bar');if(!b)return;b.classList.remove('busy');"
                f"b.firstChild.style.width='{fraction * 100:.1f}%';"
                f"document.getElementById('detail').textContent={json.dumps(detail)};}})()")

    def message(self, title: str, body: str, link: tuple[str, str] | None, buttons: list[tuple[str, str]]) -> str:
        self._progress_shown = False
        parts = [f"<h1>{html.escape(title)}</h1>", f"<p>{html.escape(body)}</p>"]
        if link:
            parts.append(f'<p><a onclick="pywebview.api.open_url({html.escape(json.dumps(link[1]))})">'
                         f"{html.escape(link[0])}</a></p>")
        buttons_html = "".join(
            f'<button class="{"primary" if i == 0 else ""}" '
            f'onclick="pywebview.api.choose({html.escape(json.dumps(bid))})">{html.escape(label)}</button>'
            for i, (bid, label) in enumerate(buttons))
        parts.append(f'<div class="buttons">{buttons_html}</div>')
        self._event.clear()
        self.window.load_html(PAGE.format(content="".join(parts)))
        self._event.wait()
        return self._choice or "closed"

    def hide(self) -> None:
        self.window.hide()

    def show(self) -> None:
        self.window.show()

    def open_app(self, server: Server) -> None:
        self.window.load_url(server.local_url)


def run() -> None:
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True  # GOOD export and backups download from the web interface
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    ui = WindowUI()
    flow = Flow(ui)
    failed: list[BaseException] = []

    def start() -> None:
        try:
            flow.run()
        except Quit:
            ui.window.destroy()
        except Exception as exc:
            log.exception("start-up failed")
            failed.append(exc)
            ui.window.destroy()

    storage = data_dir() / "webview"
    storage.mkdir(parents=True, exist_ok=True)
    # Not private: the web interface's language choice is a cookie and should survive a restart.
    webview.start(start, private_mode=False, storage_path=str(storage))
    flow.stop()
    if failed:
        raise RuntimeError("start-up failed") from failed[0]  # main() shows the error dialog
    os._exit(0)
