# Fieldwork

## Visit details

- **Date:** 09/12/2026
- **Place:** The company office, within walking distance of my home
- **Time there:** 3:45 pm – 4:15 pm
- **Person:** Badrinath
- **Role:** Operations

### Photos

| Photo | Timestamp | What it shows |
|---|---|---|
| ![photo 1](photos/photo1.jpg) | 2026-12-09 16:10 | The Operations Team desks  |
| ![photo 2](photos/photo2.jpg) | 2026-12-09 16:15 | A dealer's desk: trading terminal, risk/margin window and email on screen. The company name is blurred . |



## Conversation

**Me:** I'm looking at how daily trading charges are understood across dealers. Could you walk me through how you currently review the day's trades and MIS (Management Information System)?

**Badrinath:** They are used as backup, if the exchange ever queries for it. We have an MIS software where every day we upload the MIS made from the day's trades and calculate the day's MTM.

**Me:** Where do brokerage and other charges show up in the information you receive? Can you see them by dealer, or only as a combined total?

**Badrinath:** Only the combined total, in the contract note, as an entity total. Received from the broker. It is received every day at the end of trading session.

**Me:** When an order is filled in several parts, or covers more than one contract, how does the broker count its charges?

**Badrinath:** That is a broker-side question, differs broker to broker.

**Me:** What exchange and account details apply to this trade sheet? Is there a contract-note total we could compare a tool's result against?

**Badrinath:** Not received, as it was confidential.

**Me:** I noticed the options rows have fewer fields than the futures rows, and some options rows look identical. Do you know why that happens?

**Badrinath:** Options may be from the same strike price but a different expiry, or the same expiry with a different strike price. The day of the trade sheet you received was a low-volume trading day; that is the main reason the options are low on that day.

**Me:** What would make a dealer-wise charge report useful to you? What should you avoid relying on it for?

**Badrinath:** I would compare the tool's number to the contract note received from the broker, then use it to see which dealer is causing what amount in charges versus how much money they bring in. It can also be used to stop scalpers wasting brokerage on risky trades.

## What I learned

1. **One thing they said:** This tool should show me the charges whether 1 trade is done or thousands.
2. **Another thing they said:** STT and brokerage rates can change, both from the government and per dealer. The tool is expected to keep up with those changes so the charges are always correct.
3. **A third thing they said:** A retail trader on Zerodha Kite sees the charges and brokerage alongside each trade, but larger institutions don't have that option.
4. **What surprised me:** The 7 Dec trade sheet I got has 781 fills (only options and futures) because it was a relatively low-volume session for the company. The actual daily trade sheets go beyond 4,00,000 rows, including equity, spread across around 30 traders.

## Data note

The trade sheet was collected from an employee after office hours. They removed the confidential rows and used Copilot to change the traded volumes and prices before sharing it with me.

**What I did to it:** `anonymize.py` keeps only the 7 columns the tool needs (`order_id, dealer, instrument, contract, buy_sell, qty, price`). It renames dealers to `D1…D8` (most fills first) and order numbers to `O0001…`, and drops client codes, account/member IDs and timestamps. The mapping stays in `private/` (gitignored). The script itself does not round, fill in or remove any values.

**What this means for the numbers:** the dealers, orders, fills, instruments and buy/sell sides come from the real sheet, but the volumes and prices were altered. So the rupee amounts the tool shows are **not** the firm's actual charges for 7 Dec. The method is what's being tested here, and the real sheet would be used inside the office.

**Known gaps (left as they are):**
- Options rows have no timestamp.
- 5 pairs of options fills are identical.
- 3 orders cover more than one contract.
- Fills within one order differ in price by up to 2%, possibly from the Copilot changes.
- There is no exchange or intraday/delivery column.
