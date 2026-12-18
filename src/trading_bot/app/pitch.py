"""The Pitch room: pitch scripts (research/pitches/<date>-<TICKER>.json), the rules every pitch
must pass (sources, a real stock-pitch structure, math that ties out), the notes card, Rosa's
size proposal, questions answered out loud, and Jake's decision.

Nothing here trades. A decision only changes the paper model portfolio and the decisions log,
both in the private research repo.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

from trading_bot.app import chat
from trading_bot.company import fund
from trading_bot.company.roles import ROOT

PITCHES = ROOT / "research" / "pitches"
SAMPLE = Path(__file__).resolve().parent / "static" / "sample_pitch.json"
CACHE = ROOT / "data" / "voice_cache"
VOICE_PY = ROOT / ".voice-venv" / "bin" / "python"
TTS = ROOT / "company" / "voice" / "tts.py"
LABEL = "for learning, not advice"
RATINGS = ("Outperform", "Market perform", "Underperform")
NAMES = {"mia": "Mia", "ava": "Ava", "rosa": "Rosa", "quinn": "Quinn", "theo": "Theo"}
ORDER = ["THE CALL", "SNAPSHOT", "THESIS 1 OF", "THESIS 2 OF", "VARIANT PERCEPTION", "VALUATION",
         "CATALYSTS", "RISKS", "WHY THIS IS RISKIER", "SCENARIOS", "RECOMMENDATION"]


# ---------------------------------------------------------------- loading
def ids() -> list[dict[str, Any]]:
    out = []
    for p in sorted(PITCHES.glob("*.json"), reverse=True):
        if p.name.endswith(".meeting.json"):
            continue
        try:
            d = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        out.append({"id": p.stem, "ticker": d.get("ticker"), "company": d.get("company"),
                    "date": d.get("date"), "sample": False,
                    "rating": d.get("meta", {}).get("rating")})
    s = json.loads(SAMPLE.read_text())
    out.append({"id": s["id"], "ticker": s["ticker"], "company": s["company"], "date": s["date"],
                "sample": True, "rating": s["meta"]["rating"]})
    return out


def load(pid: str) -> dict[str, Any]:
    if pid == json.loads(SAMPLE.read_text())["id"]:
        d: dict[str, Any] = json.loads(SAMPLE.read_text())
        return d
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[A-Z.]{1,6}", pid):
        raise ValueError("bad pitch id")
    d = json.loads((PITCHES / f"{pid}.json").read_text())
    return d


# ---------------------------------------------------------------- the rules (STEPS 1B, 1C, 2)
SOURCE_RE = re.compile(r"10-K|10-Q|8-K|EDGAR|earnings call|us-gaap:|dei:|Item \d|https?://|"
                       r"model tab|Model tab|research/|market data|Mandate|mandate", re.IGNORECASE)


def problems(p: dict[str, Any]) -> list[str]:
    """Everything wrong with a pitch script. Empty list = it may be presented."""
    out: list[str] = []
    m = p.get("meta", {})
    for k in ("rating", "target", "price", "upside", "thesis", "misses", "target_build",
              "catalysts", "sell_if", "scenarios", "size", "company_line", "label",
              "market_cap", "cap_class"):
        if k not in m:
            out.append(f"meta.{k} is missing")
    if out:
        return out
    if m["rating"] not in RATINGS:
        out.append("rating must be Outperform, Market perform or Underperform")
    if LABEL not in m["label"].lower():
        out.append(f'the label must say "{LABEL}"')
    if abs(m["target"] / m["price"] - 1 - m["upside"]) > 0.006:
        out.append("upside doesn't tie out: target / price - 1")
    sc = m["scenarios"]
    if abs(sum(sc[k]["p"] for k in ("bull", "base", "bear")) - 1) > 0.001:
        out.append("scenario probabilities must add up to 100%")
    w = sum(sc[k]["p"] * sc[k]["price"] for k in ("bull", "base", "bear"))
    if abs(w - sc.get("weighted", w)) > 0.51:
        out.append("weighted scenario value doesn't tie out")
    tb = m["target_build"]
    if "dcf" in tb and "comps" in tb:
        blend = tb["dcf"] * tb["w_dcf"] + tb["comps"] * (1 - tb["w_dcf"])
        if abs(blend - m["target"]) > 0.51:
            out.append("target doesn't tie out: DCF x weight + comps x (1 - weight)")
    if len(m["thesis"]) not in (2, 3):
        out.append("2 or 3 thesis points")
    sz = m["size"]
    cap = 0.03 if m["cap_class"] == "small" else 0.05
    if sz["pct"] > cap + 1e-9:
        out.append(f"size {sz['pct']:.1%} is over the {cap:.0%} cap for a {m['cap_class']} cap")
    slides = p.get("slides", [])
    if not 10 <= len(slides) <= 13:
        out.append(f"{len(slides)} slides: a pitch has 10 to 12 (13 with the risk slide)")
    labels = [str(s.get("k", "")).upper() for s in slides]
    if not labels or labels[0] != "THE CALL":
        out.append('slide 1 must be "THE CALL" (recommendation up front)')
    if not labels or labels[-1] != "RECOMMENDATION":
        out.append('the last slide must be "RECOMMENDATION"')
    if "WHY THIS IS RISKIER" not in labels:
        out.append('a "WHY THIS IS RISKIER" slide is required')
    for need in ("SNAPSHOT", "VARIANT PERCEPTION", "VALUATION", "CATALYSTS", "RISKS",
                 "SCENARIOS"):
        if not any(lb.startswith(need) for lb in labels):
            out.append(f'missing the "{need}" slide')
    sheets = [s for s in slides if s.get("sheet")]
    if len(sheets) < 3:
        out.append("at least 3 slides must show the real Excel model (history, DCF, comps)")
    for n, s in enumerate(slides, 1):
        src = (s.get("sheet") or {}).get("src") or s.get("src") or ""
        if not p.get("sample") and not SOURCE_RE.search(src):
            out.append(f"slide {n}: no source (cite the filing, data tag, call or link)")
        if s.get("sheet"):
            sh = s["sheet"]
            for k in ("tabs", "on", "cols", "rows", "hl", "src"):
                if k not in sh:
                    out.append(f"slide {n}: sheet.{k} missing")
        elif not (s.get("h") and s.get("p") and 1 <= len(s["p"]) <= 3 and s.get("t")):
            out.append(f"slide {n}: a title, 1 to 3 lines and 2 to 4 key numbers")
        lines = s.get("lines", [])
        if not 2 <= len(lines) <= 4:
            out.append(f"slide {n}: 2 to 4 spoken lines (a back-and-forth)")
        for who, text in lines:
            if who not in NAMES:
                out.append(f"slide {n}: unknown speaker {who}")
            if re.search(r"could go (either way|up or down)", text, re.IGNORECASE):
                out.append(f"slide {n}: hedging is not allowed")
    risky = next((s for s in slides if str(s.get("k", "")).upper() == "WHY THIS IS RISKIER"),
                 None)
    if risky and "$" not in json.dumps(risky):
        out.append('"Why this is riskier" must show the bear-case loss in dollars')
    if not any(w == "rosa" for s in slides for w, _ in s.get("lines", [])):
        out.append("Rosa must push back with the bear case")
    return out


def notes(p: dict[str, Any]) -> list[dict[str, Any]]:
    """The "Pitch notes: what to remember" cards, built from the pitch script."""
    m = p["meta"]
    lab = [str(s.get("k", "")).upper() for s in p["slides"]]

    def at(*names: str) -> list[int]:
        return [i for i, k in enumerate(lab) if any(k.startswith(n) for n in names)] or [0]
    sc = m["scenarios"]
    return [
        {"title": "The call", "slides": at("THE CALL", "RECOMMENDATION"), "big": True, "kv": [
            ["Rating", m["rating"]], ["12-mo target", f"${m['target']:,.2f}".rstrip("0").rstrip(".")],
            ["Price", f"${m['price']:,.2f}"], ["Upside", f"{m['upside']:+.0%}"],
            ["Proposed size", f"{m['size']['pct']:.1%} (${m['size']['dollars']:,.0f})"],
            ["Bear-case loss", f"about ${abs(m['size']['bear_loss']):,.0f}"]]},
        {"title": "The company", "slides": at("SNAPSHOT"), "text": m["company_line"]},
        {"title": f"Why it works: {len(m['thesis'])} thesis points", "slides": at("THESIS"),
         "list": m["thesis"]},
        {"title": "What the market misses", "slides": at("VARIANT"), "text": m["misses"]},
        {"title": f"How we get ${m['target']:g}", "slides": at("VALUATION"),
         "text": m["target_build"].get("text", "")},
        {"title": "Dates to watch", "slides": at("CATALYSTS"),
         "list": [f"{c['date']}: {c['what']}" for c in m["catalysts"]]},
        {"title": "Sell if", "slides": at("RISKS", "RECOMMENDATION"), "list": m["sell_if"]},
        {"title": "Scenarios", "slides": at("SCENARIOS"), "big": True, "text":
         f"Bull ${sc['bull']['price']:g} ({sc['bull']['p']:.0%}), base ${sc['base']['price']:g} "
         f"({sc['base']['p']:.0%}), bear ${sc['bear']['price']:g} ({sc['bear']['p']:.0%}). "
         f"Weighted value ${sc.get('weighted', 0):g}."},
    ]


# ---------------------------------------------------------------- Rosa's size proposal (STEP 6)
def propose_size(conviction: str, beta: float, adv_usd: float, cap_class: str,
                 smid_now: float, portfolio_value: float, price: float, bear: float
                 ) -> dict[str, Any]:
    m = fund.mandate()
    cap = float(m["max_small"] if cap_class == "small" else m["max_mid"])
    base = cap * {"high": 1.0, "medium": 0.8, "low": 0.5}.get(conviction, 0.5)
    why = [f"{conviction} conviction: {base:.1%} of a {cap:.0%} cap"]
    if beta > 1.5:
        base *= 0.8
        why.append(f"it swings {beta:.1f}x as much as SPY, so 20% smaller")
    dollars = base * portfolio_value
    if adv_usd and dollars > 0.01 * adv_usd:
        base = 0.01 * adv_usd / portfolio_value
        why.append("kept under 1% of a day's trading so it's easy to sell")
    else:
        why.append(f"trades about ${adv_usd / 1e6:,.0f}M a day, easy to get in and out")
    room = max(0.0, float(m["smid_total"]) - smid_now)
    if base > room:
        base = room
        why.append(f"only {room:.1%} room left under the 35% small and mid cap total")
    pct = round(base * 2, 3) / 2           # to the nearest 0.05%
    dollars = pct * portfolio_value
    return {"pct": pct, "dollars": round(dollars, 2), "cap": cap, "room": room,
            "bear_loss": round(dollars * (bear / price - 1), 2), "why": why,
            "smid_after": smid_now + pct}


# ---------------------------------------------------------------- audio
def audio_dir(pid: str) -> Path:
    return CACHE / pid


def audio_file(pid: str, name: str) -> Path | None:
    if not re.fullmatch(r"[a-zA-Z0-9_]+\.mp3", name):
        return None
    f = audio_dir(pid) / name
    return f if f.exists() else None


def jobs(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Every line of a pitch -> one clip, named like the room expects."""
    voices = json.loads((ROOT / "company" / "team" / "voices.json").read_text())["people"]
    d = audio_dir(p["id"])
    out = []

    def add(pre: str, lines: list[list[str]]) -> None:
        for n, (who, text) in enumerate(lines):
            out.append({"who": who, "text": text, "out": str(d / f"{pre}_{n}.mp3"),
                        "engine": voices[who]["engine"]})
    for i, s in enumerate(p["slides"]):
        add(f"s{i}", s["lines"])
    for q, lines in enumerate(p.get("answers", [])):
        add(f"a{q}", lines)
    for k, lines in p.get("decide", {}).items():
        add(f"d{k}", lines)
    return out


def pregenerate(pid: str) -> threading.Thread:
    """Make every clip of a pitch in the background (Chatterbox is slow; minutes, not hours)."""
    p = load(pid)
    jf = audio_dir(pid) / "jobs.json"
    jf.parent.mkdir(parents=True, exist_ok=True)
    jf.write_text(json.dumps(jobs(p)))

    def go() -> None:
        subprocess.run([str(VOICE_PY), str(TTS), str(jf)], cwd=ROOT, capture_output=True,
                       timeout=6 * 3600, check=False)
    t = threading.Thread(target=go, daemon=True)
    t.start()
    return t


def speak_now(pid: str, who: str, text: str) -> str | None:
    """A fresh answer, spoken right away with the fast engine (Kokoro)."""
    name = f"q{uuid.uuid4().hex[:8]}.mp3"
    jf = audio_dir(pid) / f"{name}.json"
    jf.parent.mkdir(parents=True, exist_ok=True)
    jf.write_text(json.dumps([{"who": who, "text": text, "out": str(audio_dir(pid) / name),
                               "engine": "kokoro"}]))
    subprocess.run([str(VOICE_PY), str(TTS), str(jf)], cwd=ROOT, capture_output=True,
                   timeout=300, check=False)
    jf.unlink(missing_ok=True)
    return name if (audio_dir(pid) / name).exists() else None


# ---------------------------------------------------------------- questions (STEP 5)
RISKY = re.compile(r"risk|size|how much|lose|loss|downside|bear|position|percent|%|safe", re.IGNORECASE)


def ask(pid: str, question: str, runner: Any = None, speak: Any = None) -> list[dict[str, Any]]:
    """The presenting analyst answers (Rosa adds a line on risk or size). Read-only."""
    p = load(pid)
    runner = runner or chat.run_claude
    speak = speak or speak_now
    presenter = p.get("analyst", "mia")
    context = (f"You are presenting your pitch on {p['company']} ({p['ticker']}) in the Pitch "
               f"room. The full pitch script is research/pitches/{pid}.json"
               + (" (a made-up SAMPLE company: say so if asked for real filings)"
                  if p.get("sample") else "")
               + ". Answer Jake's question out loud like a real analyst on a call: 2 to 4 short "
               "sentences, plain words, numbers said the way people say them, cite where a "
               "number comes from (model tab or filing). No markdown, no lists. Analyst view, "
               "for learning, not advice; Jake decides.")
    q = " ".join(question.split())[:500]
    out = []
    r = runner(chat.command(presenter, f"Jake asks: {q}", None, context))
    out.append({"who": presenter, "text": r.text, "error": r.error})
    if RISKY.search(q) and not r.error:
        r2 = runner(chat.command("rosa", f"In the Pitch room Jake asked {NAMES[presenter]}: "
                                 f"\"{q}\" and she answered: \"{r.text}\". Add ONE short "
                                 "sentence on the risk or size, spoken to the room.", None,
                                 f"Pitch room, {p['company']}: research/pitches/{pid}.json"))
        if not r2.error:
            out.append({"who": "rosa", "text": r2.text, "error": ""})
    for line in out:
        line["audio"] = None if line["error"] else speak(pid, line["who"], line["text"])
    log(pid, [{"who": "jake", "text": q}] + [{"who": x["who"], "text": x["text"]} for x in out])
    return out


# ---------------------------------------------------------------- transcript and decision
def log(pid: str, entries: list[dict[str, str]]) -> None:
    if pid.startswith("sample"):
        f = ROOT / "company" / "private" / "chats" / f"{pid}.meeting.json"
    else:
        f = PITCHES / f"{pid}.meeting.json"
    data = json.loads(f.read_text()) if f.exists() else {
        "_": "data: the Pitch room meeting transcript", "pitch": pid, "entries": []}
    now = datetime.now().isoformat(timespec="seconds")
    data["entries"] += [{**e, "time": now} for e in entries]
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=1))


def decide(pid: str, choice: str, size_pct: float | None, reason: str,
           today: date | None = None, prices: dict[str, float] | None = None) -> dict[str, Any]:
    """Approve (at Rosa's size), change size, watch or reject. Records only; nothing trades."""
    p = load(pid)
    today = today or date.today()
    m = p["meta"]
    if choice not in ("approve", "change", "watch", "reject"):
        raise ValueError("choose approve, change, watch or reject")
    reason = " ".join(reason.split())[:200] or {"approve": "Approved at Rosa's size",
                                                 "change": "Approved at my own size",
                                                 "watch": "Watching for now",
                                                 "reject": "Passed"}[choice]
    if p.get("sample"):
        log(pid, [{"who": "jake", "text": f"Decision: {choice} ({reason}) [sample: not logged]"}])
        return {"ok": True, "sample": True, "text": "Sample pitch: nothing was logged."}
    action = {"approve": "add", "change": "add", "watch": "watch", "reject": "pass"}[choice]
    res: dict[str, Any] = {"ok": True}
    if action == "add":
        pct = m["size"]["pct"] if choice == "approve" else float(size_pct or 0)
        cap = 0.03 if m["cap_class"] == "small" else 0.05
        pct = max(0.0, min(pct, cap, m["size"].get("room", cap)))
        lots = fund.read_portfolio()
        prices = prices or {}
        spy = prices.get("SPY") or m.get("spy_price")
        if not spy:
            raise ValueError("no SPY price")
        lots, eff = fund.apply_add(lots, p["ticker"], pct, prices.get(p["ticker"], m["price"]),
                                   spy, p["date"], today)
        fund.write_portfolio(lots)
        fund.log_decision(today.isoformat(), p["ticker"], "add", reason, pct, eff,
                          p.get("analyst", "mia"))
        res.update(effective=eff, size_pct=pct,
                   text=f"Logged: add {p['ticker']} at {pct:.1%}, paid for from the SPY core. "
                        f"Cooling-off rule: it goes in on {eff}.")
    else:
        fund.log_decision(today.isoformat(), p["ticker"], action, reason, None, "",
                          p.get("analyst", "mia"))
        res["text"] = f"Logged: {action} {p['ticker']}."
    log(pid, [{"who": "jake", "text": f"Decision: {choice} ({reason})"}])
    return res


