"""Research desk model builder: picks the right SEC numbers, leaves blanks blank, writes formulas."""

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build_model", ROOT / "research_desk" / "build_model.py")
assert spec and spec.loader
bm = importlib.util.module_from_spec(spec)
sys.modules["build_model"] = bm
spec.loader.exec_module(bm)

ENDS = [("2023-10-01", "2024-09-30"), ("2024-10-01", "2025-09-30"), ("2025-10-01", "2026-09-30")]
NEW, OLD = "0000000001-26-000001", "0000000001-25-000001"


def dur(val: float, i: int, accn: str = NEW) -> dict[str, Any]:
    s, e = ENDS[i]
    return {"start": s, "end": e, "val": val, "accn": accn, "form": "10-K",
            "filed": "2026-11-01" if accn == NEW else "2025-11-01"}


def inst(val: float, end: str, accn: str = NEW) -> dict[str, Any]:
    return {"end": end, "val": val, "accn": accn, "form": "10-K",
            "filed": "2026-11-01" if accn == NEW else "2025-11-01"}


def facts() -> dict[str, Any]:
    m = 1e6
    d: dict[str, list[dict[str, Any]]] = {
        "RevenueFromContractWithCustomerExcludingAssessedTax": [dur(100 * m, i) for i in range(3)],
        "CostOfGoodsAndServicesSold": [dur(60 * m, i) for i in range(3)],
        "ResearchAndDevelopmentExpense": [dur(10 * m, i) for i in range(3)],
        # SG&A only as two pieces: the builder must add them.
        "SellingAndMarketingExpense": [dur(5 * m, i) for i in range(3)],
        "GeneralAndAdministrativeExpense": [dur(3 * m, i) for i in range(3)],
        "OperatingIncomeLoss": [dur(20 * m, i) for i in range(3)],
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest":
            [dur(21 * m, i) for i in range(3)],
        "IncomeTaxExpenseBenefit": [dur(4 * m, i) for i in range(3)],
        "NetIncomeLoss": [dur(17 * m, i) for i in range(3)],
        "Assets": [inst(500 * m, "2025-09-30"), inst(520 * m, "2026-09-30"),
                   inst(480 * m, "2024-09-30", OLD)],
        "AssetsCurrent": [inst(200 * m, e) for e in ("2025-09-30", "2026-09-30")]
        + [inst(190 * m, "2024-09-30", OLD)],
        "CashAndCashEquivalentsAtCarryingValue": [inst(50 * m, e) for e in ("2025-09-30",
                                                                           "2026-09-30")],
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents":
            [inst(50 * m, e) for e in ("2023-09-30", "2024-09-30", "2025-09-30", "2026-09-30")],
        "NetCashProvidedByUsedInOperatingActivities": [dur(30 * m, i) for i in range(3)],
        "PaymentsToAcquirePropertyPlantAndEquipment": [dur(8 * m, i) for i in range(3)],
    }
    us = {t: {"units": {"USD": rows}} for t, rows in d.items()}
    dei = {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
        inst(1000 * m, "2026-10-20"), inst(500 * m, "2026-10-20")]}}}
    return {"facts": {"us-gaap": us, "dei": dei}}


def test_load_picks_numbers_and_works_out_the_rest() -> None:
    co = bm.load("TEST", facts(), 1, "Test Co")
    assert co.years == ["FY2024", "FY2025", "FY2026"]
    assert co.data["sga"] == [8.0, 8.0, 8.0]            # 5 + 3 added together
    assert co.data["opx"] == [2.0, 2.0, 2.0]            # 40 - 10 - 8 - 20
    assert co.data["nonop"] == [1.0, 1.0, 1.0]          # 21 - 20
    assert co.data["capex"] == [-8.0, -8.0, -8.0]       # shown as cash out
    assert co.data["assets"][0] == 480.0                # oldest year from the older 10-K
    assert co.data["cash"][0] is None                   # not in the data: stays blank
    assert co.cover_shares == 1500.0                    # two share classes added
    assert co.latest.end == "2026-09-30"


def test_workbook_has_tabs_formulas_and_lists_blanks(tmp_path: Path) -> None:
    co = bm.load("TEST", facts(), 1, "Test Co")
    out = bm.build(co, tmp_path / "TEST_model.xlsx")
    wb = load_workbook(out)
    assert wb.sheetnames == ["Start Here", "Income Statement", "Balance Sheet", "Cash Flow",
                             "Ratios", "DCF", "Learn"]
    inc = wb["Income Statement"]
    assert inc["B5"].value == 100.0 and inc["B7"].value == "=B5-B6"
    assert "edgar/data/1/" in str(inc["A3"].value)
    assert "filed 2026-11-01" in str(inc["A2"].value)
    assert all(inc.cell(row=r, column=5).value for r in range(5, inc.max_row + 1)
               if inc.cell(row=r, column=2).value is not None)   # a note on every line
    start = "\n".join(str(c.value) for c in wb["Start Here"]["A"] if c.value)
    assert "learning file, not a recommendation" in start
    assert "Balance Sheet: Inventories" in start                   # a blank is listed
    assert wb["DCF"]["B11"].value is None                          # no made-up share price
    facts_file = json.loads((tmp_path / "TEST_facts.json").read_text())
    assert facts_file["rev"] == 100.0 and facts_file["cells"]["rev"] == "Income Statement D5"
