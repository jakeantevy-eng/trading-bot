"""Swift & Steady: start the local server (127.0.0.1 only) and open the Mac window.

Run by the app bundle (/Applications/Swift & Steady.app) with the bot's own Python, so it
always uses the code in the bot folder. Closing the window stops the server. A second launch
just brings the open window to the front.
"""

from __future__ import annotations

import json
import os
import secrets
import socketserver
import subprocess
import sys
import threading
import urllib.request

from werkzeug.serving import ThreadedWSGIServer

from trading_bot.app import api, updates, views
from trading_bot.company.roles import PRIVATE

PORT = 8765
TOKEN_FILE = PRIVATE / "app_token"
APP_NAME = "Swift & Steady"


class LocalServer(ThreadedWSGIServer):
    """Werkzeug's server, minus the network-name lookup (it can hang inside an app bundle):
    this server only ever listens on 127.0.0.1."""

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


def already_running() -> bool:
    """If the app is already open, ask it to come to the front and say so."""
    if not TOKEN_FILE.exists():
        return False
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/focus", data=b"{}", method="POST",
                                 headers={"X-SS-Token": TOKEN_FILE.read_text().strip(),
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=2) as r:
            return bool(json.loads(r.read()).get("ok"))
    except OSError:
        return False


def bring_to_front() -> None:
    try:
        from AppKit import NSApplication  # type: ignore[import-not-found]
        from PyObjCTools import AppHelper  # type: ignore[import-not-found]
        AppHelper.callAfter(lambda: NSApplication.sharedApplication()
                            .activateIgnoringOtherApps_(True))
    except ImportError:
        pass


def main() -> int:
    import webview
    from webview.menu import Menu, MenuAction

    if already_running():
        return 0
    PRIVATE.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(24)
    TOKEN_FILE.write_text(token)
    os.chmod(TOKEN_FILE, 0o600)
    holder: dict[str, webview.Window] = {}

    def focus() -> None:
        w = holder.get("w")
        if w:
            w.restore()
            w.show()
        bring_to_front()

    def restart() -> None:
        subprocess.Popen(["/bin/sh", "-c", f"sleep 2; /usr/bin/open -a '{APP_NAME}'"],
                         start_new_session=True)
        w = holder.get("w")
        if w:
            w.destroy()

    app = api.create_app(token, on_restart=restart, on_focus=focus)
    server = LocalServer("127.0.0.1", PORT, app)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def first_update() -> None:   # newest cloud results and code, only if it's safe
        app.config["STATUS"]["update"] = updates.pull()
        views.clear_cache()
    threading.Thread(target=first_update, daemon=True).start()
    from trading_bot.app import research_sync
    research_sync.start_background()        # private research repo: every 15 minutes

    w = webview.create_window(APP_NAME, f"http://127.0.0.1:{PORT}/", width=1360, height=900,
                              min_size=(400, 560), background_color="#0a1124",
                              text_select=True)
    holder["w"] = w
    menu = [Menu(APP_NAME, [
        MenuAction("Reload (⌘R)", lambda: w.evaluate_js("window.ssReload && ssReload()")),
        MenuAction("Check for updates", lambda: w.evaluate_js("window.ssUpdate && ssUpdate()")),
    ])]
    try:
        webview.start(menu=menu)
    finally:
        server.shutdown()
        TOKEN_FILE.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
