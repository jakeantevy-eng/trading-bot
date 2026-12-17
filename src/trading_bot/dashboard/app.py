"""Jake's trading dashboard (Mac, localhost only). Paper account, fake money, read-only.

Open: double-click "Trading Dashboard" on the Desktop, or
      uv run --group dashboard streamlit run src/trading_bot/dashboard/app.py
It never places orders and never shows or saves the Alpaca keys.
"""

from __future__ import annotations

import subprocess
from datetime import datetime
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from trading_bot.dashboard import data as D
from trading_bot.execution.daily_report import table as ranking_table
from trading_bot.strategy.base import NY

st.set_page_config(page_title="Trading Bot · Paper", page_icon="📈", layout="wide")
st.markdown("""
<style>
.card {background:#13294B;border:1px solid #23406E;border-radius:10px;padding:14px 16px;
       margin-bottom:6px;}
.card h4 {margin:0 0 4px 0;color:#E8EEF7;font-size:1.02rem;}
.small {color:#9FB3D1;font-size:0.82rem;}
.up {color:#4CC38A;font-weight:600;} .down {color:#F06A6A;font-weight:600;}
.flat {color:#9FB3D1;font-weight:600;}
</style>""", unsafe_allow_html=True)


def pct(x: float | None) -> str:
    if x is None or pd.isna(x):
        return '<span class="flat">–</span>'
    cls = "up" if x > 0 else "down" if x < 0 else "flat"
    return f'<span class="{cls}">{x:+.2%}</span>'


def market_open(now: datetime) -> bool:
    return now.weekday() < 5 and (9, 30) <= (now.hour, now.minute) < (16, 0)


@st.cache_data(ttl=300, show_spinner="Getting the bot's results from GitHub…")
def repo() -> dict[str, Any]:
    when, problems = D.pull_repo()
    return {"when": when, "problems": problems, "results": D.load_results(),
            "state": D.load_state(), "cfg": D.load_config(), "ledger": D.ledger_fills()}


@st.cache_data(ttl=55, show_spinner="Reading the paper account…")
def live() -> tuple[D.Live, str]:
    return D.fetch_live(), datetime.now(NY).strftime("%H:%M:%S")


@st.cache_data(ttl=3600)
def spy_closes() -> dict[str, float]:
    try:
        return D.spy_daily_closes()
    except Exception:  # noqa: BLE001
        return {}


def copy(text: str) -> None:
    """Put the text on the Mac's clipboard (this app runs on the Mac itself)."""
    subprocess.run(["/usr/bin/pbcopy"], input=text, text=True, check=False)


# ---------------------------------------------------------------- numbers per strategy
def strategy_rows(rp: dict[str, Any], lv: D.Live) -> list[dict[str, Any]]:
    today = datetime.now(NY).date().isoformat()
    cfg, state, results = rp["cfg"], rp["state"], rp["results"]
    marks = {s: p for s, (_, p) in lv.positions.items()}
    if lv.spy_now == lv.spy_now:
        marks["SPY"] = lv.spy_now
    for f in lv.fills:  # anything else: its last fill price
        marks.setdefault(f.symbol, f.price)
    past = [f for f in rp["ledger"]
            if datetime.fromtimestamp(f.ts_ns / 1e9, NY).date().isoformat() < today]
    trips = D.round_trips(past + lv.fills, marks)
    pnl_today = D.today_pnl(lv.fills, marks)
    labels = {x["label"] for x in cfg["paper"]["strategies"]}
    for f in lv.fills:  # the 3:55 safety net's own orders don't carry a strategy's name
        if f.strategy not in labels and f.strategy != "fix":
            f.strategy = "3:55 close-all"
    held = {lb: {sym: q for sym, q in h.items() if sym in lv.positions}  # account really holds
            for lb, h in D.holdings(lv.fills).items()}
    sl = D.slices(state, cfg)
    for x in results:  # a day already saved by the bot: use the balance it really had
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
        out.append({"label": lb, "cfg": s, "today": t_pct, "today_usd": pnl_today.get(lb, 0.0),
                    "week": week, "win": win, "trades": len(mine), "status": status,
                    "rules": rules, "slice": sl[lb],
                    "fills": [f for f in past + lv.fills if f.strategy == lb],
                    "question": D.ask_claude(lb, rules, t_pct, week, win, len(mine), status)})
    return out


# ---------------------------------------------------------------- strategy details
@st.dialog("Strategy details", width="large")
def details(r: dict[str, Any], lv: D.Live, results: list[dict[str, str]]) -> None:
    st.subheader(r["label"])
    st.markdown(f"**Its rules, in plain words:** {r['rules']}")
    st.markdown(f"Pretend balance at the start of today: **${r['slice']:,.0f}** · "
                f"Status: **{r['status']}**")
    today = datetime.now(NY).date()
    todays = [f for f in r["fills"] if datetime.fromtimestamp(f.ts_ns / 1e9, NY).date() == today]
    if lv.spy_bars and r["cfg"]["kind"] != "news":
        price = pd.DataFrame(lv.spy_bars, columns=["time", "SPY"])
        base = alt.Chart(price).mark_line(color="#4A90E2").encode(
            x=alt.X("time:T", title="Today (New York time)"),
            y=alt.Y("SPY:Q", scale=alt.Scale(zero=False), title="SPY price"))
        layers = [base]
        spy_fills = [f for f in todays if f.symbol == "SPY"]
        if spy_fills:
            pts = pd.DataFrame([{"time": datetime.fromtimestamp(f.ts_ns / 1e9, NY),
                                 "SPY": f.price, "what": "buy" if f.side > 0 else "sell"}
                                for f in spy_fills])
            layers.append(alt.Chart(pts).mark_point(filled=True, size=90).encode(
                x="time:T", y="SPY:Q",
                color=alt.Color("what:N", scale=alt.Scale(domain=["buy", "sell"],
                                                          range=["#4CC38A", "#F06A6A"]))))
        st.markdown("**Today: SPY's price, with this strategy's buys and sells**")
        st.altair_chart(alt.layer(*layers).properties(height=280), width="stretch")
    days = [{"day": x["day"], "%": float(x["day_pnl"]) / float(x["start_balance"])}
            for x in results if x["strategy"] == r["label"] and float(x["start_balance"])]
    if days:
        st.markdown("**Each day's result (% of its pretend balance)**")
        st.bar_chart(pd.DataFrame(days).set_index("day"), color="#4A90E2", height=180)
    st.markdown("**Its trades (newest first)**")
    if r["fills"]:
        st.dataframe(pd.DataFrame([{
            "time": datetime.fromtimestamp(f.ts_ns / 1e9, NY).strftime("%a %m-%d %H:%M:%S"),
            "stock": f.symbol, "action": "buy" if f.side > 0 else "sell", "shares": f.qty,
            "price": round(f.price, 2)} for f in reversed(r["fills"])]),
            hide_index=True, width="stretch")
    else:
        st.caption("No trades yet.")


# ---------------------------------------------------------------- page
now = datetime.now(NY)
top = st.columns([5, 1])
top[0].markdown("## 📈 Trading bot · paper account (fake money)")
if top[1].button("↻ Refresh now", width="stretch"):
    repo.clear()
    live.clear()


@st.fragment(run_every=60 if market_open(now) else None)
def page() -> None:
    rp = repo()
    lv, lv_when = live()
    st.caption(f"Bot results from GitHub at {rp['when']} · paper account read at {lv_when} · "
               + ("updates every minute while the market is open" if market_open(datetime.now(NY))
                  else "market closed: press Refresh now for new numbers"))
    if lv.problem:
        st.error(f"Couldn't read the paper account: {lv.problem}")
    if rp["problems"]:
        st.warning("Couldn't download some results from GitHub (showing the last copy): "
                   + "; ".join(rp["problems"]))
    rows = strategy_rows(rp, lv)
    t_today, t_strat, t_rank, t_practice = st.tabs(["Today", "Strategies", "Ranking",
                                                     "Practice"])

    with t_today:
        c = st.columns(4)
        day_usd = lv.equity - lv.last_equity
        c[0].metric("Balance (fake money)", f"${lv.equity:,.2f}")
        c[1].metric("Today $", f"{day_usd:+,.2f}")
        c[2].metric("Today %", f"{day_usd / lv.last_equity:+.2%}" if lv.last_equity else "–")
        c[3].metric("SPY today", f"{lv.spy_now / lv.spy_prev - 1:+.2%}" if lv.spy_prev else "–")
        st.markdown("#### What the account holds right now")
        if lv.positions:
            who = D.holdings(lv.fills)
            st.dataframe(pd.DataFrame([{
                "stock": s, "shares": q, "price": p, "value $": round(q * p, 2),
                "which strategies": ", ".join(f"{lb} ({h[s]:+g})" for lb, h in who.items()
                                              if s in h)}
                for s, (q, p) in lv.positions.items()]), hide_index=True,
                width="stretch")
        else:
            st.caption("Nothing: every strategy is out (always the case after 3:55 PM).")
        st.markdown(f"#### Today's trades ({len(lv.fills)})")
        if lv.fills:
            st.dataframe(pd.DataFrame([{
                "time": datetime.fromtimestamp(f.ts_ns / 1e9, NY).strftime("%H:%M:%S"),
                "strategy": f.strategy, "stock": f.symbol,
                "action": "buy" if f.side > 0 else "sell", "shares": f.qty,
                "price": round(f.price, 2)} for f in reversed(lv.fills)]),
                hide_index=True, width="stretch", height=360)
        else:
            st.caption("No trades yet today.")

    with t_strat:
        order = st.radio("Sort by", ["Today %", "Week %", "Name"], horizontal=True)
        key = {"Today %": lambda r: -(r["today"] or 0), "Week %": lambda r: -r["week"],
               "Name": lambda r: r["label"]}[order]
        rows_sorted = sorted(rows, key=key)
        for i in range(0, len(rows_sorted), 3):
            cols = st.columns(3)
            for col, r in zip(cols, rows_sorted[i:i + 3], strict=False):
                with col:
                    st.markdown(
                        f'<div class="card"><h4>{r["label"]}</h4>'
                        f'<div class="small">{r["status"]}</div>'
                        f'<div>Today {pct(r["today"])} · Week {pct(r["week"])}</div>'
                        f'<div class="small">Win rate {r["win"]} · {r["trades"]} trades</div>'
                        f"</div>", unsafe_allow_html=True)
                    b = st.columns(2)
                    if b[0].button("Details", key="d-" + r["label"], width="stretch"):
                        details(r, lv, rp["results"])
                    if b[1].button("Ask Claude", key="a-" + r["label"],
                                   width="stretch"):
                        copy(r["question"])
                        st.toast(f"Copied a question about {r['label']}: paste it into "
                                 "Claude Code (⌘V).")

    with t_rank:
        days = sorted({x["day"] for x in rp["results"]}, reverse=True)
        if not days:
            st.caption("No daily results yet.")
        else:
            day = st.selectbox("Day", days)
            closes = spy_closes()
            spy_d, spy_w = D.spy_moves(closes, day)
            st.markdown(ranking_table(D.cached("results.csv"), day, spy_d, spy_w))
            st.caption("Saved by the bot at 4:05 PM each trading day. % = that day's profit "
                       "divided by the strategy's pretend balance.")

    with t_practice:
        st.info("Practice results on past data will show here once Part D (nightly practice "
                "runs) is set up.")


page()
