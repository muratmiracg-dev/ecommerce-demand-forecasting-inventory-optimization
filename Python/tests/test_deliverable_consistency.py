"""The Excel workbook and both decks must show the figures in the current Data/ files.

They are built with a tool outside this repository, so the pipeline changes in #20 and #21
(back-test RMSE, recursive back test) refreshed Data/, SQLite and the PDF but left the
workbook and decks on an earlier policy: TRY 5.3M "for 10 SKUs" instead of TRY 6.2M across
42 SKUs (13 to order now), 15.7% instead of 16.1% WAPE, and a different top-order list.
This test reads the deliverables with the standard library and compares them with Data/.
"""

import csv
import posixpath
import re
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKBOOK = ROOT / "Excel" / "Ecommerce_Demand_Inventory_Scenario_Planner.xlsx"
DECKS = {
    "en": ROOT
    / "Presentation"
    / "Ecommerce_Demand_Forecasting_Inventory_Optimization_Professional_Deck_EN.pptx",
    "tr": ROOT
    / "Presentation"
    / "E_Ticaret_Talep_Tahmini_Stok_Optimizasyonu_Profesyonel_Sunum_TR.pptx",
}
NS = {
    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "r": "http://schemas.openxmlformats.org/package/2006/relationships",
}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _csv(name: str) -> list[dict[str, str]]:
    with open(ROOT / "Data" / name, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _same(cell, expected: str) -> bool:
    if expected in ("True", "False"):
        return cell == expected
    try:
        return abs(float(cell) - float(expected)) <= 1e-9 * max(
            1.0, abs(float(expected))
        )
    except (TypeError, ValueError):
        return cell == expected


def _column(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


@pytest.fixture(scope="module")
def sheets() -> dict[str, dict[str, str]]:
    """Cell values (cached values for formulas) of every worksheet, by sheet name."""
    with zipfile.ZipFile(WORKBOOK) as book:
        workbook = ElementTree.fromstring(book.read("xl/workbook.xml"))
        rels = ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        targets = {
            rel.get("Id"): rel.get("Target").lstrip("/")
            for rel in rels.findall("r:Relationship", NS)
        }
        result = {}
        for sheet in workbook.find("x:sheets", NS):
            xml = ElementTree.fromstring(book.read(targets[sheet.get(REL)]))
            cells = {}
            for cell in xml.iter(f"{{{NS['x']}}}c"):
                value = cell.find("x:v", NS)
                if value is not None:
                    text = value.text or ""
                    cells[cell.get("r")] = (
                        {"1": "True", "0": "False"}[text]
                        if cell.get("t") == "b"
                        else text
                    )
            result[sheet.get("name")] = cells
    return result


def _assert_table(
    cells: dict[str, str], rows: list[list[str]], first_row: int = 6, first_col: int = 0
) -> None:
    for r, row in enumerate(rows):
        for c, expected in enumerate(row):
            coord = f"{_column(first_col + c)}{first_row + r}"
            assert _same(cells.get(coord), expected), (
                coord,
                cells.get(coord),
                expected,
            )


def test_workbook_tables_match_data(sheets) -> None:
    rep = _csv("replenishment_recommendations.csv")
    columns = [
        "SKU",
        "ProductName",
        "Category",
        "SupplierName",
        "ChampionModel",
        "ChampionWAPE",
        "TargetServiceLevel",
        "LeadTimeDays",
        "AverageWeeklyForecastUnits",
        "AnnualForecastUnits",
        "CurrentOnHand",
        "OnOrderUnits",
        "InventoryPosition",
        "ProjectedWeeksOfSupply",
        "SafetyStockUnits",
        "ReorderPointUnits",
        "EOQUnits",
        "RecommendedOrderQty",
        "RecommendedInvestmentTRY",
        "ForecastRevenueTRY",
        "Action",
    ]
    _assert_table(sheets["Replenishment"], [[row[c] for c in columns] for row in rep])
    champions = [
        row for row in _csv("model_comparison.csv") if row["ChampionFlag"] == "True"
    ]
    _assert_table(
        sheets["Forecast Accuracy"],
        [
            [row[c] for c in ["SKU", "Model", "MAE", "WAPE", "Bias", "ChampionFlag"]]
            for row in champions
        ],
    )
    counts = Counter(row["Model"] for row in champions)
    for i, model in enumerate(
        ["Gradient Boosting", "Seasonal Naive", "8-Week Moving Average"]
    ):
        assert sheets["Forecast Accuracy"][f"H{6 + i}"] == model
        assert _same(sheets["Forecast Accuracy"][f"I{6 + i}"], str(counts[model]))
    _assert_table(
        sheets["Product Portfolio"],
        [list(row.values()) for row in _csv("sku_performance.csv")],
    )
    _assert_table(
        sheets["Forecast Data"],
        [list(row.values()) for row in _csv("forecast_monthly.csv")],
    )
    scenarios = _csv("scenario_summary.csv")
    header = [sheets["Scenario Data"][f"{_column(c)}5"] for c in range(11)]
    _assert_table(
        sheets["Scenario Data"], [[row[h] for h in header] for row in scenarios]
    )
    planner = [
        "Scenario",
        "ForecastRevenueTRY",
        "RecommendedInvestmentTRY",
        "RecommendedOrderUnits",
        "SKUsToOrder",
        "AverageWeeksOfSupply",
    ]
    _assert_table(
        sheets["Scenario Planner"],
        [[row[c] for c in planner] for row in scenarios],
        7,
        5,
    )
    _assert_table(
        sheets["Monthly Performance"],
        [list(row.values()) for row in _csv("monthly_performance.csv")],
    )
    _assert_table(
        sheets["Supplier Scorecard"],
        [list(row.values()) for row in _csv("supplier_scorecard.csv")],
    )


def test_workbook_headline_figures_match_data(sheets) -> None:
    rep = _csv("replenishment_recommendations.csv")
    champions = [
        row for row in _csv("model_comparison.csv") if row["ChampionFlag"] == "True"
    ]
    wape = sum(float(row["WAPE"]) for row in champions) / len(champions)
    base = next(
        row for row in _csv("scenario_summary.csv") if row["Scenario"] == "Base"
    )
    dashboard = sheets["Executive Dashboard"]
    revenue = sum(
        float(row["ForecastRevenueTRY"]) for row in _csv("forecast_monthly.csv")
    )
    assert _same(dashboard["D6"], str(revenue / 1e6))
    assert _same(dashboard["G6"], str(wape))
    assert _same(
        dashboard["J6"],
        str(sum(float(row["RecommendedInvestmentTRY"]) for row in rep) / 1e6),
    )
    assert _same(dashboard["J6"], str(float(base["RecommendedInvestmentTRY"]) / 1e6))
    order_now = sum(row["Action"] == "ORDER NOW" for row in rep)
    assert f"action on {order_now} SKUs" in dashboard["A32"]
    assert f"averages {wape * 100:.1f}% WAPE" in dashboard["A32"]
    planner = sheets["Scenario Planner"]
    assert planner["B6"] == "Base"
    assert _same(planner["B17"], str(float(base["RecommendedInvestmentTRY"]) / 1e6))
    assert _same(planner["B20"], base["SKUsToOrder"])
    assert all(sheets["Checks"][f"E{row}"] == "PASS" for row in range(6, 13))


def _deck(lang: str) -> list[tuple[str, list[list[float]]]]:
    """Text and chart series values of every slide, in slide order."""
    with zipfile.ZipFile(DECKS[lang]) as deck:
        names = sorted(
            (
                n
                for n in deck.namelist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)
            ),
            key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()),
        )
        slides = []
        for name in names:
            xml = ElementTree.fromstring(deck.read(name))
            text = " | ".join(
                "".join(t.text or "" for t in p.iter(f"{{{NS['a']}}}t"))
                for p in xml.iter(f"{{{NS['a']}}}p")
            )
            rels_name = name.replace("slides/", "slides/_rels/") + ".rels"
            charts = []
            if rels_name in deck.namelist():
                rels = ElementTree.fromstring(deck.read(rels_name))
                for rel in rels.findall("r:Relationship", NS):
                    if rel.get("Type").endswith("/chart"):
                        target = posixpath.normpath(
                            posixpath.join(posixpath.dirname(name), rel.get("Target"))
                        )
                        chart = ElementTree.fromstring(deck.read(target))
                        for ser in chart.iter(f"{{{NS['c']}}}ser"):
                            charts.append(
                                [
                                    float(v.text)
                                    for v in ser.find("c:val", NS).iter(
                                        f"{{{NS['c']}}}v"
                                    )
                                ]
                            )
            slides.append((text, charts))
    return slides


def _money(value: float, lang: str) -> str:
    return f"{'₺' if lang == 'tr' else 'TRY '}{value / 1e6:.1f}M"


@pytest.mark.parametrize("lang", sorted(DECKS))
def test_deck_figures_match_data(lang: str) -> None:
    slides = _deck(lang)
    scenarios = _csv("scenario_summary.csv")
    base = next(row for row in scenarios if row["Scenario"] == "Base")
    rep = _csv("replenishment_recommendations.csv")
    champions = [
        row for row in _csv("model_comparison.csv") if row["ChampionFlag"] == "True"
    ]
    wape = f"{sum(float(row['WAPE']) for row in champions) / len(champions) * 100:.1f}%"
    investment = _money(float(base["RecommendedInvestmentTRY"]), lang)
    revenue = _money(float(base["ForecastRevenueTRY"]), lang)
    actions = Counter(row["Action"] for row in rep)

    summary, _ = slides[1]
    for figure in (
        revenue,
        wape,
        investment,
        f"{base['SKUsWithOrder']} SKU",
        f"{base['SKUsToOrder']} ",
    ):
        assert figure in summary, figure
    model_text, model_charts = slides[10]
    assert wape in model_text
    by_model: dict[str, list[float]] = {}
    for row in _csv("model_comparison.csv"):
        by_model.setdefault(row["Model"], []).append(float(row["WAPE"]))
    wapes = sorted(sum(values) / len(values) for values in by_model.values())
    assert model_charts == [[pytest.approx(w * 100, abs=1e-6) for w in wapes]]
    monthly: dict[str, float] = {}
    for row in _csv("forecast_monthly.csv"):
        monthly[row["YearMonth"]] = monthly.get(row["YearMonth"], 0.0) + float(
            row["ForecastUnits"]
        )
    assert slides[11][1] == [
        [pytest.approx(monthly[m] / 1000, abs=1e-6) for m in sorted(monthly)]
    ]
    assert "RMSE" in slides[12][0]
    assert (
        f"ORDER NOW: {actions['ORDER NOW']}  •  MONITOR: {actions['MONITOR']}  •  HEALTHY: {actions['HEALTHY']}"
        in slides[13][0]
    )
    top = sorted(
        (row for row in rep if row["Action"] == "ORDER NOW"),
        key=lambda r: -float(r["RecommendedInvestmentTRY"]),
    )[:8]
    plan_text, plan_charts = slides[14]
    assert plan_charts == [
        [
            pytest.approx(float(r["RecommendedInvestmentTRY"]) / 1e6, abs=1e-6)
            for r in top
        ]
    ]
    assert all(row["SKU"] in plan_text for row in top)
    scenario_text, scenario_charts = slides[16]
    assert scenario_charts == [
        [
            pytest.approx(float(r["ForecastRevenueTRY"]) / 1e6, abs=1e-6)
            for r in scenarios
        ],
        [
            pytest.approx(float(r["RecommendedInvestmentTRY"]) / 1e6, abs=1e-6)
            for r in scenarios
        ],
    ]
    assert investment in scenario_text
    assert f"{base['SKUsToOrder']} ORDER NOW SKU" in slides[18][0]
