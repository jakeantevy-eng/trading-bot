"""Data for the fund pages: Fund overview, Portfolio, Research, Research pipeline (read-only)."""

from __future__ import annotations

import itertools
import json
from datetime import date, timedelta
from typing import Any

from trading_bot.app import pitch, views
from trading_bot.company import fund
from trading_bot.company import lessons as L
from trading_bot.company import roles as R
from trading_bot.company import scoreboard as SB

PIPE = fund.RESEARCH / "pipeline"
STEPS = [("screen", "Screen", "Mon", "Mia"), ("pick", "Pick", "Mon", "Mia + Ava"),
         ("model", "Excel model", "Tue", "Mia"), ("valuation", "Valuation and comps", "Wed",
                                                  "Mia + Ava"),
         ("memo", "Memo and bear case", "Thu", "Ava + Rosa"), ("pitch", "Pitch", "Fri", "Mia"),
         ("decision", "Decision and size", "You", "You + Rosa")]
STATUSES = ("waiting", "working", "done", "failed")


def fund_status() -> dict[str, Any]:
    return views.cached("fund", 300, fund.status)


def overview() -> dict[str, Any]:
    st = fund_status()
    items = views.products()
    decided = {d["ticker"] for d in fund.decisions()}
    waiting = [p for p in pitch.ids() if not p["sample"] and p["ticker"] not in decided]
    rundown = R.newest("quinn", [p for p in items if p.desk == "hq"])
    letter = R.newest("hq-memo", items)
    checks = st["checks"]
    broken = [c for c in checks if not c["ok"]]
    s = st["series"]
    return {
        "value": st["value"], "return_pct": st["return_pct"], "spy_pct": st["spy_pct"],
        "vs_spy_usd": st["vs_spy_usd"], "holdings": st["holdings"], "as_of": st["as_of"],
        "mandate_ok": not broken, "broken": [c["rule"] + ": " + c["detail"] for c in broken],
        "chart": {"days": s["days"], "portfolio": s["portfolio"], "spy": s["spy"]},
        "rundown": views.product_dict(rundown) if rundown else None,
        "letter": views.product_dict(letter) if letter else None,
        "waiting": waiting, "lesson": views.lesson_today(),
        "todo": [{"who": r.name, "what": views.DUE_LABEL[r.key], "made": made, "when": when}
                 for r, made, when in R.todo(views.now_ny(), items)],
        "pipeline": current_week(),
    }


def portfolio() -> dict[str, Any]:
    st = fund_status()
    lots = fund.read_portfolio()
    w = st["weights"]
    m = fund.mandate()
    rows = []
    for t, wt in sorted(w.items(), key=lambda kv: -kv[1]):
        cost = sum(x.shares * x.cost for x in lots if x.ticker == t and x.shares > 0)
        shares = fund.holdings(lots).get(t, 0.0)
        val = wt * st["value"]
        rows.append({"ticker": t, "weight": wt, "value": val, "shares": shares,
                     "return": val / cost - 1 if cost and t != "SPY" else
                     (st["spy_pct"] if t == "SPY" else None),
                     "contribution": (val - cost) / m["start_value"] if cost and t != "SPY"
                     else None, "sector": st["sectors"].get(t, "")})
    by_sector: dict[str, float] = {}
    for t, wt in w.items():
        if t not in ("SPY", "CASH"):
            by_sector[st["sectors"].get(t, "Unknown")] = by_sector.get(
                st["sectors"].get(t, "Unknown"), 0.0) + wt
    stocks = {t: x for t, x in w.items() if t not in ("SPY", "CASH")}
    gauges = [
        {"name": "SPY core", "value": w.get("SPY", 0.0), "limit": m["core_min"], "kind": "min"},
        {"name": "Largest stock", "value": max(stocks.values(), default=0.0),
         "limit": m["max_mid"], "kind": "max"},
        {"name": "Largest sector", "value": max(by_sector.values(), default=0.0),
         "limit": m["max_sector"], "kind": "max"},
        {"name": "Small + mid caps", "value": sum(stocks.values()), "limit": m["smid_total"],
         "kind": "max"},
        {"name": "Cash", "value": w.get("CASH", 0.0), "limit": m["cash"]["max"], "kind": "max"},
    ]
    _, pos, problem = views.scores()
    cost, value, gain, spy = SB.portfolio_vs_spy(pos)
    return {"rows": rows, "sectors": by_sector, "gauges": gauges, "checks": st["checks"],
            "value": st["value"], "decisions": list(reversed(fund.decisions()))[:20],
            "mine": {"holdings": [{"stock": p.symbol, "sample": p.sample, "shares": p.shares,
                                   "cost": p.cost, "price": p.price, "gain": p.gain,
                                   "spy": p.spy_gain} for p in pos],
                     "totals": {"cost": cost, "value": value, "gain": gain, "spy": spy},
                     "problem": problem},
            "sector_note": "Sectors come from each company's SEC industry code (approximate)."}


def research() -> dict[str, Any]:
    decided = {d["ticker"]: d for d in fund.decisions()}
    board: dict[str, list[dict[str, Any]]] = {k: [] for k in
                                              ("Idea", "Model", "Pitch", "Pitch meeting", "Decided")}
    for wk in weeks():
        st = wk["status"]
        t = st.get("ticker")
        if not t:
            continue
        stage = ("Decided" if t in decided else "Pitch meeting" if step(st, "pitch") == "done"
                 else "Pitch" if step(st, "memo") in ("done", "working") else
                 "Model" if step(st, "model") in ("done", "working") else "Idea")
        board[stage].append({"ticker": t, "company": st.get("company"), "week": wk["week"],
                             "decision": decided.get(t, {}).get("action")})
    memos = sorted((fund.RESEARCH / "memos").glob("*.md"), reverse=True)
    decks = {p.stem: p for p in (fund.RESEARCH / "decks").glob("*.pptx")}
    pitches = [{**p, "deck": str(decks[p["id"]].relative_to(views.ROOT)) if p["id"] in decks
                else None, "problems": len(pitch.problems(pitch.load(p["id"])))}
               for p in pitch.ids()]
    return {"board": board, "models": views.models(), "pitches": pitches,
            "memos": [{"name": m.stem, "path": str(m.relative_to(views.ROOT)),
                       "first": m.read_text().split("\n", 1)[0].strip("*# ")} for m in memos],
            "scorecard": scorecard(), "glossary": glossary()}


def scorecard() -> list[dict[str, Any]]:
    """Every pitch, graded vs SPY 6, 12 and 24 months later (blank until then)."""
    out = []
    for p in pitch.ids():
        if p["sample"]:
            continue
        d = date.fromisoformat(p["date"])
        out.append({"ticker": p["ticker"], "date": p["date"], "rating": p["rating"],
                    "grades": {m: (d + timedelta(days=round(m * 30.44))).isoformat()
                               for m in (6, 12, 24)}})
    return out


def glossary() -> list[dict[str, str]]:
    f = fund.RESEARCH / "glossary.json"
    data: list[dict[str, str]] = json.loads(f.read_text()) if f.exists() else []
    return data


# ---------------------------------------------------------------- research weeks (STEP 4C)
def step(st: dict[str, Any], key: str) -> str:
    return next((s.get("status", "waiting") for s in st.get("steps", []) if s["key"] == key),
                "waiting")


def blank_status(week: str) -> dict[str, Any]:
    return {"_": "data: one research week, written by each step (GitHub) and the app",
            "week": week, "company": None, "ticker": None,
            "steps": [{"key": k, "name": n, "day": d, "who": w, "pct": 0, "status": "waiting",
                       "note": "", "sources": [], "files": []} for k, n, d, w in STEPS]}


def status_problems(st: dict[str, Any]) -> list[str]:
    out = []
    keys = [s.get("key") for s in st.get("steps", [])]
    if keys != [k for k, *_ in STEPS]:
        out.append("steps must be: " + ", ".join(k for k, *_ in STEPS))
    for s in st.get("steps", []):
        if s.get("status") not in STATUSES:
            out.append(f"{s.get('key')}: status must be one of {STATUSES}")
        if not 0 <= int(s.get("pct", -1)) <= 100:
            out.append(f"{s.get('key')}: pct must be 0 to 100")
        if s.get("status") == "done" and s.get("key") != "decision" and not s.get("sources"):
            out.append(f"{s.get('key')}: a finished step lists its sources")
    done = [s.get("status") == "done" for s in st.get("steps", [])]
    if any(not a and b for a, b in itertools.pairwise(done)):
        out.append("a step finished before the one before it (never skip ahead)")
    return out


def weeks() -> list[dict[str, Any]]:
    out = []
    for d in sorted(PIPE.glob("*/"), reverse=True):
        f = d / "status.json"
        st = json.loads(f.read_text()) if f.exists() else blank_status(d.name)
        rel = d.relative_to(views.ROOT) if d.is_relative_to(views.ROOT) else d
        out.append({"week": d.name, "status": st, "path": str(rel)})
    return out


def current_week() -> dict[str, Any] | None:
    w = weeks()
    if not w:
        return None
    st = w[0]["status"]
    done = sum(s.get("status") == "done" for s in st.get("steps", []))
    doing = next((s for s in st.get("steps", []) if s.get("status") == "working"), None)
    return {"week": w[0]["week"], "company": st.get("company"), "done": done,
            "total": len(STEPS), "doing": doing["name"] if doing else None}


def pipeline(week: str | None = None) -> dict[str, Any]:
    ws = weeks()
    cur = next((x for x in ws if x["week"] == week), ws[0] if ws else None)
    if cur is None:
        return {"week": None, "weeks": []}
    st = cur["status"]
    d = views.ROOT / cur["path"]
    screen = json.loads((d / "screen.json").read_text()) if (d / "screen.json").exists() else None
    decisions = {x["ticker"]: x for x in fund.decisions()}
    return {"week": cur["week"], "status": st, "screen": screen,
            "screen_csv": str((d / "screen.csv").relative_to(views.ROOT))
            if (d / "screen.csv").exists() else None,
            "weeks": [{"week": x["week"], "company": x["status"].get("company"),
                       "ticker": x["status"].get("ticker"),
                       "decision": decisions.get(x["status"].get("ticker") or "", {}).get("action")}
                      for x in ws],
            "pitch_id": st.get("pitch_id"), "problems": status_problems(st)}


def learn_extra() -> dict[str, Any]:
    return {"glossary": glossary(), "weeks": L.WEEKS}


