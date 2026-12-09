# Where this data comes from

It's a sample eight-table dataset modeled on an old ERP (enterprise resource planning) system. `generate.py` makes it from a fixed seed (20261209), so every run gets the same rows.

Why not a public dataset: every public business dataset I found with five or more joined tables was either famous (Olist, dunnhumby, Favorita and the like), already known to Gemini (the JD.com 2020 challenge data: one test call and it named the dataset), carried real people's names and phones, or had only one or two tables. So I built one that no model can have seen.

What it's modeled on: the order-to-cash tables of a US janitorial and safety supplies distributor, the way an old ERP stores them.

| Table | What it holds | Rows |
|---|---|---|
| acct | customer accounts, with parent accounts for chains | 1,771 |
| loc | bill-to and ship-to addresses | 4,794 |
| itm | products | 900 |
| oh | order headers | 40,529 |
| ol | order lines | 132,056 |
| shp | shipments | 42,578 |
| ar | invoices, credit memos and debit memos | 44,418 |
| cd | a code table that explains some status and type codes | 25 |

The traps a reader has to work out: money in cents next to prices in dollars, dates stored as yyyymmdd numbers, codes that only the cd table explains (and some it doesn't), credit memos stored as positive amounts, products sold in cases and boxes, chains stored as parent and child accounts, and bill-to versus ship-to addresses.

No real people or companies are in it. Names are generated from word lists.

Caveat: I designed the data and wrote the questions, so the test could lean my way. The questions and their checked answers are in evaluation.json.
