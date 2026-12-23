# Ember & Oak: monthly report, 2026-11

**Net sales USD 28,721 (+79% vs previous month)**, 578 orders, average order USD 50.
Refunds USD 1,654 (4.9% of gross), discounts USD 3,449 (10.2% of gross), 415 new customers.
Gross margin USD 17,830 (62.1%).

## The three decisions

1. **Inventory.** Reorder now: Vanilla Bourbon Soy Candle 8oz (CAN-8-VAN): 95 left, 9 days of cover, order 509; Wick Trimmer (ACC-TRIM): 45 left, 20 days of cover, order 83. _Days of cover are below the 21-day lead time, so these will sell out before a new order arrives._
2. **Products.** Look at Amber Fig Soy Candle 12oz (CAN-12-AMB): 8% of its sales were refunded this month. _A refund rate that high usually means a product page, quality or shipping problem; fixing it is cheaper than the refunds._
3. **Inventory.** Stop reordering and discount or bundle: Ceramic Candle Warmer (ACC-WARM): 308 units, 1540 days of cover. _More than six months of stock is cash sitting on a shelf._

## Top products (net sales)

| SKU | Product | Units | Net sales | Refund rate |
|---|---|---:|---:|---:|
| CAN-8-VAN | Vanilla Bourbon Soy Candle 8oz | 312 | 6,426 | 4.3% |
| CAN-8-CED | Cedar Smoke Soy Candle 8oz | 233 | 4,896 | 2.3% |
| CAN-12-AMB | Amber Fig Soy Candle 12oz | 163 | 4,523 | 8.1% |
| GFT-03 | Gift Set of Three | 76 | 3,839 | 2.4% |
| SET-DISC | Discovery Set (4 minis) | 103 | 3,071 | 7.9% |
| CAN-8-SEA | Linen Sea Salt Soy Candle 8oz | 124 | 2,621 | 2.5% |
| DIF-12 | Amber Fig Reed Diffuser | 86 | 1,992 | 7.8% |
| ACC-TRIM | Wick Trimmer | 66 | 637 | 8.6% |

## Reorder list

| SKU | Product | Available | Days of cover | Suggested qty | Status |
|---|---|---:|---:|---:|---|
| CAN-8-VAN | Vanilla Bourbon Soy Candle 8oz | 95 | 9 | 509 | URGENT |
| ACC-TRIM | Wick Trimmer | 45 | 20 | 83 | URGENT |
| GFT-03 | Gift Set of Three | 54 | 21 | 93 | REORDER |
| DIF-12 | Amber Fig Reed Diffuser | 66 | 23 | 101 | REORDER |
| SET-DISC | Discovery Set (4 minis) | 90 | 26 | 110 | REORDER |

## Trend (last months)

| Month | Orders | Net sales | Refund rate |
|---|---:|---:|---:|
| 2026-06 | 207 | 9,864 | 4.6% |
| 2026-07 | 217 | 10,797 | 6.5% |
| 2026-08 | 253 | 14,743 | 3.0% |
| 2026-09 | 280 | 12,869 | 2.4% |
| 2026-10 | 301 | 16,015 | 5.2% |
| 2026-11 | 578 | 28,721 | 4.9% |

## Method

- Gross = line item price x quantity before discounts, returns, shipping and taxes (Shopify's definition).
- Order-level discounts and refunds are allocated to line items in proportion to their gross value.
- Refunds are attributed to the order's month (the orders export has no refund date); Shopify Analytics reports returns on the refund date, so monthly 'Returns' can differ.
- Cancelled, voided and test (Bogus gateway) orders are excluded from all sales figures.
- Dates use the store's local time as exported (the UTC offset is dropped, not converted).
- Velocity = units sold in the last 30 days / 30. Days of cover = available / velocity. Reorder point = velocity x (lead time 21 + safety 7 days). Suggested qty covers lead time + safety + 30 days of review minus available and incoming.
- New customer = first order in the data for that email; orders without email are counted as new.
- Margin figures need unit costs (Products export 'Cost per item' or a sku,cost CSV); they are blank otherwise.
