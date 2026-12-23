import csv
from pathlib import Path

import pandas as pd
import pytest

from shopify_report.analyze import Params, build, reorder_table
from shopify_report.load import load_costs, load_inventory, load_orders
from shopify_report.render import write_excel, write_markdown

ORDER_COLS = ["Name", "Email", "Financial Status", "Paid at", "Fulfillment Status", "Currency", "Subtotal", "Shipping", "Taxes",
              "Total", "Discount Code", "Discount Amount", "Created at", "Lineitem quantity", "Lineitem name", "Lineitem price",
              "Lineitem sku", "Cancelled at", "Payment Method", "Refunded Amount", "Source", "Lineitem discount"]


def _orders_csv(tmp_path: Path) -> Path:
    rows = [
        # order 1: two lines, 10% order discount, no refund
        dict(Name="#1", Email="a@x.com", **{"Financial Status": "paid", "Paid at": "2026-11-02 10:00:00 -0500", "Fulfillment Status": "fulfilled",
             "Currency": "USD", "Subtotal": "54.00", "Shipping": "0.00", "Taxes": "3.78", "Total": "57.78", "Discount Code": "W10",
             "Discount Amount": "6.00", "Created at": "2026-11-02 23:30:00 -0500", "Lineitem quantity": "1", "Lineitem name": "Candle",
             "Lineitem price": "24.00", "Lineitem sku": "CAN", "Cancelled at": "", "Payment Method": "shopify_payments",
             "Refunded Amount": "0.00", "Source": "web", "Lineitem discount": "0.00"}),
        {"Name": "", "Lineitem quantity": "1", "Lineitem name": "Gift", "Lineitem price": "36.00", "Lineitem sku": "GFT", "Lineitem discount": "0.00"},
        # order 2: cancelled (must be excluded and must NOT leak into order 3)
        dict(Name="#2", Email="b@x.com", **{"Financial Status": "voided", "Paid at": "", "Fulfillment Status": "unfulfilled", "Currency": "USD",
             "Subtotal": "24.00", "Shipping": "6.95", "Taxes": "1.68", "Total": "32.63", "Discount Code": "", "Discount Amount": "0.00",
             "Created at": "2026-11-03 09:00:00 -0500", "Lineitem quantity": "1", "Lineitem name": "Candle", "Lineitem price": "24.00",
             "Lineitem sku": "CAN", "Cancelled at": "2026-11-03 12:00:00 -0500", "Payment Method": "shopify_payments",
             "Refunded Amount": "0.00", "Source": "web", "Lineitem discount": "0.00"}),
        # order 3: returning customer a@x.com, half refunded
        dict(Name="#3", Email="a@x.com", **{"Financial Status": "partially_refunded", "Paid at": "2026-11-10 10:00:00 -0500",
             "Fulfillment Status": "fulfilled", "Currency": "USD", "Subtotal": "48.00", "Shipping": "6.95", "Taxes": "3.36", "Total": "58.31",
             "Discount Code": "", "Discount Amount": "0.00", "Created at": "2026-11-10 10:00:00 -0500", "Lineitem quantity": "2",
             "Lineitem name": "Candle", "Lineitem price": "24.00", "Lineitem sku": "CAN", "Cancelled at": "",
             "Payment Method": "paypal", "Refunded Amount": "24.00", "Source": "pos", "Lineitem discount": "0.00"}),
        # order 4: test order (bogus gateway)
        dict(Name="#4", Email="t@x.com", **{"Financial Status": "paid", "Paid at": "2026-11-11 10:00:00 -0500", "Fulfillment Status": "fulfilled",
             "Currency": "USD", "Subtotal": "24.00", "Shipping": "0.00", "Taxes": "0.00", "Total": "24.00", "Discount Code": "",
             "Discount Amount": "0.00", "Created at": "2026-11-11 10:00:00 -0500", "Lineitem quantity": "1", "Lineitem name": "Candle",
             "Lineitem price": "24.00", "Lineitem sku": "CAN", "Cancelled at": "", "Payment Method": "bogus", "Refunded Amount": "0.00",
             "Source": "web", "Lineitem discount": "0.00"}),
        # order 5: October, for the trend
        dict(Name="#5", Email="c@x.com", **{"Financial Status": "paid", "Paid at": "2026-10-05 10:00:00 -0500", "Fulfillment Status": "fulfilled",
             "Currency": "USD", "Subtotal": "36.00", "Shipping": "6.95", "Taxes": "2.52", "Total": "45.47", "Discount Code": "",
             "Discount Amount": "0.00", "Created at": "2026-10-05 10:00:00 -0500", "Lineitem quantity": "1", "Lineitem name": "Gift",
             "Lineitem price": "36.00", "Lineitem sku": "GFT", "Cancelled at": "", "Payment Method": "shopify_payments",
             "Refunded Amount": "0.00", "Source": "web", "Lineitem discount": "0.00"}),
    ]
    p = tmp_path / "orders.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ORDER_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in ORDER_COLS})
    return p


def _inventory_csv(tmp_path: Path) -> Path:
    p = tmp_path / "inventory.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Handle", "Title", "SKU", "Location", "Incoming", "Unavailable", "Committed", "Available", "On hand"])
        w.writerow(["candle", "Candle", "CAN", "Main", "0", "0", "0", "10", "10"])
        w.writerow(["candle", "Candle", "CAN", "Second", "5", "0", "0", "4", "4"])
        w.writerow(["gift", "Gift", "GFT", "Main", "0", "0", "0", "500", "500"])
    return p


def test_loader_fills_order_fields_only_within_the_same_order(tmp_path):
    df = load_orders([_orders_csv(tmp_path)])
    assert len(df) == 6
    second_line = df[(df["Name"] == "#1") & (df["Lineitem sku"] == "GFT")].iloc[0]
    assert second_line["Email"] == "a@x.com" and second_line["Discount Amount"] == 6.0
    # order 3 must not inherit order 2's cancellation
    assert not df[df["Name"] == "#3"]["cancelled"].any()
    assert df[df["Name"] == "#2"]["cancelled"].all()
    # local wall time is kept: 23:30 stays on Nov 2
    assert df[df["Name"] == "#1"]["order_date"].iloc[0] == pd.Timestamp("2026-11-02")


def test_discount_and_refund_allocation_and_exclusions(tmp_path):
    lines = load_orders([_orders_csv(tmp_path)])
    rep = build(lines, None, pd.DataFrame(columns=["sku", "unit_cost"]), Params(month="2026-11"))
    s = rep.summary
    # valid November orders: #1 (gross 60, discount 6) and #3 (gross 48, refund 24); #2 voided and #4 test excluded
    assert s["orders"] == 2
    assert s["gross"] == pytest.approx(108.0)
    assert s["discounts"] == pytest.approx(6.0)
    assert s["refunds"] == pytest.approx(24.0)
    assert s["net_sales"] == pytest.approx(78.0)
    assert s["new_customers"] == 1  # a@x.com is new on #1 and returning on #3
    # order 1's discount is split 24:36 between the two lines
    o1 = lines[lines["Name"] == "#1"].set_index("Lineitem sku")["discount"]
    assert o1["CAN"] == pytest.approx(2.4) and o1["GFT"] == pytest.approx(3.6)
    assert s["lines_excluded_cancelled_test_voided"] == 2


def test_reorder_status_and_suggested_quantity(tmp_path):
    lines = load_orders([_orders_csv(tmp_path)])
    inv = load_inventory(_inventory_csv(tmp_path))
    assert inv.set_index("sku").loc["CAN", "available"] == 14 and inv.set_index("sku").loc["CAN", "incoming"] == 5
    params = Params(month="2026-11", lead_time_days=21, safety_days=7, review_days=30, velocity_window=30)
    r = reorder_table(lines, inv, pd.DataFrame(columns=["sku", "unit_cost"]), params).set_index("sku")
    # CAN sold 3 units in the last 30 days (orders #1 and #3; voided and test excluded) -> 0.1/day -> 140 days of cover -> OK
    assert r.loc["CAN", "units_last_window"] == 3
    assert r.loc["CAN", "status"] == "OK"
    # GFT: 1 unit on Nov 2 -> velocity 0.033/day, 500 available -> OVERSTOCK
    assert r.loc["GFT", "status"] == "OVERSTOCK"
    # suggested qty = ceil(velocity*(21+7+30) - available - incoming) clipped at 0
    assert r.loc["CAN", "suggested_qty"] == 0


def test_costs_and_outputs(tmp_path):
    lines = load_orders([_orders_csv(tmp_path)])
    costs_csv = tmp_path / "costs.csv"
    costs_csv.write_text("sku,cost\nCAN,7.00\nGFT,14.00\n", encoding="utf-8")
    costs = load_costs(None, costs_csv)
    rep = build(lines, load_inventory(_inventory_csv(tmp_path)), costs, Params(month="2026-11"))
    # COGS Nov: CAN 3 units * 7 + GFT 1 * 14 = 35 -> margin = 78 - 35 = 43
    assert rep.summary["gross_margin"] == pytest.approx(43.0)
    xlsx = write_excel(rep, tmp_path / "out" / "r.xlsx")
    md = write_markdown(rep, tmp_path / "out" / "r.md", store_name="Test store")
    assert xlsx.exists() and md.exists()
    text = md.read_text(encoding="utf-8")
    assert "Net sales USD 78" in text and "The three decisions" in text
    from openpyxl import load_workbook
    wb = load_workbook(xlsx)
    assert wb.sheetnames == ["Summary", "Monthly", "Products", "Reorder", "Customers and sources", "Orders", "Method"]
