"""Write the report: an Excel workbook (6 sheets, formatted) and a one-page Markdown summary."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .analyze import Report

HEADER_FILL = PatternFill("solid", fgColor="101828")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14)
STATUS_FILL = {
    "OUT OF STOCK": "FECACA", "URGENT": "FED7AA", "REORDER": "FEF08A", "OK": "DCFCE7",
    "OVERSTOCK": "DBEAFE", "NO SALES": "E5E7EB", "INACTIVE": "F3F4F6",
}
MONEY = '#,##0.00'
PCT = '0.0%'
MONEY_COLS = {"net_sales", "gross", "discounts", "discount", "refunds", "refund", "aov", "cogs", "gross_margin",
              "suggested_cost", "unit_cost", "shipping", "taxes", "total", "net_sales_prev"}
PCT_COLS = {"refund_rate", "discount_rate", "gross_margin_pct", "margin_pct", "share_of_net_sales", "units_change",
            "net_sales_change", "share"}


def _write_df(ws, df: pd.DataFrame, start_row: int = 1, title: str | None = None) -> int:
    row = start_row
    if title:
        ws.cell(row=row, column=1, value=title).font = TITLE_FONT
        row += 2
    cols = list(df.columns)
    for j, c in enumerate(cols, start=1):
        cell = ws.cell(row=row, column=j, value=str(c).replace("_", " "))
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
    for i, rec in enumerate(df.itertuples(index=False), start=row + 1):
        for j, (c, v) in enumerate(zip(cols, rec), start=1):
            if v is pd.NA or v is None or (isinstance(v, float) and pd.isna(v)):
                v = None
            elif isinstance(v, float) and v in (float("inf"), float("-inf")):
                v = "∞"
            elif hasattr(v, "to_pydatetime"):
                v = None if pd.isna(v) else v.to_pydatetime()
            elif hasattr(v, "item") and not isinstance(v, (str, bytes)):
                try:
                    v = v.item()
                except (ValueError, AttributeError):
                    v = str(v)
            elif not isinstance(v, (str, int, float, bool)):
                v = str(v)
            cell = ws.cell(row=i, column=j, value=v)
            if c in MONEY_COLS:
                cell.number_format = MONEY
            elif c in PCT_COLS:
                cell.number_format = PCT
            if c == "status" and isinstance(v, str) and v in STATUS_FILL:
                cell.fill = PatternFill("solid", fgColor=STATUS_FILL[v])
    for j, c in enumerate(cols, start=1):
        width = max([len(str(c))] + [len(str(x)) for x in df[c].head(200).tolist()]) if len(df) else len(str(c))
        ws.column_dimensions[get_column_letter(j)].width = min(max(10, width + 2), 48)
    ws.freeze_panes = ws.cell(row=row + 1, column=1)
    return row + len(df) + 2


def write_excel(rep: Report, path: str | Path) -> Path:
    wb = Workbook()
    s = rep.summary
    cur = rep.params.currency

    # Summary
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"Monthly report: {s.get('month')}"
    ws["A1"].font = TITLE_FONT
    kpis = [("Net sales", s.get("net_sales"), MONEY), ("Orders", s.get("orders"), "0"), ("Average order value", s.get("aov"), MONEY),
            ("Gross sales", s.get("gross"), MONEY), ("Discounts", s.get("discounts"), MONEY), ("Refunds", s.get("refunds"), MONEY),
            ("Refund rate", s.get("refund_rate"), PCT), ("Discount rate", s.get("discount_rate"), PCT),
            ("New customers", s.get("new_customers"), "0")]
    if "gross_margin" in s:
        kpis += [("Gross margin", s["gross_margin"], MONEY), ("Gross margin %", s["gross_margin_pct"], PCT)]
    if s.get("net_sales_prev") is not None:
        kpis += [("Net sales previous month", s["net_sales_prev"], MONEY), ("Change vs previous month", s.get("net_sales_change"), PCT)]
    r = 3
    ws.cell(row=r, column=1, value="KPI").font = HEADER_FONT
    ws.cell(row=r, column=1).fill = HEADER_FILL
    ws.cell(row=r, column=2, value=f"Value ({cur})").font = HEADER_FONT
    ws.cell(row=r, column=2).fill = HEADER_FILL
    for name, val, fmt in kpis:
        r += 1
        ws.cell(row=r, column=1, value=name)
        c = ws.cell(row=r, column=2, value=val)
        c.number_format = fmt
    r += 2
    ws.cell(row=r, column=1, value="Decisions this month").font = TITLE_FONT
    r += 1
    for j, h in enumerate(["#", "Area", "Decision", "Why"], start=1):
        c = ws.cell(row=r, column=j, value=h)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
    for i, d in enumerate(rep.decisions, start=1):
        r += 1
        ws.cell(row=r, column=1, value=i)
        ws.cell(row=r, column=2, value=d["area"])
        ws.cell(row=r, column=3, value=d["decision"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=r, column=4, value=d["why"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 45
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 70
    ws.column_dimensions["D"].width = 60

    # Monthly + charts
    ws2 = wb.create_sheet("Monthly")
    end = _write_df(ws2, rep.monthly, title="Last 12 months")
    if len(rep.monthly) >= 2:
        hdr = 3
        first, last = hdr + 1, hdr + len(rep.monthly)
        cols = list(rep.monthly.columns)
        ch = LineChart()
        ch.title, ch.height, ch.width = "Net sales by month", 7.5, 18
        data = Reference(ws2, min_col=cols.index("net_sales") + 1, min_row=hdr, max_row=last)
        cats = Reference(ws2, min_col=cols.index("month") + 1, min_row=first, max_row=last)
        ch.add_data(data, titles_from_data=True)
        ch.set_categories(cats)
        ws2.add_chart(ch, f"A{end + 1}")
        ch2 = BarChart()
        ch2.title, ch2.height, ch2.width = "Orders by month", 7.5, 18
        data2 = Reference(ws2, min_col=cols.index("orders") + 1, min_row=hdr, max_row=last)
        ch2.add_data(data2, titles_from_data=True)
        ch2.set_categories(cats)
        ws2.add_chart(ch2, f"A{end + 17}")

    ws3 = wb.create_sheet("Products")
    _write_df(ws3, rep.products, title=f"Products, {s.get('month')}")
    ws4 = wb.create_sheet("Reorder")
    if rep.reorder.empty:
        ws4["A1"] = "No inventory export was given, so there is no reorder list."
    else:
        _write_df(ws4, rep.reorder, title="Reorder list (sorted by urgency)")
    ws5 = wb.create_sheet("Customers and sources")
    nxt = _write_df(ws5, rep.customers, title=f"Customers, {s.get('month')}")
    _write_df(ws5, rep.sources, start_row=nxt, title="Orders by source")
    ws6 = wb.create_sheet("Orders")
    _write_df(ws6, rep.orders.sort_values("created_at", ascending=False), title="Clean order list (cancelled, voided and test orders excluded)")
    ws7 = wb.create_sheet("Method")
    ws7["A1"] = "How the numbers are computed"
    ws7["A1"].font = TITLE_FONT
    for i, n in enumerate(rep.notes, start=3):
        ws7.cell(row=i, column=1, value=f"- {n}").alignment = Alignment(wrap_text=True, vertical="top")
    ws7.column_dimensions["A"].width = 120

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def _money(v, cur):
    return f"{cur} {v:,.0f}" if v is not None else "n/a"


def write_markdown(rep: Report, path: str | Path, store_name: str = "Your store") -> Path:
    s, cur = rep.summary, rep.params.currency
    lines = [f"# {store_name}: monthly report, {s.get('month')}", ""]
    chg = s.get("net_sales_change")
    chg_txt = f" ({chg:+.0%} vs previous month)" if chg is not None else ""
    lines += [
        f"**Net sales {_money(s.get('net_sales'), cur)}{chg_txt}**, {s.get('orders')} orders, average order {_money(s.get('aov'), cur)}.",
        f"Refunds {_money(s.get('refunds'), cur)} ({s.get('refund_rate', 0):.1%} of gross), discounts {_money(s.get('discounts'), cur)} ({s.get('discount_rate', 0):.1%} of gross), {s.get('new_customers')} new customers.",
    ]
    if "gross_margin" in s:
        lines.append(f"Gross margin {_money(s['gross_margin'], cur)} ({s['gross_margin_pct']:.1%}).")
    lines += ["", "## The three decisions", ""]
    for i, d in enumerate(rep.decisions[:3], start=1):
        lines.append(f"{i}. **{d['area']}.** {d['decision']} _{d['why']}_")
    if not rep.products.empty:
        lines += ["", "## Top products (net sales)", "", "| SKU | Product | Units | Net sales | Refund rate |", "|---|---|---:|---:|---:|"]
        for _, p in rep.products.head(8).iterrows():
            lines.append(f"| {p['sku']} | {p['name']} | {p['units']:.0f} | {p['net_sales']:,.0f} | {p['refund_rate']:.1%} |")
    if not rep.reorder.empty:
        act = rep.reorder[rep.reorder["status"].isin(["OUT OF STOCK", "URGENT", "REORDER"])]
        if not act.empty:
            lines += ["", "## Reorder list", "", "| SKU | Product | Available | Days of cover | Suggested qty | Status |", "|---|---|---:|---:|---:|---|"]
            for _, r in act.head(12).iterrows():
                doc = "∞" if r["days_of_cover"] == float("inf") else f"{r['days_of_cover']:.0f}"
                lines.append(f"| {r['sku']} | {r['name']} | {r['available']:.0f} | {doc} | {r['suggested_qty']} | {r['status']} |")
    if not rep.monthly.empty and len(rep.monthly) > 1:
        lines += ["", "## Trend (last months)", "", "| Month | Orders | Net sales | Refund rate |", "|---|---:|---:|---:|"]
        for _, m in rep.monthly.tail(6).iterrows():
            lines.append(f"| {m['month']} | {m['orders']} | {m['net_sales']:,.0f} | {m['refund_rate']:.1%} |")
    lines += ["", "## Method", ""] + [f"- {n}" for n in rep.notes]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
