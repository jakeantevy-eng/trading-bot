"""The app's small local server (127.0.0.1 only). Serves the page and JSON data.

The ONLY actions it can take: the team chat, open a file inside the bot folder with macOS
`open`, copy text with pbcopy, open Terminal in the bot folder, open the HQ chat link, save
learning.json, and check for updates. There is no trade endpoint, and no response contains
anything from .env. Every /api call must carry the per-launch token (so other web pages can't
use it), and requests must come from this Mac.
"""

from __future__ import annotations

import secrets
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from trading_bot.app import chat, updates, views

STATIC = Path(__file__).resolve().parent / "static"
HQ_CHAT = "https://claude.ai/code/project/chan_016BVrSQZ4jXmyyk3nyG4MDu"
LOOPBACK = {"127.0.0.1", "::1"}


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=False, timeout=20)


def create_app(token: str | None = None, runner: Callable[[list[str]], None] = run,
               chat_runner: Any = None, start_py: str | None = None,
               on_restart: Callable[[], None] | None = None,
               on_focus: Callable[[], None] | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["TOKEN"] = token or secrets.token_urlsafe(24)
    app.config["START_PY"] = start_py or updates.fingerprint("py")
    app.config["STATUS"] = {"update": None}
    chat_kw = {"runner": chat_runner} if chat_runner else {}

    @app.before_request
    def guard() -> None:
        if request.remote_addr not in LOOPBACK:
            abort(403)
        host = (request.host or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            abort(403)   # blocks pages that point another name at this Mac
        if request.path.startswith("/api/") and \
                request.headers.get("X-SS-Token") != app.config["TOKEN"]:
            abort(403)

    @app.after_request
    def headers(r: Response) -> Response:
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'")
        return r

    @app.get("/")
    def index() -> Response:
        html = (STATIC / "index.html").read_text().replace("__TOKEN__", app.config["TOKEN"])
        return Response(html, mimetype="text/html")

    @app.get("/static/<path:name>")
    def static_files(name: str) -> Response:
        return send_from_directory(STATIC, name)

    @app.get("/brand/<name>")
    def brand(name: str) -> Response:
        return send_from_directory(views.ROOT / "company" / "brand", name)

    # ------------------------------------------------------------ data (read-only)
    def j(fn: Callable[[], Any]) -> Response:
        try:
            return jsonify(fn())
        except Exception as e:  # noqa: BLE001 - show the problem on the page, not a crash
            return jsonify({"error": f"{type(e).__name__}: {str(e)[:200]}"})

    @app.get("/api/shell")
    def shell() -> Response:
        return j(lambda: {**views.sidebar(), **views.topbar(),
                          "unread": sum(t["unread"] for t in chat.threads()),
                          "version_py": updates.fingerprint("py"),
                          "version_web": updates.fingerprint("web"),
                          "update": app.config["STATUS"]["update"],
                          "restart_needed": updates.files_changed_since(app.config["START_PY"])})

    app.add_url_rule("/api/overview", "overview", lambda: j(views.overview))
    app.add_url_rule("/api/swift", "swift", lambda: j(lambda: views.swift(request.args.get("day"))))
    app.add_url_rule("/api/steady", "steady", lambda: j(views.steady))
    app.add_url_rule("/api/team", "team", lambda: j(views.team))
    app.add_url_rule("/api/library", "library", lambda: j(views.library))
    app.add_url_rule("/api/learn", "learn", lambda: j(views.learn))
    app.add_url_rule("/api/ranking", "ranking",
                     lambda: j(lambda: views.ranking_for(request.args.get("day"))))
    app.add_url_rule("/api/strategy", "strategy",
                     lambda: j(lambda: views.strategy_detail(request.args.get("label", ""))))
    app.add_url_rule("/api/file", "file",
                     lambda: j(lambda: views.read_product(request.args.get("path", ""))))

    @app.post("/api/refresh")
    def refresh() -> Response:
        views.clear_cache()
        return jsonify({"ok": True})

    # ------------------------------------------------------------ chat
    @app.get("/api/chat/threads")
    def threads() -> Response:
        return j(lambda: {"threads": chat.threads(), "names": chat.NAMES})

    @app.get("/api/chat/thread")
    def thread() -> Response:
        tid = request.args.get("id", "")
        try:
            data = chat.load(tid)
        except ValueError:
            abort(400)
        g = chat.group(tid)
        return jsonify({"id": tid, "messages": data["messages"], "group": g,
                        "typing": chat.typing.get(tid), "names": chat.NAMES})

    @app.post("/api/chat/send")
    def send() -> Response:
        body = request.get_json(force=True, silent=True) or {}
        try:
            msg = chat.send(str(body.get("thread", "")), str(body.get("text", "")), **chat_kw)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400  # type: ignore[return-value]
        return jsonify({"ok": True, "message": msg})

    @app.post("/api/chat/retry")
    def retry() -> Response:
        body = request.get_json(force=True, silent=True) or {}
        try:
            chat._file(str(body.get("thread", "")))
        except ValueError:
            abort(400)
        chat.retry(str(body["thread"]), **chat_kw)
        return jsonify({"ok": True})

    @app.post("/api/chat/read")
    def read() -> Response:
        body = request.get_json(force=True, silent=True) or {}
        try:
            chat.mark_read(str(body.get("thread", "")))
        except ValueError:
            abort(400)
        return jsonify({"ok": True})

    @app.post("/api/chat/group")
    def group_save() -> Response:
        body = request.get_json(force=True, silent=True) or {}
        try:
            if body.get("delete"):
                chat.delete_group(str(body.get("id", "")))
                return jsonify({"ok": True})
            return jsonify({"ok": True, "group": chat.upsert_group(body)})
        except ValueError as e:
            return jsonify({"error": str(e)}), 400  # type: ignore[return-value]

    # ------------------------------------------------------------ the few allowed actions
    @app.post("/api/open")
    def open_file() -> Response:
        body = request.get_json(force=True, silent=True) or {}
        p = updates.path_inside_root(str(body.get("path", "")))
        if p is None or p.name == ".env" or p.suffix in (".py", ".sh", ".command", ".app"):
            return jsonify({"error": "only files inside the bot folder"}), 400  # type: ignore[return-value]
        runner(["/usr/bin/open", str(p)])
        return jsonify({"ok": True})

    @app.post("/api/copy")
    def copy() -> Response:
        body = request.get_json(force=True, silent=True) or {}
        text = str(body.get("text", ""))[:5000]
        subprocess.run(["/usr/bin/pbcopy"], input=text, text=True, check=False, timeout=10)
        return jsonify({"ok": True})

    @app.post("/api/terminal")
    def terminal() -> Response:
        runner(["/usr/bin/open", "-a", "Terminal", str(views.ROOT)])
        return jsonify({"ok": True})

    @app.post("/api/hqchat")
    def hqchat() -> Response:
        runner(["/usr/bin/open", HQ_CHAT])
        return jsonify({"ok": True})

    @app.post("/api/learning")
    def learning() -> Response:
        body = request.get_json(force=True, silent=True) or {}
        return jsonify(views.save_weeks([int(w) for w in body.get("weeks_done", [])]))

    @app.post("/api/update")
    def update() -> Response:
        res = updates.pull()
        app.config["STATUS"]["update"] = res
        views.clear_cache()
        return jsonify({**res, "restart_needed":
                        updates.files_changed_since(app.config["START_PY"])})

    @app.post("/api/restart")
    def restart() -> Response:
        """Reopen the app so new server code is used (part of updating)."""
        if on_restart is None:
            return jsonify({"ok": False})
        on_restart()
        return jsonify({"ok": True})

    @app.post("/api/focus")
    def focus() -> Response:
        """A second launch asks the open window to come to the front."""
        if on_focus:
            on_focus()
        return jsonify({"ok": True})

    return app
