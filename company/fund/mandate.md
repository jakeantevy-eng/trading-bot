data: the fund mandate in plain words (the numbers the app checks live in mandate.yaml).

# Swift & Steady Capital: the fund mandate

**Goal.** Beat the S&P 500 (SPY, with dividends) over 2+ years with a solid long-term portfolio, and understand every company we own. We judge results over years, not weeks.

**Starting point.** A paper model portfolio of $100,000, 100% in SPY. It starts equal to the benchmark, so every change Jake makes shows whether it helped or hurt.

**Core and satellites.** SPY stays the core, at least 40% of the portfolio. Individual stocks are the satellites: 8 to 20 of them over time, each with a researched memo.

**Limits.**
- No single stock above 8% of the portfolio.
- No sector above 25% (counting the stocks we pick; what SPY already holds is shown but not counted).
- Cash between 0% and 10%.
- No leverage, no options, no shorting.

**Niche stocks (updated 2026-12-18).** Pitches are mostly about under-the-radar US-listed small and mid caps, about $300M to $10B in market value, not household names: the big ones are already owned through the SPY core. Basic quality screen: price over $5, no OTC or pink sheets, over $5M traded a day, and real revenue. A company that loses money must show how it gets to positive cash flow. Pre-revenue biotech and SPACs are skipped. Fewer than 8 analysts covering it is a plus, along with a clear reason the market might be missing something.

**Size limits for niche stocks.** At most 3% per small cap (under $2B), 5% per mid cap ($2B to $10B), and 35% for all small and mid caps together. These replace the 8% limit for them.

**Every pitch has a "Why this is riskier" slide** in plain words: small caps can fall 50% or more, can be hard to sell quickly, and get less attention. It shows what the bear case would cost in dollars at the suggested size.

**Evidence, not vibes.** Every claim cites its source (10-K or 10-Q with form, year and item or page; the SEC EDGAR data tag; the earnings call date and quote; or a named industry source with a link). No source, no claim. Every upside number shows how it was built: assumptions, where each comes from, bull/base/bear math, and "what would have to be true".

**Before anything is added.** It needs an Excel model and a one-page memo, and it is never added the same day the memo is written (a cooling-off day). When a stock is added, the money comes out of the SPY core.

**Reviews.** Every holding gets a review at least once a quarter. If its thesis breaks, it gets a review memo and Jake decides whether to keep or remove it.

**Records, not trades.** Changes are written down, never traded: the model portfolio (ticker, shares, cost, date) and a decisions log (date, ticker, add / trim / remove / watch / pass, Jake's one-line reason) live in the private research repo. Prices come from the read-only market data keys. Jake's real holdings stay separate in company/private/holdings.csv.

**Pitches.** An analyst may give a view on a stock as a rating against SPY (Outperform, Market perform or Underperform over 2 years) with a value range and a 12-month target, always labeled "Analyst view, for learning, not advice". Jake makes every decision. Nothing ever trades automatically. Paper money only.
