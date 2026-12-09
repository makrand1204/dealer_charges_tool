"""Dealer-wise trading charges for one day of trades.

Usage:
    python charges.py data.csv [--rates rates.yaml] [--out report.csv]

Reads the anonymized fills (one row per fill), works out brokerage, STT,
exchange transaction charges, SEBI fees, stamp duty and GST with the rates in
rates.yaml, and prints one row per dealer, most expensive first.
Bad rows are skipped and listed with their line numbers, never dropped silently.
P&L is out of scope. Amounts are rounded only when printed or written.
"""
import argparse
import csv
import math

import numpy as np
import pandas as pd
import yaml

CRORE = 10_000_000

# Instrument Name in the trade sheet -> rate-card segment.
# EQ is split into eq_intraday / eq_delivery by segments() below.
SEGMENT_OF = {
    "FUTSTK": "futures",
    "FUTIDX": "futures",
    "OPTSTK": "options",
    "OPTIDX": "options",
    "EQ": "equity",
}

# Allowed values of the switches in rates.yaml.
SWITCHES = {
    "brokerage_basis": ["order", "fill"],
    "brokerage_group": ["order", "order_contract"],
    "stt_rounding": ["none", "per_order"],
    "equity_default": ["intraday", "delivery"],
}

COLUMNS = ["order_id", "dealer", "instrument", "contract", "buy_sell", "qty", "price"]  # "product" is optional
CHARGES = ["brokerage", "stt", "txn", "sebi", "stamp", "gst"]


def load_rates(path):
    with open(path, encoding="utf-8") as fh:
        rates = yaml.safe_load(fh)
    for name, allowed in SWITCHES.items():
        if rates.get(name) not in allowed:
            raise SystemExit(f"{path}: {name} must be one of {allowed}, got {rates.get(name)!r}")
    if rates.get("exchange") not in rates["txn_charges"]:
        raise SystemExit(f"{path}: no txn_charges for exchange {rates.get('exchange')!r}")
    return rates


def load_fills(path):
    """Read data.csv as text. Returns (fills, problems).

    `row` is the line number in the file (the header is line 1). Lines that
    can't be split into the right columns go straight into `problems`, a dict
    of {line number: [reasons]}.
    """
    records, problems = [], {}
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.reader(fh)
        header = [h.strip() for h in next(reader, [])]
        missing = [c for c in COLUMNS if c not in header]
        if missing:
            raise SystemExit(f"{path}: missing column(s) {missing}")
        for fields in reader:
            if not any(x.strip() for x in fields):
                problems[reader.line_num] = ["empty row"]
            elif len(fields) != len(header):
                problems[reader.line_num] = [f"has {len(fields)} fields, expected {len(header)}"]
            else:
                records.append([reader.line_num] + [x.strip() for x in fields])
    return pd.DataFrame(records, columns=["row"] + header), problems


def validate(fills):
    """Check every row. Returns (good rows with numeric columns, problems).

    A row with any problem is left out of every total; `problems` says why.
    """
    f = fills.copy()
    for col in ["order_id", "dealer", "instrument"]:
        f[col] = f[col].fillna("").astype(str).str.strip()
    for col in ["buy_sell", "qty", "price"]:
        f[col] = pd.to_numeric(f[col], errors="coerce").astype(float)  # text -> NaN

    # (column, rows that fail, reason); {!r} is filled with the value as written in the file
    checks = [
        ("order_id", f["order_id"] == "", "order_id is missing"),
        ("dealer", f["dealer"] == "", "dealer is missing"),
        ("instrument", ~f["instrument"].isin(list(SEGMENT_OF)), "unknown instrument {!r}"),
        ("buy_sell", ~f["buy_sell"].isin([1, 2]), "buy_sell is {!r}, not 1 (buy) or 2 (sell)"),
        ("qty", ~np.isfinite(f["qty"]), "qty {!r} is not a number"),
        ("qty", f["qty"] <= 0, "qty {!r} is not more than 0"),
        ("qty", f["qty"] % 1 > 0, "qty {!r} is not a whole number"),
        ("price", ~np.isfinite(f["price"]), "price {!r} is not a number"),
        ("price", f["price"] < 0, "price {!r} is negative"),
    ]
    if "product" in f.columns:
        f["product"] = f["product"].fillna("").astype(str).str.strip().str.lower()
        checks.append(("product", ~f["product"].isin(["", "intraday", "delivery"]),
                       "product {!r} is not intraday or delivery"))

    problems = {}
    bad = pd.Series(False, index=f.index)
    for col, mask, reason in checks:
        for line, raw in zip(f.loc[mask, "row"], fills.loc[mask, col]):
            problems.setdefault(int(line), []).append(reason.format(raw))
        bad |= mask
    return f[~bad], problems


def identical_fills(fills):
    """Groups of line numbers whose rows are identical in every column.

    data.csv has no trade time, so a repeat fill and a copied row look the same.
    They are kept and counted; this is only used to print a note.
    """
    cols = [c for c in fills.columns if c != "row"]
    dups = fills[fills.duplicated(cols, keep=False)]
    groups = [list(g["row"]) for _, g in dups.groupby(cols, dropna=False)]
    return sorted(groups)


def segments(fills, rates):
    """Rate-card segment of each fill: futures, options, eq_intraday or eq_delivery."""
    seg = fills["instrument"].map(SEGMENT_OF)
    if "product" in fills.columns:
        product = fills["product"].replace("", rates["equity_default"])
    else:
        product = rates["equity_default"]
    return seg.where(seg != "equity", "eq_" + product)


def brokerage(segment, value, rates):
    """Brokerage on one executed order (or one fill) worth `value` rupees."""
    b = rates["segments"][segment]["brokerage"]
    if "flat" in b:
        return b["flat"]
    return min(value * b["pct"], b["max"])


def rate(f, rates, name):
    """The rate-card value `name` (e.g. "stt_sell") for each fill's segment."""
    return f["segment"].map(lambda s: rates["segments"][s][name])


def fill_charges(fills, rates):
    """Charges that are a percentage of value, worked out on each fill."""
    f = fills.copy()
    f["segment"] = segments(f, rates)
    f["value"] = f["qty"] * f["price"]
    sell = f["buy_sell"] == 2
    f["stt"] = f["value"] * rate(f, rates, "stt_sell").where(sell, rate(f, rates, "stt_buy"))
    f["txn"] = f["value"] * f["segment"].map(rates["txn_charges"][rates["exchange"]])
    f["sebi"] = f["value"] * rates["sebi_per_crore"] / CRORE
    f["stamp"] = f["value"] * rate(f, rates, "stamp_buy").where(~sell, 0)
    # Only used when brokerage_basis is "fill".
    f["fill_brokerage"] = [brokerage(s, v, rates) for s, v in zip(f["segment"], f["value"])]
    return f


def round_half_up(x):
    """Nearest rupee; 50 paise or more rounds up (Python's round() would round 0.5 to even).
    round(x, 4) first so float noise such as 39.4999999 still counts as 39.50."""
    return math.floor(round(x, 4) + 0.5)


def order_charges(f, rates):
    """One row per executed order, with its brokerage and STT."""
    key = ["order_id", "contract"] if rates["brokerage_group"] == "order_contract" else ["order_id"]
    orders = f.groupby(["dealer", "segment"] + key, as_index=False, dropna=False).agg(
        value=("value", "sum"), stt=("stt", "sum"), fill_brokerage=("fill_brokerage", "sum"))
    if rates["brokerage_basis"] == "order":
        orders["brokerage"] = [brokerage(s, v, rates) for s, v in zip(orders["segment"], orders["value"])]
    else:
        orders["brokerage"] = orders["fill_brokerage"]
    if rates["stt_rounding"] == "per_order":
        orders["stt"] = orders["stt"].map(round_half_up)
    return orders


def dealer_table(f, orders, rates):
    """One row per dealer, most expensive first. Nothing is rounded here."""
    by_fill = f.groupby("dealer", dropna=False).agg(
        fills=("value", "size"), turnover=("value", "sum"),
        txn=("txn", "sum"), sebi=("sebi", "sum"), stamp=("stamp", "sum"))
    by_order = orders.groupby("dealer", dropna=False).agg(
        orders=("value", "size"), brokerage=("brokerage", "sum"), stt=("stt", "sum"))
    t = by_fill.join(by_order)
    t["gst"] = rates["gst_rate"] * (t["brokerage"] + t["txn"] + t["sebi"])
    t["total"] = t[CHARGES].sum(axis=1)
    t["pct_of_firm"] = 100 * t["total"] / t["total"].sum()
    t["per_crore"] = t["total"] / (t["turnover"] / CRORE)
    cols = ["orders", "fills", "turnover"] + CHARGES + ["total", "pct_of_firm", "per_crore"]
    return t[cols].sort_values("total", ascending=False)


def dealer_charges(fills, rates):
    """The whole calculation: validated fills in, dealer table out."""
    f = fill_charges(fills, rates)
    return dealer_table(f, order_charges(f, rates), rates)


def print_problems(problems, n_rows, path):
    print(f"WARNING: skipped {len(problems)} of {n_rows} rows in {path}. They are not in any total below.")
    for line in sorted(problems):
        print(f"  line {line}: {'; '.join(problems[line])}")
    print()


def print_table(table):
    """Console view: whole rupees, turnover in crore."""
    show = table.copy()
    show["turnover"] = show["turnover"] / CRORE
    fmt = {c: "{:,.0f}".format for c in show.columns}
    fmt["turnover"] = "{:,.2f}".format
    fmt["pct_of_firm"] = "{:.1f}%".format
    headers = ["Orders", "Fills", "Turnover cr", "Brokerage", "STT", "Txn", "SEBI", "Stamp", "GST",
               "Total charges", "% of firm", "Per Rs 1 cr"]
    print("Amounts in Rs. Turnover in Rs crore (options: premium). Sorted by total charges.")
    print(show.rename_axis("Dealer").to_string(formatters=fmt, header=headers))


def firm_line(table, rates, skipped=0):
    """One line to compare with the broker's contract note."""
    t = table.sum()
    parts = " + ".join(f"{name} {t[c]:,.2f}" for name, c in
                       zip(["brokerage", "STT", "txn", "SEBI", "stamp", "GST"], CHARGES))
    line = (f"FIRM TOTAL: Rs {t['total']:,.2f} = {parts} | {t['orders']:.0f} orders, {t['fills']:.0f} fills, "
            f"Rs {t['turnover'] / CRORE:,.2f} cr turnover | {rates['exchange']}, brokerage per "
            f"{rates['brokerage_basis']} (grouped by {rates['brokerage_group']}), STT rounding {rates['stt_rounding']}")
    if skipped:
        line += f" | {skipped} bad rows skipped, see warning above"
    return line


CSV_HEADERS = {
    "orders": "Orders", "fills": "Fills", "turnover": "Turnover", "brokerage": "Brokerage", "stt": "STT",
    "txn": "Txn", "sebi": "SEBI", "stamp": "Stamp", "gst": "GST", "total": "Total charges",
    "pct_of_firm": "% of firm's charges", "per_crore": "Charges per ₹1 cr turnover",
}


def write_csv(table, path):
    # utf-8-sig so Excel shows the rupee sign correctly
    table.round(2).rename(columns=CSV_HEADERS).rename_axis("Dealer").to_csv(path, encoding="utf-8-sig")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Dealer-wise trading charges for one day of trades.")
    ap.add_argument("data", help="anonymized fills, e.g. data.csv")
    ap.add_argument("--rates", default="rates.yaml")
    ap.add_argument("--out", default="report.csv")
    args = ap.parse_args(argv)

    try:
        rates = load_rates(args.rates)
        fills, problems = load_fills(args.data)
    except FileNotFoundError as e:
        raise SystemExit(f"File not found: {e.filename}")

    n_rows = len(fills) + len(problems)
    good, bad = validate(fills)
    problems.update(bad)
    if problems:
        print_problems(problems, n_rows, args.data)
    if good.empty:
        raise SystemExit("No valid rows, so there is nothing to report.")

    repeats = identical_fills(good)
    if repeats:
        print(f"NOTE: kept {len(repeats)} sets of identical fills (no trade time in the data to tell a repeat "
              f"fill from a copied row): lines " + ", ".join("+".join(map(str, g)) for g in repeats))
        print()

    table = dealer_charges(good, rates)
    print_table(table)
    print()
    print(firm_line(table, rates, skipped=len(problems)))
    write_csv(table, args.out)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
