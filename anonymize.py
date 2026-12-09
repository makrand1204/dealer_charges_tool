"""Turn the raw trade sheet (xlsx) into an anonymized data.csv.

Usage:
    python anonymize.py "Akash Assignment.xlsx" [--out data.csv] [--private-dir private]

Keeps only the columns the charge calculator needs. Real dealer IDs become
D1..Dn (most fills first) and exchange order numbers become O0001.. (in order of
first appearance), so fills of one order still share one ID. The mapping files
are written to private/, which is gitignored and must never be committed.

No validation happens here: every row is copied through as-is, so charges.py
can report bad rows with their row numbers.
"""
import argparse
import os

import pandas as pd

# raw sheet header -> data.csv column
KEEP = {
    "Exch.Order Number": "order_id",
    "Trader/User Id": "dealer",
    "Instrument Name": "instrument",
    "SecurityDesc": "contract",
    "BuySell": "buy_sell",
    "Trade Qty": "qty",
    "Trade Price": "price",
}


def anonymize(raw):
    """Return (clean DataFrame, dealer map, order map). `raw` is the sheet as read by pandas."""
    missing = [c for c in KEEP if c not in raw.columns]
    if missing:
        raise SystemExit(f"Input sheet is missing columns: {missing}")

    df = raw[list(KEEP)].rename(columns=KEEP)

    # Dealers: most fills first, ties broken by first appearance (stable).
    counts = df["dealer"].value_counts(sort=False)
    first_seen = {d: i for i, d in enumerate(df["dealer"].drop_duplicates())}
    ordered = sorted(counts.index, key=lambda d: (-counts[d], first_seen[d]))
    dealer_map = {real: f"D{i + 1}" for i, real in enumerate(ordered)}

    # Orders: numbered in the order they first appear in the sheet.
    order_map = {real: f"O{i + 1:04d}" for i, real in enumerate(df["order_id"].dropna().drop_duplicates())}

    df["dealer"] = df["dealer"].map(dealer_map)
    df["order_id"] = df["order_id"].map(order_map)
    df["contract"] = df["contract"].astype("string").str.split().str.join(" ")  # collapse padding spaces
    return df, dealer_map, order_map


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("xlsx")
    ap.add_argument("--out", default="data.csv")
    ap.add_argument("--private-dir", default="private")
    args = ap.parse_args()

    raw = pd.read_excel(args.xlsx, header=0)
    df, dealer_map, order_map = anonymize(raw)

    os.makedirs(args.private_dir, exist_ok=True)
    pd.DataFrame(list(dealer_map.items()), columns=["real_dealer_id", "dealer"]).to_csv(
        os.path.join(args.private_dir, "dealer_map.csv"), index=False)
    pd.DataFrame(list(order_map.items()), columns=["real_order_number", "order_id"]).to_csv(
        os.path.join(args.private_dir, "order_map.csv"), index=False)
    df.to_csv(args.out, index=False)

    print(f"Wrote {args.out}: {len(df)} rows, {df['order_id'].nunique()} orders, "
          f"{df['dealer'].nunique()} dealers. Mappings in {args.private_dir}/ (do not commit).")


if __name__ == "__main__":
    main()
