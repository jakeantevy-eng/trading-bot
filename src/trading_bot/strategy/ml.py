"""Item 23: machine-learning prediction (day trade only, long only, fake money).

Each morning, before the first trade, a small model (logistic regression: a weighted score
turned into a probability) is trained ONLY on earlier days' 1-minute bars (the last
`train_bars` of them). It guesses whether the price will be higher `horizon` minutes later.
Buy when the guess is above `enter_p`; sell when it falls below `exit_p`, or at the end of the
day. Training only on the past, and retraining every day, is a strict walk-forward test.
Inputs: the last 1, 5, 15 and 30-minute moves and volume vs its 30-minute average.
"""

from __future__ import annotations

import numpy as np

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong

Arr = np.ndarray
LAGS = (1, 5, 15, 30)


def features(c: Arr, v: Arr) -> Arr:
    """One row per bar from index 30 on (earlier bars lack the inputs)."""
    rows = [c[30:] / c[30 - lag:len(c) - lag] - 1 for lag in LAGS]
    avg = np.convolve(v, np.ones(30) / 30, mode="valid")[:-1]  # previous 30 bars
    rows.append(np.where(avg > 0, v[30:] / np.where(avg > 0, avg, 1.0), 1.0) - 1)
    return np.column_stack(rows)


def fit(x: Arr, y: Arr, steps: int = 300, lr: float = 0.5, l2: float = 1e-3) -> Arr:
    """Logistic regression by plain gradient descent (deterministic)."""
    w = np.zeros(x.shape[1] + 1)
    xb = np.column_stack([np.ones(len(x)), x])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(xb @ w)))
        w -= lr * (xb.T @ (p - y) / len(y) + l2 * np.r_[0.0, w[1:]])
    return w


class MLPredict(DaySwingLong):
    def __init__(self, symbol: str, horizon: int, enter_p: float, exit_p: float,
                 dollars: float, train_bars: int = 2000, min_train: int = 500,
                 min_order: float = 1.0) -> None:
        if not 0 < exit_p < enter_p < 1 or horizon < 1:
            raise ValueError("need 0 < exit_p < enter_p < 1 and horizon >= 1")
        super().__init__(f"23 ML {symbol} next {horizon} min, buy p > {enter_p:g}", symbol,
                         dollars, "day", min_order=min_order)
        self.horizon, self.enter_p, self.exit_p = horizon, enter_p, exit_p
        self.train_bars, self.min_train = train_bars, min_train
        self.day = ""
        self.w: Arr | None = None
        self.mu = self.sd = np.zeros(0)
        self.min_bars = 31

    def _train(self, h: History) -> None:
        """Train on every bar seen before today's first bar (never today's)."""
        k = h.count(self.sym)
        n = min(k - 1, self.train_bars + 30 + self.horizon)
        c = h.series(self.sym, "close", k)[k - 1 - n:k - 1]
        v = h.series(self.sym, "volume", k)[k - 1 - n:k - 1]
        self.w = None
        if len(c) < 31 + self.horizon:
            return
        x = features(c, v)[: -self.horizon]
        y = (c[30 + self.horizon:] > c[30:-self.horizon]).astype(float)
        if len(y) < self.min_train:
            return
        self.mu, self.sd = x.mean(0), x.std(0) + 1e-12
        self.w = fit((x - self.mu) / self.sd, y)

    def prob(self, h: History) -> float | None:
        if self.w is None:
            return None
        c = h.series(self.sym, "close", 31)
        v = h.series(self.sym, "volume", 31)
        x = (features(c, v)[-1] - self.mu) / self.sd
        return float(1 / (1 + np.exp(-(self.w[0] + x @ self.w[1:]))))

    def signal(self, h: History) -> tuple[bool, bool]:
        if h.day != self.day:
            self.day = h.day
            self._train(h)
        p = self.prob(h)
        if p is None:
            return False, False
        return p > self.enter_p, p < self.exit_p
