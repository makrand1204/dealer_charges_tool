"""Tests for charges.py. Run from the repo root: python -m pytest

Rates come from tests/rates_zerodha_2026.yaml, a frozen copy of rates.yaml
(Zerodha, NSE), so editing rates.yaml doesn't break the hand calculations.
Each test also sets every switch it relies on.
Expected rupee amounts are worked out by hand in the comments.
"""
import copy
import os
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

import charges

ROOT = Path(__file__).resolve().parent.parent
RATES_FILE = str(ROOT / "tests" / "rates_zerodha_2026.yaml")
BASE_RATES = charges.load_rates(RATES_FILE)
DEFAULTS = {"exchange": "NSE", "brokerage_basis": "order", "brokerage_group": "order_contract",
            "stt_rounding": "none", "equity_default": "intraday"}
HEADER = "order_id,dealer,instrument,contract,buy_sell,qty,price"


def rates(**switches):
    r = copy.deepcopy(BASE_RATES)
    r.update(DEFAULTS)
    r.update(switches)
    return r


def csv_file(tmp_path, lines, header=HEADER, name="fills.csv"):
    path = tmp_path / name
    path.write_text("\n".join([header] + lines) + "\n", encoding="utf-8")
    return path


def run(tmp_path, lines, header=HEADER, **switches):
    """Load, validate and calculate, as the CLI does. Returns (dealer table, problems)."""
    fills, problems = charges.load_fills(csv_file(tmp_path, lines, header))
    good, bad = charges.validate(fills)
    problems.update(bad)
    return charges.dealer_charges(good, rates(**switches)), problems


def cli(tmp_path, lines, out_name="report.csv"):
    """Run the CLI on these lines with the test rate card. Returns the path of the CSV it wrote."""
    out = tmp_path / out_name
    charges.main([str(csv_file(tmp_path, lines)), "--rates", RATES_FILE, "--out", str(out)])
    return out


# ---------------------------------------------------------------- hand-calculated cases

OPTIONS_3_FILLS = [
    "O1,D1,OPTIDX,NIFTY26D0826000CE,2,65,100.00",
    "O1,D1,OPTIDX,NIFTY26D0826000CE,2,65,100.50",
    "O1,D1,OPTIDX,NIFTY26D0826000CE,2,130,99.75",
]


def test_options_one_order_three_fills(tmp_path):
    # One SELL order of NIFTY options, filled in 3 pieces:
    #    65 x 100.00 =  6,500.00
    #    65 x 100.50 =  6,532.50
    #   130 x  99.75 = 12,967.50
    #   premium turnover = 26,000.00
    # Brokerage  Rs 20 flat, once per order (not 3 x 20)        = 20.00
    # STT        0.15% x 26,000 (sell side)                      = 39.00
    # Txn        0.03553% x 26,000                               =  9.2378
    # SEBI       26,000 x Rs 10 / 1,00,00,000                    =  0.026
    # Stamp      buy side only, and this is a sell               =  0.00
    # GST        18% x (20 + 9.2378 + 0.026) = 18% x 29.2638     =  5.267484
    # Total      20 + 39 + 9.2378 + 0.026 + 0 + 5.267484         = 73.531284
    table, problems = run(tmp_path, OPTIONS_3_FILLS)
    d1 = table.loc["D1"]
    assert problems == {}
    assert (d1["orders"], d1["fills"]) == (1, 3)
    assert d1["turnover"] == pytest.approx(26_000.00)
    assert d1["brokerage"] == pytest.approx(20.00)
    assert d1["stt"] == pytest.approx(39.00)
    assert d1["txn"] == pytest.approx(9.2378)
    assert d1["sebi"] == pytest.approx(0.026)
    assert d1["stamp"] == pytest.approx(0.00)
    assert d1["gst"] == pytest.approx(5.267484)
    assert d1["total"] == pytest.approx(73.531284)
    assert d1["pct_of_firm"] == pytest.approx(100.0)


def test_options_brokerage_per_fill_switch(tmp_path):
    # Same trade with brokerage_basis: fill -> Rs 20 on each of the 3 fills = 60.00
    # GST    18% x (60 + 9.2378 + 0.026) = 18% x 69.2638              = 12.467484
    # Total  60 + 39 + 9.2378 + 0.026 + 0 + 12.467484                 = 120.731284
    table, _ = run(tmp_path, OPTIONS_3_FILLS, brokerage_basis="fill")
    d1 = table.loc["D1"]
    assert d1["brokerage"] == pytest.approx(60.00)
    assert d1["gst"] == pytest.approx(12.467484)
    assert d1["total"] == pytest.approx(120.731284)


def test_futures_order_where_0_03_percent_beats_rs_20(tmp_path):
    # One BUY order of a stock future, 2 fills. Made-up small size: every real
    # futures order on 7 Dec is above Rs 66,667, where Rs 20 is the lower one.
    #   60 x 500.00 = 30,000.00
    #   40 x 500.00 = 20,000.00
    #   order value = 50,000.00
    # Brokerage  0.03% x 50,000 = 15.00, lower than Rs 20 -> 15.00
    # STT        sell side only, and this is a buy             =  0.00
    # Txn        0.00183% x 50,000                             =  0.915
    # SEBI       50,000 x Rs 10 / 1,00,00,000                  =  0.05
    # Stamp      0.002% x 50,000 (buy side)                    =  1.00
    # GST        18% x (15 + 0.915 + 0.05) = 18% x 15.965      =  2.8737
    # Total      15 + 0 + 0.915 + 0.05 + 1 + 2.8737            = 19.8387
    table, problems = run(tmp_path, [
        "O1,D1,FUTSTK,ABC26DECFUT,1,60,500.00",
        "O1,D1,FUTSTK,ABC26DECFUT,1,40,500.00",
    ])
    d1 = table.loc["D1"]
    assert problems == {}
    assert (d1["orders"], d1["fills"]) == (1, 2)
    assert d1["brokerage"] == pytest.approx(15.00)
    assert d1["stt"] == pytest.approx(0.00)
    assert d1["txn"] == pytest.approx(0.915)
    assert d1["sebi"] == pytest.approx(0.05)
    assert d1["stamp"] == pytest.approx(1.00)
    assert d1["gst"] == pytest.approx(2.8737)
    assert d1["total"] == pytest.approx(19.8387)


@pytest.mark.parametrize("basis, expected", [("order", 20.00), ("fill", 45.00)])
def test_futures_cap_applies_per_order_not_per_fill(tmp_path, basis, expected):
    # One SELL order of 3 fills, each 100 x 500.00 = 50,000.00; order value 1,50,000.
    # per order: min(0.03% x 1,50,000 = 45, 20)       = 20.00
    # per fill:  3 x min(0.03% x 50,000 = 15, 20)     = 45.00
    # STT either way: 0.05% x 1,50,000 (sell side)    = 75.00
    table, _ = run(tmp_path, ["O1,D1,FUTSTK,ABC26DECFUT,2,100,500.00"] * 3, brokerage_basis=basis)
    assert table.loc["D1", "brokerage"] == pytest.approx(expected)
    assert table.loc["D1", "stt"] == pytest.approx(75.00)


@pytest.mark.parametrize("group, orders, expected", [("order_contract", 2, 40.00), ("order", 1, 20.00)])
def test_order_covering_two_contracts(tmp_path, group, orders, expected):
    # Order O1 has a buy of contract AAA and a sell of contract BBB, each 1,00,000.
    # order_contract: two orders, each min(0.03% x 1,00,000 = 30, 20) = 20 -> 40.00
    # order:          one order,  min(0.03% x 2,00,000 = 60, 20)      -> 20.00
    table, _ = run(tmp_path, [
        "O1,D1,FUTSTK,AAA26DECFUT,1,100,1000.00",
        "O1,D1,FUTSTK,BBB26DECFUT,2,100,1000.00",
    ], brokerage_group=group)
    assert table.loc["D1", "orders"] == orders
    assert table.loc["D1", "brokerage"] == pytest.approx(expected)


@pytest.mark.parametrize("lines, unrounded, per_order", [
    # Two SELL orders of 100 x 770.00 = 77,000 -> STT 0.05% = 38.50 each.
    #   none: 77.00 | per order, 50 paise rounds up: 39 + 39 = 78
    #   (Python's round() would give 38 + 38 = 76; rounding the dealer's total would give 77)
    (["O1,D1,FUTSTK,ABC26DECFUT,2,100,770.00", "O2,D1,FUTSTK,ABC26DECFUT,2,100,770.00"], 77.00, 78),
    # One SELL order in 2 fills of 100 x 6.00 = 600 -> STT 0.30 each.
    #   The order's STT is 0.60 -> 1 (rounding each fill would give 0 + 0)
    (["O1,D1,FUTSTK,ABC26DECFUT,2,100,6.00"] * 2, 0.60, 1),
    # One SELL order: 100 x 64.07 + 100 x 5.93 = 7,000 -> STT exactly 3.50 -> 4.
    #   In floats the sum is 3.4999999999999996, which must not round down to 3.
    (["O1,D1,FUTSTK,ABC26DECFUT,2,100,64.07", "O1,D1,FUTSTK,ABC26DECFUT,2,100,5.93"], 3.50, 4),
    # One SELL fill of 1 x 78,999.99 -> STT 39.499995 (49.9995 paise) -> 39, not 40.
    (["O1,D1,FUTSTK,ABC26DECFUT,2,1,78999.99"], 39.499995, 39),
])
def test_stt_rounding(tmp_path, lines, unrounded, per_order):
    table, _ = run(tmp_path, lines, stt_rounding="none")
    assert table.loc["D1", "stt"] == pytest.approx(unrounded)
    table, _ = run(tmp_path, lines, stt_rounding="per_order")
    assert table.loc["D1", "stt"] == pytest.approx(per_order)


def test_equity_delivery_and_intraday(tmp_path):
    # D1: BUY 100 x 1,000.00 = 1,00,000, product column says delivery
    #   Brokerage 0 (free) | STT 0.1% = 100.00 | Txn 0.00307% = 3.07 | SEBI 0.10
    #   Stamp 0.015% = 15.00 | GST 18% x (0 + 3.07 + 0.10) = 0.5706
    #   Total 0 + 100 + 3.07 + 0.10 + 15 + 0.5706 = 118.7406
    # D2: SELL 100 x 1,000.00 = 1,00,000, product blank -> equity_default (intraday)
    #   Brokerage min(0.03% x 1,00,000 = 30, 20) = 20.00 | STT 0.025% = 25.00 | Txn 3.07 | SEBI 0.10
    #   Stamp 0 (sell) | GST 18% x (20 + 3.07 + 0.10) = 18% x 23.17 = 4.1706
    #   Total 20 + 25 + 3.07 + 0.10 + 0 + 4.1706 = 52.3406
    lines = ["O1,D1,EQ,INFY,1,100,1000.00,delivery", "O2,D2,EQ,INFY,2,100,1000.00,"]
    table, problems = run(tmp_path, lines, header=HEADER + ",product")
    assert problems == {}
    assert table.loc["D1", "total"] == pytest.approx(118.7406)
    assert table.loc["D2", "total"] == pytest.approx(52.3406)
    # With equity_default: delivery, D2's blank product becomes delivery:
    #   0 + STT 100.00 + 3.07 + 0.10 + stamp 0 (sell) + GST 0.5706 = 103.7406
    table, _ = run(tmp_path, lines, header=HEADER + ",product", equity_default="delivery")
    assert table.loc["D2", "total"] == pytest.approx(103.7406)


@pytest.mark.parametrize("default, stt, stamp", [("intraday", 0.00, 3.00), ("delivery", 100.00, 15.00)])
def test_equity_default_without_product_column(tmp_path, default, stt, stamp):
    # No product column at all (like today's data.csv). BUY 100 x 1,000.00 = 1,00,000:
    #   intraday: STT on sells only = 0      | stamp 0.003% = 3.00
    #   delivery: STT 0.1% on buys too = 100 | stamp 0.015% = 15.00
    table, _ = run(tmp_path, ["O1,D1,EQ,INFY,1,100,1000.00"], equity_default=default)
    assert table.loc["D1", "stt"] == pytest.approx(stt)
    assert table.loc["D1", "stamp"] == pytest.approx(stamp)


def test_product_column_any_case_and_only_for_equity(tmp_path):
    lines = [
        "O1,D1,EQ,INFY,1,100,1000.00,Delivery",         # line 2: delivery BUY 1,00,000 -> STT 0.1% = 100.00
        "O2,D1,FUTSTK,ABC26DECFUT,2,100,1000.00,NRML",  # line 3: F&O ignores product -> SELL STT 0.05% = 50.00
        "O3,D1,EQ,INFY,1,100,1000.00,margin",           # line 4: an EQ row with a product we don't know
    ]
    table, problems = run(tmp_path, lines, header=HEADER + ",Product")
    assert problems == {4: ["product 'margin' is not intraday or delivery"]}
    assert table.loc["D1", "stt"] == pytest.approx(150.00)


def test_exchange_switch_picks_the_txn_rate(tmp_path):
    # BSE: futures txn 0; options 0.0325% x (500 x 10.00 = 5,000) = 1.625
    table, _ = run(tmp_path, ["O1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00",
                              "O2,D2,OPTSTK,XYZ26DEC100CE,2,500,10.00"], exchange="BSE")
    assert table.loc["D1", "txn"] == pytest.approx(0.0)
    assert table.loc["D2", "txn"] == pytest.approx(1.625)


def test_report_outputs(tmp_path, capsys):
    # One SELL of 100 x 1,000.00 futures = 1,00,000 (0.01 crore):
    #   Brokerage min(30, 20) = 20.00 | STT 0.05% = 50.00 | Txn 1.83 | SEBI 0.10 | Stamp 0 (sell)
    #   GST 18% x (20 + 1.83 + 0.10) = 3.9474 | Total 75.8774
    out = cli(tmp_path, ["O1,D1,FUTSTK,ABC26DECFUT,2,100,1000.00"])
    printed = " ".join(capsys.readouterr().out.split())
    assert ("Orders Fills Turnover cr Brokerage STT Txn SEBI Stamp GST Total charges % of firm "
            "Dealer D1 1 1 0.01 20 50 2 0 0 4 76 100.0%") in printed
    assert ("FIRM TOTAL: Rs 75.88 = brokerage 20.00 + STT 50.00 + txn 1.83 + SEBI 0.10 + stamp 0.00 + GST 3.95 "
            "| 1 orders, 1 fills") in printed
    report = pd.read_csv(out, encoding="utf-8-sig")
    assert list(report.columns) == ["Dealer", "Orders", "Fills", "Turnover", "Brokerage", "STT", "Txn", "SEBI",
                                    "Stamp", "GST", "Total charges", "% of firm's charges"]
    row = report.iloc[0]
    assert (row["Brokerage"], row["STT"], row["Total charges"], row["% of firm's charges"]) == \
        (20.00, 50.00, 75.88, 100.00)


def test_zero_price_is_allowed(tmp_path):
    # Only a negative price is bad. D2's one fill has price 0, so its turnover is 0,
    # but the order still pays Rs 20 brokerage + 18% GST = 23.60.
    table, problems = run(tmp_path, ["O1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00",
                                     "O2,D2,OPTSTK,XYZ26DEC100CE,2,500,0"])
    assert problems == {}
    assert table.loc["D2", "turnover"] == 0
    assert table.loc["D2", "total"] == pytest.approx(23.60)


def test_percent_of_firm_shows_a_dash_when_the_firm_paid_nothing(tmp_path, capsys):
    # One futures fill at price 0: brokerage min(0.03% x 0, Rs 20) = 0 and every other
    # charge is 0, so the firm total is 0 and "% of firm" can't be worked out (0 / 0).
    table, problems = run(tmp_path, ["O1,D1,FUTSTK,ABC26DECFUT,1,100,0"])
    assert problems == {}
    assert table.loc["D1", "total"] == 0
    assert pd.isna(table.loc["D1", "pct_of_firm"])
    charges.print_table(table)
    d1_line = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("D1")][0]
    assert d1_line.endswith(" -")


# ---------------------------------------------------------------- bad rows

BAD_FILE = [
    "O1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00",      # line 2: good
    ",D2,FUTSTK,ABC26DECFUT,1,100,1000.00",        # line 3
    "O2,,FUTSTK,ABC26DECFUT,1,100,1000.00",        # line 4
    "O3,D1,FUTSTK,ABC26DECFUT,1,0,1000.00",        # line 5
    "O4,D1,FUTSTK,ABC26DECFUT,1,-5,1000.00",       # line 6
    "O5,D1,FUTSTK,ABC26DECFUT,1,1.5,1000.00",      # line 7
    "O6,D1,FUTSTK,ABC26DECFUT,1,abc,1000.00",      # line 8
    "O7,D1,FUTSTK,ABC26DECFUT,1,100,-1",           # line 9
    "O8,D1,FUTSTK,ABC26DECFUT,1,100,",             # line 10
    "O9,D1,FUTCUR,ABC26DECFUT,1,100,1000.00",      # line 11
    "O10,D1,FUTSTK,ABC26DECFUT,3,100,1000.00",     # line 12
    "O11,D1,FUTSTK,ABC26DECFUT,1,100,1,234.50",    # line 13: unquoted comma in the price
    ",,,,,,",                                      # line 14
    "O12,D2,OPTSTK,XYZ26DEC100CE,2,500,10.00",     # line 15: good
    "O13,D1,FUTSTK,ABC26DECFUT,1,100,inf",         # line 16
    "O14,D1,FUTSTK,ABC26DECFUT,1,inf,1000.00",     # line 17
]
EXPECTED_REASONS = {
    3: "order_id is missing",
    4: "dealer is missing",
    5: "qty '0' is not more than 0",
    6: "qty '-5' is not more than 0",
    7: "qty '1.5' is not a whole number",
    8: "qty 'abc' is not a number",
    9: "price '-1' is negative",
    10: "price '' is not a number",
    11: "unknown instrument 'FUTCUR'",
    12: "buy_sell is '3', not 1 (buy) or 2 (sell)",
    13: "has 8 fields, expected 7",
    14: "empty row",
    16: "price 'inf' is not a number",
    17: "qty 'inf' is not a number",
}


def test_bad_rows_are_skipped_and_reported(tmp_path):
    table, problems = run(tmp_path, BAD_FILE)
    assert sorted(problems) == sorted(EXPECTED_REASONS)
    for line, reason in EXPECTED_REASONS.items():
        assert reason in problems[line], f"line {line}: {problems[line]}"
    # The good rows give exactly the same table as a file holding only them.
    good_only, _ = run(tmp_path, [BAD_FILE[0], BAD_FILE[13]])
    pd.testing.assert_frame_equal(table, good_only)
    # D1: futures BUY 100 x 1,000 = 1,00,000
    #   20 + txn 1.83 + SEBI 0.10 + stamp 2.00 + GST 18% x 21.93 = 3.9474  -> 27.8774
    # D2: options SELL 500 x 10.00 = 5,000
    #   20 + STT 7.50 + txn 1.7765 + SEBI 0.005 + GST 18% x 21.7815 = 3.92067 -> 33.20217
    assert list(table.index) == ["D2", "D1"]  # most expensive first
    assert table.loc["D1", "total"] == pytest.approx(27.8774)
    assert table.loc["D2", "total"] == pytest.approx(33.20217)
    assert table["pct_of_firm"].sum() == pytest.approx(100.0)


def test_cli_does_not_crash_on_bad_rows(tmp_path, capsys):
    out = cli(tmp_path, BAD_FILE)
    printed = capsys.readouterr().out
    assert "WARNING: skipped 14 of 16 rows" in printed
    assert "line 13: has 8 fields, expected 7" in printed
    assert "14 bad rows skipped" in printed
    assert list(pd.read_csv(out, encoding="utf-8-sig")["Dealer"]) == ["D2", "D1"]


def test_stray_quote_only_breaks_its_own_line(tmp_path):
    table, problems = run(tmp_path, [
        "O1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00",
        'O2,D1,FUTSTK,"ABC26DECFUT,1,100,1000.00',   # line 3: the quote is never closed
        "O3,D2,FUTSTK,ABC26DECFUT,1,100,1000.00",
        "O4,D2,FUTSTK,ABC26DECFUT,1,0,1000.00",       # line 5: qty 0
    ])
    assert problems == {3: ["has 4 fields, expected 7"], 5: ["qty '0' is not more than 0"]}
    assert table.loc["D1", "fills"] == 1 and table.loc["D2", "fills"] == 1


def test_line_the_csv_reader_rejects_is_a_bad_row(tmp_path):
    # Python's csv module refuses a field longer than 131,072 characters.
    table, problems = run(tmp_path, ["O1,D1,FUTSTK," + "X" * 200_000 + ",1,100,1000.00",
                                     "O2,D1,FUTSTK,ABC26DECFUT,1,100,1000.00"])
    assert list(problems) == [2] and problems[2][0].startswith("cannot be read as CSV")
    assert table.loc["D1", "fills"] == 1


def test_bytes_that_are_not_utf8_make_a_bad_row(tmp_path):
    # A file saved in another encoding: the dealer on line 3 has a byte that isn't UTF-8.
    path = tmp_path / "fills.csv"
    path.write_bytes((HEADER + "\nO1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00\n"
                      "O2,D\xe91,FUTSTK,ABC26DECFUT,1,100,1000.00\n").encode("latin-1"))
    fills, problems = charges.load_fills(path)
    assert problems == {3: ["has characters that are not UTF-8 (save the file as CSV UTF-8)"]}
    assert list(fills["dealer"]) == ["D1"]


def test_header_case_bom_and_extra_columns(tmp_path):
    # Excel's "CSV UTF-8" adds a BOM; header case and spaces don't matter; other columns are ignored.
    path = tmp_path / "fills.csv"
    path.write_text('Order_ID, "Dealer",instrument,contract,buy_sell,QTY,price,,note\n'
                    "O1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00,,x\n", encoding="utf-8-sig")
    fills, problems = charges.load_fills(path)
    assert problems == {}
    assert list(fills.columns) == ["row"] + charges.COLUMNS
    assert fills.loc[0, "dealer"] == "D1"


def test_cli_stops_cleanly_when_every_row_is_bad(tmp_path):
    with pytest.raises(SystemExit, match="No valid rows"):
        cli(tmp_path, BAD_FILE[1:13])


def test_identical_fills_are_kept_and_noted(tmp_path, capsys):
    # Two identical rows: no trade time, so they could be two real fills. Both are charged.
    lines = ["O1,D1,OPTSTK,XYZ26DEC100CE,2,500,10.00"] * 2 + ["O2,D1,OPTSTK,XYZ26DEC100CE,1,500,10.00"]
    table, _ = run(tmp_path, lines)
    assert table.loc["D1", "fills"] == 3
    assert table.loc["D1", "turnover"] == pytest.approx(15_000.00)
    fills, _ = charges.load_fills(tmp_path / "fills.csv")
    good, _ = charges.validate(fills)
    assert charges.identical_fills(good) == [[2, 3]]
    out = cli(tmp_path, lines)
    assert "NOTE: kept 1 sets of identical fills" in capsys.readouterr().out
    assert pd.read_csv(out, encoding="utf-8-sig").loc[0, "Fills"] == 3


@pytest.mark.parametrize("text, message", [
    ("", "the file is empty"),
    ("order_id,dealer,instrument,contract,buy_sell,qty\nO1,D1,FUTSTK,ABC26DECFUT,1,100\n",
     "missing column(s) ['price']"),
    (HEADER + ",qty\nO1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00,100\n", "column(s) ['qty'] appear more than once"),
])
def test_unusable_data_file_stops_with_a_message(tmp_path, text, message):
    path = tmp_path / "fills.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match=re.escape(message)):
        charges.load_fills(path)


@pytest.mark.parametrize("edit, message", [
    (lambda r: r.update(stt_rounding="perorder"), "stt_rounding must be one of"),
    (lambda r: r.update(exchange="MCX"), "no txn_charges for exchange 'MCX'"),
    (lambda r: r["txn_charges"]["NSE"].pop("futures"), "txn_charges.NSE.futures must be a number >= 0"),
    (lambda r: r["segments"]["futures"].update(stt_sell="5e-4"), "segments.futures.stt_sell must be a number >= 0"),
    (lambda r: r["segments"]["options"].update(stamp_buy=-0.00003), "segments.options.stamp_buy must be a number >= 0"),
    (lambda r: r["segments"]["futures"]["brokerage"].pop("max"), "segments.futures.brokerage.max must be a number"),
    (lambda r: r.pop("gst_rate"), "gst_rate must be a number >= 0"),
    (lambda r: r.update(sebi_per_crore=float("nan")), "sebi_per_crore must be a number >= 0"),  # .nan in the YAML
    (lambda r: r.update(gst_rate=float("inf")), "gst_rate must be a number >= 0"),  # .inf in the YAML
])
def test_rate_card_mistakes_stop_with_a_message(tmp_path, edit, message):
    bad = copy.deepcopy(BASE_RATES)
    edit(bad)
    path = tmp_path / "rates.yaml"
    path.write_text(yaml.safe_dump(bad), encoding="utf-8")
    with pytest.raises(SystemExit, match=re.escape(message)):
        charges.load_rates(path)


def test_rates_file_that_is_not_valid_yaml(tmp_path):
    path = tmp_path / "rates.yaml"
    path.write_text("brokerage_basis order\nexchange: [NSE\n", encoding="utf-8")  # missing colon, open bracket
    with pytest.raises(SystemExit, match="cannot read the rate card"):
        charges.load_rates(path)


def test_files_that_cannot_be_read_or_written_stop_with_a_message(tmp_path):
    with pytest.raises(SystemExit, match="Cannot read"):
        charges.main([str(tmp_path / "no_such_file.csv"), "--rates", RATES_FILE])
    with pytest.raises(SystemExit, match="Cannot read"):  # a folder instead of a file
        charges.main([str(tmp_path), "--rates", RATES_FILE])
    with pytest.raises(SystemExit, match="Cannot write"):
        cli(tmp_path, ["O1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00"], out_name="no_such_folder/report.csv")


def test_cli_survives_a_console_that_cannot_show_the_rupee_sign(tmp_path):
    # Git Bash and redirected output use cp1252 on Windows, which has no rupee sign.
    path = csv_file(tmp_path, ["O1,D1,FUTSTK,ABC26DECFUT,1,100,1000.00", "O2,D1,FUTSTK,ABC26DECFUT,1,100,₹1000.00"])
    result = subprocess.run(
        [sys.executable, str(ROOT / "charges.py"), str(path), "--rates", RATES_FILE, "--out", str(tmp_path / "r.csv")],
        capture_output=True, text=True, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
    assert result.returncode == 0, result.stderr
    assert "line 3: price" in result.stdout


# ---------------------------------------------------------------- the real day

def test_live_rates_yaml_is_a_valid_rate_card():
    # The tests use a frozen copy, so check the file the tool really reads, too.
    charges.load_rates(ROOT / "rates.yaml")  # stops with SystemExit if anything is wrong


def test_real_data_matches_independent_estimate():
    # 2026-12-09: a separate script on the raw xlsx put the
    # statutory charges (everything except brokerage and its GST) at Rs 3,70,035.46
    # (exactly 3,70,035.4636; adding the paise-rounded parts gives .47).
    fills, problems = charges.load_fills(ROOT / "data.csv")
    good, bad = charges.validate(fills)
    assert problems == {} and bad == {}
    r = rates()
    t = charges.dealer_charges(good, r).sum()
    assert (t["fills"], t["orders"]) == (781, 508)
    statutory = t["stt"] + t["txn"] + t["sebi"] + t["stamp"] + r["gst_rate"] * (t["txn"] + t["sebi"])
    assert statutory == pytest.approx(370_035.4636, abs=0.001)
