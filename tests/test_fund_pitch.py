"""FUND PIVOT + PITCH ROOM: mandate limits, the niche screen, size caps, the pitch rules
(sources required, structure, sheet slides, math that ties out), the research-week status
format, decision logging with the cooling-off rule, no order code reachable, no secrets in git."""

import copy
import json
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from trading_bot.app import pitch, views_fund
from trading_bot.company import fund, screen
from trading_bot.company.deck import set_status

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- mandate and portfolio math
def test_mandate_limits_and_niche_caps() -> None:
    m = fund.mandate()
    assert (m["core_min"], m["max_stock"], m["max_sector"]) == (0.40, 0.08, 0.25)
    assert (m["max_small"], m["max_mid"], m["smid_total"]) == (0.03, 0.05, 0.35)
    n = m["niche"]
    assert (n["min_market_cap"], n["max_market_cap"], n["min_price"], n["min_adv_usd"]) == (
        300e6, 10e9, 5, 5e6)
    lots = [fund.Lot("SPY", 50, 100, "2026-12-18"), fund.Lot("ABC", 40, 10, "2026-12-19"),
            fund.Lot("XYZ", 60, 10, "2026-12-19")]
    prices = {"SPY": 100.0, "ABC": 10.0, "XYZ": 10.0}             # ABC 7.4%, XYZ 11.1%
    sectors = {"ABC": "Industrials", "XYZ": "Industrials", "ABC:cap": "small", "XYZ:cap": "mid"}
    checks = {c.rule: c for c in fund.check(lots, prices, sectors, memos={"ABC"})}
    assert not checks["Stock size"].ok and "ABC" in checks["Stock size"].detail  # 3% small cap
    assert "XYZ" in checks["Stock size"].detail                                  # 5% mid cap
    assert checks["Core"].ok and checks["Small and mid caps"].ok
    assert not checks["Model and memo"].ok and "XYZ" in checks["Model and memo"].detail
    short = lots + [fund.Lot("QQQ", -5, 100, "2026-12-19")]
    assert not {c.rule: c for c in fund.check(short, {**prices, "QQQ": 100}, sectors)}[
        "No leverage, options or shorting"].ok


def test_portfolio_vs_spy_and_cooling_off(tmp_path: Path) -> None:
    lots = fund.start_portfolio(100.0, "2026-12-18", path=tmp_path / "p.csv")
    closes = {"SPY": {"2026-12-17": 100.0, "2026-12-18": 101.0, "2026-12-21": 102.0},
              "ABC": {"2026-12-21": 21.0}}
    lots2, eff = fund.apply_add(lots, "ABC", 0.03, 20.0, 101.0, "2026-12-18", date(2026, 12, 18))
    assert eff == "2026-12-21"                     # Friday memo -> next weekday, never same day
    days, port, bench = fund.series(lots2, closes, "2026-12-18")
    assert days == ["2026-12-18", "2026-12-21"]
    assert port[0] == pytest.approx(101_000) and bench == pytest.approx([101_000, 102_000])
    spy_after = fund.holdings(lots2)["SPY"]
    assert spy_after == pytest.approx(1000 - 0.03 * 101_000 / 101)   # paid for from the SPY core
    with pytest.raises(ValueError):
        fund.apply_add(lots, "BIG", 0.7, 20.0, 101.0, "2026-12-18", date(2026, 12, 18))


def test_decisions_are_logged_with_a_reason(tmp_path: Path) -> None:
    f = tmp_path / "d.csv"
    fund.log_decision("2026-12-18", "abc", "watch", "  wait for   Q4  ", path=f)
    fund.log_decision("2026-12-18", "XYZ", "add", "fits", 0.025, "2026-12-21", "mia", path=f)
    rows = fund.decisions(f)
    assert [(r["ticker"], r["action"], r["reason"]) for r in rows] == [
        ("ABC", "watch", "wait for Q4"), ("XYZ", "add", "fits")]
    with pytest.raises(ValueError):
        fund.log_decision("2026-12-18", "X", "buy-now", "x", path=f)
    with pytest.raises(ValueError):
        fund.log_decision("2026-12-18", "X", "pass", "   ", path=f)


# ---------------------------------------------------------------- the niche screen
def test_niche_screen_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    ex = {"data": [[1, "Good Co", "GOOD", "Nasdaq"], [2, "Otc Co", "OTCX", "OTC"],
                   [3, "Mega Co", "MEGA", "NYSE"], [4, "Penny Co", "PNY", "NYSE"],
                   [5, "Thin Co", "THIN", "Nasdaq"], [6, "Shell Co", "SPAC", "NYSE"],
                   [7, "Loss Co", "LOSS", "Nasdaq"]]}
    monkeypatch.setattr(screen, "sec_json", lambda url, name, max_age_s=0: ex)
    shares = {k: 100e6 for k in range(1, 8)}

    def frame(tax: str, tag: str, unit: str, period: str) -> dict[int, float]:
        if tag == "EntityCommonStockSharesOutstanding":
            return shares
        if tag == "NetIncomeLoss":
            return {k: (-5e6 if k == 7 else 10e6) for k in range(1, 8)}
        if tag == "NetCashProvidedByUsedInOperatingActivities":
            return {k: 20e6 for k in range(1, 8)}
        if tag == "Revenues":
            return {k: (0.0 if k == 6 else (120e6 if period.endswith("2025") else 100e6))
                    for k in range(1, 8)}
        return {}
    monkeypatch.setattr(screen, "frame", frame)
    prices = {"GOOD": {"price": 15, "adv_usd": 9e6}, "OTCX": {"price": 20, "adv_usd": 9e6},
              "MEGA": {"price": 500, "adv_usd": 9e8}, "PNY": {"price": 4, "adv_usd": 9e6},
              "THIN": {"price": 20, "adv_usd": 1e6}, "SPAC": {"price": 10, "adv_usd": 9e6},
              "LOSS": {"price": 20, "adv_usd": 9e6}}
    rows = {r.ticker: r for r in screen.screen(date(2026, 12, 18), prices)}
    assert rows["GOOD"].result == "kept" and rows["GOOD"].cap_class == "small"
    assert rows["GOOD"].growth == pytest.approx(0.2)
    assert "OTC" in rows["OTCX"].why and "too big" in rows["MEGA"].why
    assert "$5 or under" in rows["PNY"].why and "a day" in rows["THIN"].why
    assert "no real revenue" in rows["SPAC"].why
    assert rows["LOSS"].result == "kept" and "path to positive cash flow" in rows["LOSS"].why
    assert next(r.ticker for r in screen.shortlist(list(rows.values()))) == "GOOD"


def test_rosa_size_respects_caps_liquidity_and_room() -> None:
    s = pitch.propose_size("high", 1.0, 50e6, "small", 0.10, 100_000, 30.0, 18.0)
    assert s["pct"] == pytest.approx(0.03) and s["bear_loss"] == pytest.approx(-1200.0)
    assert pitch.propose_size("medium", 2.0, 50e6, "mid", 0.10, 100_000, 30, 18)["pct"] \
        == pytest.approx(0.032)                                         # 5% x 0.8 x 0.8
    assert pitch.propose_size("high", 1.0, 50e6, "mid", 0.34, 100_000, 30, 18)["pct"] \
        == pytest.approx(0.01)                                          # only 1% room left
    tiny = pitch.propose_size("high", 1.0, 100_000, "small", 0.0, 100_000, 30, 18)
    assert tiny["pct"] <= 0.01 + 1e-9                                   # <= 1% of daily volume


# ---------------------------------------------------------------- the pitch rules
def good_pitch() -> dict[str, Any]:
    p = json.loads(pitch.SAMPLE.read_text())
    p = copy.deepcopy(p)
    p.update(id="2026-12-18-GOOD", ticker="GOOD", company="Good Co", sample=False)
    src = "Good Co 10-K FY2025, Item 7, p. 41 (SEC EDGAR us-gaap:Revenues)"
    for s in p["slides"]:
        s["src"] = src
        if s.get("sheet"):
            s["sheet"]["src"] = src + "; model tab DCF"
        if len(s["lines"]) == 1:
            s["lines"].append(["rosa", "And if that number misses, what's the downside?"])
        s["lines"] = s["lines"][:4]
    risky = {"k": "WHY THIS IS RISKIER", "v": "risk", "h": "Why this is riskier", "p": [
        "Small caps can fall 50% or more and can be hard to sell quickly."],
             "t": [["-$1,048", "bear-case loss"], ["2.5%", "size"]], "src": src,
             "lines": [["mia", "Small caps can drop fifty percent."],
                       ["rosa", "At two and a half percent that's about a thousand bucks."]]}
    p["slides"].insert(10, risky)
    return p


def test_a_complete_pitch_passes() -> None:
    p = good_pitch()
    assert pitch.problems(p) == []
    assert sum(1 for s in p["slides"] if s.get("sheet")) >= 3
    assert pitch.notes(p)[0]["title"] == "The call"


@pytest.mark.parametrize("break_it, message", [
    (lambda p: p["slides"][3].update(src="trust me") or p["slides"][3].get("sheet", {}).update(
        src="trust me"), "no source"),
    (lambda p: p["meta"].update(label="Analyst view"), "for learning, not advice"),
    (lambda p: p["meta"].update(target=50), "doesn't tie out"),
    (lambda p: p["meta"]["scenarios"]["bull"].update(p=0.5), "add up to 100%"),
    (lambda p: p["slides"].pop(10), "WHY THIS IS RISKIER"),
    (lambda p: p["slides"].insert(0, p["slides"].pop(1)), "THE CALL"),
    (lambda p: [s.pop("sheet") for s in p["slides"] if s.get("sheet")][:0] or [
        s.update(p=["x"], t=[["1", "a"]], h="x") for s in p["slides"] if "sheet" in s] or [
        s.pop("sheet", None) for s in p["slides"]], "at least 3 slides"),
    (lambda p: p["slides"][2].update(lines=[["mia", "It could go either way."],
                                            ["ava", "Hm."]]), "hedging"),
    (lambda p: p["meta"]["size"].update(pct=0.04), "over the 3% cap"),
    (lambda p: p["meta"].update(rating="Strong buy"), "rating must be"),
])
def test_pitch_rules_catch_problems(break_it: Any, message: str) -> None:
    p = good_pitch()
    break_it(p)
    assert any(message in x for x in pitch.problems(p)), pitch.problems(p)


def test_sheet_slides_have_the_real_model_layout() -> None:
    for s in pitch.load("sample-KGS")["slides"]:
        if s.get("sheet"):
            sh = s["sheet"]
            assert {"tabs", "on", "cols", "rows", "hl", "src"} <= set(sh)
            assert all(len(r) == len(sh["cols"]) for r in sh["rows"])
            assert 0 <= sh["on"] < len(sh["tabs"])


# ---------------------------------------------------------------- research week status
def test_status_json_format(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(views_fund, "PIPE", tmp_path)
    f = set_status("2026-W52", "screen", "done", 100, "Picked GOOD. Here's why.",
                   ["SEC EDGAR frames"], ["research/pipeline/2026-W52/screen.csv"],
                   company="Good Co", ticker="GOOD")
    st = json.loads(f.read_text())
    assert [s["key"] for s in st["steps"]] == ["screen", "pick", "model", "valuation", "memo",
                                               "pitch", "decision"]
    assert views_fund.status_problems(st) == [] and st["ticker"] == "GOOD"
    set_status("2026-W52", "memo", "done", 100, "skipped ahead", ["x"])
    assert any("never skip ahead" in x for x in
               views_fund.status_problems(json.loads(f.read_text())))
    set_status("2026-W52", "pick", "done", 100, "no sources", [])
    assert any("lists its sources" in x for x in
               views_fund.status_problems(json.loads(f.read_text())))
    with pytest.raises(ValueError):
        set_status("2026-W52", "pick", "finished", 100, "x", [])


def test_decision_is_logged_with_cooling_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch
                                             ) -> None:
    monkeypatch.setattr(fund, "PORTFOLIO", tmp_path / "p.csv")
    monkeypatch.setattr(fund, "DECISIONS", tmp_path / "d.csv")
    monkeypatch.setattr(pitch, "PITCHES", tmp_path)
    fund.start_portfolio(100.0, "2026-12-18", path=tmp_path / "p.csv")
    p = good_pitch()
    (tmp_path / "2026-12-18-GOOD.json").write_text(json.dumps(p))
    monkeypatch.setattr(fund, "FUND", tmp_path)
    r = pitch.decide("2026-12-18-GOOD", "change", 0.09, "Love the backlog",
                     today=date(2026, 12, 18), prices={"SPY": 100.0, "GOOD": 31.0})
    assert r["effective"] == "2026-12-21" and r["size_pct"] == pytest.approx(0.03)  # 3% cap
    d = fund.decisions(tmp_path / "d.csv")[-1]
    assert (d["ticker"], d["action"], d["reason"]) == ("GOOD", "add", "Love the backlog")
    assert fund.holdings(fund.read_portfolio()) == {"SPY": pytest.approx(1000)}  # nothing yet
    with pytest.raises(ValueError):                                   # cooling-off not over
        fund.confirm("GOOD", date(2026, 12, 18), {"SPY": 100.0, "GOOD": 31.0})
    out = fund.confirm("GOOD", date(2026, 12, 21), {"SPY": 100.0, "GOOD": 31.0})
    assert out["ok"] and fund.holdings(fund.read_portfolio())["GOOD"] == pytest.approx(
        0.03 * 100_000 / 31)
    assert fund.decisions(tmp_path / "d.csv")[-1]["action"] == "confirm"
    assert fund.read_pending() == []
    assert json.loads((tmp_path / "2026-12-18-GOOD.meeting.json").read_text())["entries"]
    assert pitch.decide("2026-12-18-GOOD", "watch", None, "", today=date(2026, 12, 18)
                        )["text"].startswith("Logged: watch")
    assert pitch.decide("sample-KGS", "approve", None, "x")["sample"] is True


def test_questions_go_to_the_presenter_and_rosa_on_risk(monkeypatch: pytest.MonkeyPatch) -> None:
    from trading_bot.app import chat
    calls: list[list[str]] = []

    def fake(cmd: list[str]) -> chat.Reply:
        calls.append(cmd)
        return chat.Reply("It's half DCF, half comps.", "s1")
    monkeypatch.setattr(pitch, "log", lambda pid, entries: None)
    out = pitch.ask("sample-KGS", "How much could I lose?", fake, lambda *a: "x.mp3")
    assert [x["who"] for x in out] == ["mia", "rosa"] and out[0]["audio"] == "x.mp3"
    assert "--permission-mode" in calls[0] and "dontAsk" in calls[0]          # read-only setup
    assert [x["who"] for x in pitch.ask("sample-KGS", "What's the target based on?", fake,
                                        lambda *a: None)] == ["mia"]


# ---------------------------------------------------------------- safety
def test_no_order_code_reachable_from_fund_or_pitch_room() -> None:
    for f in ("src/trading_bot/company/fund.py", "src/trading_bot/company/screen.py",
              "src/trading_bot/company/deck.py", "src/trading_bot/app/pitch.py",
              "src/trading_bot/app/views_fund.py", "src/trading_bot/app/mic.py",
              "src/trading_bot/app/research_sync.py"):
        src = (ROOT / f).read_text()
        imports = "\n".join(x for x in src.splitlines() if x.strip().startswith(("import ", "from ")))
        for bad in ("paper_runner", "execution.broker", "killswitch", "TradingClient",
                    "submit_order", "close_all", "cancel_order"):
            assert bad not in imports and bad not in src, (f, bad)


def test_no_secrets_in_any_committed_file() -> None:
    env = ROOT / ".env"
    secrets = [x.split("=", 1)[1].strip().strip("\"'") for x in
               (env.read_text().splitlines() if env.exists() else [])
               if "=" in x and not x.startswith("#") and not x.startswith("SEC_USER_AGENT")]
    secrets = [s for s in secrets if len(s) >= 12]
    for repo in (ROOT, ROOT / "research"):
        if not (repo / ".git").exists():
            continue
        files = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True,
                               check=True).stdout.split()
        for f in files:
            p = repo / f
            if not p.is_file() or p.stat().st_size > 5_000_000:
                continue
            text = p.read_bytes().decode("utf-8", "ignore")
            for s in secrets:
                assert s not in text, f"{repo.name}/{f} contains a value from .env"
            assert not re.search(r"sk-ant-[a-z]{2,4}\d{2}-[A-Za-z0-9_-]{20,}", text), f  # a real token
    for p in ("company/private/x", "research/fund/x", ".voice-venv/x", "data/voice_cache/x"):
        assert subprocess.run(["git", "check-ignore", "-q", p], cwd=ROOT,
                              check=False).returncode == 0, p
