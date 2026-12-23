"""The data behind each page of the Mac app, as plain dicts (sent to the page as JSON).

Reuses the existing data code (dashboard.data, company.*). Read-only: files, the bot's results
from GitHub, and the paper account / market data with the keys in .env (keys never leave this
process and never appear in any result).
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, TypeVar

from trading_bot.company import lessons as L
from trading_bot.company import roles as R
from trading_bot.company import scoreboard as SB
from trading_bot.dashboard import data as D
from trading_bot.execution.daily_report import ranking
from trading_bot.strategy.base import NY

ROOT = R.ROOT
MODELS = ROOT / "research_desk" / "models"
EXCEL_GUIDE = ROOT / "company" / "app" / "excel-how-to.md"
ORDER_LIMIT = 1000
COMPANY_START = date(2026, 12, 17)   # Swift & Steady Capital opened (Part G)
DUE_LABEL = {"quinn": "Quinn's ranking", "rosa": "Rosa's risk check", "theo": "Theo's test report",
             "mia": "Mia's study list", "hq-memo": "HQ weekly memo", "ava": "Ava's model"}
T = TypeVar("T")

# ---------------------------------------------------------------- small time-limited cache
_cache: dict[str, tuple[float, Any]] = {}
_lock = threading.Lock()


def cached[T](key: str, ttl: float, fn: Callable[[], T]) -> T:
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]  # type: ignore[no-any-return]
    value = fn()
    with _lock:
        _cache[key] = (time.time(), value)
    return value


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def now_ny() -> datetime:
    return datetime.now(NY)


def market_open(t: datetime) -> bool:
    return t.weekday() < 5 and (9, 30) <= (t.hour, t.minute) < (16, 0)


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


# ---------------------------------------------------------------- shared data
def repo() -> dict[str, Any]:
    def load() -> dict[str, Any]:
        when, problems = D.pull_repo()
        return {"when": when, "problems": problems, "results": D.load_results(),
                "state": D.load_state(), "cfg": D.load_config(), "ledger": D.ledger_fills()}
    return cached("repo", 300, load)


def live() -> tuple[D.Live, str]:
    return cached("live", 55, lambda: (D.fetch_live(), now_ny().strftime("%-I:%M %p")))


def scores() -> tuple[SB.Board, list[SB.Position], str]:
    repo()
    return cached("scores", 300, lambda: SB.load(results_path=D.cached("results.csv")))


def products() -> list[R.Product]:
    return R.products()


def short_title(p: R.Product) -> str:
    """A short name for a product, like the mock-up ("Risk check: PASS, 0 issues")."""
    s = p.summary
    if p.role == "rosa":
        m = re.search(r"found (no|\d+) issue|(\d+) things? ", s)
        n = "0" if not m or m.group(1) == "no" else (m.group(1) or m.group(2))
        return f"Risk check: {s.split(':')[0]}, {n} issue{'' if n == '1' else 's'}"
    if p.role == "quinn":
        m = re.search(r"(?:best of|all) (\d+) strategies|topped (\d+) strategies", s)
        n = m and (m.group(1) or m.group(2))
        return "Daily ranking" + (f", {n} strategies" if n else "") + \
            (" (table)" if p.path.suffix == ".csv" else "")
    if p.role == "ava":
        tick = p.path.stem.split("-ava-")[-1] if "-ava-" in p.path.stem else ""
        return f"{tick} model" + (" + explainer" if p.path.suffix == ".md" else " (Excel)")
    return {"theo": "Weekly test report", "mia": "Study list + portfolio",
            "hq-memo": "Weekly memo"}.get(p.role, s or p.path.name)


def product_dict(p: R.Product) -> dict[str, Any]:
    role = R.BY_KEY[p.role]
    return {"path": rel(p.path), "desk": R.DESKS[p.desk], "desk_key": p.desk, "role": p.role,
            "who": role.name, "day": p.day, "summary": p.summary or p.path.name,
            "title": short_title(p), "ext": p.path.suffix.lstrip(".")}


def cloud_ran_today() -> dict[str, Any]:
    """Did the cloud bot run today? (GitHub Actions, read with the logged-in gh.)"""
    def load() -> dict[str, Any]:
        today = now_ny().date().isoformat()
        try:
            out = subprocess.run(
                ["gh", "run", "list", "--workflow", "paper.yml", "--created", today, "--json",
                 "status,conclusion,displayTitle"], capture_output=True, text=True, timeout=15,
                cwd=ROOT, check=True).stdout
            runs = [r for r in json.loads(out) if r["displayTitle"].startswith("Shift")]
        except (subprocess.SubprocessError, FileNotFoundError, json.JSONDecodeError):
            return {"ok": None, "text": "cloud bot: status unknown"}
        if any(r["status"] != "completed" for r in runs):
            return {"ok": True, "text": "cloud bot running"}
        if any(r.get("conclusion") == "success" for r in runs):
            return {"ok": True, "text": "cloud bot ran today"}
        if runs:
            return {"ok": False, "text": "cloud bot failed today"}
        return {"ok": False, "text": "cloud bot hasn't run today"}
    return cached("cloud", 300, load)


def pct_vs(a: float | None, b: float | None) -> str:
    if a is None or b is None:
        return ""
    d = (a - b) * 100
    return f"{'▲ beats' if d >= 0 else '▼ behind'} SPY by {abs(d):.2f} pts"


# ---------------------------------------------------------------- per strategy (old Strategies view)
def strategy_rows(rp: dict[str, Any], lv: D.Live) -> list[dict[str, Any]]:
    today = now_ny().date().isoformat()
    cfg, state, results = rp["cfg"], rp["state"], rp["results"]
    marks = {s: p for s, (_, p) in lv.positions.items()}
    if lv.spy_now == lv.spy_now:
        marks["SPY"] = lv.spy_now
    for f in lv.fills:
        marks.setdefault(f.symbol, f.price)
    past = [f for f in rp["ledger"]
            if datetime.fromtimestamp(f.ts_ns / 1e9, NY).date().isoformat() < today]
    trips = D.round_trips(past + lv.fills, marks)
    pnl_today = D.today_pnl(lv.fills, marks)
    labels = {x["label"] for x in cfg["paper"]["strategies"]}
    for f in lv.fills:   # the 3:55 safety net's own orders don't carry a strategy's name
        if f.strategy not in labels and f.strategy != "fix":
            f.strategy = "3:55 close-all"
    held = {lb: {sym: q for sym, q in h.items() if sym in lv.positions}
            for lb, h in D.holdings(lv.fills).items()}
    sl = D.slices(state, cfg)
    for x in results:   # a day already saved by the bot: use the balance it really had
        if x["day"] == today and x["strategy"] in sl:
            sl[x["strategy"]] = float(x["start_balance"])
    out = []
    for s in cfg["paper"]["strategies"]:
        lb = s["label"]
        mine = [t for t in trips if t.strategy == lb and t.closed_ns is not None]
        wins = sum(t.pnl > 0 for t in mine)
        t_pct = pnl_today[lb] / sl[lb] if lb in pnl_today and sl[lb] else (0.0 if lv.fills else None)
        halted = state.get("books", {}).get(lb, {}).get("halted")
        h = held.get(lb, {})
        if halted:
            status = f"Sitting out ({halted})"
        elif h:
            status = ", ".join(f"{'Holding' if q > 0 else 'Short'} {abs(q):g} {sym}"
                               for sym, q in h.items())
        else:
            status = "Waiting for a signal"
        rules = D.plain_rules(s)
        win = f"{wins / len(mine):.0%}" if mine else "–"
        week = D.week_pct(results, lb, today, t_pct)
        out.append({"label": lb, "kind": s["kind"], "today": t_pct,
                    "today_usd": pnl_today.get(lb, 0.0), "week": week, "win": win,
                    "trades": len(mine), "status": status, "rules": rules, "slice": sl[lb],
                    "question": D.ask_claude(lb, rules, t_pct, week, win, len(mine), status)})
    return out


def strategy_detail(label: str) -> dict[str, Any]:
    rp = repo()
    lv, _ = live()
    rows = {r["label"]: r for r in strategy_rows(rp, lv)}
    if label not in rows:
        return {"error": "unknown strategy"}
    r = rows[label]
    today = now_ny().date()
    day = today.isoformat()   # like the old app: earlier days from the ledger, today from Alpaca
    past = [f for f in rp["ledger"]
            if datetime.fromtimestamp(f.ts_ns / 1e9, NY).date().isoformat() < day]
    uniq = [f for f in past + lv.fills if f.strategy == label]
    todays = [f for f in uniq if datetime.fromtimestamp(f.ts_ns / 1e9, NY).date() == today]
    return {
        **{k: r[k] for k in ("label", "rules", "status", "slice", "kind")},
        "spy": [[t.strftime("%H:%M"), p] for t, p in lv.spy_bars] if r["kind"] != "news" else [],
        "marks": [[datetime.fromtimestamp(f.ts_ns / 1e9, NY).strftime("%H:%M"), f.price,
                   "buy" if f.side > 0 else "sell"] for f in todays if f.symbol == "SPY"],
        "days": [[x["day"], float(x["day_pnl"]) / float(x["start_balance"])]
                 for x in rp["results"] if x["strategy"] == label and float(x["start_balance"])],
        "trades": [{"time": datetime.fromtimestamp(f.ts_ns / 1e9, NY).strftime("%a %m-%d %H:%M:%S"),
                    "stock": f.symbol, "action": "buy" if f.side > 0 else "sell", "shares": f.qty,
                    "price": round(f.price, 2)} for f in reversed(uniq)],
    }


# ---------------------------------------------------------------- pages
def sidebar() -> dict[str, Any]:
    items = products()
    today = now_ny().date().isoformat()
    return {"new_products": sum(p.day == today and p.path.suffix != ".csv" for p in items),
            "swift_new": sum(p.day == today and p.desk == "swift" and p.path.suffix == ".md"
                             for p in items),
            "cloud": cloud_ran_today()}


def topbar() -> dict[str, Any]:
    t = now_ny()
    return {"date": f"{t:%A, %b} {t.day}", "time": f"{t:%-I:%M %p} ET",
            "market": "Market open" if market_open(t) else "Market closed"}


def rosa_card(items: list[R.Product]) -> dict[str, Any]:
    p = R.newest("rosa", items)
    if p is None:
        return {"verdict": None}
    text = p.path.read_text(errors="replace")
    sec, issues, passed = "", [], []
    for line in text.splitlines():
        if line.startswith("#"):
            sec = line.lstrip("#").strip().lower()
        elif line.startswith("- ") and sec.startswith("issues"):
            issues.append(line[2:])
        elif line.startswith("- ") and sec.startswith("checks"):
            passed.append(line[2:])
    return {"verdict": "PASS" if p.summary.upper().startswith("PASS") else "FAIL",
            "day": p.day, "issues": issues, "passed": passed, "path": rel(p.path),
            "time": datetime.fromtimestamp(p.path.stat().st_mtime, NY).strftime("%-I:%M %p")}


def leaderboard(rp: dict[str, Any]) -> dict[str, Any]:
    days = sorted({x["day"] for x in rp["results"]})
    if not days:
        return {"day": None, "rows": []}
    day = days[-1]
    rows = ranking(D.cached("results.csv"), day)
    pick = rows if len(rows) <= 7 else rows[:4] + rows[-3:]
    return {"day": day, "count": len(rows),
            "rows": [{"rank": rows.index(r) + 1, "label": r[0], "pct": r[1]} for r in pick]}


def lesson_today() -> dict[str, Any]:
    state = L.load_state()
    lesson, example, new = L.pick(now_ny().date().isoformat(), state, L.load_facts())
    if new.get("today") != state.get("today"):
        L.save_state(new)
    return {"id": lesson.id, "week": lesson.week, "title": lesson.title,
            "text": L.render(lesson, example),
            "uses": f"{example['name']} model" if example else ""}


def overview() -> dict[str, Any]:
    t = now_ny()
    board, _, problem = scores()
    rp = repo()
    items = products()
    sw = board.swift[-1] if board.swift else None
    st = board.steady[-1] if board.steady else None
    spy = board.spy[-1] if board.spy else None
    hello = "Good morning" if t.hour < 12 else "Good afternoon" if t.hour < 18 else "Good evening"
    weeks_done = set(L.load_state().get("weeks_done", []))
    next_week = next((i + 1 for i in range(8) if i + 1 not in weeks_done), None)
    todo = [{"role": r.key, "who": r.name, "what": DUE_LABEL[r.key], "made": made, "when": when,
             "command": f"/{r.key}"} for r, made, when in R.todo(t, items)]
    return {
        "hello": f"{hello}, Jake", "label": board.label,
        "since": board.label.replace("Since start (", "since ").rstrip(")") if
        board.label.startswith("Since") else "this year",
        "swift": sw, "steady": st, "spy": spy, "swift_vs": pct_vs(sw, spy),
        "steady_vs": pct_vs(st, spy), "problem": problem, "rosa": rosa_card(items),
        "chart": {"days": board.days, "swift": board.swift, "steady": board.steady,
                  "spy": board.spy},
        "new": [product_dict(p) for p in items if p.path.suffix != ".csv"][:5],
        "leaders": leaderboard(rp), "todo": todo,
        "learning": {"week": next_week, "title": L.WEEKS[next_week - 1] if next_week else ""},
        "lesson": lesson_today(),
    }


def ranking_for(day: str | None) -> dict[str, Any]:
    rp = repo()
    days = sorted({x["day"] for x in rp["results"]}, reverse=True)
    day = day if day in days else (days[0] if days else None)
    if day is None:
        return {"days": [], "day": None, "rows": []}
    from trading_bot.company.quinn import trade_counts
    closes = cached("spy_closes", 3600, lambda: _spy_closes())
    spy_d, spy_w = D.spy_moves(closes, day)
    counts = trade_counts(day, D.cached("paper.sqlite"))
    rows = [{"rank": i, "label": s, "pct": p, "usd": usd, "week": w,
             "trades": counts.get(s, 0)}
            for i, (s, p, w, usd) in enumerate(ranking(D.cached("results.csv"), day), 1)]
    return {"days": days, "day": day, "spy_day": spy_d, "spy_week": spy_w, "rows": rows}


def _spy_closes() -> dict[str, float]:
    try:
        return D.spy_daily_closes()
    except Exception:  # noqa: BLE001
        return {}


def swift(day: str | None = None) -> dict[str, Any]:
    rp = repo()
    lv, lv_when = live()
    items = products()
    rows = strategy_rows(rp, lv)
    with_today = [r for r in rows if r["today"] is not None]
    worst = min(with_today, key=lambda r: r["today"]) if with_today else None
    day_usd = lv.equity - lv.last_equity if lv.last_equity == lv.last_equity else None
    theo = R.newest("theo", items)
    quinn = R.newest("quinn", items)
    who = D.holdings(lv.fills)
    return {
        "tiles": {
            "pnl_usd": day_usd,
            "pnl_pct": day_usd / lv.last_equity if day_usd is not None and lv.last_equity
            else None,
            "trades": len(lv.fills), "limit": ORDER_LIMIT,
            "winners": sum((r["today"] or 0) > 0 for r in rows), "total": len(rows),
            "worst": None if worst is None else {"label": worst["label"], "pct": worst["today"]},
        },
        "rosa": rosa_card(items), "ranking": ranking_for(day),
        "quinn": product_dict(quinn) if quinn else None,
        "theo": product_dict(theo) if theo else None,
        "account": {"equity": lv.equity if lv.equity == lv.equity else None,
                    "day_usd": day_usd,
                    "spy_today": lv.spy_now / lv.spy_prev - 1 if lv.spy_prev == lv.spy_prev
                    and lv.spy_prev else None},
        "positions": [{"stock": s, "shares": q, "price": p, "value": round(q * p, 2),
                       "strategies": ", ".join(f"{lb} ({h[s]:+g})" for lb, h in who.items()
                                               if s in h)}
                      for s, (q, p) in lv.positions.items()],
        "fills": [{"time": datetime.fromtimestamp(f.ts_ns / 1e9, NY).strftime("%H:%M:%S"),
                   "strategy": f.strategy, "stock": f.symbol,
                   "action": "buy" if f.side > 0 else "sell", "shares": f.qty,
                   "price": round(f.price, 2)} for f in reversed(lv.fills)],
        "strategies": rows,
        "status": {"results_at": rp["when"], "account_at": lv_when,
                   "market_open": market_open(now_ny()), "problem": lv.problem,
                   "repo_problems": rp["problems"]},
    }


def models() -> list[dict[str, Any]]:
    out = []
    seen: set[str] = set()
    for m in sorted([*MODELS.glob("*_model.xlsx"), *(ROOT / "research" / "models").glob("*_model.xlsx")]):
        if m.name in seen:
            continue
        seen.add(m.name)
        ticker = m.name.split("_")[0]
        facts_file = MODELS / f"{ticker}_facts.json"
        facts = json.loads(facts_file.read_text()) if facts_file.exists() else {}
        out.append({"ticker": ticker, "name": facts.get("name", ""), "path": rel(m),
                    "built": f"{datetime.fromtimestamp(m.stat().st_mtime):%b} "
                             f"{datetime.fromtimestamp(m.stat().st_mtime).day}",
                    "range": [facts.get("dcf_min"), facts.get("dcf_max")],
                    "year": facts.get("year", "")})
    return out


def steady() -> dict[str, Any]:
    board, pos, problem = scores()
    items = products()
    cost, value, gain, spy = SB.portfolio_vs_spy(pos)
    state = L.load_state()
    done = set(state.get("weeks_done", []))
    next_week = next((i + 1 for i in range(8) if i + 1 not in done), None)
    ava, mia = R.newest("ava", items), R.newest("mia", items)
    real = any(not p.sample for p in pos)
    return {
        "tiles": {"gain": gain if real else None, "spy": spy if real else None,
                  "vs": pct_vs(gain, spy) if real else "", "label": board.label,
                  "models": len(models()), "lesson": lesson_today(),
                  "week": next_week, "week_title": L.WEEKS[next_week - 1] if next_week else ""},
        "models": models(),
        "ava": product_dict(ava) if ava else None,
        "ava_text": ava.path.read_text(errors="replace")[:4000] if ava else "",
        "mia": product_dict(mia) if mia else None,
        "mia_text": mia.path.read_text(errors="replace")[:4000] if mia else "",
        "holdings": [{"stock": p.symbol, "sample": p.sample, "shares": p.shares,
                      "cost": p.cost, "price": p.price, "value": p.value, "gain": p.gain,
                      "spy": p.spy_gain} for p in pos],
        "totals": {"cost": cost, "value": value, "gain": gain, "spy": spy, "real": real},
        "problem": problem,
    }


def last_due(role: str, today: date, now: datetime) -> date | None:
    """The most recent day this role's product was due (and its time has passed)."""
    for back in range(40):
        d = today - timedelta(days=back)
        if not R.due_today(role, d):
            continue
        if back == 0 and role in ("quinn", "rosa", "hq-memo") and (now.hour, now.minute) < (16, 5):
            continue
        return d
    return None


def team() -> dict[str, Any]:
    items = products()
    now = now_ny()
    out = []
    for r in R.ROLES:
        last = R.newest(r.key, items)
        due = last_due(r.key, now.date(), now)
        if r.key == "ava":
            state = "on request"
        elif r.key == "theo" and last is None:
            state = "waiting for Part D"
        elif due is None or due < COMPANY_START or (last and last.day >= due.isoformat()):
            state = "up to date"
        else:
            state = "late"
        out.append({"key": r.key, "name": r.name, "title": r.title, "desk": R.DESKS[r.desk],
                    "desk_key": r.desk, "makes": r.makes, "often": r.often,
                    "last": last.day if last else None, "state": state,
                    "command": f"/{r.key}" + (" MSFT" if r.key == "ava" else ""),
                    "thread": "g-hq" if r.key == "hq-memo" else f"dm-{r.key}"})
    return {"roles": out}


def library() -> dict[str, Any]:
    return {"items": [product_dict(p) for p in products()],
            "desks": list(R.DESKS.values()), "roles": [r.name for r in R.ROLES]}


def learn() -> dict[str, Any]:
    state = L.load_state()
    done = set(state.get("weeks_done", []))
    lesson_today()
    facts = L.load_facts()
    history = []
    for lid, day in sorted(state.get("seen", {}).items(), key=lambda x: x[1], reverse=True):
        if lid in L.BY_ID:
            x = L.BY_ID[lid]
            ex = facts[L.LESSONS.index(x) % len(facts)] if facts else None
            history.append({"day": day, "week": x.week, "title": x.title,
                            "text": L.render(x, ex)})
    return {"weeks": [{"n": i + 1, "title": w, "done": i + 1 in done}
                      for i, w in enumerate(L.WEEKS)],
            "history": history,
            "excel": EXCEL_GUIDE.read_text() if EXCEL_GUIDE.exists() else "",
            "glossary": _glossary()}


def _glossary() -> list[dict[str, str]]:
    from trading_bot.app.views_fund import glossary
    return glossary()


def save_weeks(weeks: list[int]) -> dict[str, Any]:
    state = L.load_state()
    state["weeks_done"] = sorted({int(w) for w in weeks if 1 <= int(w) <= 8})
    L.save_state(state)
    return {"weeks_done": state["weeks_done"]}


def read_product(path: str) -> dict[str, Any]:
    """Text of a product (Markdown/CSV) for the in-app viewer. Only company/reports/."""
    p = (ROOT / path).resolve()
    base = (ROOT / "company" / "reports").resolve()
    if base not in p.parents or not p.is_file() or p.suffix not in (".md", ".csv"):
        return {"error": "not a team product"}
    return {"path": rel(p), "ext": p.suffix.lstrip("."), "text": p.read_text(errors="replace")}
