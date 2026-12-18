"""Research desk: build a learning model (Excel) for one company from free SEC EDGAR data.

Usage:  uv run python research_desk/build_model.py AAPL [--peers MSFT,GOOGL,META,AMZN,ORCL]
Output: research_desk/models/AAPL_model.xlsx  (with --peers: also a Comps tab)

Reads only free SEC data (company list + "company facts"), at most 10 requests a second,
cached in data/sec_cache/. Never invents a number: anything the SEC data lacks is left blank
and listed on the Start Here tab. A learning file, never a recommendation. Places no trades.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "sec_cache"
MODELS = Path(__file__).resolve().parent / "models"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
MIN_GAP = 0.11  # seconds between SEC requests: stays under 10 a second

# ---------------------------------------------------------------- download (cached)

_last = 0.0


def user_agent() -> str:
    ua = os.environ.get("SEC_USER_AGENT", "")
    env = ROOT / ".env"
    if not ua and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("SEC_USER_AGENT="):
                ua = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not ua:
        sys.exit("SEC_USER_AGENT is missing from .env (the SEC needs a name and email).")
    return ua


def fetch(url: str, path: Path, max_age_s: float) -> Any:
    """Return JSON from the cache if fresh enough, else download it (politely)."""
    global _last
    if path.exists() and time.time() - path.stat().st_mtime < max_age_s:
        return json.loads(path.read_text())
    wait = MIN_GAP - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    _last = time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return json.loads(body)


def cik_for(ticker: str) -> tuple[int, str]:
    table = fetch(TICKERS_URL, CACHE / "company_tickers.json", 7 * 86400)
    for row in table.values():
        if row["ticker"].upper() == ticker.upper():
            return int(row["cik_str"]), str(row["title"])
    sys.exit(f"{ticker}: not in the SEC's ticker list.")


def company_facts(cik: int) -> dict[str, Any]:
    data: dict[str, Any] = fetch(FACTS_URL.format(cik=cik), CACHE / f"CIK{cik:010d}.json", 86400)
    return data


# ---------------------------------------------------------------- pick the numbers

# Each item: kind ('dur' = over a year, 'inst' = on one day), scale, and fallback choices.
# A choice is a tuple of tags added together; all must exist, except mode "any".
SRC: dict[str, tuple[str, float, list[tuple[str, ...]], str]] = {
    "rev": ("dur", 1e6, [("Revenues",), ("RevenueFromContractWithCustomerExcludingAssessedTax",),
                         ("SalesRevenueNet",),
                         ("RevenueFromContractWithCustomerIncludingAssessedTax",)], "all"),
    "cogs": ("dur", 1e6, [("CostOfRevenue",), ("CostOfGoodsAndServicesSold",),
                          ("CostOfGoodsSold",), ("CostOfServices",)], "all"),
    "rd": ("dur", 1e6, [("ResearchAndDevelopmentExpense",),
                        ("ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",)], "all"),
    "sga": ("dur", 1e6, [("SellingGeneralAndAdministrativeExpense",),
                         ("SellingAndMarketingExpense", "GeneralAndAdministrativeExpense")], "all"),
    "opinc": ("dur", 1e6, [("OperatingIncomeLoss",)], "all"),
    "pretax": ("dur", 1e6, [
        ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",),
        ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",),
    ], "all"),
    "nonop_tag": ("dur", 1e6, [("NonoperatingIncomeExpense",),
                               ("OtherNonoperatingIncomeExpense",)], "all"),
    "tax": ("dur", 1e6, [("IncomeTaxExpenseBenefit",)], "all"),
    "ni10k": ("dur", 1e6, [("NetIncomeLoss",), ("ProfitLoss",)], "all"),
    "sh": ("dur", 1e6, [("WeightedAverageNumberOfDilutedSharesOutstanding",)], "all"),
    "eps10k": ("dur", 1.0, [("EarningsPerShareDiluted",)], "all"),
    "cash": ("inst", 1e6, [("CashAndCashEquivalentsAtCarryingValue",), ("Cash",)], "all"),
    "sti": ("inst", 1e6, [("MarketableSecuritiesCurrent",), ("ShortTermInvestments",),
                          ("AvailableForSaleSecuritiesDebtSecuritiesCurrent",)], "all"),
    "ar": ("inst", 1e6, [("AccountsReceivableNetCurrent",)], "all"),
    "inv": ("inst", 1e6, [("InventoryNet",)], "all"),
    "ca": ("inst", 1e6, [("AssetsCurrent",)], "all"),
    "ppe": ("inst", 1e6, [
        ("PropertyPlantAndEquipmentNet",),
        ("PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",),
    ], "all"),
    "gw": ("inst", 1e6, [("Goodwill",)], "all"),
    "lti": ("inst", 1e6, [("MarketableSecuritiesNoncurrent",), ("LongTermInvestments",)], "all"),
    "assets": ("inst", 1e6, [("Assets",)], "all"),
    "ap": ("inst", 1e6, [("AccountsPayableCurrent",)], "all"),
    "std": ("inst", 1e6, [("CommercialPaper", "ShortTermBorrowings", "LongTermDebtCurrent"),
                          ("DebtCurrent",)], "any"),
    "defrev": ("inst", 1e6, [("ContractWithCustomerLiabilityCurrent",),
                             ("DeferredRevenueCurrent",)], "all"),
    "cl": ("inst", 1e6, [("LiabilitiesCurrent",)], "all"),
    "ltd": ("inst", 1e6, [("LongTermDebtNoncurrent",),
                          ("LongTermDebtAndCapitalLeaseObligations",)], "all"),
    "liab": ("inst", 1e6, [("Liabilities",)], "all"),
    "paid": ("inst", 1e6, [("CommonStocksIncludingAdditionalPaidInCapital",),
                           ("CommonStockValue", "AdditionalPaidInCapital")], "all"),
    "re": ("inst", 1e6, [("RetainedEarningsAccumulatedDeficit",)], "all"),
    "se": ("inst", 1e6, [("StockholdersEquity",)], "all"),
    "nci": ("inst", 1e6, [("MinorityInterest",)], "all"),
    "le": ("inst", 1e6, [("LiabilitiesAndStockholdersEquity",)], "all"),
    "da": ("dur", 1e6, [("DepreciationDepletionAndAmortization",),
                        ("DepreciationAmortizationAndAccretionNet",),
                        ("DepreciationAndAmortization",)], "all"),
    "sbc": ("dur", 1e6, [("ShareBasedCompensation",),
                         ("AllocatedShareBasedCompensationExpense",)], "all"),
    "cfo": ("dur", 1e6, [("NetCashProvidedByUsedInOperatingActivities",),
                         ("NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",)], "all"),
    "capex": ("dur", 1e6, [("PaymentsToAcquirePropertyPlantAndEquipment",),
                           ("PaymentsToAcquireProductiveAssets",)], "all"),
    "cfi": ("dur", 1e6, [("NetCashProvidedByUsedInInvestingActivities",),
                         ("NetCashProvidedByUsedInInvestingActivitiesContinuingOperations",)], "all"),
    "div": ("dur", 1e6, [("PaymentsOfDividends",), ("PaymentsOfDividendsCommonStock",)], "all"),
    "buyback": ("dur", 1e6, [("PaymentsForRepurchaseOfCommonStock",)], "all"),
    "cff": ("dur", 1e6, [("NetCashProvidedByUsedInFinancingActivities",),
                         ("NetCashProvidedByUsedInFinancingActivitiesContinuingOperations",)], "all"),
    "fx": ("dur", 1e6, [
        ("EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",),
        ("EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsIncludingDisposalGroupAndDiscontinuedOperations",),
        ("EffectOfExchangeRateOnCashAndCashEquivalents",),
    ], "all"),
    "cashr": ("inst", 1e6, [("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",),
                            ("CashAndCashEquivalentsAtCarryingValue",)], "all"),
}
# Shown as money paid out (negative) in the cash flow statement.
NEGATIVE = {"capex", "div", "buyback"}


@dataclass
class Filing:
    accn: str
    filed: str
    end: str

    def url(self, cik: int) -> str:
        return (f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                f"{self.accn.replace('-', '')}/{self.accn}-index.htm")


@dataclass
class Company:
    ticker: str
    name: str
    cik: int
    years: list[str]                       # FY labels, oldest first
    ends: list[str]                        # fiscal year end dates, oldest first
    data: dict[str, list[float | None]]    # $ millions (or shares millions / $ per share)
    used: dict[str, set[str]]              # sheet -> accession numbers used
    filings: dict[str, Filing]
    latest: Filing
    cover_shares: float | None             # millions, from the 10-K cover page
    cover_date: str | None
    blanks: list[str] = field(default_factory=list)


def _days(x: dict[str, Any]) -> int:
    return (date.fromisoformat(x["end"]) - date.fromisoformat(x["start"])).days


def _facts_10k(facts: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for ns in ("us-gaap", "dei"):
        for tag, body in facts.get("facts", {}).get(ns, {}).items():
            rows = [x for unit in body["units"].values() for x in unit if x.get("form") == "10-K"]
            if rows:
                out[tag] = rows
    return out


def _pick(idx: dict[str, list[dict[str, Any]]], tag: str, kind: str,
          end: str) -> dict[str, Any] | None:
    rows = [x for x in idx.get(tag, []) if x["end"] == end and
            (("start" in x and 340 <= _days(x) <= 380) if kind == "dur" else "start" not in x)]
    return max(rows, key=lambda x: x["filed"]) if rows else None   # newest filing wins


def _value(idx: dict[str, list[dict[str, Any]]], key: str,
           end: str) -> tuple[float | None, set[str]]:
    kind, scale, choices, mode = SRC[key]
    for choice in choices:
        hits = [_pick(idx, t, kind, end) for t in choice]
        found = [h for h in hits if h is not None]
        if (mode == "all" and len(found) == len(choice)) or (mode == "any" and found):
            total = sum(float(h["val"]) for h in found) / scale
            if key in NEGATIVE:
                total = -total
            return total, {h["accn"] for h in found}
    return None, set()


def load(ticker: str, facts: dict[str, Any], cik: int, name: str) -> Company:
    idx = _facts_10k(facts)
    every = [x for rows in idx.values() for x in rows]
    if not every:
        sys.exit(f"{ticker}: the SEC has no 10-K numbers for this company.")
    filings: dict[str, Filing] = {}
    for x in every:
        f = filings.setdefault(x["accn"], Filing(x["accn"], x["filed"], ""))
        if "start" in x and 340 <= _days(x) <= 380:   # the year the report covers
            f.end = max(f.end, x["end"])
    latest = max(filings.values(), key=lambda f: f.filed)
    year_tags = ("NetIncomeLoss", "ProfitLoss", "NetCashProvidedByUsedInOperatingActivities")
    spans = {(x["start"], x["end"]) for t in year_tags for x in idx.get(t, [])
             if x["accn"] == latest.accn and "start" in x and 340 <= _days(x) <= 380}
    spans_sorted = sorted(spans, key=lambda s: s[1])[-3:]
    if not spans_sorted:
        sys.exit(f"{ticker}: could not find yearly numbers in the latest 10-K.")
    ends = [e for _, e in spans_sorted]
    starts = [str(date.fromisoformat(s) - timedelta(days=1)) for s, _ in spans_sorted]

    sheet_of = {k: ("IS" if k in {"rev", "cogs", "rd", "sga", "opinc", "pretax", "nonop_tag",
                                  "tax", "ni10k", "sh", "eps10k"} else
                    "CF" if SRC[k][0] == "dur" or k == "cashr" else "BS") for k in SRC}
    data: dict[str, list[float | None]] = {}
    used: dict[str, set[str]] = {"IS": set(), "BS": set(), "CF": set()}
    for key in SRC:
        data[key] = []
        for end in ends:
            v, accns = _value(idx, key, end)
            data[key].append(v)
            used[sheet_of[key]] |= accns
    data["cash_start"] = []
    for s in starts:
        v, accns = _value(idx, "cashr", s)
        data["cash_start"].append(v)
        used["CF"] |= accns

    cover = [x for x in idx.get("EntityCommonStockSharesOutstanding", [])
             if x["accn"] == latest.accn]
    cover_date = max((x["end"] for x in cover), default=None)
    cover_shares = (sum(float(x["val"]) for x in cover if x["end"] == cover_date) / 1e6
                    if cover_date else None)

    co = Company(ticker.upper(), name, cik, [f"FY{e[:4]}" for e in ends], ends, data, used,
                 filings, latest, cover_shares, cover_date)
    _work_out(co)
    return co


def _minus(total: float | None, *parts: float | None) -> float | None:
    if total is None:
        return None
    return total - sum(p for p in parts if p is not None)


def _work_out(co: Company) -> None:
    """The 'worked out' lines: a 10-K total minus the named lines above it."""
    d = co.data
    n = len(co.ends)
    gp = [None if d["rev"][i] is None or d["cogs"][i] is None else
          d["rev"][i] - d["cogs"][i] for i in range(n)]  # type: ignore[operator]
    d["opx"] = [None if gp[i] is None or d["opinc"][i] is None else
                _minus(gp[i], d["rd"][i], d["sga"][i], d["opinc"][i]) for i in range(n)]
    d["nonop"] = [_minus(d["pretax"][i], d["opinc"][i]) if d["opinc"][i] is not None
                  and d["pretax"][i] is not None else d["nonop_tag"][i] for i in range(n)]
    d["ca_rest"] = [_minus(d["ca"][i], d["cash"][i], d["sti"][i], d["ar"][i], d["inv"][i])
                    for i in range(n)]
    d["nca_rest"] = [None if d["assets"][i] is None or d["ca"][i] is None else
                     _minus(d["assets"][i], d["ca"][i], d["ppe"][i], d["gw"][i], d["lti"][i])
                     for i in range(n)]
    for i in range(n):  # some companies print no "total liabilities" line
        if d["liab"][i] is None and d["le"][i] is not None and d["se"][i] is not None:
            d["liab"][i] = d["le"][i] - d["se"][i] - (d["nci"][i] or 0.0)  # type: ignore[operator]
    d["cl_rest"] = [_minus(d["cl"][i], d["ap"][i], d["std"][i], d["defrev"][i])
                    for i in range(n)]
    d["ncl_rest"] = [None if d["liab"][i] is None or d["cl"][i] is None else
                     _minus(d["liab"][i], d["cl"][i], d["ltd"][i]) for i in range(n)]
    d["eq_rest"] = [_minus(d["se"][i], d["paid"][i], d["re"][i]) for i in range(n)]
    d["cfo_rest"] = [_minus(d["cfo"][i], d["ni10k"][i], d["da"][i], d["sbc"][i])
                     for i in range(n)]
    d["cfi_rest"] = [_minus(d["cfi"][i], d["capex"][i]) for i in range(n)]
    d["cff_rest"] = [_minus(d["cff"][i], d["div"][i], d["buyback"][i]) for i in range(n)]


# ---------------------------------------------------------------- workbook layout

NAVY = "1F2A44"
MONEY = "$#,##0;($#,##0);-"
PCT = "0.0%;(0.0%);-"
FONT = "Arial"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
NOTE_FILL = PatternFill("solid", fgColor="EEEEEE")
SEC_FILL = PatternFill("solid", fgColor="F3E3B5")
YELLOW = PatternFill("solid", fgColor="FFFF00")
BLUE, GREEN, GRAY, WHITE = "0000FF", "008000", "555555", "FFFFFF"
COLS = ["B", "C", "D"]
NAMES = {"IS": "Income Statement", "BS": "Balance Sheet", "CF": "Cash Flow", "R": "Ratios"}


@dataclass
class Line:
    key: str
    label: str
    note: str
    kind: str = "in"         # in | rest | f | sec
    formula: str = ""        # {key}, {IS.key}, {key@p} (previous year column)
    fmt: str = MONEY
    bold: bool = False
    first: str = ""          # text for the first column when the formula needs last year


def font(color: str | None = None, bold: bool = False) -> Font:
    return Font(name=FONT, color=color, bold=bold)


def expand(template: str, col: str, rows: dict[str, dict[str, int]], sheet: str) -> str:
    def sub(m: re.Match[str]) -> str:
        sh, key, prev = m.group(1) or sheet, m.group(2), m.group(3)
        c = COLS[COLS.index(col) - 1] if prev else col
        ref = f"{c}{rows[sh][key]}"
        return ref if sh == sheet else f"'{NAMES[sh]}'!{ref}"
    return re.sub(r"\{(?:(IS|BS|CF|R)\.)?(\w+)(@p)?\}", sub, template)


def header(ws: Worksheet, title: str, sub: str, link: str | None, cols: list[str],
           widths: list[float]) -> None:
    ws["A1"] = title
    ws["A1"].font = font(WHITE, True)
    ws["A1"].fill = HEAD_FILL
    ws["A2"] = sub
    ws["A2"].font = font(GRAY)
    if link:
        ws["A3"] = link
        ws["A3"].hyperlink = link.split()[1] if link.startswith("EDGAR:") else None
        ws["A3"].font = Font(name=FONT, color="0563C1", underline="single")
    for i, text in enumerate(cols):
        c = ws.cell(row=4, column=i + 1, value=text)
        c.font = font(WHITE, True)
        c.fill = HEAD_FILL
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    ws.freeze_panes = "A5"


def source_line(co: Company, sheet: str) -> tuple[str, str]:
    fs = sorted((co.filings[a] for a in co.used[sheet]), key=lambda f: f.filed, reverse=True)
    if not fs:
        fs = [co.latest]
    text = "; ".join(f"Form 10-K for the year ended {f.end}, filed {f.filed}" for f in fs)
    links = " ".join(f.url(co.cik) for f in fs)
    return f"Source: {co.name}, {text} (SEC EDGAR). $ in millions.", f"EDGAR: {links}"


def write_lines(ws: Worksheet, co: Company, sheet: str, lines: list[Line],
                rows: dict[str, dict[str, int]], note_col: str) -> None:
    for ln in lines:
        r = rows[sheet][ln.key]
        a = ws.cell(row=r, column=1, value=ln.label)
        a.font = font(bold=ln.bold or ln.kind == "sec")
        if ln.kind == "sec":
            a.fill = SEC_FILL
            continue
        missing: list[str] = []
        for i, col in enumerate(COLS):
            c = ws[f"{col}{r}"]
            c.number_format = ln.fmt
            if ln.kind in ("in", "rest"):
                v = co.data[ln.key][i]
                if v is None:
                    missing.append(co.years[i])
                    continue
                c.value = round(v, 3) if ln.fmt != MONEY else round(v, 1)
                c.font = font(BLUE)
            else:
                if i == 0 and ln.first:
                    c.value = ln.first
                    c.font = font()
                    continue
                c.value = expand(ln.formula, col, rows, sheet)
                c.font = font(GREEN if "!" in c.value and not ln.bold else None, ln.bold)
        note = ln.note
        if missing:
            yrs = ", ".join(missing)
            note = f"BLANK for {yrs}: not in the SEC data for {co.ticker}. " + note
            co.blanks.append(f"{NAMES[sheet]}: {ln.label} ({yrs})")
        n = ws[f"{note_col}{r}"]
        n.value = note
        n.font = font(GRAY)
        n.fill = NOTE_FILL
        n.alignment = Alignment(wrap_text=False)


def place(lines: list[Line], start: int = 5) -> dict[str, int]:
    return {ln.key: start + i for i, ln in enumerate(lines)}


WORKED = "Worked out: the 10-K's {total} minus the lines above (blue, typed from the filing)."


def is_lines() -> list[Line]:
    return [
        Line("rev", "Revenue", "Everything customers paid. The 'top line'."),
        Line("cogs", "Cost of revenue", "The direct cost of what was sold: parts, factories, "
             "servers, delivery."),
        Line("gp", "Gross profit", "Revenue minus the direct cost of what was sold.", "f",
             "={rev}-{cogs}", bold=True),
        Line("rd", "Research and development", "Spending on new products and technology."),
        Line("sga", "Selling, general and admin (SG&A)", "Marketing, sales staff, offices, "
             "lawyers: the cost of running the company."),
        Line("opx", "Other operating costs (worked out)", "Anything else between gross profit and "
            "operating income. Worked out: the 10-K's gross profit minus R&D, SG&A and "
            "operating income. Often 0."),
        Line("op", "Operating income", "Profit from the actual business, before interest and "
             "taxes.", "f", "={gp}-{rd}-{sga}-{opx}", bold=True),
        Line("nonop", "Other income / (expense) (worked out)", "Interest earned minus interest "
             "paid, investment gains and losses. Worked out: the 10-K's pre-tax income "
             "minus its operating income."),
        Line("pre", "Income before taxes", "Also called pre-tax income.", "f", "={op}+{nonop}",
             bold=True),
        Line("tax", "Income tax", "Tax for the year. Check the tax rate on the Ratios tab: an "
             "odd year usually has a one-time item."),
        Line("ni", "Net income", "The 'bottom line'. Profit that belongs to shareholders.", "f",
             "={pre}-{tax}", bold=True),
        Line("sh", "Diluted shares (millions)", "Average number of shares, counting stock "
             "options. Falling = the company buys back stock.", fmt="#,##0"),
        Line("eps", "Diluted EPS ($ per share)", "Earnings per share = net income / shares.",
             "f", '=IFERROR({ni}/{sh},"n/a")', fmt="$#,##0.00", bold=True),
        Line("sec1", "CHECKS (compare with the 10-K)", "", "sec"),
        Line("ni10k", "Net income as printed in the 10-K", "Typed from the filing, to check our "
             "formula."),
        Line("chk_ni", "Check: our net income minus the 10-K's, must be 0", "If this is not 0, "
             "a number above was typed wrong.", "f", "={ni}-{ni10k}", bold=True),
        Line("eps10k", "Diluted EPS as printed in the 10-K", "The 10-K rounds EPS to cents.",
             fmt="$#,##0.00"),
        Line("chk_eps", "Check: our EPS minus the 10-K's (a cent of rounding is fine)",
             "Shows our formula matches the filing.", "f", '=IFERROR(ROUND({eps}-{eps10k},2),"n/a")',
             fmt="0.00;(0.00);-", bold=True),
    ]


def bs_lines() -> list[Line]:
    return [
        Line("s_a", "ASSETS (what the company owns)", "", "sec"),
        Line("cash", "Cash and cash equivalents", "Money in the bank and very short-term "
             "investments."),
        Line("sti", "Short-term investments", "Investments it can sell within a year."),
        Line("ar", "Accounts receivable", "Money customers owe for things already sold."),
        Line("inv", "Inventories", "Products made or bought but not yet sold."),
        Line("ca_rest", "Other current assets (worked out)", WORKED.format(
            total="total current assets")),
        Line("tca", "Total current assets", "Assets that turn into cash within a year.", "f",
             "=SUM({cash}:{ca_rest})", bold=True),
        Line("ppe", "Property, plant and equipment, net", "Buildings, data centers, machines, "
             "minus wear and tear (depreciation)."),
        Line("gw", "Goodwill", "The extra paid above book value when it bought other "
             "companies."),
        Line("lti", "Long-term investments", "Investments held for more than a year."),
        Line("nca_rest", "Other non-current assets (worked out)", WORKED.format(
            total="total assets minus total current assets")),
        Line("tnca", "Total non-current assets", "Long-lived assets.", "f",
             "=SUM({ppe}:{nca_rest})", bold=True),
        Line("ta", "TOTAL ASSETS", "Everything it owns.", "f", "={tca}+{tnca}", bold=True),
        Line("s_l", "LIABILITIES (what the company owes)", "", "sec"),
        Line("ap", "Accounts payable", "Bills owed to suppliers."),
        Line("std", "Short-term debt", "Borrowing due within a year (commercial paper and the "
             "part of long-term debt due soon)."),
        Line("defrev", "Deferred revenue (current)", "Cash received for things not yet "
             "delivered, like subscriptions paid in advance."),
        Line("cl_rest", "Other current liabilities (worked out)", "Taxes, wages and other "
             "bills due soon. " + WORKED.format(total="total current liabilities")),
        Line("tcl", "Total current liabilities", "What it must pay within a year.", "f",
             "=SUM({ap}:{cl_rest})", bold=True),
        Line("ltd", "Long-term debt", "Bonds and loans due in more than a year."),
        Line("ncl_rest", "Other non-current liabilities (worked out)", "Long-term taxes, "
             "leases and more. " + WORKED.format(total="total liabilities minus total "
                                                 "current liabilities")),
        Line("tncl", "Total non-current liabilities", "Owed after more than a year.", "f",
             "={ltd}+{ncl_rest}", bold=True),
        Line("tl", "TOTAL LIABILITIES", "Everything it owes.", "f", "={tcl}+{tncl}",
             bold=True),
        Line("s_e", "SHAREHOLDERS' EQUITY (what is left for owners)", "", "sec"),
        Line("paid", "Common stock and paid-in capital", "Money put in by shareholders over the "
             "years, including stock paid to employees."),
        Line("re", "Retained earnings / (deficit)", "Profits kept minus dividends and "
             "buybacks. Negative can mean years of losses OR huge buybacks: context matters."),
        Line("eq_rest", "Other equity items (worked out)", "Mostly paper gains and losses on "
             "investments and currencies. " + WORKED.format(total="total shareholders' "
                                                            "equity")),
        Line("nci", "Noncontrolling interest", "The part of companies it controls but does not "
             "fully own. Blank = none reported."),
        Line("te", "TOTAL EQUITY", "Book value. Usually far below market value: brands and "
             "know-how are not on the balance sheet.", "f", "=SUM({paid}:{nci})", bold=True),
        Line("tle", "TOTAL LIABILITIES + EQUITY", "Must equal total assets.", "f",
             "={tl}+{te}", bold=True),
        Line("s_c", "CHECK", "", "sec"),
        Line("chk", "Check: assets minus (liabilities + equity), must be 0", "Assets = "
             "liabilities + equity, always. If this is not 0, a number was typed wrong.", "f",
             "={ta}-{tle}", bold=True),
    ]


def cf_lines() -> list[Line]:
    return [
        Line("s_o", "OPERATING: cash from running the business", "", "sec"),
        Line("ni", "Net income", "Starts from the bottom line of the income statement (green = "
             "linked).", "f", "={IS.ni}"),
        Line("da", "Depreciation and amortization", "An expense that used no cash this year, so "
             "add it back."),
        Line("sbc", "Share-based compensation", "Employees paid in stock, not cash, so add it "
             "back."),
        Line("cfo_rest", "Other operating items (worked out)", "Changes in receivables, "
             "inventory, payables and other items. " + WORKED.format(
                 total="cash from operations minus net income")),
        Line("cfo", "Cash from operations (CFO)", "The most important cash number. Compare it to "
             "net income.", "f", "=SUM({ni}:{cfo_rest})", bold=True),
        Line("s_i", "INVESTING: cash spent on the future", "", "sec"),
        Line("capex", "Capital expenditures (capex)", "Buying buildings, equipment, data "
             "centers. Negative = cash out."),
        Line("cfi_rest", "Other investing (worked out)", "Buying and selling investments, "
             "buying companies. " + WORKED.format(total="cash from investing")),
        Line("cfi", "Cash from investing", "Usually negative for a growing company.", "f",
             "={capex}+{cfi_rest}", bold=True),
        Line("s_f", "FINANCING: cash to and from owners and lenders", "", "sec"),
        Line("div", "Dividends paid", "Cash handed to shareholders."),
        Line("buyback", "Share buybacks", "The company buying its own stock."),
        Line("cff_rest", "Other financing (worked out)", "New debt, debt repaid, taxes on "
             "employee stock. " + WORKED.format(total="cash from financing")),
        Line("cff", "Cash from financing", "Negative = more cash went back to owners and "
             "lenders than came in.", "f", "={div}+{buyback}+{cff_rest}", bold=True),
        Line("fx", "Effect of exchange rates", "Foreign cash changes value when currencies "
             "move. Blank = none reported."),
        Line("chg", "NET CHANGE IN CASH", "Operating + investing + financing + exchange rates.",
             "f", "={cfo}+{cfi}+{cff}+{fx}", bold=True),
        Line("cash_start", "Cash at start of year (incl. restricted)", "From the 10-K."),
        Line("end", "Cash at end of year", "Start + change.", "f", "={cash_start}+{chg}",
             bold=True),
        Line("s_c", "CHECKS", "", "sec"),
        Line("cashr", "Cash at end of year as printed in the 10-K", "Typed from the filing, to "
             "check our formulas."),
        Line("chk", "Check: our end cash minus the 10-K's, must be 0", "If this is not 0, a "
             "number above was typed wrong.", "f", "={end}-{cashr}", bold=True),
        Line("restricted", "Cash here minus balance sheet cash", "Not a check. Usually 0; if "
             "not, it is restricted cash (held for a set purpose), which this statement "
             "counts.", "f", "={end}-{BS.cash}"),
        Line("s_fcf", "FREE CASH FLOW (FCF)", "", "sec"),
        Line("fcf", "Free cash flow = CFO + capex", "Cash left after keeping the business "
             "running. This feeds the DCF.", "f", "={cfo}+{capex}", bold=True),
        Line("conv", "Cash conversion (FCF / net income)", "Above 100% means profits are backed "
             "by real cash.", "f", '=IFERROR({fcf}/{ni},"n/a")', fmt=PCT, bold=True),
    ]


def ratio_lines() -> list[Line]:
    g = '=IFERROR({IS.%s}/{IS.%s@p}-1,"n/a")'
    m = '=IFERROR({IS.%s}/{IS.rev},"n/a")'
    return [
        Line("growth", "Revenue growth", "How fast sales grew vs. last year.", "f",
             g % ("rev", "rev"), PCT, first="n/a"),
        Line("gm", "Gross margin", "Cents of gross profit per $1 of sales. Rising = pricing "
             "power or a better mix.", "f", m % "gp", PCT),
        Line("om", "Operating margin", "Cents of business profit per $1 of sales. Most "
             "companies keep 10-15; 30+ is rare.", "f", m % "op", PCT),
        Line("nm", "Net margin", "Cents of final profit per $1 of sales.", "f", m % "ni", PCT),
        Line("taxr", "Effective tax rate", "Tax / pre-tax income. An odd year usually has a "
             "one-time item: ask 'is this a normal year?'", "f",
             '=IFERROR({IS.tax}/{IS.pre},"n/a")', PCT),
        Line("rdp", "R&D as % of revenue", "How much it reinvests in new technology.", "f",
             m % "rd", PCT),
        Line("eps_g", "EPS growth", "Can beat profit growth when buybacks shrink the share "
             "count.", "f", g % ("eps", "eps"), PCT, first="n/a"),
        Line("cr", "Current ratio (x)", "Current assets / current liabilities. Under 1 can mean "
             "tight cash, unless it holds big long-term investments.", "f",
             '=IFERROR({BS.tca}/{BS.tcl},"n/a")', '0.00"x"'),
        Line("debt", "Total debt ($m)", "Short-term plus long-term debt.", "f",
             "={BS.std}+{BS.ltd}"),
        Line("cashinv", "Cash + all investments ($m)", "Cash, short-term and long-term "
             "investments.", "f", "={BS.cash}+{BS.sti}+{BS.lti}"),
        Line("netcash", "Net cash ($m)", "Cash and investments minus debt. Positive = could pay "
             "off all its debt today.", "f", "={cashinv}-{debt}"),
        Line("roe", "Return on equity (ROE)", "Profit / book equity. Buybacks shrink equity and "
             "can make this look huge: it can mislead.", "f",
             '=IFERROR({IS.ni}/{BS.te},"n/a")', PCT),
        Line("fcfm", "FCF margin", "Free cash per $1 of sales.", "f",
             '=IFERROR({CF.fcf}/{IS.rev},"n/a")', PCT),
        Line("capexp", "Capex as % of revenue", "How much it spends on buildings and equipment. "
             "A jump means a big building phase (for example data centers).", "f",
             '=IFERROR(-{CF.capex}/{IS.rev},"n/a")', PCT),
    ]


def build(co: Company, out: Path, peers: list[Company] | None = None,
          prices: dict[str, tuple[float, str]] | None = None) -> Path:
    wb = Workbook()
    wb.remove(wb.active)  # type: ignore[arg-type]
    sheets = {"IS": is_lines(), "BS": bs_lines(), "CF": cf_lines(), "R": ratio_lines()}
    rows = {k: place(v) for k, v in sheets.items()}
    widths = [58, 14, 14, 14, 80]
    start = wb.create_sheet("Start Here")
    subs = {
        "IS": "A movie of one year: money in, costs out, profit left over. ",
        "BS": "A photo on one day (the last day of the fiscal year). Assets = liabilities + "
              "equity, always. ",
        "CF": "Follows the real cash. Profit is an opinion, cash is a fact. ",
    }
    for key in ("IS", "BS", "CF"):
        ws = wb.create_sheet(NAMES[key])
        src, link = source_line(co, key)
        title = {"IS": "Income Statement", "BS": "Balance Sheet",
                 "CF": "Cash Flow Statement"}[key]
        header(ws, f"{title} ($ millions)", subs[key] + src, link,
               ["Line", *co.years, "What it means"], widths)
        write_lines(ws, co, key, sheets[key], rows, "E")
    ws = wb.create_sheet("Ratios")
    header(ws, "Ratios: turning numbers into a story", "Ratios let you compare years and "
           "companies of different sizes. All formulas (green = pulled from another tab).",
           None, ["Ratio", *co.years, "How to read it"], [34, 13, 13, 13, 80])
    write_lines(ws, co, "R", sheets["R"], rows, "E")
    build_dcf(wb.create_sheet("DCF"), co, rows)
    build_learn(wb.create_sheet("Learn"))
    if peers is not None:
        build_comps(wb.create_sheet("Comps"), co, peers, prices or {})
    build_start(start, co)
    wb.calculation.fullCalcOnLoad = True
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    out.with_name(f"{co.ticker}_facts.json").write_text(json.dumps(summary(co, rows), indent=1))
    return out


def summary(co: Company, rows: dict[str, dict[str, int]]) -> dict[str, Any]:
    """Key numbers of the latest year, with the cell that shows each (for the daily lesson)."""
    d = co.data

    def last(key: str, i: int = -1) -> float:
        v = d[key][i]
        return float(v) if v is not None else 0.0

    rev, cogs = last("rev"), last("cogs")
    gp, op, ni = rev - cogs, last("opinc"), last("ni10k")
    fcf = last("cfo") + last("capex")
    net_cash = (last("cash") + last("sti") + last("lti")) - (last("std") + last("ltd"))
    g, r, tg = 0.05, 0.09, 0.03          # the DCF tab's starting guesses
    pv = sum(fcf * (1 + g) ** t / (1 + r) ** t for t in range(1, 6))
    pv_tv = fcf * (1 + g) ** 5 * (1 + tg) / (r - tg) / (1 + r) ** 5
    shares = co.cover_shares or 0.0

    def per_share(gg: float, rr: float) -> float:
        pv_ = sum(fcf * (1 + gg) ** t / (1 + rr) ** t for t in range(1, 6))
        tv_ = fcf * (1 + gg) ** 5 * (1 + tg) / (rr - tg) / (1 + rr) ** 5
        return (pv_ + tv_ + net_cash) / shares if shares else 0.0

    grid = [per_share(gg, rr) for gg in (0.02, 0.05, 0.08, 0.11, 0.14)
            for rr in (0.07, 0.08, 0.09, 0.10, 0.11)]
    IS, BS, CF, R = rows["IS"], rows["BS"], rows["CF"], rows["R"]
    return {
        "ticker": co.ticker, "name": co.name, "year": co.years[-1], "prev_year": co.years[-2],
        "filed": co.latest.filed,
        "rev": rev, "rev_prev": last("rev", -2), "cogs": cogs, "gp": gp, "op": op, "ni": ni,
        "tax": last("tax"), "gm": gp / rev if rev else 0.0, "om": op / rev if rev else 0.0,
        "nm": ni / rev if rev else 0.0, "gm_first": (last("rev", 0) - last("cogs", 0))
        / last("rev", 0) if last("rev", 0) else 0.0, "first_year": co.years[0],
        "cash": last("cash"), "assets": last("assets"), "liab": last("liab"),
        "equity": last("se") + last("nci"), "cfo": last("cfo"), "capex": last("capex"),
        "capex_first": last("capex", 0), "fcf": fcf, "sbc": last("sbc"), "da": d["da"][-1],
        "buyback": last("buyback"), "div": last("div"), "net_cash": net_cash,
        "dcf_value": per_share(g, r), "dcf_tv_share": pv_tv / (pv + pv_tv) if pv + pv_tv else 0,
        "dcf_min": min(grid), "dcf_max": max(grid),
        "cells": {
            "rev": f"Income Statement D{IS['rev']}", "gp": f"Income Statement D{IS['gp']}",
            "op": f"Income Statement D{IS['op']}", "ni": f"Income Statement D{IS['ni']}",
            "gm": f"Ratios row {R['gm']}", "om": f"Ratios D{R['om']}", "nm": f"Ratios D{R['nm']}",
            "cash": f"Balance Sheet D{BS['cash']}", "assets": f"Balance Sheet D{BS['ta']}",
            "liab": f"Balance Sheet D{BS['tl']}", "equity": f"Balance Sheet D{BS['te']}",
            "bs_check": f"Balance Sheet row {BS['chk']}", "cfo": f"Cash Flow D{CF['cfo']}",
            "capex": f"Cash Flow row {CF['capex']}", "fcf": f"Cash Flow D{CF['fcf']}",
            "cf_ni": f"Cash Flow D{CF['ni']}", "sbc": f"Cash Flow D{CF['sbc']}",
            "buyback": f"Cash Flow D{CF['buyback']}", "dcf_value": "DCF B26",
            "dcf_tv": "DCF B29", "dcf_grid": "DCF B34:F38", "dcf_inputs": "DCF B6:B8",
        },
    }


def _cell(ws: Worksheet, ref: str, value: Any, fmt: str | None = None, color: str | None = None,
          bold: bool = False, fill: PatternFill | None = None) -> None:
    c = ws[ref]
    c.value = value
    c.font = font(color, bold)
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill


def build_dcf(ws: Worksheet, co: Company, rows: dict[str, dict[str, int]]) -> dict[str, str]:
    ws["A1"] = "Simple DCF (discounted cash flow)"
    ws["A1"].font = font(WHITE, True)
    ws["A1"].fill = HEAD_FILL
    ws["A2"] = ("Change the YELLOW cells and watch the value per share move. A DCF is a range of "
                "'what you would have to believe', not a fair price.")
    ws["A2"].font = font(GRAY)
    for i, w in enumerate([46, 14, 14, 14, 14, 14, 14, 50]):
        ws.column_dimensions[chr(65 + i)].width = w
    ws.freeze_panes = "A5"
    last = co.years[-1]
    ws["A4"] = "ASSUMPTIONS (your guesses, change them)"
    ws["A4"].font = font(bold=True)
    ws["A4"].fill = SEC_FILL
    notes = {}
    _cell(ws, "A5", f"Starting free cash flow, {last} ($m)")
    _cell(ws, "B5", f"='Cash Flow'!D{rows['CF']['fcf']}", MONEY, GREEN)
    notes["C5"] = "Linked from the Cash Flow tab."
    _cell(ws, "A6", "FCF growth per year, years 1-5")
    _cell(ws, "B6", 0.05, PCT, BLUE, fill=YELLOW)
    notes["C6"] = ("A starting guess, not a forecast. Compare with revenue growth on the Ratios "
                   "tab.")
    _cell(ws, "A7", "Discount rate (required return)")
    _cell(ws, "B7", 0.09, PCT, BLUE, fill=YELLOW)
    notes["C7"] = "The yearly return you demand for the risk. Higher = lower value today."
    _cell(ws, "A8", "Terminal growth (forever, after year 5)")
    _cell(ws, "B8", 0.03, PCT, BLUE, fill=YELLOW)
    notes["C8"] = "Must be below the discount rate. Usually 2-3%, near long-run economy growth."
    _cell(ws, "A9", "Net cash ($m)")
    _cell(ws, "B9", f"=Ratios!D{rows['R']['netcash']}", MONEY, GREEN)
    notes["C9"] = "Cash and investments minus debt (from the Ratios tab)."
    _cell(ws, "A10", "Shares outstanding (millions)")
    if co.cover_shares is not None:
        _cell(ws, "B10", round(co.cover_shares, 3), "#,##0", BLUE, fill=YELLOW)
        notes["C10"] = f"From the 10-K cover page (as of {co.cover_date})."
    else:
        _cell(ws, "B10", None, "#,##0", BLUE, fill=YELLOW)
        notes["C10"] = "BLANK: not in the SEC data. Type the share count from the 10-K cover."
        co.blanks.append("DCF: shares outstanding (cover page)")
    _cell(ws, "A11", "Share price to compare ($)")
    _cell(ws, "B11", None, "$#,##0.00", BLUE, fill=YELLOW)
    notes["C11"] = ("Left blank on purpose (the SEC has no prices). Type today's price from any "
                    "quote site.")
    for ref, text in notes.items():
        _cell(ws, ref, text, color=GRAY)
    for i, h in enumerate(["Forecast", "Year 1", "Year 2", "Year 3", "Year 4", "Year 5"]):
        c = ws.cell(row=13, column=i + 1, value=h)
        c.font = font(WHITE, True)
        c.fill = HEAD_FILL
    _cell(ws, "A14", "Year number")
    _cell(ws, "A15", "Free cash flow ($m)")
    _cell(ws, "A16", "Discount factor = 1/(1+rate)^year")
    _cell(ws, "A17", "Present value of FCF ($m)")
    for i, col in enumerate("BCDEF"):
        _cell(ws, f"{col}14", i + 1, "0")
        prev = "$B$5" if col == "B" else f"{chr(ord(col) - 1)}15"
        _cell(ws, f"{col}15", f"={prev}*(1+$B$6)", MONEY)
        _cell(ws, f"{col}16", f"=1/(1+$B$7)^{col}14", "0.000")
        _cell(ws, f"{col}17", f"={col}15*{col}16", MONEY)
    ws["A19"] = "VALUE"
    ws["A19"].font = font(bold=True)
    ws["A19"].fill = SEC_FILL
    value_rows = [
        ("A20", "Sum of PV of 5 years of FCF ($m)", "=SUM(B17:F17)", MONEY, False,
         "Value of the next 5 years."),
        ("A21", "Terminal value at year 5 ($m)",
         '=IF($B$7<=$B$8,"n/a: rate must be above terminal growth",F15*(1+B8)/(B7-B8))', MONEY,
         False, "Value of every year after 5: next year's FCF / (rate - growth)."),
        ("A22", "PV of terminal value ($m)", '=IFERROR(B21*F16,"n/a")', MONEY, False,
         "Brought back to today's dollars."),
        ("A23", "Enterprise value ($m)", '=IFERROR(B20+B22,"n/a")', MONEY, True,
         "Value of the business itself."),
        ("A24", "+ Net cash ($m)", "=B9", MONEY, False, "Plus cash and investments, minus debt."),
        ("A25", "Equity value ($m)", '=IFERROR(B23+B24,"n/a")', MONEY, True,
         "Value that belongs to shareholders."),
        ("A26", "Value per share ($)", '=IFERROR(B25/B10,"n/a")', "$#,##0.00", True,
         "Equity value / shares. One point inside a wide range: see the table below."),
        ("A27", "Share price to compare ($)", '=IF(B11="","price in B11?",B11)',
         "$#,##0.00", False, ""),
        ("A28", "Gap: value vs. price", ('=IF(B11="","price in B11?",'
         'IFERROR(B26/B11-1,"n/a"))'), PCT, False, ("Not a buy or sell signal. It shows how far "
         "YOUR guesses are from what the market's price implies.")),
        ("A29", "% of value from terminal value", '=IFERROR(B22/B23,"n/a")', PCT, False,
         "Usually 60-80%: most of the value rests on guesses about the far future."),
    ]
    for ref, label, formula, fmt, bold, note in value_rows:
        r = ref[1:]
        _cell(ws, ref, label, bold=bold)
        _cell(ws, f"B{r}", formula, fmt, bold=bold)
        if note:
            _cell(ws, f"C{r}", note, color=GRAY)
    ws["A31"] = "SENSITIVITY: value per share for different guesses"
    ws["A31"].font = font(bold=True)
    ws["A31"].fill = SEC_FILL
    _cell(ws, "A32", "Rows = discount rate, columns = FCF growth years 1-5 (terminal growth stays "
          "as in B8)", color=GRAY)
    _cell(ws, "A33", "Discount rate \\ Growth", color=WHITE, bold=True, fill=HEAD_FILL)
    growths = [0.02, 0.05, 0.08, 0.11, 0.14]
    rates = [0.07, 0.08, 0.09, 0.10, 0.11]
    for j, gr in enumerate(growths):
        _cell(ws, f"{'BCDEF'[j]}33", gr, PCT, WHITE, True, HEAD_FILL)
    for i, rt in enumerate(rates):
        r = 34 + i
        _cell(ws, f"A{r}", rt, PCT, bold=True)
        for col in "BCDEF":
            pv = "+".join(f"$B$5*(1+{col}$33)^{t}/(1+$A{r})^{t}" for t in range(1, 6))
            tv = f"$B$5*(1+{col}$33)^5*(1+$B$8)/($A{r}-$B$8)/(1+$A{r})^5"
            _cell(ws, f"{col}{r}", f'=IFERROR(({pv}+{tv}+$B$9)/$B$10,"n/a")', "$#,##0")
    _cell(ws, "A39", "Range: lowest to highest ($/share)", bold=True)
    _cell(ws, "B39", "=MIN(B34:F38)", "$#,##0", bold=True)
    _cell(ws, "C39", "=MAX(B34:F38)", "$#,##0", bold=True)
    _cell(ws, "A40", "Read it like a map: find the boxes closest to the share price. Those are "
          "the guesses the market seems to be making. Ask whether you believe them.", color=GRAY)
    return {"value": "B26", "tv_share": "B29", "g8": "D36", "r8": "C35", "min": "B39",
            "max": "C39"}


def build_learn(ws: Worksheet) -> None:
    header(ws, "Learn: how to read each piece", "Read one block, then go find it in the model.",
           None, ["Topic", "Explanation"], [26, 110])
    blocks: list[tuple[str, str | None]] = [
        ("THE BIG PICTURE", None),
        ("Three statements, one company", ("The income statement says if the company made a "
         "PROFIT. The balance sheet says what it OWNS and OWES on one day. The cash flow "
         "statement says where real CASH moved. They connect: net income starts the cash flow "
         "statement, and the 'Check' rows prove the numbers tie together.")),
        ("Read top to bottom", ("Each statement starts big and gets subtracted down: revenue, "
         "minus costs, minus expenses, minus tax, equals net income. At every line ask: what "
         "took money away here, and is that normal?")),
        ("Blue, black, green, yellow", ("Blue = typed from the 10-K. Black = a formula. Green = "
         "pulled from another tab. Yellow = a guess you can change. Lines marked '(worked out)' "
         "are a 10-K total minus the lines above, so nothing is left out.")),
        ("INCOME STATEMENT", None),
        ("Revenue and growth", ("Look at growth on the Ratios tab. A flat total can hide a "
         "fast-growing piece: the 10-K's segment table shows the pieces.")),
        ("Margins", ("Gross margin = gross profit / revenue. Operating margin = operating income "
         "/ revenue. Rising margins mean each dollar of sales leaves more profit.")),
        ("One-time items", ("A big jump in tax or 'other income' is often a one-time event. "
         "Always ask: is this a normal year?")),
        ("EPS", ("Net income / shares. If the share count falls (buybacks), EPS can grow faster "
         "than profit.")),
        ("BALANCE SHEET", None),
        ("Assets = Liabilities + Equity", ("Always true. Everything a company owns was paid for "
         "either by borrowing (liabilities) or by owners (equity).")),
        ("Current vs non-current", ("Current = within one year. Compare current assets with "
         "current liabilities to see if it can pay its bills soon.")),
        ("Net cash", "Cash + investments - debt (Ratios tab). Positive = a cushion."),
        ("CASH FLOW STATEMENT", None),
        ("Why it exists", ("Profit includes non-cash things (depreciation, stock pay) and timing "
         "(sold but not yet paid). The cash flow statement shows the real dollars.")),
        ("Capex and free cash flow", ("Capex = spending on buildings and equipment. Free cash "
         "flow = operating cash + capex (capex is negative). It is the cash a company could "
         "hand to owners, and what a DCF values.")),
        ("Financing", "Shows cash to owners (dividends, buybacks) and lenders (debt)."),
        ("DCF", None),
        ("The idea", ("A business is worth the cash it will make in the future, adjusted because "
         "a dollar later is worth less than a dollar now.")),
        ("Discounting", ("$100 next year, if you demand 9% a year, is worth 100 / 1.09 = $91.74 "
         "today. In year 2 it is 100 / 1.09^2. That is the 'discount factor' row.")),
        ("Terminal value", ("We cannot forecast forever, so after year 5 we assume FCF grows at a "
         "small steady rate forever: next year's FCF / (discount rate - growth). It is usually "
         "most of the value, so a DCF is only as good as its guesses.")),
        ("Enterprise vs equity value", ("Enterprise value = value of the business. Add net cash "
         "to get what belongs to shareholders. Divide by shares for value per share.")),
        ("How to use a DCF", ("Not as a fair price. It is a range of 'what you would have to "
         "believe'. Find the boxes in the sensitivity table near the share price and ask: do I "
         "believe that growth and that discount rate?")),
        ("HOW TO READ ANY EXCEL MODEL", None),
        ("5 steps", ("1) Find the inputs (blue/yellow). 2) Click a total and read its formula. "
         "3) Find the checks (should be 0). 4) Change one input and see what moves. 5) Ask "
         "which guess matters most (the sensitivity table answers this).")),
    ]
    for i, (topic, text) in enumerate(blocks):
        r = 5 + i
        a = ws.cell(row=r, column=1, value=topic)
        a.font = font(bold=True)
        if text is None:
            a.fill = SEC_FILL
        else:
            ws.cell(row=r, column=2, value=text).font = font()


def build_start(ws: Worksheet, co: Company) -> None:
    ws.column_dimensions["A"].width = 120
    src = co.latest
    lines: list[tuple[str, bool]] = [
        (f"{co.name} ({co.ticker}): a model for learning", True),
        ("Paper study only. This is a learning file, not a recommendation.", False),
        ("", False),
        ("How to use this file", True),
        (("1. Go tab by tab, left to right: Income Statement, Balance Sheet, Cash Flow, Ratios, "
         "DCF."), False),
        (("2. On each tab, read the gray 'What it means' column next to every line. Then open the "
         "Learn tab for the bigger picture."), False),
        (("3. On the DCF tab, change the yellow cells and watch what moves. There is no right "
         "answer: it shows what you would have to believe."), False),
        (("4. Click any black number and look at the formula bar. Every total is a formula, so "
         "you can see exactly how it is built."), False),
        ("", False),
        ("Color code (this is what real analysts use)", True),
        (("Blue numbers = typed in from the filing (inputs). Black numbers = formulas. Green = "
         "pulled from another tab. Yellow cells = guesses YOU can change."), False),
        (("Lines marked '(worked out)' = a 10-K total minus the named lines above it, so the "
         "totals match the filing exactly."), False),
        ("", False),
        ("Where the numbers come from", True),
        ((f"Source: {co.name} Form 10-K for the year ended {src.end} (filed {src.filed}), from "
         f"the SEC's free EDGAR data: {src.url(co.cik)}"), False),
        (("Fiscal years are labeled by the year they end in. All $ are in millions. Each "
         "statement tab lists the exact filing(s) used in rows 2-3."), False),
        (("Still, spot-check 3 numbers against the real 10-K yourself: that habit is lesson "
         "one."), False),
        ("", False),
        ("Blanks (numbers the SEC data does not have for this company)", True),
    ]
    if co.blanks:
        lines += [(f"- {b}. Left blank on purpose: never guessed.", False) for b in co.blanks]
    else:
        lines.append(("- None. Every line was found in the SEC data.", False))
    lines += [
        ("- DCF share price (cell B11): left blank on purpose. Type today's price.", False),
        ("", False),
        ("The one-sentence version of each statement", True),
        ("Income statement: did the company make a profit over the year?", False),
        ("Balance sheet: what does it own and owe on one single day?", False),
        ("Cash flow statement: where did the actual cash come from and go?", False),
        (("DCF: if I add up all the cash this business might make, what would I have to "
         "believe for today's price to make sense?"), False),
    ]
    for i, (text, bold) in enumerate(lines):
        c = ws.cell(row=i + 1, column=1, value=text or None)
        c.font = font(WHITE if i == 0 else (GRAY if i == 1 else None), bold)
        if i == 0:
            c.fill = HEAD_FILL



# ---------------------------------------------------------------- Comps tab (FUND PIVOT)
COMP_COLS = ["Company", "Ticker", "Price ($)", "Shares (m)", "Market cap ($m)", "Cash + inv. ($m)",
             "Debt ($m)", "Enterprise value ($m)", "Revenue ($m)", "Revenue last yr ($m)",
             "Revenue growth", "Operating income ($m)", "D&A ($m)", "EBITDA ($m)",
             "Operating margin", "Net income ($m)", "P/E (x)", "EV/EBITDA (x)", "Source"]


def comp_inputs(c: Company) -> dict[str, float | None]:
    d = c.data

    def last(k: str, i: int = -1) -> float | None:
        v = d[k][i] if k in d and len(d[k]) >= abs(i) else None
        return None if v is None else float(v)

    cash = sum(v for v in (last("cash"), last("sti"), last("lti")) if v is not None)
    debt = sum(v for v in (last("std"), last("ltd")) if v is not None)
    return {"shares": c.cover_shares, "cash": cash, "debt": debt, "rev": last("rev"),
            "rev_prev": last("rev", -2), "op": last("opinc"), "da": last("da"),
            "ni": last("ni10k")}


def build_comps(ws: Worksheet, co: Company, peers: list[Company],
                prices: dict[str, tuple[float, str]]) -> None:
    """The company vs 5 similar companies: P/E, EV/EBITDA, growth and margin, all as formulas
    from blue inputs (SEC 10-K numbers, plus prices from read-only market data)."""
    header(ws, "Comps: how the market values similar companies",
           "Blue = typed from each company's latest 10-K (SEC EDGAR) or the last market close. "
           "Black = formulas. Medians ignore the company itself. $ in millions.", None,
           COMP_COLS, [26, 8, 11, 11, 14, 13, 11, 14, 12, 13, 10, 13, 10, 11, 10, 12, 9, 11, 60])
    rows = [co] + peers
    for i, c in enumerate(rows):
        r = 5 + i
        v = comp_inputs(c)
        px, px_day = prices.get(c.ticker, (None, ""))
        cells: list[tuple[str, Any, str, str | None]] = [
            ("A", c.name, "General", None), ("B", c.ticker, "General", None),
            ("C", px, "$#,##0.00", BLUE), ("D", v["shares"], "#,##0.0", BLUE),
            ("E", f"=IFERROR(C{r}*D{r},\"n/a\")", MONEY, None),
            ("F", v["cash"], MONEY, BLUE), ("G", v["debt"], MONEY, BLUE),
            ("H", f"=IFERROR(E{r}-F{r}+G{r},\"n/a\")", MONEY, None),
            ("I", v["rev"], MONEY, BLUE), ("J", v["rev_prev"], MONEY, BLUE),
            ("K", f"=IFERROR(I{r}/J{r}-1,\"n/a\")", PCT, None),
            ("L", v["op"], MONEY, BLUE), ("M", v["da"], MONEY, BLUE),
            ("N", f"=IFERROR(L{r}+M{r},\"n/a\")", MONEY, None),
            ("O", f"=IFERROR(L{r}/I{r},\"n/a\")", PCT, None), ("P", v["ni"], MONEY, BLUE),
            ("Q", f"=IFERROR(IF(P{r}>0,E{r}/P{r},\"n/m\"),\"n/a\")", '0.0"x"', None),
            ("R", f"=IFERROR(IF(N{r}>0,H{r}/N{r},\"n/m\"),\"n/a\")", '0.0"x"', None),
            ("S", f"10-K filed {c.latest.filed} ({c.latest.url(c.cik)}); price: close {px_day}"
             if px else f"10-K filed {c.latest.filed}; price: BLANK (no market data)", "General",
             GRAY),
        ]
        for col, val, fmt, color in cells:
            cell = ws[f"{col}{r}"]
            cell.value = round(val, 3) if isinstance(val, float) else val
            cell.number_format = fmt
            cell.font = font(color, i == 0 and col in "AB")
            if val is None and col not in "AB":
                cell.value = None
        if i == 0:
            for col in "ABCDEFGHIJKLMNOPQRS":
                ws[f"{col}{r}"].fill = SEC_FILL
    last_r = 4 + len(rows)
    mr = last_r + 2
    ws[f"A{mr}"] = "Peer median (excludes the company)"
    ws[f"A{mr}"].font = font(bold=True)
    for col, fmt in (("K", PCT), ("O", PCT), ("Q", '0.0"x"'), ("R", '0.0"x"')):
        c = ws[f"{col}{mr}"]
        c.value = f"=IFERROR(MEDIAN({col}6:{col}{last_r}),\"n/a\")"
        c.number_format = fmt
        c.font = font(bold=True)
    notes = [
        ("How to read it: P/E = market cap / net income (what you pay for $1 of profit). "
        "EV/EBITDA = enterprise value / EBITDA (what you pay for the whole business, debt "
        "included, per $1 of operating cash profit)."),
        ("If the company's multiple is far above the peer median, the market expects more growth "
        "or quality; far below can mean doubts, or an opportunity. It is a range of what you'd "
        "have to believe, not a verdict."),
        "n/m = not meaningful (losses or negative EBITDA). Blank = not in the SEC data.",
    ]
    for k, t in enumerate(notes):
        c = ws[f"A{mr + 2 + k}"]
        c.value = t
        c.font = font(GRAY)


def latest_prices(tickers: list[str]) -> dict[str, tuple[float, str]]:
    """Last daily close for each ticker (read-only market data, keys from .env)."""
    try:
        from alpaca.data.enums import DataFeed
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame
        from dotenv import dotenv_values
    except ImportError:
        return {}
    from datetime import datetime as dt
    env = dotenv_values(ROOT / ".env")
    dc = StockHistoricalDataClient(env.get("ALPACA_API_KEY"), env.get("ALPACA_SECRET_KEY"))
    try:
        bars: Any = dc.get_stock_bars(StockBarsRequest(
            symbol_or_symbols=tickers, timeframe=TimeFrame.Day, feed=DataFeed.IEX,
            start=dt.now() - timedelta(days=10)))
    except Exception:  # noqa: BLE001 - prices stay blank (and say so)
        return {}
    return {s: (float(bs[-1].close), bs[-1].timestamp.date().isoformat())
            for s, bs in bars.data.items() if bs}


def load_ticker(ticker: str) -> Company:
    cik, name = cik_for(ticker)
    return load(ticker, company_facts(cik), cik, name.title() if name.isupper() else name)


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--peers")]
    peer_arg = next((a for a in argv[1:] if a.startswith("--peers")), "")
    if "--peers" in argv[1:]:
        i = argv.index("--peers")
        peer_arg = "--peers=" + (argv[i + 1] if i + 1 < len(argv) else "")
        args = [a for a in args if a != argv[i + 1]] if i + 1 < len(argv) else args
    if len(args) != 1:
        print(__doc__)
        return 2
    ticker = args[0].upper()
    co = load_ticker(ticker)
    peers = None
    prices: dict[str, tuple[float, str]] = {}
    if peer_arg:
        names = [x.strip().upper() for x in peer_arg.split("=", 1)[1].split(",") if x.strip()]
        peers = [load_ticker(x) for x in names]
        prices = latest_prices([ticker, *names])
    out = build(co, MODELS / f"{ticker}_model.xlsx", peers, prices)
    print(f"Built {out.relative_to(ROOT)}")
    print(f"Years: {', '.join(co.years)}  (10-K filed {co.latest.filed}: {co.latest.url(co.cik)})")
    print("Blanks: " + ("; ".join(co.blanks) if co.blanks else "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
