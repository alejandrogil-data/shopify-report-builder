# shopify-report-builder

Turn the CSV exports you already have in Shopify into a monthly report a store owner can act on: net sales, margin by product, refunds, new vs returning customers, and a reorder list with suggested quantities. No app to install, no API keys, nothing connected to the store.

**Input** (exported from the Shopify admin, no code needed):

- `Orders > Export` (by date range) — one or more CSVs
- `Products > Inventory > Export` — optional, needed for the reorder list
- `Products > Export` — optional, gives `Cost per item` for margins (or a simple `sku,cost` CSV)

**Output**

- `report-YYYY-MM.xlsx` with 7 sheets: Summary (KPIs + the decisions), Monthly (last 12 months + charts), Products, Reorder, Customers and sources, Orders (clean list), Method
- `report-YYYY-MM.md`: a one-page summary with "the three decisions" at the top
- `summary-YYYY-MM.json` for anything downstream

## Quick start

```bash
pip install -r requirements.txt
python examples/make_sample_exports.py          # fictional store, 8 months, Shopify column layout
python -m shopify_report --orders examples/orders_export.csv \
    --inventory examples/inventory_export.csv --products examples/products_export.csv \
    --month 2026-11 --store "Ember & Oak" --out examples/report
```

The one-page summary of the sample run is in `examples/sample_output/ember-oak-report-2026-11.md`. The sample orders export (1.2 MB) and the Excel workbook are not committed; the two commands above regenerate both in under a minute.

Output of the sample run:

```
Month 2026-11: 578 orders, net sales 28,720.96 USD
  1. [Inventory] Reorder now: Vanilla Bourbon Soy Candle 8oz (CAN-8-VAN): 95 left, 9 days of cover, order 509; ...
  2. [Products] Look at Amber Fig Soy Candle 12oz (CAN-12-AMB): 8% of its sales were refunded this month.
  3. [Inventory] Stop reordering and discount or bundle: Ceramic Candle Warmer (ACC-WARM): 308 units, 1540 days of cover.
```

Options: `--lead-time 21 --safety-days 7 --review-days 30 --currency USD`. Without `--month` the latest full month in the data is used.

## What it gets right that a quick pivot table gets wrong

- **Shopify's export puts order fields only on the first line of each order.** Continuation rows are filled in per order (a blank `Cancelled at` never inherits the previous order's cancellation).
- **Gross = price x quantity before discounts, returns, shipping and taxes**, the same definition Shopify Analytics uses, so the numbers reconcile with the admin.
- **Order-level discounts and refunds are allocated to line items** in proportion to gross value, so product margins include them.
- **Cancelled, voided and test orders are excluded** from every sales figure (and counted, so you know how many).
- **Store local time is kept.** The export's `Created at` carries a UTC offset; converting it moves evening orders to the next day. The offset is dropped instead.
- **Reorder logic is explicit**: velocity from the last 30 days, days of cover, reorder point = velocity x (lead time + safety), suggested quantity covers lead time + safety + review period minus available and incoming stock. Status: OUT OF STOCK, URGENT, REORDER, OK, OVERSTOCK, NO SALES.
- **The "three decisions" are rules, not opinions**: stock below lead time, products with refund rate >= 8%, margin < 30% on a top seller, discounts >= 15% of gross, sales drop >= 15%.

Every assumption is written in the Method sheet of the workbook so the reader can disagree with it.

## Limits

- The orders export has no refund date, so refunds are attributed to the order's month. Shopify Analytics reports returns on the refund date; monthly "Returns" can differ.
- No marketing attribution: the orders export does not carry UTM or ad data. `Source` (web, pos, draft) is reported; ad spend per channel needs a separate file.
- Costs come from `Cost per item` at export time, not the cost at the time of sale.

## Tests

```bash
python -m pytest -q tests
```

Four tests cover the per-order forward fill, discount/refund allocation and exclusions, reorder statuses and the Excel/Markdown output.

## License

MIT. Built by Alejandro Gil.
