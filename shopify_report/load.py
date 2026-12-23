"""Load Shopify CSV exports (orders, inventory, products) into clean pandas frames.

Shopify's orders export puts order-level fields on the first row of each order and leaves
them blank on the following line-item rows. load_orders() forward-fills those fields so every
row is a complete line item, parses dates (keeping the store's local time), converts numbers
and allocates order-level discounts and refunds to line items proportionally to gross value.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import pandas as pd

ORDER_LEVEL = [
    "Name", "Email", "Financial Status", "Paid at", "Fulfillment Status", "Fulfilled at",
    "Currency", "Subtotal", "Shipping", "Taxes", "Total", "Discount Code", "Discount Amount",
    "Shipping Method", "Created at", "Cancelled at", "Payment Method", "Refunded Amount",
    "Source", "Tags", "Risk Level", "Id", "Shipping Country", "Shipping Province", "Billing Country",
]
LINE_LEVEL = [
    "Lineitem quantity", "Lineitem name", "Lineitem price", "Lineitem compare at price",
    "Lineitem sku", "Lineitem requires shipping", "Lineitem taxable", "Lineitem fulfillment status",
    "Lineitem discount", "Vendor",
]
NUMERIC = ["Subtotal", "Shipping", "Taxes", "Total", "Discount Amount", "Refunded Amount",
           "Lineitem quantity", "Lineitem price", "Lineitem compare at price", "Lineitem discount"]

_TZ_RE = re.compile(r"\s*([+-]\d{2}):?(\d{2})$")


def parse_local_datetime(series: pd.Series) -> pd.Series:
    """Parse Shopify timestamps like '2026-11-03 14:22:10 -0500' keeping the LOCAL wall time.

    Shopify exports timestamps in the store's time zone with the UTC offset appended. Sales
    reports are built on the store's local day, so we drop the offset instead of converting to UTC
    (converting would move late-evening orders to the next day).
    """
    s = series.astype("string").str.strip()
    s = s.str.replace(_TZ_RE, "", regex=True)
    return pd.to_datetime(s, errors="coerce", format="mixed")


def _to_number(series: pd.Series) -> pd.Series:
    s = series.astype("string").str.strip()
    s = s.str.replace(r"[^0-9.\-]", "", regex=True)
    return pd.to_numeric(s, errors="coerce")


def read_csvs(paths: Iterable[str | Path]) -> pd.DataFrame:
    frames = []
    for p in paths:
        df = pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        df["_source_file"] = Path(p).name
        frames.append(df)
    if not frames:
        raise ValueError("No CSV files given")
    return pd.concat(frames, ignore_index=True)


def load_orders(paths: Iterable[str | Path]) -> pd.DataFrame:
    """Return one row per line item with order-level fields filled in and money columns numeric."""
    raw = read_csvs(paths)
    missing = [c for c in ("Name", "Created at", "Lineitem quantity", "Lineitem price") if c not in raw.columns]
    if missing:
        raise ValueError(f"This does not look like a Shopify orders export; missing columns: {missing}")

    df = raw.copy()
    present_order_cols = [c for c in ORDER_LEVEL if c in df.columns]
    # Blank order-level cells on continuation rows -> NA -> forward fill, but only inside the same
    # order (a blank 'Cancelled at' must not inherit the previous order's cancellation).
    df["Name"] = df["Name"].replace("", pd.NA).ffill()
    for c in present_order_cols:
        if c != "Name":
            df[c] = df[c].replace("", pd.NA)
    df[present_order_cols] = df.groupby("Name", sort=False)[present_order_cols].ffill()

    for c in NUMERIC:
        if c in df.columns:
            df[c] = _to_number(df[c]).fillna(0.0)
    if "Lineitem compare at price" in df.columns:
        df["Lineitem compare at price"] = df["Lineitem compare at price"].replace(0.0, pd.NA)

    df["created_at"] = parse_local_datetime(df["Created at"])
    df["order_date"] = df["created_at"].dt.normalize()
    df["month"] = df["created_at"].dt.to_period("M").astype(str)
    if "Cancelled at" in df.columns:
        df["cancelled"] = df["Cancelled at"].astype("string").str.strip().ne("") & df["Cancelled at"].notna()
    else:
        df["cancelled"] = False
    fin = df.get("Financial Status", pd.Series("", index=df.index)).astype("string").str.lower()
    df["financial_status"] = fin
    df["test_order"] = df.get("Payment Method", pd.Series("", index=df.index)).astype("string").str.lower().str.contains("bogus", na=False)

    df["sku"] = df.get("Lineitem sku", pd.Series("", index=df.index)).astype("string").str.strip()
    df.loc[df["sku"].isna() | (df["sku"] == ""), "sku"] = "(no sku) " + df["Lineitem name"].astype(str)
    df["qty"] = df["Lineitem quantity"].astype(float)
    df["gross"] = df["qty"] * df["Lineitem price"].astype(float)
    df["line_discount"] = df.get("Lineitem discount", 0.0)

    # Allocate order-level discounts and refunds to lines in proportion to gross value.
    g = df.groupby("Name")
    order_gross = g["gross"].transform("sum").replace(0, pd.NA)
    share = (df["gross"] / order_gross).fillna(0.0)
    line_disc_total = g["line_discount"].transform("sum")
    order_disc = (df.get("Discount Amount", 0.0) - line_disc_total).clip(lower=0)
    df["discount"] = df["line_discount"] + order_disc * share
    df["refund"] = df.get("Refunded Amount", 0.0) * share
    df["net_sales"] = df["gross"] - df["discount"] - df["refund"]
    df["email"] = df.get("Email", pd.Series("", index=df.index)).astype("string").str.lower().str.strip()
    df["source"] = df.get("Source", pd.Series("", index=df.index)).astype("string").str.lower().replace("", "unknown")
    return df


def load_inventory(path: str | Path) -> pd.DataFrame:
    """Inventory export -> one row per SKU with available/on hand/incoming summed over locations."""
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    cols = {c.lower().strip(): c for c in raw.columns}
    sku_col = cols.get("sku")
    if not sku_col:
        raise ValueError("Inventory export needs a SKU column")
    df = pd.DataFrame({"sku": raw[sku_col].str.strip()})
    df["title"] = raw[cols["title"]] if "title" in cols else ""
    for key, out in (("available", "available"), ("on hand", "on_hand"), ("on hand (current)", "on_hand"),
                     ("incoming", "incoming"), ("committed", "committed"), ("unavailable", "unavailable")):
        if key in cols:
            df[out] = _to_number(raw[cols[key]]).fillna(0.0)
    for out in ("available", "on_hand", "incoming", "committed", "unavailable"):
        if out not in df.columns:
            df[out] = 0.0
    df = df[df["sku"] != ""]
    agg = df.groupby("sku", as_index=False).agg(title=("title", "first"), available=("available", "sum"),
                                                on_hand=("on_hand", "sum"), incoming=("incoming", "sum"),
                                                committed=("committed", "sum"), unavailable=("unavailable", "sum"))
    return agg


def load_costs(products_path: str | Path | None = None, costs_path: str | Path | None = None) -> pd.DataFrame:
    """Unit cost per SKU from a Shopify products export ('Cost per item') and/or a simple sku,cost CSV."""
    frames = []
    if products_path:
        raw = pd.read_csv(products_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        cols = {c.lower().strip(): c for c in raw.columns}
        sku_col = cols.get("variant sku")
        cost_col = cols.get("cost per item")
        price_col = cols.get("variant price")
        if sku_col and cost_col:
            f = pd.DataFrame({"sku": raw[sku_col].str.strip(), "unit_cost": _to_number(raw[cost_col])})
            if price_col:
                f["list_price"] = _to_number(raw[price_col])
            frames.append(f[f["sku"] != ""])
    if costs_path:
        raw = pd.read_csv(costs_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        cols = {c.lower().strip(): c for c in raw.columns}
        f = pd.DataFrame({"sku": raw[cols["sku"]].str.strip(), "unit_cost": _to_number(raw[cols.get("cost", cols.get("unit_cost", "cost"))])})
        frames.append(f[f["sku"] != ""])
    if not frames:
        return pd.DataFrame(columns=["sku", "unit_cost"])
    out = pd.concat(frames, ignore_index=True).dropna(subset=["unit_cost"])
    return out.drop_duplicates("sku", keep="last")
