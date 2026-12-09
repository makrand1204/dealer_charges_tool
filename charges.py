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
import sys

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
SEGMENTS = ["futures", "options", "eq_intraday", "eq_delivery"]  # the segments in rates.yaml

# Allowed values of the switches in rates.yaml.
SWITCHES = {
    "brokerage_basis": ["order", "fill"],
    "brokerage_group": ["order", "order_contract"],
    "stt_rounding": ["none", "per_order"],
    "equity_default": ["intraday", "delivery"],
}

COLUMNS = ["order_id", "dealer", "instrument", "contract", "buy_sell", "qty", "price"]  # "product" is optional
CHARGES = ["brokerage", "stt", "txn", "sebi", "stamp", "gst"]


def lookup(d, *keys):
    """d[k1][k2]..., or None if any key is missing."""
    for k in keys:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def load_rates(path):
    """Read rates.yaml and check every value the calculation uses, so a typo
    stops the run with a message instead of a crash or a quietly wrong total."""
    try:
        with open(path, encoding="utf-8") as fh:
            rates = yaml.safe_load(fh)
    except (yaml.YAMLError, UnicodeDecodeError) as e:
        raise SystemExit(f"{path}: cannot read the rate card: {e}")
    if not isinstance(rates, dict):
        raise SystemExit(f"{path}: this is not a rate card")
    for name, allowed in SWITCHES.items():
        if rates.get(name) not in allowed:
            raise SystemExit(f"{path}: {name} must be one of {allowed}, got {rates.get(name)!r}")
    if not isinstance(rates.get("txn_charges"), dict) or rates.get("exchange") not in rates["txn_charges"]:
        raise SystemExit(f"{path}: no txn_charges for exchange {rates.get('exchange')!r}")

    needed = [("gst_rate",), ("sebi_per_crore",)]
    for seg in SEGMENTS:
        needed += [("segments", seg, name) for name in ["stt_buy", "stt_sell", "stamp_buy"]]
        needed.append(("txn_charges", rates["exchange"], seg))
        b = lookup(rates, "segments", seg, "brokerage")
        needed += [("segments", seg, "brokerage", k) for k in (["flat"] if isinstance(b, dict) and "flat" in b else ["pct", "max"])]
    for keys in needed:
        value = lookup(rates, *keys)
        # isfinite: YAML reads .nan and .inf as numbers, and NaN slips past "< 0" (a NaN rate made SEBI 0)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise SystemExit(f"{path}: {'.'.join(keys)} must be a number >= 0 (write 0.05% as 0.0005), got {value!r}")
    return rates


def load_fills(path):
    """Read data.csv as text. Returns (fills, problems).

    Each line is parsed on its own, so one broken line (say, a stray quote)
    can't swallow the lines after it. `row` is the line number in the file
    (the header is line 1). Lines that can't be split into the right columns
    go straight into `problems`, a dict of {line number: [reasons]}.
    Columns other than COLUMNS and "product" are ignored.
    """
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        lines = list(fh)
    if not lines:
        raise SystemExit(f"{path}: the file is empty")
    header = [h.strip().lower() for h in next(csv.reader(lines[:1], skipinitialspace=True), [])]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise SystemExit(f"{path}: missing column(s) {missing}; found {header}")
    wanted = COLUMNS + (["product"] if "product" in header else [])
    twice = [c for c in wanted if header.count(c) > 1]
    if twice:
        raise SystemExit(f"{path}: column(s) {twice} appear more than once")
    position = [header.index(c) for c in wanted]

    records, problems = [], {}
    for line, text in enumerate(lines[1:], start=2):
        try:
            fields = next(csv.reader([text], skipinitialspace=True), [])
        except csv.Error as e:
            problems[line] = [f"cannot be read as CSV: {e}"]
            continue
        if "�" in text:  # what errors="replace" puts in place of bytes that aren't UTF-8
            problems[line] = ["has characters that are not UTF-8 (save the file as CSV UTF-8)"]
        elif not any(x.strip() for x in fields):
            problems[line] = ["empty row"]
        elif len(fields) != len(header):
            problems[line] = [f"has {len(fields)} fields, expected {len(header)}"]
        else:
            records.append([line] + [fields[i].strip() for i in position])
    return pd.DataFrame(records, columns=["row"] + wanted), problems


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
    if "product" in f.columns:  # only used to split EQ rows, so only checked on EQ rows
        f["product"] = f["product"].fillna("").astype(str).str.strip().str.lower()
        checks.append(("product", (f["instrument"] == "EQ") & ~f["product"].isin(["", "intraday", "delivery"]),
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
    round(x, 7) first removes float noise (3.4999999999999996 -> 3.5) without
    touching real digits: STT is a 2-decimal value times a rate with at most 5 decimals."""
    return math.floor(round(x, 7) + 0.5)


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
    t["pct_of_firm"] = 100 * t["total"] / t["total"].sum()  # blank (NaN) if the firm paid nothing at all
    cols = ["orders", "fills", "turnover"] + CHARGES + ["total", "pct_of_firm"]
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
    """Console view: whole rupees, turnover in crore, "-" where % of firm can't be worked out."""
    show = table.copy()
    show["turnover"] = show["turnover"] / CRORE
    fmt = {c: "{:,.0f}".format for c in show.columns}
    fmt["turnover"] = "{:,.2f}".format
    fmt["pct_of_firm"] = "{:.1f}%".format
    headers = ["Orders", "Fills", "Turnover cr", "Brokerage", "STT", "Txn", "SEBI", "Stamp", "GST",
               "Total charges", "% of firm"]
    print("Amounts in Rs. Turnover in Rs crore (options: premium). Sorted by total charges.")
    print(show.rename_axis("Dealer").to_string(formatters=fmt, header=headers, na_rep="-"))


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
    "pct_of_firm": "% of firm's charges",
}


def write_csv(table, path):
    # utf-8-sig so Excel reads the file as UTF-8 (matters if a name has non-English characters)
    table.round(2).rename(columns=CSV_HEADERS).rename_axis("Dealer").to_csv(path, encoding="utf-8-sig")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):  # a console that can't show a character (e.g. ₹) must not crash the run
        sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(description="Dealer-wise trading charges for one day of trades.")
    ap.add_argument("data", help="anonymized fills, e.g. data.csv")
    ap.add_argument("--rates", default="rates.yaml")
    ap.add_argument("--out", default="report.csv")
    args = ap.parse_args(argv)

    try:
        rates = load_rates(args.rates)
        fills, problems = load_fills(args.data)
    except OSError as e:
        raise SystemExit(f"Cannot read {e.filename}: {e.strerror}")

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
    try:
        write_csv(table, args.out)
    except OSError as e:
        raise SystemExit(f"Cannot write {args.out}: {e.strerror or e} (is it open in Excel?)")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
