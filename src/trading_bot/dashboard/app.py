"""Swift & Steady Capital: Jake's home page (Mac, localhost only). Paper money, read-only.

Open: double-click "Trading Dashboard" on the Desktop, or
      uv run --group dashboard streamlit run src/trading_bot/dashboard/app.py
Tabs: HQ, Swift desk (the paper bot), Steady desk (research, holdings, learning), Message the
team, Library. It never places orders, never shows or saves keys and makes no paid AI calls:
it only reads files and read-only price data.
"""

from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from trading_bot.company import lessons as L
from trading_bot.company import roles as R
from trading_bot.company import scoreboard as SB
from trading_bot.dashboard import data as D
from trading_bot.execution.daily_report import table as ranking_table
from trading_bot.strategy.base import NY

BRAND = R.COMPANY / "brand"
HQ_CHAT = "https://claude.ai/code/project/chan_016BVrSQZ4jXmyyk3nyG4MDu"
NAVY, GOLD = "#0f1c3f", "#d4ad55"

st.set_page_config(page_title="Swift & Steady Capital", page_icon=str(BRAND / "logo-mark.png"),
                   layout="wide")
st.markdown("""
<style>
.card {background:#1a2b57;border:1px solid #2c3f73;border-radius:10px;padding:14px 16px;
       margin-bottom:6px;}
.card h4 {margin:0 0 4px 0;color:#ffffff;font-size:1.02rem;}
.small {color:#aab6d3;font-size:0.82rem;}
.up {color:#4CC38A;font-weight:600;} .down {color:#F06A6A;font-weight:600;}
.flat {color:#aab6d3;font-weight:600;}
.brand {font-size:1.9rem;font-weight:800;color:#ffffff;line-height:1.1;margin-top:6px;}
.brand2 {font-size:0.85rem;letter-spacing:0.45em;color:#d4ad55;font-weight:700;}
.big {font-size:2.6rem;font-weight:800;line-height:1.1;}
.pass {color:#4CC38A;} .fail {color:#F06A6A;}
.lesson {background:#1a2b57;border-left:4px solid #d4ad55;border-radius:8px;padding:12px 16px;}
.lesson .t {color:#d4ad55;font-weight:700;font-size:0.8rem;letter-spacing:0.08em;}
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
        base = alt.Chart(price).mark_line(color="#d4ad55").encode(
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
        st.bar_chart(pd.DataFrame(days).set_index("day"), color="#d4ad55", height=180)
    st.markdown("**Its trades (newest first)**")
    if r["fills"]:
        st.dataframe(pd.DataFrame([{
            "time": datetime.fromtimestamp(f.ts_ns / 1e9, NY).strftime("%a %m-%d %H:%M:%S"),
            "stock": f.symbol, "action": "buy" if f.side > 0 else "sell", "shares": f.qty,
            "price": round(f.price, 2)} for f in reversed(r["fills"])]),
            hide_index=True, width="stretch")
    else:
        st.caption("No trades yet.")


# ---------------------------------------------------------------- company helpers
def open_file(path: Path) -> None:
    """Open a local file in its Mac app (Excel/Numbers/LibreOffice for .xlsx)."""
    subprocess.run(["/usr/bin/open", str(path)], check=False)


@st.cache_data(ttl=300, show_spinner="Working out the scoreboard…")
def scores(results_file: str) -> tuple[SB.Board, list[SB.Position], str]:
    return SB.load(results_path=Path(results_file))


@st.dialog("Team product", width="large")
def show_product(path_str: str) -> None:
    path = Path(path_str)
    st.caption(str(path.relative_to(R.ROOT)))
    if path.suffix == ".md":
        st.markdown(path.read_text(errors="replace"))
    elif path.suffix == ".csv":
        lines = [x for x in path.read_text().splitlines() if not x.startswith("#")]
        if lines:
            st.dataframe(pd.read_csv(pd.io.common.StringIO("\n".join(lines))),
                         hide_index=True, width="stretch")
    if st.button("Open in its Mac app", key="open-" + path.name):
        open_file(path)


def product_rows(items: list[R.Product], prefix: str) -> None:
    if not items:
        st.caption("Nothing yet.")
    for p in items:
        role = R.BY_KEY[p.role]
        c = st.columns([1.2, 1.4, 6, 1])
        c[0].markdown(f"**{p.day}**")
        c[1].markdown(f"{role.name} · {R.DESKS[p.desk]}")
        c[2].markdown(p.summary or p.path.name)
        if c[3].button("Open", key=f"{prefix}-{p.path.name}", width="stretch"):
            show_product(str(p.path))


def verdict(p: R.Product | None) -> str:
    if p is None:
        return '<div class="big flat">–</div><div class="small">No risk check yet</div>'
    ok = p.summary.upper().startswith("PASS")
    return (f'<div class="big {"pass" if ok else "fail"}">{"PASS" if ok else "FAIL"}</div>'
            f'<div class="small">Rosa, {p.day}</div>')


def pct_or(x: float | None) -> str:
    return "–" if x is None else f"{x:+.2%}"


# ---------------------------------------------------------------- page
now = datetime.now(NY)
top = st.columns([0.7, 6, 1.3])
top[0].image(str(BRAND / "logo-mark.png"), width=64)
top[1].markdown('<div class="brand">Swift &amp; Steady</div><div class="brand2">CAPITAL</div>',
                unsafe_allow_html=True)
if top[2].button("↻ Refresh now", width="stretch"):
    repo.clear()
    live.clear()
    scores.clear()


def hq_tab(items: list[R.Product]) -> None:
    left, right = st.columns([2.2, 1])
    with left:
        board, _, problem = scores(str(D.cached("results.csv")))
        st.markdown(f"#### Firm scoreboard · {board.label}")
        c = st.columns(3)
        c[0].metric("Swift desk (paper bot)", pct_or(board.swift[-1] if board.swift else None))
        c[1].metric("Steady desk (my holdings)", "no holdings yet" if board.steady is None
                    else pct_or(board.steady[-1]))
        c[2].metric("SPY, same dates", pct_or(board.spy[-1] if board.spy else None))
        if problem:
            st.warning(f"Scoreboard: {problem}")
        if board.days:
            labels = [f"{pd.Timestamp(d):%b} {pd.Timestamp(d).day}" for d in board.days]
            df = pd.DataFrame({"day": labels, "Swift desk": board.swift, "SPY": board.spy})
            if board.steady is not None:
                df["Steady desk"] = board.steady
            long = df.melt("day", var_name="what", value_name="pct").dropna()
            st.altair_chart(alt.Chart(long).mark_line(point=True).encode(
                x=alt.X("day:O", title=None, sort=labels, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("pct:Q", title=None, axis=alt.Axis(format="+%")),
                color=alt.Color("what:N", title=None, scale=alt.Scale(
                    domain=["Swift desk", "Steady desk", "SPY"],
                    range=[GOLD, "#7FB2F0", "#ffffff"]))).properties(height=260),
                width="stretch")
    with right:
        state = L.load_state()
        lesson, example, new = L.pick(now.date().isoformat(), state, L.load_facts())
        if new.get("today") != state.get("today"):
            L.save_state(new)
        st.markdown(
            f'<div class="lesson"><div class="t">LESSON OF THE DAY · WEEK {lesson.week}</div>'
            f"<h4>{lesson.title}</h4><div>{L.render(lesson, example)}</div></div>",
            unsafe_allow_html=True)
        st.markdown("#### Today's to-do")
        todo = R.todo(now, items)
        if not todo:
            st.caption("Nothing due today.")
        for role, made, when in todo:
            mark = "✅ made" if made else ("⏳ due " + when)
            st.markdown(f"- **/{role.key}** ({role.name}): {mark}")
    st.markdown("#### Newest products")
    product_rows([p for p in items if p.path.suffix != ".csv"][:5], "hq")


def swift_tab(items: list[R.Product]) -> None:
    c = st.columns([1, 2, 2])
    rosa, quinn, theo = (R.newest(k, items) for k in ("rosa", "quinn", "theo"))
    with c[0]:
        st.markdown(verdict(rosa), unsafe_allow_html=True)
        if rosa and st.button("Open risk check", key="sw-rosa"):
            show_product(str(rosa.path))
    with c[1]:
        st.markdown("**Quinn's ranking**")
        st.caption(quinn.summary if quinn else "No ranking yet: type /quinn after 4:05 PM.")
        if quinn and st.button("Open ranking", key="sw-quinn"):
            show_product(str(quinn.path))
    with c[2]:
        st.markdown("**Theo's weekly test**")
        st.caption(theo.summary if theo else "Waiting for Part D (practice runs on past data).")
        if theo and st.button("Open test report", key="sw-theo"):
            show_product(str(theo.path))
    bot_views()


def steady_tab(items: list[R.Product]) -> None:
    st.markdown("#### Research models")
    models = sorted((R.ROOT / "research_desk" / "models").glob("*_model.xlsx"))
    if not models:
        st.caption("No models yet: type /ava MSFT in Claude Code.")
    for m in models:
        c = st.columns([1, 2, 2])
        c[0].markdown(f"**{m.name.split('_')[0]}**")
        c[1].markdown(f"built {datetime.fromtimestamp(m.stat().st_mtime):%Y-%m-%d}")
        if c[2].button("Open in Excel", key="xl-" + m.name):
            open_file(m)
    c = st.columns(2)
    for col, key in zip(c, ("ava", "mia"), strict=True):
        with col:
            p = R.newest(key, items)
            st.markdown(f"**{R.BY_KEY[key].name}: newest**")
            st.caption(p.summary if p else "Nothing yet.")
            if p and st.button("Open", key=f"st-{key}"):
                show_product(str(p.path))
    st.markdown("#### My holdings vs SPY")
    _, pos, problem = scores(str(D.cached("results.csv")))
    if problem:
        st.warning(problem)
    cost, value, gain, spy = SB.portfolio_vs_spy(pos)
    if any(not p.sample for p in pos):
        m = st.columns(3)
        m[0].metric("Value now", f"${value:,.2f}", f"cost ${cost:,.2f}", delta_color="off")
        m[1].metric("My holdings", pct_or(gain))
        m[2].metric("Same money in SPY, same dates", pct_or(spy))
    if pos:
        st.dataframe(pd.DataFrame([{
            "stock": p.symbol + (" (SAMPLE: delete this row)" if p.sample else ""),
            "shares": p.shares, "cost $": p.cost,
            "price now $": None if p.price is None else round(p.price, 2),
            "value $": None if p.value is None else round(p.value, 2),
            "since bought": pct_or(p.gain), "SPY same dates": pct_or(p.spy_gain)}
            for p in pos]), hide_index=True, width="stretch")
    st.caption(f"From {SB.HOLDINGS.relative_to(R.ROOT)} (private, never uploaded). Prices: "
               "read-only market data (IEX), last daily close.")
    st.markdown("#### Learning path (8 weeks)")
    state = L.load_state()
    done = set(state.get("weeks_done", []))
    new_done = {i + 1 for i, w in enumerate(L.WEEKS)
                if st.checkbox(w, value=(i + 1) in done, key=f"wk-{i}")}
    if new_done != done:
        state["weeks_done"] = sorted(new_done)
        L.save_state(state)
    st.caption(f"{len(new_done)} of 8 weeks done · {len(state.get('seen', {}))} of "
               f"{len(L.LESSONS)} daily lessons seen · saved in company/private/learning.json")


def team_tab(items: list[R.Product]) -> None:
    b = st.columns([1, 1, 3])
    b[0].link_button("Open HQ chat", HQ_CHAT, width="stretch")
    if b[1].button("Open bot folder in Terminal", width="stretch"):
        subprocess.run(["/usr/bin/open", "-a", "Terminal", str(R.ROOT)], check=False)
    st.caption("To message a role: open the bot folder in Terminal, start Claude Code (type "
               "`claude`), then paste the command from its card.")
    for i in range(0, len(R.ROLES), 3):
        cols = st.columns(3)
        for col, role in zip(cols, R.ROLES[i:i + 3], strict=False):
            with col:
                last = R.newest(role.key, items)
                st.markdown(
                    f'<div class="card"><h4>{role.name} · {role.title}</h4>'
                    f'<div class="small">{R.DESKS[role.desk]}</div>'
                    f"<div>Hands you: {role.makes}</div>"
                    f'<div class="small">{role.often} · last product: '
                    f'{last.day if last else "none yet"}</div></div>', unsafe_allow_html=True)
                st.code(f"/{role.key}" + (" MSFT" if role.key == "ava" else ""), language=None)


def library_tab(items: list[R.Product]) -> None:
    c = st.columns(2)
    desk = c[0].selectbox("Desk", ["All", *R.DESKS.values()], key="lib-desk")
    role = c[1].selectbox("Role", ["All", *[r.name for r in R.ROLES]], key="lib-role")
    keep = [p for p in items
            if (desk == "All" or R.DESKS[p.desk] == desk)
            and (role == "All" or R.BY_KEY[p.role].name == role)]
    st.caption(f"{len(keep)} files in company/reports/, newest first.")
    product_rows(keep, "lib")


@st.fragment(run_every=60 if market_open(now) else None)
def bot_views() -> None:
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


repo()   # download the bot's newest results first: the scoreboard reads them too
products = R.products()
t_hq, t_swift, t_steady, t_team, t_lib = st.tabs(
    ["HQ", "Swift desk", "Steady desk", "Message the team", "Library"])
with t_hq:
    hq_tab(products)
with t_swift:
    swift_tab(products)
with t_steady:
    steady_tab(products)
with t_team:
    team_tab(products)
with t_lib:
    library_tab(products)
