"""Staying up to date: pull the newest cloud results and code (only when it's safe), and notice
when the app's own files change so the page can offer a reload."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from trading_bot.company.roles import ROOT

APP_DIRS = [ROOT / "src" / "trading_bot" / "app", ROOT / "company" / "team"]


def _git(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          timeout=timeout, check=False)


def pull() -> dict[str, str | bool]:
    """git pull --ff-only, but only if no tracked file has local changes."""
    try:
        st = _git("status", "--porcelain", "--untracked-files=no")
        if st.returncode != 0:
            return {"ok": False, "text": "Update skipped: " + st.stderr.strip()[:200]}
        if st.stdout.strip():
            return {"ok": False, "text": "Update skipped: local changes"}
        before = _git("rev-parse", "HEAD").stdout.strip()
        p = _git("pull", "--ff-only", "-q")
        if p.returncode != 0:
            return {"ok": False, "text": "Update skipped: " + (p.stderr.strip() or
                                                                "git pull failed")[:200]}
        after = _git("rev-parse", "HEAD").stdout.strip()
        return {"ok": True, "changed": before != after,
                "text": "Updated to the newest version" if before != after else "Up to date"}
    except (subprocess.SubprocessError, FileNotFoundError) as e:
        return {"ok": False, "text": f"Update skipped: {type(e).__name__}"}


def fingerprint(kind: str = "all") -> str:
    """A short hash of the app's files ("py" = server code only, "web" = page files only)."""
    h = hashlib.sha256()
    for d in APP_DIRS:
        for p in sorted(d.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts:
                continue
            is_py = p.suffix == ".py"
            if (kind == "py" and not is_py) or (kind == "web" and is_py):
                continue
            h.update(str(p).encode())
            h.update(str(p.stat().st_mtime_ns).encode())
    return h.hexdigest()[:16]


def files_changed_since(start_py: str) -> bool:
    return fingerprint("py") != start_py


def path_inside_root(path: str) -> Path | None:
    """The real file for a path, only if it is inside the bot folder."""
    try:
        p = (ROOT / path).resolve()
    except (OSError, ValueError):
        return None
    root = ROOT.resolve()
    return p if (root in p.parents) and p.exists() else None
