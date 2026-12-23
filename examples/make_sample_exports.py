"""Generate realistic Shopify-format exports for a fictional candle store so you can try the tool.

Writes examples/orders_export.csv, examples/inventory_export.csv and examples/products_export.csv
with the same column names Shopify uses (orders: 71 columns, first row of each order carries the
order-level fields, following line items leave them blank).
"""
from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(7)
HERE = Path(__file__).parent
TZ = "-0500"

PRODUCTS = [
    # sku, name, price, cost, weekly base units, on hand, incoming
    ("CAN-8-VAN", "Vanilla Bourbon Soy Candle 8oz", 24.00, 7.10, 52, 95, 0),
    ("CAN-8-CED", "Cedar Smoke Soy Candle 8oz", 24.00, 7.30, 31, 260, 0),
    ("CAN-12-AMB", "Amber Fig Soy Candle 12oz", 34.00, 10.20, 22, 180, 120),
    ("CAN-8-SEA", "Linen Sea Salt Soy Candle 8oz", 24.00, 7.10, 18, 140, 0),
    ("DIF-12", "Amber Fig Reed Diffuser", 28.00, 9.40, 12, 70, 0),
    ("SET-DISC", "Discovery Set (4 minis)", 36.00, 14.90, 15, 90, 0),
    ("GFT-03", "Gift Set of Three", 59.00, 21.50, 11, 60, 0),
    ("ACC-WARM", "Ceramic Candle Warmer", 42.00, 19.00, 1, 310, 0),
    ("ACC-TRIM", "Wick Trimmer", 12.00, 3.10, 9, 45, 0),
    ("ACC-MATCH", "Long Matches Box", 6.00, 1.40, 14, 400, 0),
]
SEASON = {4: 0.8, 5: 0.85, 6: 0.8, 7: 0.75, 8: 0.85, 9: 1.0, 10: 1.2, 11: 1.9}  # Nov = BFCM
FIRST = ["Ana", "Mark", "Sofia", "James", "Lucia", "Tom", "Nora", "Chen", "Priya", "Liam", "Emma", "Noah", "Olivia", "Ava", "Mia", "Ethan"]
LAST = ["Lopez", "Taylor", "Reyes", "Chen", "Patel", "Brown", "Kim", "Nguyen", "Smith", "Garcia", "Miller", "Davis"]
STATES = ["NY", "CA", "TX", "FL", "IL", "WA", "MA", "CO", "OR", "GA"]
CODES = [None, None, None, None, "WELCOME10", "FALL15", "BFCM20"]

ORDER_COLS = ["Name", "Phone", "Email", "Financial Status", "Paid at", "Fulfillment Status", "Fulfilled at", "Accepts Marketing",
              "Currency", "Subtotal", "Shipping", "Taxes", "Total", "Discount Code", "Discount Amount", "Shipping Method", "Created at",
              "Lineitem quantity", "Lineitem name", "Lineitem price", "Lineitem compare at price", "Lineitem sku",
              "Lineitem requires shipping", "Lineitem taxable", "Lineitem fulfillment status", "Billing Name", "Billing Street",
              "Billing Address1", "Billing Address2", "Billing Company", "Billing City", "Billing Zip", "Billing Province",
              "Billing Province Name", "Billing Country", "Billing Phone", "Shipping Name", "Shipping Street", "Shipping Address1",
              "Shipping Address2", "Shipping Company", "Shipping City", "Shipping Zip", "Shipping Province", "Shipping Province Name",
              "Shipping Country", "Shipping Phone", "Notes", "Note Attributes", "Cancelled at", "Payment Method",
              "Payment Reference", "Refunded Amount", "Vendor", "Outstanding Balance", "Employee", "Location", "Device ID", "Id",
              "Tags", "Risk Level", "Source", "Lineitem discount", "Tax 1 Name", "Tax 1 Value", "Tax 2 Name", "Tax 2 Value",
              "Tax 3 Name", "Tax 3 Value", "Tax 4 Name", "Tax 4 Value", "Tax 5 Name", "Tax 5 Value", "Phone", "Receipt Number",
              "Duties", "Billing Province Name", "Shipping Province Name", "Payment ID", "Payment Terms Name", "Next Payment Due At",
              "Payment References"]


def ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S ") + TZ


def main() -> None:
    customers: dict[str, dict] = {}
    rows: list[dict] = []
    order_no = 1001
    start = datetime(2026, 4, 1)
    end = datetime(2026, 11, 30, 23, 59)
    day = start
    while day <= end:
        base = 9 * SEASON.get(day.month, 1.0)
        if day.weekday() >= 5:
            base *= 1.25
        if day.month == 11 and 27 <= day.day <= 30:
            base *= 2.2
        n_orders = max(0, int(random.gauss(base, base * 0.35)))
        for _ in range(n_orders):
            hour = random.choices(range(24), weights=[1, 1, 1, 1, 1, 2, 3, 5, 7, 8, 9, 9, 9, 9, 8, 8, 8, 9, 10, 10, 9, 7, 5, 3])[0]
            created = day.replace(hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59))
            # returning customer 28% of the time
            if customers and random.random() < 0.28:
                email = random.choice(list(customers))
                cust = customers[email]
            else:
                f, l = random.choice(FIRST), random.choice(LAST)
                email = f"{f.lower()}.{l.lower()}{random.randint(1, 999)}@example.com"
                cust = {"name": f"{f} {l}", "state": random.choice(STATES)}
                customers[email] = cust
            n_lines = random.choices([1, 2, 3, 4], weights=[55, 28, 12, 5])[0]
            picks = random.sample(PRODUCTS, k=min(n_lines, len(PRODUCTS)))
            # weight by popularity: re-pick with probability proportional to weekly units
            weights = [p[4] for p in PRODUCTS]
            picks = []
            while len(picks) < n_lines:
                p = random.choices(PRODUCTS, weights=weights)[0]
                if p not in picks:
                    picks.append(p)
            lines = []
            for p in picks:
                qty = random.choices([1, 2, 3], weights=[78, 17, 5])[0]
                lines.append((p, qty))
            subtotal_gross = sum(p[2] * q for p, q in lines)
            code = random.choice(CODES) if created.month != 11 else random.choice(CODES + ["BFCM20", "BFCM20"])
            disc_rate = {"WELCOME10": 0.10, "FALL15": 0.15, "BFCM20": 0.20}.get(code, 0.0)
            discount = round(subtotal_gross * disc_rate, 2)
            subtotal = round(subtotal_gross - discount, 2)
            shipping = 0.0 if subtotal >= 60 else 6.95
            taxes = round(subtotal * 0.07, 2)
            total = round(subtotal + shipping + taxes, 2)
            source = random.choices(["web", "pos", "shopify_draft_order"], weights=[92, 6, 2])[0]
            fin = "paid"
            refunded = 0.0
            cancelled_at = ""
            r = random.random()
            if r < 0.025:
                fin, cancelled_at = "voided", ts(created + timedelta(hours=random.randint(1, 30)))
            elif r < 0.06:
                # partial or full refund; Discovery Set refunds more often
                refunded = round(total if random.random() < 0.6 else total * 0.5, 2)
                fin = "refunded" if refunded == total else "partially_refunded"
            if any(p[0] == "SET-DISC" for p, _ in lines) and random.random() < 0.06 and fin == "paid":
                refunded, fin = round(total * 0.5, 2), "partially_refunded"
            test = random.random() < 0.004
            pay = "bogus" if test else random.choice(["shopify_payments", "shopify_payments", "paypal"])
            fulfilled = "fulfilled" if fin != "voided" else "unfulfilled"
            name = f"#{order_no}"
            for i, (p, qty) in enumerate(lines):
                row = {c: "" for c in ORDER_COLS}
                if i == 0:
                    row.update({
                        "Name": name, "Email": email, "Financial Status": fin, "Paid at": ts(created) if fin != "voided" else "",
                        "Fulfillment Status": fulfilled, "Fulfilled at": ts(created + timedelta(days=1)) if fulfilled == "fulfilled" else "",
                        "Accepts Marketing": random.choice(["yes", "no"]), "Currency": "USD", "Subtotal": f"{subtotal:.2f}",
                        "Shipping": f"{shipping:.2f}", "Taxes": f"{taxes:.2f}", "Total": f"{total:.2f}", "Discount Code": code or "",
                        "Discount Amount": f"{discount:.2f}", "Shipping Method": "Standard" if shipping else "Free Shipping",
                        "Created at": ts(created), "Billing Name": cust["name"], "Billing City": "Springfield", "Billing Zip": "10001",
                        "Billing Province": cust["state"], "Billing Country": "US", "Shipping Name": cust["name"], "Shipping City": "Springfield",
                        "Shipping Zip": "10001", "Shipping Province": cust["state"], "Shipping Country": "US", "Cancelled at": cancelled_at,
                        "Payment Method": pay, "Refunded Amount": f"{refunded:.2f}", "Vendor": "Ember & Oak", "Id": str(5900000000000 + order_no),
                        "Risk Level": "Low", "Source": source, "Tax 1 Name": "State Tax", "Tax 1 Value": f"{taxes:.2f}",
                    })
                row.update({
                    "Lineitem quantity": str(qty), "Lineitem name": p[1], "Lineitem price": f"{p[2]:.2f}",
                    "Lineitem compare at price": "", "Lineitem sku": p[0], "Lineitem requires shipping": "true",
                    "Lineitem taxable": "true", "Lineitem fulfillment status": fulfilled if fin != "voided" else "pending",
                    "Lineitem discount": "0.00", "Vendor": "Ember & Oak",
                })
                rows.append(row)
            order_no += 1
        day += timedelta(days=1)

    with open(HERE / "orders_export.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ORDER_COLS)
        w.writeheader()
        w.writerows(rows)

    inv_cols = ["Handle", "Title", "Option1 Name", "Option1 Value", "Option2 Name", "Option2 Value", "Option3 Name", "Option3 Value",
                "SKU", "HS Code", "COO", "Location", "Bin name", "Incoming", "Unavailable", "Committed", "Available", "On hand"]
    with open(HERE / "inventory_export.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=inv_cols)
        w.writeheader()
        for sku, name, price, cost, weekly, on_hand, incoming in PRODUCTS:
            committed = random.randint(0, 6)
            w.writerow({"Handle": name.lower().replace(" ", "-"), "Title": name, "Option1 Name": "Title", "Option1 Value": "Default Title",
                        "SKU": sku, "HS Code": "340600", "COO": "US", "Location": "Main warehouse", "Bin name": "",
                        "Incoming": incoming, "Unavailable": 0, "Committed": committed, "Available": on_hand - committed, "On hand": on_hand})

    prod_cols = ["Handle", "Title", "Body (HTML)", "Vendor", "Product Category", "Type", "Tags", "Published", "Option1 Name", "Option1 Value",
                 "Variant SKU", "Variant Grams", "Variant Inventory Tracker", "Variant Inventory Qty", "Variant Inventory Policy",
                 "Variant Fulfillment Service", "Variant Price", "Variant Compare At Price", "Variant Requires Shipping", "Variant Taxable",
                 "Cost per item", "Status"]
    with open(HERE / "products_export.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=prod_cols)
        w.writeheader()
        for sku, name, price, cost, weekly, on_hand, incoming in PRODUCTS:
            w.writerow({"Handle": name.lower().replace(" ", "-"), "Title": name, "Vendor": "Ember & Oak", "Type": "Home fragrance",
                        "Published": "true", "Option1 Name": "Title", "Option1 Value": "Default Title", "Variant SKU": sku,
                        "Variant Grams": 450, "Variant Inventory Tracker": "shopify", "Variant Inventory Qty": on_hand,
                        "Variant Inventory Policy": "deny", "Variant Fulfillment Service": "manual", "Variant Price": f"{price:.2f}",
                        "Variant Requires Shipping": "true", "Variant Taxable": "true", "Cost per item": f"{cost:.2f}", "Status": "active"})
    print(f"orders rows: {len(rows)}, orders: {order_no - 1001}, customers: {len(customers)}")


if __name__ == "__main__":
    main()
