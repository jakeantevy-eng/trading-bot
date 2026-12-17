"""Talking to the broker. Alpaca PAPER only (fake money), plus a pretend broker for dry runs.

The live runner asks for prices over plain web requests (not a live stream) because Alpaca's
free plan allows one live data stream at a time and the recorder uses it.
"""

from __future__ import annotations

import bisect
import math
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any, Protocol

from trading_bot.backtest.simulator import Costs

TIMEOUT_S = 10  # never let one web request freeze the bot
OPTION = re.compile(r"^([A-Z]+)(\d{6})([CP])(\d{8})$")  # e.g. SPY261218C00680000


def is_option(symbol: str) -> bool:
    return OPTION.match(symbol) is not None


def multiplier(symbol: str) -> int:
    """Shares per unit: an option contract is for 100 shares; a stock share is 1."""
    return 100 if is_option(symbol) else 1


@dataclass
class Bar:
    start_ns: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class Quote:
    bid: float
    ask: float
    ts_ns: int

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2


@dataclass
class OrderState:
    order_id: str
    client_id: str
    symbol: str
    side: int  # +1 buy, -1 sell
    status: str  # new / partially_filled / filled / canceled / rejected / expired
    filled_qty: float = 0.0
    avg_price: float = 0.0

    @property
    def done(self) -> bool:
        return self.status in ("filled", "canceled", "rejected", "expired", "done_for_day")


class Broker(Protocol):
    def check_paper(self) -> str: ...
    def positions(self) -> dict[str, float]: ...
    def cancel_all(self) -> None: ...
    def close_all(self) -> None: ...
    def submit(self, client_id: str, symbol: str, side: int, *, notional: float | None = None,
               qty: float | None = None) -> OrderState: ...
    def order(self, o: OrderState) -> OrderState: ...
    def find(self, client_id: str) -> OrderState | None: ...
    def quote(self, symbol: str) -> Quote: ...
    def bars(self, symbol: str, start_ns: int, end_ns: int) -> list[Bar]: ...
    def bars_many(self, symbols: list[str], start_ns: int, end_ns: int) -> dict[str, list[Bar]]: ...
    def news(self, symbols: list[str], start_ns: int, end_ns: int) -> list[tuple[int, tuple[str, ...]]]: ...
    def shortable(self, symbol: str) -> bool: ...
    def option_contract(self, underlying: str, right: str, day: str,
                        max_premium: float) -> tuple[str, float] | None: ...
    def session(self, day: str) -> tuple[str, str] | None: ...
    def equity(self) -> float: ...


def _ns(t: datetime) -> int:
    return int(t.timestamp() * 1_000_000_000)


class AlpacaPaperBroker:
    """Alpaca paper account. There is deliberately no way to point this at a live account."""

    def __init__(self, root: Path) -> None:
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.trading.client import TradingClient
        from dotenv import load_dotenv

        load_dotenv(root / ".env")
        key, secret = os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]
        from alpaca.data.historical import OptionHistoricalDataClient
        from alpaca.data.historical.news import NewsClient

        self.trading = TradingClient(key, secret, paper=True)
        self.data = StockHistoricalDataClient(key, secret)
        self.opt = OptionHistoricalDataClient(key, secret)
        self.newsc = NewsClient(key, secret)
        self._shortable: dict[str, bool] = {}
        for c in (self.trading, self.data, self.opt, self.newsc):  # timeout on every request
            sess: Any = c._session
            sess.request = partial(sess.request, timeout=TIMEOUT_S)

    def check_paper(self) -> str:
        base: Any = self.trading._base_url
        url = str(getattr(base, "value", base))  # an enum in alpaca-py; we want the address
        if "paper-api" not in url:
            raise RuntimeError(f"Refusing to run: not the paper account ({url})")
        a: Any = self.trading.get_account()
        return f"paper account {a.status}, cash ${float(a.cash):,.2f}"

    def session(self, day: str) -> tuple[str, str] | None:
        """Stock market open and close (\"HH:MM\" New York) on `day`, or None if closed."""
        from datetime import date

        from alpaca.trading.requests import GetCalendarRequest

        d = date.fromisoformat(day)
        cal: Any = self.trading.get_calendar(GetCalendarRequest(start=d, end=d))
        if not cal:
            return None
        return cal[0].open.strftime("%H:%M"), cal[0].close.strftime("%H:%M")

    def equity(self) -> float:
        """The paper account's balance (fake money)."""
        a: Any = self.trading.get_account()
        return float(a.equity)

    def positions(self) -> dict[str, float]:
        ps: Any = self.trading.get_all_positions()
        return {p.symbol: float(p.qty) for p in ps}

    def cancel_all(self) -> None:
        self.trading.cancel_orders()

    def close_all(self) -> None:
        self.trading.close_all_positions(cancel_orders=True)

    def submit(self, client_id: str, symbol: str, side: int, *, notional: float | None = None,
               qty: float | None = None) -> OrderState:
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest

        req = MarketOrderRequest(
            symbol=symbol, side=OrderSide.BUY if side > 0 else OrderSide.SELL,
            time_in_force=TimeInForce.DAY, client_order_id=client_id,
            notional=round(notional, 2) if notional is not None else None,
            qty=round(qty, 9) if qty is not None else None,
        )
        o: Any = self.trading.submit_order(req)
        return self._state(o, side)

    def order(self, o: OrderState) -> OrderState:
        return self._state(self.trading.get_order_by_id(o.order_id), o.side)

    def find(self, client_id: str) -> OrderState | None:
        """The order with our own id, or None if Alpaca never got it (used before a retry)."""
        from alpaca.common.exceptions import APIError

        try:
            o: Any = self.trading.get_order_by_client_id(client_id)
        except APIError as e:
            if getattr(e, "status_code", None) == 404 or "not found" in str(e).lower():
                return None
            raise
        side = 1 if getattr(o.side, "value", str(o.side)) == "buy" else -1
        return self._state(o, side)

    @staticmethod
    def _state(o: Any, side: int) -> OrderState:
        status = getattr(o.status, "value", str(o.status))
        return OrderState(str(o.id), str(o.client_order_id), str(o.symbol), side, status,
                          float(o.filled_qty or 0), float(o.filled_avg_price or 0))

    def quote(self, symbol: str) -> Quote:
        from alpaca.data.enums import DataFeed, OptionsFeed
        from alpaca.data.requests import OptionLatestQuoteRequest, StockLatestQuoteRequest

        if is_option(symbol):
            oq: Any = self.opt.get_option_latest_quote(OptionLatestQuoteRequest(
                symbol_or_symbols=symbol, feed=OptionsFeed.INDICATIVE))[symbol]
            return Quote(float(oq.bid_price), float(oq.ask_price), _ns(oq.timestamp))
        q: Any = self.data.get_stock_latest_quote(
            StockLatestQuoteRequest(symbol_or_symbols=symbol, feed=DataFeed.IEX))[symbol]
        return Quote(float(q.bid_price), float(q.ask_price), _ns(q.timestamp))

    def bars(self, symbol: str, start_ns: int, end_ns: int) -> list[Bar]:
        from alpaca.data.enums import DataFeed
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame

        req = StockBarsRequest(
            symbol_or_symbols=symbol, timeframe=TimeFrame.Minute, feed=DataFeed.IEX,
            start=datetime.fromtimestamp(start_ns / 1e9, tz=UTC),
            end=datetime.fromtimestamp(end_ns / 1e9, tz=UTC))
        bs: Any = self.data.get_stock_bars(req)
        return [Bar(_ns(b.timestamp), float(b.open), float(b.high), float(b.low),
                    float(b.close), float(b.volume)) for b in bs.data.get(symbol, [])]

    def bars_many(self, symbols: list[str], start_ns: int, end_ns: int) -> dict[str, list[Bar]]:
        """1-minute bars for several stocks in one request."""
        from alpaca.data.enums import DataFeed
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame

        req = StockBarsRequest(
            symbol_or_symbols=symbols, timeframe=TimeFrame.Minute, feed=DataFeed.IEX,
            start=datetime.fromtimestamp(start_ns / 1e9, tz=UTC),
            end=datetime.fromtimestamp(end_ns / 1e9, tz=UTC))
        bs: Any = self.data.get_stock_bars(req)
        return {s: [Bar(_ns(b.timestamp), float(b.open), float(b.high), float(b.low),
                        float(b.close), float(b.volume)) for b in bs.data.get(s, [])]
                for s in symbols}

    def news(self, symbols: list[str], start_ns: int, end_ns: int) -> list[tuple[int, tuple[str, ...]]]:
        """News stories about these stocks: (published, stocks), oldest first."""
        from alpaca.data.requests import NewsRequest

        req = NewsRequest(symbols=",".join(symbols), limit=50, sort="asc",
                          start=datetime.fromtimestamp(start_ns / 1e9, tz=UTC),
                          end=datetime.fromtimestamp(end_ns / 1e9, tz=UTC))
        got: Any = self.newsc.get_news(req)
        items = got.data.get("news", []) if hasattr(got, "data") else []
        return sorted((_ns(n.created_at), tuple(n.symbols)) for n in items)

    def shortable(self, symbol: str) -> bool:
        """Can this stock be sold short on Alpaca today (easy to borrow)? Asked once a run."""
        if symbol not in self._shortable:
            a: Any = self.trading.get_asset(symbol)
            self._shortable[symbol] = bool(a.shortable and a.easy_to_borrow)
        return self._shortable[symbol]

    def option_contract(self, underlying: str, right: str, day: str,
                        max_premium: float) -> tuple[str, float] | None:
        """Today's (0DTE) call or put closest to the price that one contract of costs at most
        `max_premium` dollars (ask x 100), with a real bid. (symbol, ask) or None."""
        from datetime import date

        from alpaca.data.enums import OptionsFeed
        from alpaca.data.requests import OptionChainRequest
        from alpaca.trading.enums import ContractType

        req = OptionChainRequest(underlying_symbol=underlying, feed=OptionsFeed.INDICATIVE,
                                 type=ContractType.CALL if right == "call" else ContractType.PUT,
                                 expiration_date=date.fromisoformat(day))
        chain: Any = self.opt.get_option_chain(req)
        best: tuple[str, float] | None = None
        for sym, snap in chain.items():
            q = snap.latest_quote
            if q is None or not q.bid_price or not q.ask_price:
                continue
            ask, bid = float(q.ask_price), float(q.bid_price)
            if ask * 100 <= max_premium and bid >= 0.5 * ask and (best is None or ask > best[1]):
                best = (sym, ask)
        return best


@dataclass
class FakeBroker:
    """Pretend broker for dry runs and tests: replays saved 1-minute bars on a fake clock and
    fills market orders at once at the current minute's open, paying the simulator's costs."""

    all_bars: dict[str, list[Bar]]
    costs: Costs
    now_ns: int = 0
    qty: dict[str, float] = field(default_factory=dict)
    submitted: list[OrderState] = field(default_factory=list)
    quote_age_ns: int = 100_000_000
    reject_next: bool = False
    fail_requests: bool = False
    paper: bool = True
    closed_all_at: list[int] = field(default_factory=list)
    hours: tuple[str, str] | None = ("09:30", "16:00")  # what session() reports
    balance: float = 100_000.0  # what equity() reports
    lose_reply: int = 0  # the next N submits reach the broker, but the answer is lost (timeout)
    news_items: list[tuple[int, tuple[str, ...]]] = field(default_factory=list)
    no_short: set[str] = field(default_factory=set)

    def _check(self) -> None:
        if self.fail_requests:
            raise ConnectionError("pretend network failure")

    def check_paper(self) -> str:
        if not self.paper:
            raise RuntimeError("Refusing to run: not the paper account")
        return "pretend paper account"

    def session(self, day: str) -> tuple[str, str] | None:
        return self.hours

    def equity(self) -> float:
        return self.balance

    def positions(self) -> dict[str, float]:
        self._check()
        return {s: q for s, q in self.qty.items() if abs(q) > 1e-12}

    def cancel_all(self) -> None:
        self._check()

    def close_all(self) -> None:
        self._check()
        self.closed_all_at.append(self.now_ns)
        self.qty.clear()

    def _price(self, symbol: str) -> float:
        """Open of the minute in progress; between minutes, the last close. An option: its
        value at expiry if the stock stayed at this price, plus $0.50."""
        if m := OPTION.match(symbol):
            under, strike = self._price(m.group(1)), int(m.group(4)) / 1000
            inner = under - strike if m.group(3) == "C" else strike - under
            return max(inner, 0.0) + 0.5
        bars = self.all_bars[symbol]
        i = bisect.bisect_right([b.start_ns for b in bars], self.now_ns) - 1
        if i < 0:
            return bars[0].open
        b = bars[i]
        return b.open if self.now_ns < b.start_ns + 60_000_000_000 else b.close

    def submit(self, client_id: str, symbol: str, side: int, *, notional: float | None = None,
               qty: float | None = None) -> OrderState:
        self._check()
        if any(x.client_id == client_id for x in self.submitted):
            raise ValueError(f"client_order_id must be unique: {client_id}")  # as Alpaca does
        oid = f"fake-{len(self.submitted)}"
        if self.reject_next:
            self.reject_next = False
            o = OrderState(oid, client_id, symbol, side, "rejected")
        else:
            px = self.costs.fill_price(symbol, side, self._price(symbol))
            q = qty if qty is not None else (notional or 0.0) / px
            have = self.qty.get(symbol, 0.0)
            new = have + side * q
            if have * new < -1e-12 or (new < -1e-12 and (abs(q - round(q)) > 1e-9
                                                          or symbol in self.no_short)):
                o = OrderState(oid, client_id, symbol, side, "rejected")  # as Alpaca does
            else:
                self.qty[symbol] = new
                o = OrderState(oid, client_id, symbol, side, "filled", q, px)
        self.submitted.append(o)
        if self.lose_reply:
            self.lose_reply -= 1
            raise TimeoutError("pretend read timeout")
        return o

    def order(self, o: OrderState) -> OrderState:
        self._check()
        return o

    def find(self, client_id: str) -> OrderState | None:
        self._check()
        return next((o for o in self.submitted if o.client_id == client_id), None)

    def quote(self, symbol: str) -> Quote:
        self._check()
        p = self._price(symbol)
        return Quote(p - 0.01, p + 0.01, self.now_ns - self.quote_age_ns)

    def bars(self, symbol: str, start_ns: int, end_ns: int) -> list[Bar]:
        self._check()
        return [b for b in self.all_bars.get(symbol, [])
                if start_ns <= b.start_ns and b.start_ns + 60_000_000_000 <= min(end_ns, self.now_ns)]

    def bars_many(self, symbols: list[str], start_ns: int, end_ns: int) -> dict[str, list[Bar]]:
        return {s: self.bars(s, start_ns, end_ns) for s in symbols}

    def news(self, symbols: list[str], start_ns: int, end_ns: int) -> list[tuple[int, tuple[str, ...]]]:
        self._check()
        return [n for n in self.news_items if start_ns <= n[0] <= min(end_ns, self.now_ns)
                and set(n[1]) & set(symbols)]

    def shortable(self, symbol: str) -> bool:
        return symbol not in self.no_short

    def option_contract(self, underlying: str, right: str, day: str,
                        max_premium: float) -> tuple[str, float] | None:
        """Pretend chain: whole-dollar strikes; the priciest contract within the budget."""
        under = self._price(underlying)
        yymmdd = day[2:4] + day[5:7] + day[8:10]
        best: tuple[str, float] | None = None
        step = max(0.001, round(under / 100, 3))  # about 1% apart, like $1 strikes on SPY
        for i in range(-20, 21):
            k = round((math.floor(under / step) + i) * step, 3)
            if k <= 0:
                continue
            sym = f"{underlying}{yymmdd}{'C' if right == 'call' else 'P'}{round(k * 1000):08d}"
            ask = self._price(sym) + 0.01
            if ask * 100 <= max_premium and (best is None or ask > best[1]):
                best = (sym, ask)
        return best
