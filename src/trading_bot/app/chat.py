"""The team chat: texting Quinn, Rosa, Theo, Ava, Mia and the chief of staff, alone or in groups.

Each reply comes from the Claude Code CLI already logged in on this Mac (Jake's subscription,
no API key): `claude -p` in the bot folder, JSON output, the role's persona added with
--append-system-prompt, and a strict per-role permission list:
- every role: Read, Grep, Glob anywhere in the bot folder except keys; writing only in
  company/reports/**; nothing else (no web, no MCP, no code edits, no git, no orders).
- Quinn, Rosa, Mia, the chief of staff: may also run their own read-only report command.
- Ava: may also run the model builder, and write in research_desk/output/**.
History and Claude session ids live in company/private/chats/ (never uploaded).
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from trading_bot.company import roles as R

ROOT = R.ROOT
TEAM = ROOT / "company" / "team"
GROUPS = TEAM / "groups.json"
CHATS = ROOT / "company" / "private" / "chats"
CLAUDE = str(Path.home() / ".local" / "bin" / "claude")
NAMES = {"quinn": "Quinn", "rosa": "Rosa", "theo": "Theo", "ava": "Ava", "mia": "Mia",
         "hq-memo": "HQ"}
DM_ROLES = ["quinn", "rosa", "theo", "ava", "mia"]
MAX_REPLIES = 3
TIMEOUT_S = 600

# ---------------------------------------------------------------- permissions
READ_ONLY = ["Read", "Grep", "Glob"]
WRITE_REPORTS = ["Edit(./company/reports/**)", "Write(./company/reports/**)",
                 "Edit(./research/memos/**)", "Write(./research/memos/**)"]
OWN_COMMANDS = {
    "quinn": ["Bash(uv run python -m trading_bot.company.markets)",
              "Bash(uv run python -m trading_bot.company.fund)",
              "Bash(uv run python -m trading_bot.company.scoreboard)",
              "Bash(uv run python -m trading_bot.company.quinn)",
              "Bash(uv run python -m trading_bot.company.quinn *)"],
    "rosa": ["Bash(uv run python -m trading_bot.company.fund)",
             "Bash(uv run python -m trading_bot.company.rosa)",
             "Bash(uv run python -m trading_bot.company.rosa *)"],
    "mia": ["Bash(uv run python -m trading_bot.company.fund)",
            "Bash(uv run python -m trading_bot.company.scoreboard)",
            "Bash(uv run python research_desk/build_model.py *)"],
    "hq-memo": ["Bash(uv run python -m trading_bot.company.fund)",
                "Bash(uv run python -m trading_bot.company.scoreboard)"],
    "theo": [],
    "ava": ["Bash(uv run python research_desk/build_model.py *)",
            "Bash(uv run python -m trading_bot.company.fund)",
            "Edit(./research_desk/output/**)", "Write(./research_desk/output/**)"],
}
DENY = [
    # keys and secrets
    "Read(./.env)", "Read(.env)", "Read(**/.env)", "Read(**/.env.*)", "Read(**/*.pem)",
    "Read(**/*.key)", "Read(**/*secret*)", "Read(**/*credential*)", "Read(~/.ssh/**)",
    "Read(~/.aws/**)", "Read(~/.config/gh/**)", "Read(./company/private/app_token)",
    "Grep(./.env)", "Grep(.env)",
    # code, config and the rules
    "Edit(./src/**)", "Edit(./tests/**)", "Edit(./scripts/**)", "Edit(./.github/**)",
    "Edit(./config.yaml)", "Edit(./CLAUDE.md)", "Edit(./.claude/**)", "Edit(./company/team/**)",
    "Edit(./company/app/**)", "Edit(./research_desk/build_model.py)", "Edit(./pyproject.toml)",
    "Edit(./.env)", "Write(./.env)", "Edit(./research/fund/**)", "Write(./research/fund/**)",
    "Edit(./company/fund/**)", "Write(./company/fund/**)",
    # git, installs, network, orders
    "Bash(git *)", "Bash(pip *)", "Bash(uv add *)", "Bash(uv pip *)", "Bash(brew *)",
    "Bash(curl *)", "Bash(wget *)", "Bash(*paper_runner*)", "Bash(*killswitch*)",
    "Bash(*cat*.env*)", "WebFetch", "WebSearch", "NotebookEdit",
]


def tools_for(role: str) -> tuple[list[str], list[str], list[str]]:
    """(built-in tools offered, allowed rules, denied rules) for a role."""
    allowed = READ_ONLY + WRITE_REPORTS + OWN_COMMANDS.get(role, [])
    offered = READ_ONLY + ["Edit", "Write"] + (["Bash"] if OWN_COMMANDS.get(role) else [])
    return offered, allowed, DENY


def persona(role: str) -> str:
    return (TEAM / f"{role}.md").read_text()


def command(role: str, prompt: str, session: str | None, extra_system: str = "") -> list[str]:
    """The exact claude command for one reply."""
    offered, allowed, denied = tools_for(role)
    cmd = [CLAUDE, "-p", prompt, "--output-format", "json",
           "--append-system-prompt", persona(role) + ("\n\n" + extra_system if extra_system else ""),
           "--tools", ",".join(offered),
           "--allowedTools", *allowed,
           "--disallowedTools", *denied,
           "--permission-mode", "dontAsk",
           "--restricted", "--strict-mcp-config", "--disable-slash-commands"]
    if session:
        cmd += ["--resume", session]
    return cmd


# ---------------------------------------------------------------- groups and threads
def load_groups() -> list[dict[str, Any]]:
    data: dict[str, Any] = json.loads(GROUPS.read_text())
    return list(data["groups"])


def save_groups(groups: list[dict[str, Any]]) -> None:
    data = json.loads(GROUPS.read_text())
    data["groups"] = groups
    GROUPS.write_text(json.dumps(data, indent=1))


def slug(name: str) -> str:
    return "g-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or uuid.uuid4().hex[:6])


def upsert_group(g: dict[str, Any]) -> dict[str, Any]:
    """Add or change a group from the app. Only known roles, a lead that is a member."""
    members = [m for m in g.get("members", []) if m in NAMES]
    if not members:
        raise ValueError("a group needs at least one member")
    lead = g.get("lead") if g.get("lead") in members else members[0]
    groups = load_groups()
    gid = g.get("id") or slug(str(g.get("name", "group")))
    old = next((x for x in groups if x["id"] == gid), None)
    new = {"id": gid, "name": str(g.get("name") or (old or {}).get("name") or "Group")[:40],
           "icon": str(g.get("icon") or (old or {}).get("icon") or "users"), "lead": lead,
           "members": members,
           "joins_on": {m: w for m, w in ((old or {}).get("joins_on") or {}).items()
                        if m in members}}
    groups = [new if x["id"] == gid else x for x in groups] if old else groups + [new]
    save_groups(groups)
    return new


def delete_group(gid: str) -> None:
    save_groups([g for g in load_groups() if g["id"] != gid])


def group(gid: str) -> dict[str, Any] | None:
    return next((g for g in load_groups() if g["id"] == gid), None)


def route(g: dict[str, Any], text: str) -> list[str]:
    """Who answers in a group: @mentioned members, else the lead plus anyone whose topic
    words appear. At most 3, lead first."""
    low = text.lower()
    names = {v.lower(): k for k, v in NAMES.items()} | {"hq": "hq-memo", "chief": "hq-memo"}
    mentioned = [names[m] for m in re.findall(r"@([a-z\-]+)", low) if m in names]
    mentioned = [m for m in dict.fromkeys(mentioned) if m in g["members"]]
    if mentioned:
        return mentioned[:MAX_REPLIES]
    out = [g["lead"]]
    for m, words in (g.get("joins_on") or {}).items():
        if m != g["lead"] and m in g["members"] and any(w in low for w in words):
            out.append(m)
    return out[:MAX_REPLIES]


# ---------------------------------------------------------------- storage
_locks: dict[str, threading.Lock] = {}
typing: dict[str, str] = {}   # thread id -> role currently writing


def _file(tid: str) -> Path:
    if not re.fullmatch(r"(g|dm)-[a-z0-9\-]+", tid):
        raise ValueError("bad thread id")
    return CHATS / f"{tid}.json"


def load(tid: str) -> dict[str, Any]:
    f = _file(tid)
    if f.exists():
        data: dict[str, Any] = json.loads(f.read_text())
        return data
    return {"_": "state: chat history (private, never uploaded)", "messages": [],
            "sessions": {}, "read_at": 0}


def save(tid: str, data: dict[str, Any]) -> None:
    CHATS.mkdir(parents=True, exist_ok=True)
    f = _file(tid)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(f)


def lock(tid: str) -> threading.Lock:
    return _locks.setdefault(tid, threading.Lock())


def post(tid: str, sender: str, text: str, attachments: list[str] | None = None,
         **extra: Any) -> dict[str, Any]:
    with lock(tid):
        data = load(tid)
        msg = {"id": uuid.uuid4().hex[:10], "ts": time.time(), "from": sender, "text": text,
               "attachments": attachments or [], **extra}
        data["messages"].append(msg)
        save(tid, data)
    return msg


def threads() -> list[dict[str, Any]]:
    """Groups first, then private chats, each with its last message and unread count."""
    out = []
    for g in load_groups():
        out.append({"id": g["id"], "name": g["name"], "icon": g["icon"], "group": True,
                    "members": g["members"], "lead": g["lead"]})
    for r in DM_ROLES:
        out.append({"id": f"dm-{r}", "name": NAMES[r], "role": r, "group": False,
                    "members": [r], "lead": r})
    for t in out:
        data = load(t["id"])
        msgs = data["messages"]
        last = msgs[-1] if msgs else None
        t["last"] = ((NAMES.get(last["from"], "You") + ": " if t["group"] and last else "")
                     + (last["text"][:80] if last else ""))
        t["last_ts"] = last["ts"] if last else 0
        t["unread"] = sum(m["ts"] > data.get("read_at", 0) and m["from"] != "jake"
                          for m in msgs)
        t["typing"] = typing.get(t["id"])
    return out


def mark_read(tid: str) -> None:
    with lock(tid):
        data = load(tid)
        data["read_at"] = time.time()
        save(tid, data)


# ---------------------------------------------------------------- answering
@dataclass
class Reply:
    text: str
    session: str | None
    error: str = ""          # "" | "usage" | "error"


USAGE_WORDS = ("usage limit", "rate limit", "limit reached", "out of extra usage",
               "credit balance", "quota", "429")


def run_claude(cmd: list[str]) -> Reply:
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT_S,
                           check=False)
    except subprocess.TimeoutExpired:
        return Reply("That took too long, so I stopped. Try again, or ask for something smaller.",
                     None, "error")
    except FileNotFoundError:
        return Reply("Claude Code isn't installed where I expected (~/.local/bin/claude).", None,
                     "error")
    raw = p.stdout.strip()
    try:
        data = json.loads(raw.splitlines()[-1]) if raw else {}
    except json.JSONDecodeError:
        data = {}
    text = str(data.get("result") or "").strip()
    blob = (text + " " + p.stderr + " " + raw[-500:]).lower()
    if data.get("is_error") or p.returncode != 0 or not text:
        kind = "usage" if any(w in blob for w in USAGE_WORDS) else "error"
        msg = ("Claude usage limit reached on your subscription. Your message is kept: press "
               "Retry later." if kind == "usage" else
               "Something went wrong while I was answering: " + (text or p.stderr.strip()
                                                                 or "no reply")[:300])
        return Reply(msg, data.get("session_id"), kind)
    return Reply(text, data.get("session_id"))


def _report_files() -> dict[str, float]:
    base = ROOT / "company" / "reports"
    return {str(p.relative_to(ROOT)): p.stat().st_mtime for p in base.glob("*/*")
            if p.is_file() and p.name != ".gitkeep"}


def _transcript(msgs: list[dict[str, Any]], n: int = 16) -> str:
    lines = []
    for m in msgs[-n:]:
        who = "Jake" if m["from"] == "jake" else NAMES.get(m["from"], m["from"])
        t = time.strftime("%a %H:%M", time.localtime(m["ts"]))
        lines.append(f"[{t}] {who}: {m['text']}")
    return "\n".join(lines)


def answer(tid: str, runner: Any = run_claude) -> None:
    """Answer Jake's newest message in a thread (runs in a background thread)."""
    data = load(tid)
    if not data["messages"] or data["messages"][-1]["from"] != "jake":
        return
    text = data["messages"][-1]["text"]
    if tid.startswith("dm-"):
        role = tid[3:]
        if role not in NAMES:
            return
        who, g = [role], None
    else:
        g = group(tid)
        if g is None:
            return
        who = route(g, text)
    for role in who:
        typing[tid] = role
        try:
            data = load(tid)
            if g is None:
                prompt = text
                extra = "This is Jake's private chat with you."
            else:
                others = ", ".join(NAMES[m] for m in g["members"] if m != role)
                prompt = (f"Group chat \"{g['name']}\" (you, {others} and Jake). The thread so "
                          f"far:\n{_transcript(data['messages'])}\n\nReply to Jake's newest "
                          f"message as {NAMES[role]}. Others may reply after you, so don't "
                          "repeat what they already said and stick to your own job.")
                extra = (f"You are in the group chat \"{g['name']}\". Start with what only you "
                         "can add.")
            before = _report_files()
            reply = runner(command(role, prompt, data["sessions"].get(role), extra))
            after = _report_files()
            files = sorted(k for k, v in after.items() if before.get(k) != v)
            with lock(tid):
                data = load(tid)
                if reply.session:
                    data["sessions"][role] = reply.session
                data["messages"].append({"id": uuid.uuid4().hex[:10], "ts": time.time(),
                                         "from": role, "text": reply.text,
                                         "attachments": files, "error": reply.error})
                save(tid, data)
            if reply.error == "usage":
                break
        finally:
            typing.pop(tid, None)


def send(tid: str, text: str, runner: Any = run_claude, background: bool = True) -> dict[str, Any]:
    text = text.strip()[:4000]
    if not text:
        raise ValueError("empty message")
    _file(tid)
    if tid.startswith("g-") and group(tid) is None:
        raise ValueError("unknown group")
    if tid.startswith("dm-") and tid[3:] not in DM_ROLES:
        raise ValueError("unknown chat")
    msg = post(tid, "jake", text)
    if background:
        threading.Thread(target=answer, args=(tid, runner), daemon=True).start()
    else:
        answer(tid, runner)
    return msg


def retry(tid: str, runner: Any = run_claude) -> None:
    """Drop the failed reply and ask again (Jake's message was kept)."""
    with lock(tid):
        data = load(tid)
        while data["messages"] and data["messages"][-1].get("error"):
            data["messages"].pop()
        save(tid, data)
    threading.Thread(target=answer, args=(tid, runner), daemon=True).start()
