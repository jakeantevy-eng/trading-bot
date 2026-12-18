"""Builders for the fund's files: the pitch deck (.pptx), the weekly portfolio summary (.xlsx),
and the research week's status updates.

    uv run python -m trading_bot.company.deck pitch 2026-12-18-ATLC     # research/decks/<id>.pptx
    uv run python -m trading_bot.company.deck summary                   # research/fund/portfolio-summary.xlsx
    uv run python -m trading_bot.company.deck status 2026-W52 model done 100 "Model built" SRC...
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from trading_bot.company import fund
from trading_bot.company.roles import ROOT

NAVY, GOLD, WHITE, GRAY = "0F1C3F", "D4AD55", "FFFFFF", "5B6685"


def _rgb(h: str) -> Any:
    from pptx.dml.color import RGBColor
    return RGBColor.from_string(h)


def pitch_deck(p: dict[str, Any], out: Path) -> Path:
    """Navy and gold deck with the logo: one slide per pitch slide, sheets as real tables."""
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    logo = ROOT / "company" / "brand" / "mark.png"

    def text(slide: Any, x: float, y: float, w: float, h: float, t: str, size: int,
             color: str = NAVY, bold: bool = False) -> Any:
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        r = tf.paragraphs[0].add_run()
        r.text = t
        r.font.size, r.font.bold, r.font.color.rgb = Pt(size), bold, _rgb(color)
        return tf

    for n, s in enumerate(p["slides"], 1):
        sl = prs.slides.add_slide(blank)
        bar = sl.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.7))
        bar.fill.solid()
        bar.fill.fore_color.rgb = _rgb(NAVY)
        bar.line.fill.background()
        if logo.exists():
            sl.shapes.add_picture(str(logo), Inches(0.25), Inches(0.1), height=Inches(0.5))
        text(sl, 0.9, 0.13, 7, 0.5, "SWIFT & STEADY CAPITAL", 16, GOLD, True)
        text(sl, 9.0, 0.15, 4.0, 0.5, f"{p['ticker']} · {n} / {len(p['slides'])}", 14, "CFD6EA")
        text(sl, 0.6, 0.9, 12, 0.4, str(s.get("k", "")), 12, "9A7726", True)
        text(sl, 0.6, 1.2, 12.2, 0.9, s["h"], 28, NAVY, True)
        if s.get("sheet"):
            sh = s["sheet"]
            rows, cols = len(sh["rows"]) + 1, len(sh["cols"])
            tbl = sl.shapes.add_table(rows, cols, Inches(0.6), Inches(2.2), Inches(12.1),
                                      Inches(0.42 * rows)).table
            for c, h in enumerate(sh["cols"]):
                tbl.cell(0, c).text = str(h)
            for r, row in enumerate(sh["rows"], 1):
                for c, v in enumerate(row):
                    cell = tbl.cell(r, c)
                    cell.text = str(v)
                    if [r - 1, c] == list(sh.get("hl", [])):
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = _rgb("FBF3E0")
            src = sh.get("src") or s.get("src", "")
        else:
            tf = text(sl, 0.6, 2.2, 7.4, 3.5, "", 18)
            for k, line in enumerate(s.get("p", [])):
                par = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
                r = par.add_run()
                r.text = "• " + line
                r.font.size, r.font.color.rgb = Pt(18), _rgb("2C3756")
            for k, (val, lab) in enumerate(s.get("t", [])[:4]):
                x = 0.6 + k * 3.1
                box = sl.shapes.add_shape(1, Inches(x), Inches(5.5), Inches(2.9), Inches(1.1))
                box.fill.solid()
                box.fill.fore_color.rgb = _rgb(NAVY if k == 0 else "F4F6FB")
                box.line.fill.background()
                text(sl, x + 0.15, 5.55, 2.6, 0.6, str(val), 24, WHITE if k == 0 else NAVY, True)
                text(sl, x + 0.15, 6.1, 2.6, 0.4, str(lab), 12, "C9D1E6" if k == 0 else GRAY)
            src = s.get("src", "")
        text(sl, 0.6, 6.85, 12.2, 0.4, "Source: " + src, 10, GRAY)
        sl.notes_slide.notes_text_frame.text = "\n".join(f"{w.title()}: {t}"
                                                         for w, t in s.get("lines", []))
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    return out


def portfolio_summary(out: Path = fund.FUND / "portfolio-summary.xlsx") -> Path:
    """Holdings, weights, returns vs SPY and sectors, with visible formulas and the color
    code (blue = typed in, black = formula), so Jake can practice Excel on his own fund."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    st = fund.status()
    lots = fund.read_portfolio()
    wb = Workbook()
    ws = wb.active
    ws.title = "Portfolio"
    blue, bold = Font(name="Arial", color="0000FF"), Font(name="Arial", bold=True)
    head = PatternFill("solid", fgColor="1F2A44")
    ws["A1"] = f"Swift & Steady model portfolio, {st['as_of']} (paper, records not trades)"
    ws["A1"].font = Font(name="Arial", bold=True, size=13)
    ws["A2"] = "Blue = typed in (shares, cost, today's price). Black = formulas. Click a black cell to read its formula."
    cols = ["Ticker", "Sector", "Shares", "Cost per share", "Price now", "Value", "Weight",
            "Return", "Gain ($)"]
    for c, h in enumerate(cols, 1):
        cell = ws.cell(4, c, h)
        cell.font, cell.fill = Font(name="Arial", bold=True, color="FFFFFF"), head
    hold = fund.holdings(lots)
    prices = {t: st["weights"][t] * st["value"] / q for t, q in hold.items() if q and t in st["weights"]}
    r = 5
    for t, q in hold.items():
        cost = sum(x.shares * x.cost for x in lots if x.ticker == t and x.shares > 0)
        buys = sum(x.shares for x in lots if x.ticker == t and x.shares > 0)
        ws.cell(r, 1, t)
        ws.cell(r, 2, st["sectors"].get(t, ""))
        for c, v, fmt in ((3, q, "#,##0.000"), (4, cost / buys if buys else 0, "$#,##0.00"),
                          (5, prices.get(t, 0), "$#,##0.00")):
            cell = ws.cell(r, c, round(v, 4))
            cell.font, cell.number_format = blue, fmt
        ws.cell(r, 6, f"=C{r}*E{r}").number_format = "$#,##0"
        ws.cell(r, 7, f"=F{r}/$F${4 + len(hold) + 1}").number_format = "0.0%"
        ws.cell(r, 8, f"=E{r}/D{r}-1").number_format = "0.0%"
        ws.cell(r, 9, f"=(E{r}-D{r})*C{r}").number_format = "$#,##0;($#,##0)"
        r += 1
    ws.cell(r, 1, "Total").font = bold
    ws.cell(r, 6, f"=SUM(F5:F{r - 1})").number_format = "$#,##0"
    ws.cell(r, 7, f"=SUM(G5:G{r - 1})").number_format = "0.0%"
    ws.cell(r + 2, 1, "Started with").font = bold
    c = ws.cell(r + 2, 6, fund.mandate()["start_value"])
    c.font, c.number_format = blue, "$#,##0"
    ws.cell(r + 3, 1, "Return since start").font = bold
    ws.cell(r + 3, 6, f"=F{r}/F{r + 2}-1").number_format = "0.00%"
    ws.cell(r + 4, 1, "SPY over the same dates (total return)").font = bold
    c = ws.cell(r + 4, 6, round(st["spy_pct"], 6))
    c.font, c.number_format = blue, "0.00%"
    ws.cell(r + 5, 1, "Ahead (+) or behind (-) SPY").font = bold
    ws.cell(r + 5, 6, f"=F{r + 3}-F{r + 4}").number_format = "+0.00%;-0.00%"
    for col, w in zip("ABCDEFGHI", (12, 18, 12, 14, 12, 14, 10, 10, 12), strict=True):
        ws.column_dimensions[col].width = w
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def set_status(week: str, step_key: str, status: str, pct: int, note: str,
               sources: list[str], files: list[str] | None = None, who: str = "",
               **top: Any) -> Path:
    """Update one step of a research week (used by the GitHub steps and the app)."""
    from trading_bot.app.views_fund import PIPE, STATUSES, blank_status
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    f = PIPE / week / "status.json"
    st = json.loads(f.read_text()) if f.exists() else blank_status(week)
    for s in st["steps"]:
        if s["key"] == step_key:
            s.update(status=status, pct=int(pct), note=note, sources=sources,
                     files=files or s.get("files", []),
                     updated=datetime.now().isoformat(timespec="minutes"))
            if who:
                s["who"] = who
    st.update(top)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, indent=1))
    return f


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[1] == "pitch":
        from trading_bot.app import pitch
        p = pitch.load(argv[2])
        print(pitch_deck(p, fund.RESEARCH / "decks" / f"{p['id']}.pptx"))
    elif len(argv) >= 2 and argv[1] == "summary":
        print(portfolio_summary())
    elif len(argv) >= 7 and argv[1] == "status":
        print(set_status(argv[2], argv[3], argv[4], int(argv[5]), argv[6], argv[7:]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
