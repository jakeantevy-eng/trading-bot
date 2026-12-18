"""Swift & Steady Capital: roles and products, Rosa's risk check, Quinn's ranking, the
scoreboard and portfolio maths, and the daily lesson. No network."""

from datetime import date, datetime
from pathlib import Path

import pytest

from trading_bot.company import lessons as L
from trading_bot.company import roles as R
from trading_bot.company import scoreboard as SB
from trading_bot.company.quinn import build as quinn_build
from trading_bot.company.rosa import Account, Order, review
from trading_bot.strategy.base import NY

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- roles and products
def test_every_role_has_a_slash_command_file_with_the_rules() -> None:
    for r in R.ROLES:
        text = (ROOT / ".claude" / "commands" / f"{r.key}.md").read_text()
        assert "paper money only" in text.lower()
        assert "TEAM VOICE" in text
        assert "plain words" in text.lower()
        assert "company/reports/" in text


def test_products_are_found_newest_first_with_summary(tmp_path: Path) -> None:
    (tmp_path / "swift").mkdir()
    (tmp_path / "hq").mkdir()
    (tmp_path / "swift" / "2026-12-17-rosa.md").write_text("PASS: all good.\n\n# Risk")
    (tmp_path / "swift" / "2026-12-18-quinn.md").write_text("Best was x.\n")
    (tmp_path / "hq" / "2026-12-18-hq-memo.md").write_text("A calm week.\n")
    (tmp_path / "swift" / "notes.txt").write_text("not a product")
    items = R.products(tmp_path)
    assert [p.role for p in items][:2] in (["quinn", "hq-memo"], ["hq-memo", "quinn"])
    assert items[-1].summary == "PASS: all good."
    assert R.newest("rosa", items) == items[-1]
    assert R.newest("theo", items) is None


def test_product_path_and_due_days() -> None:
    assert R.product_path("ava", "2026-12-18", "MSFT").name == "2026-12-18-ava-MSFT.md"
    assert R.product_path("hq-memo", "2026-12-18").parent.name == "hq"
    fri, sat, sun = date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 20)
    assert R.due_today("rosa", fri) and not R.due_today("rosa", sat)
    assert R.due_today("hq-memo", fri) and R.due_today("theo", sat)
    assert R.due_today("mia", date(2027, 1, 2)) and R.due_today("mia", date(2027, 1, 3))
    assert not R.due_today("mia", sat) and not R.due_today("mia", sun)
    assert not R.due_today("ava", fri)
    morning = datetime(2026, 12, 18, 10, 0, tzinfo=NY)
    todo = {r.key: (made, when) for r, made, when in R.todo(morning, [])}
    assert todo == {"quinn": (False, "after 4:05 PM"), "rosa": (False, "after 4:05 PM"),
                    "hq-memo": (False, "after 4:05 PM")}


# ---------------------------------------------------------------- Rosa
DAY = "2026-12-18"
LABELS = ["orb_day", "rsi_day"]
T0 = datetime(2026, 12, 18, 10, 0, tzinfo=NY).timestamp()
LATE = datetime(2026, 12, 18, 16, 30, tzinfo=NY)
GOOD = [{"day": DAY, "strategy": "orb_day", "start_balance": "1000", "day_pnl": "-10"},
        {"day": DAY, "strategy": "rsi_day", "start_balance": "1000", "day_pnl": "5"}]


def o(cid: str, ts: float, filled: float = 1.0, done: float | None = None) -> Order:
    return Order(cid, "SPY", 1, filled, ts, ts + 0.5 if done is None else done)


def test_rosa_passes_a_clean_day() -> None:
    orders = [o("orb_day-1", T0), o("orb_day-2", T0 + 3)]   # two pieces, one after the other
    issues, ok, _ = review(DAY, orders, orders, GOOD, LABELS, Account(100_000, 100_100, {}),
                           {"Shift 1": True, "Shift 2": True}, LATE)
    assert issues == []
    assert any("No duplicate" in x for x in ok) and any("Shift 2 ran" in x for x in ok)


def test_rosa_finds_every_kind_of_problem() -> None:
    ledger = [o("orb_day-1", T0), o("rsi_day-9", T0 + 50)]
    alpaca = [o("orb_day-1", T0, done=T0 + 10),
              o("orb_day-2", T0 + 2),             # sent while orb_day-1 was still open
              o("rsi_day-7", T0 + 20),            # filled at Alpaca, missing from the books
              o("abc-uuid", T0 + 30)]             # an order the bot didn't make, mid-day
    results = [{"day": DAY, "strategy": "orb_day", "start_balance": "1000", "day_pnl": "-60"}]
    issues, _, _ = review(DAY, ledger, alpaca, results, LABELS,
                          Account(90_000, 100_000, {"SPY": 3.0}),
                          {"Shift 1": True, "Shift 2": False}, LATE)
    text = "\n".join(issues)
    for needle in ("Alpaca doesn't have: rsi_day-9", "Possible duplicate", "rsi_day-7",
                   "didn't make", "lost -6.00%", "No saved result for 1", "down -10.00%",
                   "Still holding", "Shift 2 did not run"):
        assert needle in text, needle


def test_rosa_accepts_the_355_close_all() -> None:
    t = datetime(2026, 12, 18, 15, 55, tzinfo=NY).timestamp()
    issues, _, notes = review(DAY, [], [o("3f2a-uuid", t)], GOOD, LABELS, None,
                              {"Shift 1": True, "Shift 2": True}, LATE)
    assert issues == [] and any("close-all" in n for n in notes)


# ---------------------------------------------------------------- Quinn
def team_voice_ok(md: str) -> None:
    """TEAM VOICE: bold headline first, short paragraphs, <= 4 bullets and <= 5 table rows
    before the details, a "Next:" line, then "## All details"."""
    main, _, details = md.partition("## All details")
    lines = main.strip().splitlines()
    assert lines[0].startswith("**") and lines[0].endswith("**") and len(lines[0]) > 20
    assert not lines[0].lstrip("*").lower().startswith(("daily ranking", "risk check"))  # not a label
    assert sum(x.startswith("- ") for x in lines) <= 4
    assert sum(x.startswith("| ") for x in lines) <= 7          # header + rule + 5 rows
    assert any(x.startswith("Next:") for x in lines)
    assert not any(x.startswith("#") for x in lines[1:])         # no headings before details
    for para in [x for x in main.split("\n\n") if x and x[0].isalpha()]:
        assert para.count(". ") <= 3, para                         # 1 to 3 sentences
    assert details.strip()
    assert "you should" not in md.lower() and " buy " not in md.lower()


def test_quinn_ranks_with_spy_and_trades_in_team_voice() -> None:
    rows = [("a", 0.02, 0.03, 20.0), ("b", -0.01, 0.0, -10.0)]
    md, table = quinn_build(DAY, rows, {"a": 4}, 0.005, 0.01)
    team_voice_ok(md)
    assert md.startswith("**a led the pack at +2.00% while b took the worst hit at -1.00%**")
    assert "1 of 2 strategies beat it" in md
    assert "| 1 | a | +2.00% | +20.00 | +3.00% | 4 | yes |" in md      # full table in details
    assert table[2][1:] == ["b", "-0.010000", "-10.00", "0.000000", "0", "no"]
    assert quinn_build(DAY, [], {}, None, None)[0].startswith("**No results")


def test_rosa_report_in_team_voice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from trading_bot.company import rosa
    monkeypatch.setattr(rosa, "product_path", lambda role, day: tmp_path / f"{day}-{role}.md")
    ok = rosa.write(DAY, [], ["The bot's books match Alpaca: 3 checked."], [])
    team_voice_ok(ok.read_text())
    assert ok.read_text().startswith("**PASS")
    bad = rosa.write(DAY, ["Possible duplicate: x", "Shift 2 did not run (or failed) in the cloud."],
                     [], []).read_text()
    team_voice_ok(bad)
    assert bad.startswith("**FAIL: 2 things") and "- No duplicate orders: NO" in bad
    assert "- Both cloud shifts ran: NO" in bad and "### Issues" in bad


# ---------------------------------------------------------------- scoreboard and portfolio
def test_swift_and_spy_series_over_the_same_dates() -> None:
    results = [{"day": "2026-12-14", "strategy": "a", "start_balance": "100", "day_pnl": "1"},
               {"day": "2026-12-14", "strategy": "b", "start_balance": "100", "day_pnl": "1"},
               {"day": "2026-12-15", "strategy": "a", "start_balance": "100", "day_pnl": "-2"}]
    closes = {"SPY": {"2026-12-11": 100.0, "2026-12-14": 102.0, "2026-12-15": 101.0}}
    b = SB.board(results, [], closes, date(2026, 12, 15))
    assert b.label == "Since start (Dec 14)"
    assert b.days == ["2026-12-14", "2026-12-15"]
    assert b.swift == pytest.approx([0.01, 1.01 * 0.98 - 1])
    assert b.spy == pytest.approx([0.02, 0.01])
    assert b.steady is None


def test_steady_desk_counts_only_what_was_held() -> None:
    h = [SB.Holding("X", 10, 50.0, "2026-12-01"), SB.Holding("Y", 1, 100.0, "2026-12-14")]
    closes = {"X": {"2026-12-11": 50.0, "2026-12-14": 55.0, "2026-12-15": 55.0},
              "Y": {"2026-12-14": 100.0, "2026-12-15": 110.0}}
    daily = SB.steady_daily(h, closes, ["2026-12-14", "2026-12-15"])
    assert daily["2026-12-14"] == pytest.approx(0.10)          # only X was held
    assert daily["2026-12-15"] == pytest.approx(10 / 650)      # Y joins at its close


def test_holdings_file_sample_row_and_portfolio_vs_spy(tmp_path: Path) -> None:
    p = tmp_path / "holdings.csv"
    p.write_text("# data: test\nsymbol,shares,cost_per_share,date_bought,note\n"
                 "AAPL,1,250,2026-01-02,SAMPLE row - delete me\nmsft,2,400,2026-06-01,\n")
    hs = SB.read_holdings(p)
    assert [(h.symbol, h.sample) for h in hs] == [("AAPL", True), ("MSFT", False)]
    closes = {"AAPL": {"2026-12-17": 300.0}, "MSFT": {"2026-12-17": 500.0},
              "SPY": {"2026-01-02": 100.0, "2026-06-01": 110.0, "2026-12-17": 121.0}}
    pos = SB.positions(hs, closes)
    assert pos[1].gain == pytest.approx(0.25) and pos[1].spy_gain == pytest.approx(0.10)
    cost, value, gain, spy = SB.portfolio_vs_spy(pos)
    assert (cost, value) == (800, 1000)                          # sample row not counted
    assert gain == pytest.approx(0.25) and spy == pytest.approx(0.10)


# ---------------------------------------------------------------- lesson of the day
FACTS = {"ticker": "TST", "name": "Test Co", "year": "FY2026", "prev_year": "FY2025",
         "first_year": "FY2024", "filed": "2026-11-01", "rev": 1000.0, "rev_prev": 900.0,
         "cogs": 400.0, "gp": 600.0, "op": 300.0, "ni": 200.0, "tax": 50.0, "gm": 0.6,
         "om": 0.3, "nm": 0.2, "gm_first": 0.55, "cash": 100.0, "assets": 2000.0,
         "liab": 1200.0, "equity": 800.0, "cfo": 260.0, "capex": -60.0, "capex_first": -40.0,
         "fcf": 200.0, "sbc": 20.0, "da": 30.0, "buyback": -100.0, "div": -50.0,
         "net_cash": 300.0, "dcf_value": 50.0, "dcf_tv_share": 0.75, "dcf_min": 30.0,
         "dcf_max": 90.0, "cells": {k: f"Tab {k}" for k in (
             "rev", "gp", "op", "ni", "gm", "om", "nm", "cash", "assets", "liab", "equity",
             "bs_check", "cfo", "capex", "fcf", "cf_ni", "sbc", "buyback", "dcf_value",
             "dcf_tv", "dcf_grid", "dcf_inputs")}}


def test_every_lesson_renders_plain_text_without_verdicts() -> None:
    assert len(L.LESSONS) == 16 and {x.week for x in L.LESSONS} == set(range(1, 9))
    for x in L.LESSONS:
        text = L.render(x, FACTS)
        assert text and "?" not in text.replace("What would you have to believe?", "")
        for banned in ("you should", " buy ", " sell ", "price target"):
            assert banned not in text.lower(), (x.id, banned)
    assert L.money(331_839) == "$331.8 billion" and L.money(-500) == "minus $500 million"


def test_one_new_lesson_a_day_and_progress_saved(tmp_path: Path) -> None:
    state = L.load_state(tmp_path / "learning.json")
    first, ex, state = L.pick("2026-12-18", state, [FACTS])
    again, _, state = L.pick("2026-12-18", state, [FACTS])
    nxt, _, state = L.pick("2026-12-19", state, [FACTS])
    assert first.id == again.id == "is-1" and nxt.id == "is-2" and ex == FACTS
    L.save_state(state, tmp_path / "learning.json")
    back = L.load_state(tmp_path / "learning.json")
    assert set(back["seen"]) == {"is-1", "is-2"}
    assert "Build a model first" in L.render(first, None)
