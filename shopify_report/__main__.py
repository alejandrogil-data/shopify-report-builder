"""Command line: python -m shopify_report --orders orders_export.csv [--inventory inventory_export.csv]
       [--products products_export.csv] [--costs costs.csv] --month 2026-11 --out report/
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from .analyze import Params, build
from .load import load_costs, load_inventory, load_orders
from .render import write_excel, write_markdown


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="shopify_report", description="Monthly sales, margin and reorder report from Shopify CSV exports.")
    ap.add_argument("--orders", nargs="+", required=True, help="One or more Shopify orders export CSVs")
    ap.add_argument("--inventory", help="Shopify inventory export CSV (for the reorder list)")
    ap.add_argument("--products", help="Shopify products export CSV (for 'Cost per item')")
    ap.add_argument("--costs", help="Simple CSV with columns sku,cost (overrides products export)")
    ap.add_argument("--month", help="Report month YYYY-MM (default: latest full month in the data)")
    ap.add_argument("--store", default="Your store", help="Store name for the report title")
    ap.add_argument("--currency", default="USD")
    ap.add_argument("--lead-time", type=int, default=21, help="Supplier lead time in days")
    ap.add_argument("--safety-days", type=int, default=7)
    ap.add_argument("--review-days", type=int, default=30)
    ap.add_argument("--out", default="report", help="Output folder")
    a = ap.parse_args(argv)

    lines = load_orders(a.orders)
    if a.month:
        month = a.month
    else:
        last = lines["created_at"].max()
        month = (last.to_period("M") - 1).strftime("%Y-%m") if last.day < 28 else last.strftime("%Y-%m")
    inventory = load_inventory(a.inventory) if a.inventory else None
    costs = load_costs(a.products, a.costs)
    params = Params(month=month, lead_time_days=a.lead_time, safety_days=a.safety_days, review_days=a.review_days, currency=a.currency)
    rep = build(lines, inventory, costs, params)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    slug = a.store.lower().replace(" ", "-")
    xlsx = write_excel(rep, out / f"{slug}-report-{month}.xlsx")
    md = write_markdown(rep, out / f"{slug}-report-{month}.md", store_name=a.store)
    (out / f"{slug}-summary-{month}.json").write_text(json.dumps(rep.summary, indent=2, default=str), encoding="utf-8")
    print(f"Month {month}: {rep.summary.get('orders')} orders, net sales {rep.summary.get('net_sales'):,.2f} {a.currency}")
    for i, d in enumerate(rep.decisions[:3], start=1):
        print(f"  {i}. [{d['area']}] {d['decision']}")
    print(f"Wrote {xlsx} and {md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
