"""Excel and CSV export. Excel needs the optional openpyxl package; CSV always works."""
import csv
import io
import re
import zipfile

from evo_core import all_blocks, cell_value, leaderboard_rows, stat_value

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    HAVE_XLSX = True
except ImportError:  # pragma: no cover - depends on the machine
    HAVE_XLSX = False


def safe(v):
    """Stop spreadsheet formula injection: text that starts like a formula is quoted."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def display(v):
    if v is True:
        return "Yes"
    if v is False:
        return "No"
    return "" if v is None else v


def tables(doc):
    for page, b in all_blocks(doc):
        if b["type"] == "table":
            header = [c["name"] for c in b["columns"]]
            rows = [[display(cell_value(b, r, c)) for c in b["columns"]] for r in b["rows"]]
            yield page, b, header, rows


def sheet_name(title, used):
    base = re.sub(r"[\[\]:*?/\\]", "", title)[:28] or "Sheet"
    name, n = base, 2
    while name.lower() in used:
        name = f"{base[:25]} {n}"
        n += 1
    used.add(name.lower())
    return name


def build_xlsx(doc) -> bytes:
    if not HAVE_XLSX:
        raise RuntimeError("Excel export needs openpyxl: run  py -m pip install openpyxl")
    wb = Workbook()
    ws = wb.active
    used = set()
    ws.title = sheet_name("Event", used)
    ev = doc["event"]
    head = PatternFill("solid", fgColor="1F2430")
    hfont = Font(bold=True, color="FFFFFF")
    ws.append([safe(ev["name"])])
    ws["A1"].font = Font(bold=True, size=16)
    for label, key in (("Tagline", "tagline"), ("Date", "date"), ("Venue", "venue"), ("Organiser", "organiser")):
        if ev.get(key):
            ws.append([label, safe(ev[key])])
    ws.append([])
    ws.append(["Summary"])
    ws.cell(ws.max_row, 1).font = Font(bold=True)
    for page, b in all_blocks(doc):
        if b["type"] == "stat":
            ws.append([safe(f"{page['name']} / {b['title']}"), stat_value(doc, b)])
        elif b["type"] == "counter":
            ws.append([safe(f"{page['name']} / {b['title']}"), b["value"]])
        elif b["type"] == "leaderboard":
            ws.append([safe(f"{page['name']} / {b['title']}")])
            for rank, name, score in leaderboard_rows(doc, b):
                ws.append([f"  #{rank}", safe(name), score])
        elif b["type"] == "checklist":
            done = sum(1 for i in b["items"] if i["done"])
            ws.append([safe(f"{page['name']} / {b['title']}"), f"{done} of {len(b['items'])} done"])
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 28

    for page, b, header, rows in tables(doc):
        w = wb.create_sheet(sheet_name(b["title"], used))
        w.append([safe(h) for h in header])
        for c in w[1]:
            c.fill, c.font = head, hfont
            c.alignment = Alignment(vertical="center")
        for r in rows:
            w.append([safe(v) for v in r])
        w.freeze_panes = "A2"
        if rows:
            w.auto_filter.ref = f"A1:{get_column_letter(len(header))}{len(rows) + 1}"
        for i, h in enumerate(header, 1):
            longest = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:500]])
            w.column_dimensions[get_column_letter(i)].width = min(48, max(10, longest + 2))

    log = wb.create_sheet(sheet_name("History", used))
    log.append(["When (UTC ms)", "Who", "What"])
    for c in log[1]:
        c.fill, c.font = head, hfont
    for h in doc.get("history", []):
        log.append([h["t"], safe(h["who"]), safe(h["msg"])])
    log.column_dimensions["C"].width = 90
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def table_csv(header, rows) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([safe(h) for h in header])
    for r in rows:
        w.writerow([safe(v) for v in r])
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM so Excel opens UTF-8 names correctly


def build_csv_zip(doc) -> bytes:
    buf = io.BytesIO()
    used = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for page, b, header, rows in tables(doc):
            z.writestr(sheet_name(f"{page['name']} - {b['title']}", used) + ".csv", table_csv(header, rows))
    return buf.getvalue()
