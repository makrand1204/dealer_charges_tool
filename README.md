# dealer_charges_tool
Works out how much each dealer's trades cost in brokerage and taxes, so each dealer's share of the firm's charges is visible.

- **Place:** Dadar, Mumbai
- **Person:** Badrinath, Operations, who decides dealers' bonuses and appraisals.
- **Date:** the trade sheet of 7 Dec 2026 (one trading day, futures and options only). Built and tested on 8–9 Dec 2026; not yet checked against the broker's contract note.
- **Screen recording:** https://drive.google.com/file/d/1mUfSNvBNUSl3nieXfoJ-x7ETM778aMbe/view?usp=sharing

## Why

The daily MIS shows only each dealer's gross profit, and bonuses and appraisals go by it. Every trade also costs the firm brokerage, STT, exchange transaction charges, SEBI fees, stamp duty and GST, but nobody adds these up per dealer. So a dealer who trades a lot can look good on gross profit and still earn the firm little.

This tool takes one day's trade sheet, works out those six charges on every trade from a published rate card, and puts each rupee against the dealer whose trade caused it. A few charges are left out; see "What it gets wrong". It does not work out profit: P&L is out of scope, and the MIS already has gross profit. More in [research.md](research.md).

## How to run

Open a terminal in this folder (the one with `charges.py`) and type:

```
pip install -r requirements.txt
python charges.py data.csv
```

- `--rates rates.yaml` and `--out report.csv` are the defaults; pass either to use another file.
- It prints one row per dealer, most expensive first, and a FIRM TOTAL line.
- `report.csv` gets the dealer table only, with 2 decimals, for Excel. It is overwritten on every run and is not committed. Warnings about skipped rows, the NOTE about identical fills and the FIRM TOTAL line appear on screen only. A run that skipped rows writes a `report.csv` that looks just like a clean one, so read the screen before using the file.
- Tested with Python 3.12, pandas 3.0 and PyYAML 6.0.

Tests (44, all passing):

```
python -m pytest
```

If a globally installed `anyio` package prints a deprecation warning, `python -m pytest -p no:anyio` hides it. It doesn't come from this project.

Rebuilding `data.csv` is only needed by someone who has the raw sheet, which is never committed:

```
python anonymize.py "<trade sheet>.xlsx"
```

It keeps only the 7 columns the calculator needs. Real dealer IDs become D1–D8 (most fills first) and exchange order numbers become O0001, O0002, … (all fills of one order keep one ID). The mapping files go to `private/`, which is gitignored.

## Real output: data.csv, 7 Dec 2026

```
$ python charges.py data.csv
NOTE: kept 5 sets of identical fills (no trade time in the data to tell a repeat fill from a copied row): lines 101+102, 104+109, 153+154, 599+602, 732+736

Amounts in Rs. Turnover in Rs crore (options: premium). Sorted by total charges.
       Orders Fills Turnover cr Brokerage     STT    Txn SEBI Stamp   GST Total charges % of firm
Dealer
D1        320   320       64.12     6,400 169,553 11,734  641 6,042 3,380       197,750     51.8%
D3         34   111       20.75       680  52,986  4,465  208 2,077   963        61,379     16.1%
D4         71   106       22.40     1,420  51,801  4,100  224 2,409 1,034        60,988     16.0%
D2         40   137        8.78       800  30,041  5,593   88   780 1,166        38,468     10.1%
D5         25    88        8.33       500  17,890  2,751   83 1,044   600        22,868      6.0%
D6         15    15        0.01       300     105     25    0     0    58           488      0.1%
D7          2     3        0.00        40       9      2    0     0     8            59      0.0%
D8          1     1        0.00        20       1      0    0     0     4            25      0.0%

FIRM TOTAL: Rs 382,024.26 = brokerage 10,160.00 + STT 322,384.79 + txn 28,669.73 + SEBI 1,243.89 + stamp 12,352.61 + GST 7,213.25 | 508 orders, 781 fills, Rs 124.39 cr turnover | NSE, brokerage per order (grouped by order_contract), STT rounding none
Wrote report.csv
```

Total charges for the day: **₹3,82,024.26**.

- **Government and exchange charges: ₹3,70,035.46.** That is STT, transaction charges, SEBI fees, stamp duty, and the GST on transaction charges and SEBI fees. A second script, written separately and run on the raw sheet with the same rates, gave exactly the same figure. So the arithmetic is right and anonymizing changed no trade (that script is not in this repo). Whether these are the rates the firm really pays, only the contract note can show. The rough estimate in research.md was ₹3.7 lakh, and one of the tests checks this figure on every run.
- **Brokerage and its GST: ₹11,988.80** (3.1% of the total). This part depends on the broker; see below.

**This is one day of charges, not profit. Read [What it gets wrong](#what-it-gets-wrong--what-not-to-trust-it-for) before using it for bonuses.**

How to read the table:

- **Orders**: executed orders. Fills are grouped by order number and contract, and brokerage is charged once per order. data.csv has 505 order numbers; 3 of them cover two contracts, which makes 508 orders.
- **Fills**: trades as the exchange reports them, one per row of data.csv. One order can be filled in several trades at different prices.
- **Turnover**: traded value, buys plus sells: quantity × price for each fill. For options the price is the premium, so this is premium turnover. It is not profit, and not the income-tax "F&O turnover", which is built from profits and losses. 0.00 cr means under ₹50,000, not nothing (D7 and D8); `report.csv` has the rupees.
- **Brokerage, STT, Txn, SEBI, Stamp, GST**: rupees for the day. Txn is the exchange transaction charge.
- **% of firm**: the dealer's share of the firm's total charges.
- **NOTE**: 5 pairs of identical fills, kept and charged (see "What it gets wrong").
- **FIRM TOTAL**: all dealers and all three exchange accounts together, split the way a broker's contract note is. Compare it with the three accounts' contract notes added up.

The dealer table on screen rounds to whole rupees and shows turnover in crore; the FIRM TOTAL line keeps paise. `report.csv` has turnover in rupees and everything to 2 decimals. Nothing is rounded before that, unless `stt_rounding: per_order` is switched on.

## Bad rows

A row with a problem is skipped, listed with its line number and reason, and left out of every total. It is never dropped without a warning on screen, and it never crashes the tool; only if every row is bad does the run stop, with a message instead of an empty report. Here, three bad rows are added to the end of a copy of data.csv:

```
O9991,,FUTIDX,NIFTY26DECFUT,1,65,26000
O9992,D1,FUTSTK,ABC26DECFUT,1,-5,100
O9993,D2,FUTCUR,USDINR26DECFUT,2,1000,84.5
```

```
$ python charges.py data_with_bad_rows.csv
WARNING: skipped 3 of 784 rows in data_with_bad_rows.csv. They are not in any total below.
  line 783: dealer is missing
  line 784: qty '-5' is not more than 0
  line 785: unknown instrument 'FUTCUR'

(NOTE line and dealer table: same as above)

FIRM TOTAL: Rs 382,024.26 = brokerage 10,160.00 + STT 322,384.79 + txn 28,669.73 + SEBI 1,243.89 + stamp 12,352.61 + GST 7,213.25 | 508 orders, 781 fills, Rs 124.39 cr turnover | NSE, brokerage per order (grouped by order_contract), STT rounding none | 3 bad rows skipped, see warning above
Wrote report.csv
```

Every row is checked for: an order_id and a dealer; an instrument of FUTSTK, FUTIDX, OPTSTK, OPTIDX or EQ; buy_sell of 1 (buy) or 2 (sell); a qty that is a whole number above 0; a price that is a number and not negative (0 is allowed); the right number of fields; only UTF-8 text; and, for EQ rows when data.csv has a `product` column, a product of `intraday`, `delivery` or blank. Empty lines and lines that can't be read as CSV are listed too. Line numbers count the header as line 1. In data.csv they are also the row numbers of the original sheet.

A mistake in `rates.yaml` that leaves a value unusable (a misspelt switch; a rate that is missing, negative, written as text, or `.nan`) stops the run with a message naming the key. A wrong number is not caught. Rates are fractions (0.05% is 0.0005), and typing `stt_sell: 0.05` under futures makes the day ₹3.13 crore without any message. After editing a rate, compare the FIRM TOTAL with the one above.

## How it calculates

- One row is one fill. Value = quantity × price; quantity is in units, not lots.
- Brokerage is per executed order. Fills are grouped by order number and contract, then the cap applies to each order. Futures: 0.03% of the order's value or ₹20, whichever is lower. Options: ₹20 flat.
- STT, transaction charges, SEBI fees and stamp duty are percentages of value, so they are worked out on each fill. STT on futures and options is charged on sells, stamp duty on buys.
- GST is 18% of brokerage + transaction charges + SEBI fees.
- Every rate is in `rates.yaml`, with its source, written as a fraction (0.05% is 0.0005). To change one, say the ₹20 cap (`max: 20` under `futures`), edit it there and run again. The tool checks the file every time it starts. The tests use a frozen copy (`tests/rates_zerodha_2026.yaml`), so they still pass after such an edit.

The switches in `rates.yaml`, and what each one does to the 7 Dec total:

| Switch | Default | Other value | Firm total with the other value |
|---|---|---|---|
| `exchange` | `NSE` | `BSE` | ₹3,54,915.52 (BSE has no transaction charge on futures) |
| `brokerage_basis` | `order` | `fill`: brokerage on every fill | ₹3,88,467.06 |
| `brokerage_group` | `order_contract` | `order`: one order number is one order | ₹3,81,953.46 |
| `stt_rounding` | `none` | `per_order`: each order's STT to the nearest rupee | ₹3,82,023.48 |
| `equity_default` | `intraday` | `delivery` | no change (no equity on 7 Dec) |

## How it was checked

- **Hand-calculated tests**, including the two cases from the brief: one options order filled in 3 pieces, and a futures order where 0.03% is less than ₹20. Each expected amount is worked out by hand in the test's comments.
- **A second, separate calculation.** A script written separately and run on the raw sheet gave the same government and exchange charges to the paisa (₹3,70,035.46).
- **The rates.** Every number in `rates.yaml` was compared with [zerodha.com/charges](https://zerodha.com/charges) on 9 Dec 2026.
- **Trying to break it**, on scratch copies, with AI agents. About 90 crafted bad inputs found two silent failures, both fixed and tested: one stray `"` in a row swallowed every row after it, and a misspelt `txn_charges` key charged 0 and understated the day by ₹26,482.09 with no message. Planting bugs in a copy of the code showed what the tests missed: the first run caught 52 of 69 planted bugs; after the fixes and more tests, all 87 planted bugs of a second run were caught.
- **A fact-check of this README** against fresh runs found one more silent failure: a rate written as `.nan` passed the checks and made the SEBI fee 0. Fixed and tested.
- **Confidentiality.** A script searched every committed file for the 982 values that the anonymizer removes from the raw sheet (such as client codes, exchange and member IDs, real order numbers and dealer IDs). None was found.

## Assumptions

- **NSE only.** The sheet has no exchange column. (`exchange`)
- **Zerodha's published rate card** for NSE, checked against [zerodha.com/charges](https://zerodha.com/charges) on 9 Dec 2026, with STT on futures and options at the rates raised by Budget 2026-27. The firm's own deal with its broker was not available.
- **Brokerage per executed order**, not per fill. An order that covers two contracts counts as two orders. (`brokerage_basis`, `brokerage_group`)
- **No STT on exercised options.** Options exercised at expiry pay STT on their intrinsic value. That happens after the trading day and is not in the sheet, so it is ignored.
- **No intraday/delivery flag.** It only matters for equity, and 7 Dec has none. Equity rows would be charged as intraday (`equity_default`) unless data.csv has a `product` column that says `intraday` or `delivery`.

## What it gets wrong / what not to trust it for

- **It covers one day and is not a profit figure, so don't rank or pay dealers on it alone.** It shows what each dealer's trades cost the firm on 7 Dec, not whether the dealer made money. Use it next to the MIS gross profit for the same day: gross profit minus these charges is closer to what a dealer earned the firm. A big share of the charges mostly means a big share of the trading: D1's trades caused 51.8% of the charges and were about half the turnover (₹64.12 cr of ₹124.39 cr). One day can also mislead on its own. STT, 84% of the charges, is charged only on sells, so a dealer who buys today and sells tomorrow looks cheap today and expensive tomorrow (on 7 Dec, 38% of D5's turnover was sells and 60% of D2's). For bonuses, add up many days; the tool does one day per run and doesn't add days up.
- **D1–D8 are labels for this one sheet.** `anonymize.py` numbers dealers by how many fills each has in that sheet, so D1 on 7 Dec can be a different dealer on another day. The real ID behind each label is in `private/dealer_map.csv`, which stays on this PC. Never add up a D number across days without looking it up.
- **Brokerage is an estimate.** It uses Zerodha's rates, per order. The firm's own deal could differ, and if its broker charges per fill, the day comes to ₹3,88,467.06. Brokerage and its GST are only ₹11,988.80 (3.1%) of the total; the government and exchange charges (₹3,70,035.46) don't depend on the broker.
- **NSE is assumed for every trade.** The NIFTY and BANKNIFTY contracts (78 fills) trade only on NSE anyway. If the stock futures and options were on BSE, transaction charges would be lower: ₹3,55,316.82 for the day.
- **One rate card for every account.** D4 trades on a second exchange account, and D6 and D7 have one fill each on a third. If those accounts are with a different broker, their brokerage is wrong.
- **5 pairs of identical fills are charged twice.** Options rows have no trade time, so a repeat fill and a copied row look the same. They are kept, and every run prints their line numbers. If they are copies, the total is ₹493.72 too high (D2 ₹242.49, D5 ₹184.61, D3 ₹66.62).
- **STT and stamp duty are not rounded.** Brokers round both to the nearest rupee, but at which level (fill, order or contract note) is not confirmed. Each rounding is worth at most 50 paise: at most ₹130.50 of STT for the day if rounded per order (261 sell orders) or ₹200.50 per fill (401 sell fills), and ₹123.50 of stamp duty per order (247 buy orders). In practice it is less: rounding both per order would lower the day's total by about ₹12.
- **3 orders (all D1) cover two contracts** and pay brokerage once per contract: ₹70.80 (₹60 + GST) more than charging once per order.
- **STT on exercised options is ignored** (see Assumptions).
- **Equity intraday vs delivery is not worked out.** For now all equity would count as intraday. It could later be inferred from the data: for each dealer and stock on the day, the quantity squared off the same day (bought and sold, in either order) is intraday, and the rest is delivery.
- **Options turnover is premium only**, so options look tiny next to futures: ₹1.75 cr of the ₹124.39 cr. Don't compare the turnover of a futures dealer with that of an options dealer.
- **Only the six charges on the rate card.** One-off charges such as call & trade or auto square-off are not included.
- **It trusts the trade sheet.** A row that is well-formed but wrong (wrong dealer, price or quantity) is charged as it stands. One open question for the office: within an order, fills are sometimes up to 2% apart in price (58 of the 93 orders with more than one fill are over 1% apart), and nobody has confirmed that is real rather than an export problem.
- **Not yet checked against the broker's contract note.** That is the real test, and the FIRM TOTAL line is laid out for it. The trades are on three exchange accounts, so add up all three accounts' notes first (D4's account alone is about ₹61,000). Expect small rounding differences (see above), and on an expiry day the notes will also have STT on exercised options, which this tool leaves out.
- **Input limits.** One line of data.csv is one row, so quoted fields with line breaks in them are not supported. The `product` column takes only `intraday` and `delivery`, not broker product codes like MIS (intraday) or CNC (delivery). One day at a time.
- **Only tested on a small day.** The 7 Dec sheet has 781 fills, but real daily sheets run past 4 lakh rows, including equity, across about 30 dealers ([fieldwork.md](fieldwork.md)). The tool hasn't been run at that size, so its speed and memory there are unknown.

## Open questions for the office

Answers to these would firm up the numbers above.

1. Does the broker charge brokerage per **order** or per **fill**, and what are the firm's actual rates? Are D4's exchange account and the third one (one fill each from D6 and D7) with the same broker?
2. Are all trades on NSE?
3. Can we see the 7 Dec contract notes for all three accounts, to check the FIRM TOTAL? Do they show STT and stamp duty rounding (for example an "STT-RND" line), and at what level?
4. Are the 5 pairs of identical options fills real repeat fills, or copied rows?
5. Within one order, fills are up to 2% apart in price. Is that real, or an export problem?
6. The 3 orders that cover two futures contracts (all D1): basket or spread orders, or an export glitch? Does the broker charge them as one order or one per contract?
7. Why does the options part of the sheet have no timestamp, client or member columns? Can we get options fills with a trade time?
8. What are the stray numbers in the far-right columns of the sheet?
9. Do any options get exercised at expiry? (Exercise STT is left out.)
10. Do dealers ever trade equity, and if so, mostly intraday or delivery?
11. Has anyone compared dealers on charges before, or on net instead of gross profit?

## Changed from the first plan

The first plan had a "Charges per ₹1 cr turnover" column. It was dropped because it misled. D8's one ₹643.50 options fill showed as ₹3.86 lakh per crore. Options turnover is premium, so options dealers looked expensive. And because 84% of the charges are STT, which is charged on sells, the ratio mostly showed how much of a dealer's trading was sells.

## Files

| File | What it is |
|---|---|
| `charges.py` | The calculator |
| `rates.yaml` | Every rate and switch, with sources |
| `data.csv` | The anonymized trade sheet: 781 fills, 505 order numbers (508 orders once the 3 two-contract orders are split), 8 dealers |
| `anonymize.py` | Raw sheet to data.csv |
| `tests/` | 44 tests: hand-calculated cases, bad rows, rate-card mistakes and the real day. `rates_zerodha_2026.yaml` is their frozen rate card. |
| `research.md` | The problem and the person |
| `notes/` | My raw notes for the reflection |
