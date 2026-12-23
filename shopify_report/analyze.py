"""Turn clean line items + inventory + costs into the tables of the monthly report."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Params:
    month: str                     # report month, e.g. "2026-11"
    lead_time_days: int = 21       # supplier lead time
    safety_days: int = 7           # safety stock, in days of sales
    review_days: int = 30          # how often the store reorders
    velocity_window: int = 30      # days of sales used to estimate velocity
    currency: str = "USD"


@dataclass
class Report:
    params: Params
    summary: dict = field(default_factory=dict)
    monthly: pd.DataFrame = field(default_factory=pd.DataFrame)
    products: pd.DataFrame = field(default_factory=pd.DataFrame)
    reorder: pd.DataFrame = field(default_factory=pd.DataFrame)
    customers: pd.DataFrame = field(default_factory=pd.DataFrame)
    sources: pd.DataFrame = field(default_factory=pd.DataFrame)
    orders: pd.DataFrame = field(default_factory=pd.DataFrame)
    decisions: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def _valid_lines(lines: pd.DataFrame) -> pd.DataFrame:
    """Lines that count as sales: not cancelled, not test, not voided."""
    mask = (~lines["cancelled"]) & (~lines["test_order"]) & (~lines["financial_status"].isin(["voided"]))
    return lines[mask].copy()


def month_bounds(month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(month + "-01")
    end = (start + pd.offsets.MonthEnd(1)).normalize() + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
    return start, end


def order_table(lines: pd.DataFrame) -> pd.DataFrame:
    """One row per order with totals, status and whether the customer was new."""
    v = _valid_lines(lines)
    agg = v.groupby("Name").agg(
        created_at=("created_at", "first"), month=("month", "first"), email=("email", "first"),
        source=("source", "first"), items=("qty", "sum"), gross=("gross", "sum"),
        discount=("discount", "sum"), refund=("refund", "sum"), net_sales=("net_sales", "sum"),
        shipping=("Shipping", "first") if "Shipping" in v.columns else ("gross", "size"),
        taxes=("Taxes", "first") if "Taxes" in v.columns else ("gross", "size"),
        total=("Total", "first") if "Total" in v.columns else ("gross", "sum"),
        financial_status=("financial_status", "first"),
    ).reset_index().sort_values("created_at")
    first_order = agg[agg["email"].fillna("") != ""].groupby("email")["created_at"].transform("min")
    agg["new_customer"] = True
    agg.loc[first_order.index, "new_customer"] = agg.loc[first_order.index, "created_at"].eq(first_order)
    agg["refunded"] = agg["refund"] > 0
    return agg


def monthly_table(orders: pd.DataFrame, lines: pd.DataFrame, costs: pd.DataFrame, months: int = 12) -> pd.DataFrame:
    o = orders.copy()
    m = o.groupby("month").agg(orders=("Name", "count"), net_sales=("net_sales", "sum"), gross=("gross", "sum"),
                               discounts=("discount", "sum"), refunds=("refund", "sum"),
                               new_customers=("new_customer", "sum")).reset_index()
    m["aov"] = (m["net_sales"] / m["orders"]).round(2)
    m["refund_rate"] = (m["refunds"] / m["gross"].replace(0, np.nan)).fillna(0).round(4)
    m["discount_rate"] = (m["discounts"] / m["gross"].replace(0, np.nan)).fillna(0).round(4)
    if len(costs):
        v = _valid_lines(lines).merge(costs[["sku", "unit_cost"]], on="sku", how="left")
        v["cogs"] = v["qty"] * v["unit_cost"]
        c = v.groupby("month")["cogs"].sum(min_count=1).reset_index()
        m = m.merge(c, on="month", how="left")
        m["gross_margin"] = (m["net_sales"] - m["cogs"])
        m["gross_margin_pct"] = (m["gross_margin"] / m["net_sales"].replace(0, np.nan)).round(4)
    m = m.sort_values("month").tail(months).reset_index(drop=True)
    m["net_sales_change"] = m["net_sales"].pct_change().round(4)
    return m


def product_table(lines: pd.DataFrame, costs: pd.DataFrame, month: str) -> pd.DataFrame:
    v = _valid_lines(lines)
    cur = v[v["month"] == month]
    p = cur.groupby("sku").agg(name=("Lineitem name", "first"), units=("qty", "sum"), orders=("Name", "nunique"),
                               gross=("gross", "sum"), discounts=("discount", "sum"), refunds=("refund", "sum"),
                               net_sales=("net_sales", "sum")).reset_index()
    if len(costs):
        p = p.merge(costs[["sku", "unit_cost"]], on="sku", how="left")
        p["cogs"] = p["units"] * p["unit_cost"]
        p["gross_margin"] = p["net_sales"] - p["cogs"]
        p["margin_pct"] = (p["gross_margin"] / p["net_sales"].replace(0, np.nan)).round(4)
    p["refund_rate"] = (p["refunds"] / p["gross"].replace(0, np.nan)).fillna(0).round(4)
    p["share_of_net_sales"] = (p["net_sales"] / p["net_sales"].sum()).round(4) if p["net_sales"].sum() else 0
    # previous month units for trend
    prev_month = (pd.Period(month) - 1).strftime("%Y-%m")
    prev = v[v["month"] == prev_month].groupby("sku")["qty"].sum().rename("units_prev_month")
    p = p.merge(prev, on="sku", how="left").fillna({"units_prev_month": 0})
    p["units_change"] = ((p["units"] - p["units_prev_month"]) / p["units_prev_month"].replace(0, np.nan)).round(4)
    return p.sort_values("net_sales", ascending=False).reset_index(drop=True)


def reorder_table(lines: pd.DataFrame, inventory: pd.DataFrame, costs: pd.DataFrame, params: Params) -> pd.DataFrame:
    if inventory is None or inventory.empty:
        return pd.DataFrame()
    v = _valid_lines(lines)
    _, end = month_bounds(params.month)
    window_start = end - pd.Timedelta(days=params.velocity_window)
    recent = v[(v["created_at"] > window_start) & (v["created_at"] <= end)]
    sold = recent.groupby("sku")["qty"].sum().rename("units_last_window")
    name = v.groupby("sku")["Lineitem name"].first().rename("name")
    r = inventory.merge(sold, on="sku", how="left").merge(name, on="sku", how="left")
    r["units_last_window"] = r["units_last_window"].fillna(0)
    r["name"] = r["name"].fillna(r["title"])
    r["daily_velocity"] = (r["units_last_window"] / params.velocity_window).round(3)
    r["days_of_cover"] = np.where(r["daily_velocity"] > 0, (r["available"] / r["daily_velocity"]).round(1), np.inf)
    r["reorder_point"] = (r["daily_velocity"] * (params.lead_time_days + params.safety_days)).round(1)
    target = r["daily_velocity"] * (params.lead_time_days + params.safety_days + params.review_days)
    r["suggested_qty"] = np.ceil((target - r["available"] - r["incoming"]).clip(lower=0)).astype(int)
    if len(costs):
        r = r.merge(costs[["sku", "unit_cost"]], on="sku", how="left")
        r["suggested_cost"] = (r["suggested_qty"] * r["unit_cost"]).round(2)

    def status(row):
        if row["daily_velocity"] == 0:
            return "NO SALES" if row["available"] > 0 else "INACTIVE"
        if row["available"] <= 0:
            return "OUT OF STOCK"
        if row["days_of_cover"] < params.lead_time_days:
            return "URGENT"
        if row["available"] <= row["reorder_point"]:
            return "REORDER"
        if row["days_of_cover"] > 180:
            return "OVERSTOCK"
        return "OK"

    r["status"] = r.apply(status, axis=1)
    order = {"OUT OF STOCK": 0, "URGENT": 1, "REORDER": 2, "OK": 3, "OVERSTOCK": 4, "NO SALES": 5, "INACTIVE": 6}
    r["_o"] = r["status"].map(order)
    r = r.sort_values(["_o", "days_of_cover"]).drop(columns="_o").reset_index(drop=True)
    return r


def customer_table(orders: pd.DataFrame, month: str) -> pd.DataFrame:
    cur = orders[orders["month"] == month]
    known = cur[cur["email"].fillna("") != ""]
    rows = [
        {"metric": "Orders", "value": int(len(cur))},
        {"metric": "Orders with email", "value": int(len(known))},
        {"metric": "New customers", "value": int(known["new_customer"].sum())},
        {"metric": "Returning customers", "value": int((~known["new_customer"]).sum())},
        {"metric": "Returning share", "value": round(float((~known["new_customer"]).mean()), 4) if len(known) else 0},
        {"metric": "Net sales from returning", "value": round(float(known.loc[~known["new_customer"], "net_sales"].sum()), 2)},
        {"metric": "AOV new customers", "value": round(float(known.loc[known["new_customer"], "net_sales"].mean()), 2) if known["new_customer"].any() else 0},
        {"metric": "AOV returning customers", "value": round(float(known.loc[~known["new_customer"], "net_sales"].mean()), 2) if (~known["new_customer"]).any() else 0},
    ]
    return pd.DataFrame(rows)


def source_table(orders: pd.DataFrame, month: str) -> pd.DataFrame:
    cur = orders[orders["month"] == month]
    s = cur.groupby("source").agg(orders=("Name", "count"), net_sales=("net_sales", "sum"),
                                  refunds=("refund", "sum")).reset_index()
    s["aov"] = (s["net_sales"] / s["orders"]).round(2)
    s["share"] = (s["net_sales"] / s["net_sales"].sum()).round(4) if s["net_sales"].sum() else 0
    return s.sort_values("net_sales", ascending=False).reset_index(drop=True)


def summary_dict(monthly: pd.DataFrame, month: str, orders: pd.DataFrame) -> dict:
    row = monthly[monthly["month"] == month]
    prev = monthly[monthly["month"] == (pd.Period(month) - 1).strftime("%Y-%m")]
    if row.empty:
        return {"month": month, "orders": 0, "net_sales": 0.0}
    r = row.iloc[0]
    out = {
        "month": month,
        "orders": int(r["orders"]), "net_sales": round(float(r["net_sales"]), 2),
        "gross": round(float(r["gross"]), 2), "discounts": round(float(r["discounts"]), 2),
        "refunds": round(float(r["refunds"]), 2), "aov": float(r["aov"]),
        "refund_rate": float(r["refund_rate"]), "discount_rate": float(r["discount_rate"]),
        "new_customers": int(r["new_customers"]),
    }
    if "gross_margin" in monthly.columns and pd.notna(r.get("gross_margin")):
        out["gross_margin"] = round(float(r["gross_margin"]), 2)
        out["gross_margin_pct"] = float(r["gross_margin_pct"])
    if not prev.empty:
        p = prev.iloc[0]
        out["net_sales_prev"] = round(float(p["net_sales"]), 2)
        out["net_sales_change"] = round((out["net_sales"] - out["net_sales_prev"]) / out["net_sales_prev"], 4) if out["net_sales_prev"] else None
        out["orders_prev"] = int(p["orders"])
    cur = orders[orders["month"] == month]
    out["cancelled_or_test_excluded"] = int(cur.attrs.get("excluded", 0)) if hasattr(cur, "attrs") else 0
    return out


def decide(report: Report) -> list[dict]:
    """Rule-based 'three decisions': the things a store owner should act on this month."""
    d: list[dict] = []
    s, p, r, m = report.summary, report.products, report.reorder, report.monthly
    cur = report.params.month

    # 1. Stock: anything urgent / out of stock among products that actually sell.
    if not r.empty:
        urgent = r[r["status"].isin(["OUT OF STOCK", "URGENT"]) & (r["daily_velocity"] > 0)]
        if not urgent.empty:
            top = urgent.sort_values("units_last_window", ascending=False).head(3)
            names = "; ".join(f"{x['name']} ({x['sku']}): {x['available']:.0f} left, {x['days_of_cover']:.0f} days of cover, order {x['suggested_qty']}" for _, x in top.iterrows())
            d.append({"priority": 1, "area": "Inventory", "decision": f"Reorder now: {names}.",
                      "why": f"Days of cover are below the {report.params.lead_time_days}-day lead time, so these will sell out before a new order arrives."})
        over = r[(r["status"] == "OVERSTOCK") & (r["available"] > 0)]
        if not over.empty:
            top = over.sort_values("available", ascending=False).head(2)
            names = "; ".join(f"{x['name']} ({x['sku']}): {x['available']:.0f} units, {x['days_of_cover']:.0f} days of cover" for _, x in top.iterrows())
            d.append({"priority": 3, "area": "Inventory", "decision": f"Stop reordering and discount or bundle: {names}.",
                      "why": "More than six months of stock is cash sitting on a shelf."})

    # 2. Products: high refund rate or negative margin.
    if not p.empty:
        bad = p[(p["refund_rate"] >= 0.08) & (p["orders"] >= 5)]
        if not bad.empty:
            x = bad.sort_values("refunds", ascending=False).iloc[0]
            d.append({"priority": 2, "area": "Products",
                      "decision": f"Look at {x['name']} ({x['sku']}): {x['refund_rate']:.0%} of its sales were refunded this month.",
                      "why": "A refund rate that high usually means a product page, quality or shipping problem; fixing it is cheaper than the refunds."})
        if "margin_pct" in p.columns:
            low = p[(p["margin_pct"] < 0.30) & (p["net_sales"] > 0) & p["margin_pct"].notna()]
            if not low.empty:
                x = low.sort_values("net_sales", ascending=False).iloc[0]
                d.append({"priority": 2, "area": "Pricing",
                          "decision": f"Raise the price or the bundle size of {x['name']} ({x['sku']}): margin is {x['margin_pct']:.0%} on {x['net_sales']:,.0f} of sales.",
                          "why": "It is one of your biggest sellers and it earns the least per unit."})

    # 3. Discounts and trend.
    if s.get("discount_rate", 0) >= 0.15:
        d.append({"priority": 2, "area": "Promotions",
                  "decision": f"Discounts took {s['discount_rate']:.0%} of gross sales this month. Check which codes drove new customers and drop the ones used mostly by returning ones.",
                  "why": "Returning customers would likely have bought at full price."})
    if s.get("net_sales_change") is not None and s["net_sales_change"] <= -0.15:
        d.append({"priority": 1, "area": "Sales",
                  "decision": f"Net sales fell {abs(s['net_sales_change']):.0%} vs last month ({s['net_sales_prev']:,.0f} -> {s['net_sales']:,.0f}). Check traffic and the top 3 products first.",
                  "why": "A drop that size is rarely seasonality alone."})
    if not d:
        d.append({"priority": 3, "area": "General", "decision": "No urgent action this month: stock covers lead time, refunds and discounts are in range.",
                  "why": "Keep the same cadence and review again next month."})
    d.sort(key=lambda x: x["priority"])
    return d[:5]


def build(lines: pd.DataFrame, inventory: pd.DataFrame | None, costs: pd.DataFrame, params: Params) -> Report:
    rep = Report(params=params)
    excluded = int((lines["cancelled"] | lines["test_order"] | lines["financial_status"].isin(["voided"])).sum())
    orders = order_table(lines)
    rep.orders = orders
    rep.monthly = monthly_table(orders, lines, costs)
    rep.products = product_table(lines, costs, params.month)
    rep.reorder = reorder_table(lines, inventory, costs, params)
    rep.customers = customer_table(orders, params.month)
    rep.sources = source_table(orders, params.month)
    rep.summary = summary_dict(rep.monthly, params.month, orders)
    rep.summary["lines_excluded_cancelled_test_voided"] = excluded
    rep.notes = [
        "Gross = line item price x quantity before discounts, returns, shipping and taxes (Shopify's definition).",
        "Order-level discounts and refunds are allocated to line items in proportion to their gross value.",
        "Refunds are attributed to the order's month (the orders export has no refund date); Shopify Analytics reports returns on the refund date, so monthly 'Returns' can differ.",
        "Cancelled, voided and test (Bogus gateway) orders are excluded from all sales figures.",
        "Dates use the store's local time as exported (the UTC offset is dropped, not converted).",
        f"Velocity = units sold in the last {params.velocity_window} days / {params.velocity_window}. Days of cover = available / velocity. Reorder point = velocity x (lead time {params.lead_time_days} + safety {params.safety_days} days). Suggested qty covers lead time + safety + {params.review_days} days of review minus available and incoming.",
        "New customer = first order in the data for that email; orders without email are counted as new.",
        "Margin figures need unit costs (Products export 'Cost per item' or a sku,cost CSV); they are blank otherwise.",
    ]
    rep.decisions = decide(rep)
    return rep
