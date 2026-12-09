# Research: Dealer-wise trading charges are missing from our daily MIS

Person: Badrinath Sawant, [Operations]

## The problem

1. The firm's trade sheet has every trade of every dealer for the day: sector, quantity, price, buy/sell and dealer ID.
2. The daily MIS made from this sheet shows only each dealer's gross profit.
3. Every trade also costs money: brokerage, STT, exchange charges, SEBI fees, stamp duty and GST. Nobody adds these up per dealer.
4. So bonuses and appraisals go by gross profit. A dealer who trades a lot can look great on gross profit and still earn the firm very little once charges are taken out.
5. On 7 Dec 2026 the sheet had 781 fills, 505 orders and 8 dealer IDs, all F&O. Statutory charges for just one dealer came to about Rs 1.9 lakh, roughly half of the firm's Rs 3.7 lakh total for the day.

## Existing solutions, and why they don't fit

**1. Broker's contract note / back-office statement**
It lists the day's brokerage, STT, stamp duty, exchange charges and GST. But it is per trading account, not per dealer. 7 of our 8 dealer IDs trade under the same exchange account, so the note gives one combined number and person can't tell which dealer caused how much. 

**2. Online brokerage calculators (like Zerodha's)**
You type in one trade at a time and it gives the charges for that trade. With around 780 fills a day that is not practical. It also knows nothing about dealers, so there is no per-dealer total.

## Sources I read

**1. Zerodha, Charges page** (https://zerodha.com/charges)
- Lists brokerage and statutory charges for each segment: delivery, intraday, futures and options.
- Brokerage is per executed order (futures: Rs 20 or 0.03%, whichever is lower; options: flat Rs 20). STT, stamp duty and exchange charges depend on turnover. [check these numbers against the page before committing]
- I'll use this as my rate card. Company's broker may charge differently, so every rate goes in one config file.

**2. Zerodha Support, How is STT calculated?** (https://support.zerodha.com/category/account-opening/charges-at-zerodha/statutory-and-exchange/articles/how-is-the-securities-transaction-tax-stt-calculated)
- STT on F&O went up on 1 April 2026 (Budget 2026-27). Futures: 0.02% to 0.05%. Options premium: 0.1% to 0.15%.
- It is charged only on the sell side, so my buy/sell column matters.
- STT is rounded to the nearest whole rupee, but at what level (per fill, per order or per contract note) is not confirmed. Zerodha's worked examples round per order.
- Old blog posts still show the old rates. For futures they would give less than half the real STT, so the date of a source matters.

## Questions to ask at the office

- Does the broker charge brokerage per order or per fill? (The sheet has 781 fills but only 505 orders.)
- Are all trades on NSE? The sheet has no exchange column.
- Can I see the broker's contract note total for the day, so I can check that my per-dealer charges add up to it?
- Has anyone ever compared dealers on net P&L instead of gross?
