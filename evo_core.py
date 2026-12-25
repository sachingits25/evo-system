"""Evo System core: the event document and every change that can be made to it.

The whole event lives in one JSON document. Browsers never send a new
document; they send small "operations" (ops) such as "add a row" or
"change this cell". Every op is checked here, so a bad or hostile request
can never corrupt the event. This file has no web code, so it is easy to test.
"""
import copy
import re
import secrets
import time

SCHEMA = 1

BLOCK_TYPES = {
    "table": "Table: rows and columns you define (teams, players, budget, schedule...)",
    "leaderboard": "Leaderboard: ranks rows of a table by a score column",
    "stat": "Stat: one big number worked out from a table (total, average, count)",
    "counter": "Counter: a big number with + and - buttons (attendance, tokens, laps)",
    "timer": "Timer: a shared countdown or stopwatch everyone sees",
    "checklist": "Checklist: tasks to tick off",
    "notes": "Notes: free text (rules, contacts, instructions)",
    "announce": "Announcement: a big banner message",
    "link": "Links: buttons to forms, maps, live streams",
}
COLUMN_TYPES = ["text", "number", "choice", "check", "date", "time", "rating", "link", "total"]
PRESETS = ["midnight", "paper", "neon", "campus", "arena", "gala", "forest", "sunset",
           "ocean", "terminal", "festival", "mono"]
FONTS = ["system", "serif", "mono", "rounded", "condensed", "display"]
PATTERNS = ["none", "dots", "grid", "glow", "stripes", "waves"]
AGGS = ["count", "sum", "avg", "min", "max", "checked"]

MAX_PAGES = 30
MAX_BLOCKS = 60          # per page
MAX_COLS = 40
MAX_ROWS = 5000          # per table
MAX_ITEMS = 500          # checklist items / links
MAX_TEXT = 4000
MAX_LOGO = 150_000       # data: URL length
HISTORY = 400
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class OpError(Exception):
    """A request that cannot be applied; the message is shown to the user."""


def now_ms():
    return int(time.time() * 1000)


def new_id(prefix=""):
    return prefix + secrets.token_hex(5)


# ---------------------------------------------------------------- cleaning
def text(v, maxlen=120, default=""):
    if v is None:
        return default
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        raise OpError("Expected text.")
    s = str(v).replace("\r\n", "\n").replace("\r", "\n")
    s = "".join(ch for ch in s if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    if maxlen <= 200:
        s = s.replace("\n", " ")
    return s.strip()[:maxlen]


def number(v, lo=-1e12, hi=1e12):
    if isinstance(v, bool) or v is None or v == "":
        return None
    try:
        x = float(str(v).replace(",", "").strip())
    except ValueError:
        raise OpError("Expected a number.")
    if x != x or x in (float("inf"), float("-inf")):
        raise OpError("Expected a number.")
    x = max(lo, min(hi, x))
    return int(x) if x == int(x) and abs(x) < 1e15 else round(x, 6)


def integer(v, lo, hi, default=None):
    if v is None and default is not None:
        return default
    x = number(v, lo, hi)
    if x is None:
        if default is not None:
            return default
        raise OpError("Expected a number.")
    return int(x)


def choice(v, allowed, default=None):
    if v in allowed:
        return v
    if default is not None:
        return default
    raise OpError("Unknown option.")


def colour(v, default):
    if isinstance(v, str) and HEX.match(v):
        return v.lower()
    if v in (None, ""):
        return default
    raise OpError("Colours must look like #1a2b3c.")


def url(v):
    s = text(v, 500)
    if not s:
        return ""
    if not re.match(r"^(https?://|mailto:|tel:)", s, re.I):
        s = "https://" + s
    if re.match(r"^\s*(javascript|data|vbscript):", s, re.I):
        raise OpError("That link is not allowed.")
    return s


# ---------------------------------------------------------------- defaults
def default_theme(preset="midnight"):
    return {"preset": preset, "accent": "", "bg": "", "surface": "", "text": "",
            "font": "system", "pattern": "glow", "radius": 14, "density": "comfy",
            "mode": "auto", "animate": True}


def new_doc(name="My event"):
    page = {"id": new_id("p"), "name": "Overview", "blocks": []}
    return {
        "schema": SCHEMA,
        "version": 1,
        "updated": now_ms(),
        "event": {"name": name, "tagline": "", "date": "", "venue": "", "organiser": "",
                  "logo": "", "publicView": False, "currency": "",
                  "theme": default_theme()},
        "pages": [page],
        "history": [],
    }


def make_column(name="Column", ctype="text", options=None, sources=None):
    col = {"id": new_id("c"), "name": text(name, 60) or "Column", "type": choice(ctype, COLUMN_TYPES, "text")}
    if col["type"] == "choice":
        col["options"] = [text(o, 40) for o in (options or ["Yes", "No"]) if text(o, 40)][:50]
    if col["type"] == "total":
        col["sources"] = list(sources or [])
    return col


def make_block(btype, title=None, width=None, **cfg):
    btype = choice(btype, list(BLOCK_TYPES))
    b = {"id": new_id("b"), "type": btype, "title": text(title, 80) if title else btype.capitalize(),
         "width": width or (3 if btype in ("table", "announce") else 1)}
    if btype == "table":
        cols = cfg.get("columns") or [("Name", "text"), ("Notes", "text")]
        b["columns"] = []
        for c in cols:
            if isinstance(c, dict):
                b["columns"].append(make_column(c.get("name"), c.get("type"), c.get("options")))
            else:
                b["columns"].append(make_column(*c))
        # "total" columns given source names in templates: map names to ids
        for c, spec in zip(b["columns"], cols):
            if c["type"] == "total":
                wanted = spec.get("sources") if isinstance(spec, dict) else (spec[3] if len(spec) > 3 else [])
                byname = {x["name"]: x["id"] for x in b["columns"] if x["type"] == "number"}
                c["sources"] = [byname[n] for n in (wanted or []) if n in byname] or list(byname.values())
        b["rows"] = []
        for r in cfg.get("rows") or []:
            row = {"id": new_id("r"), "cells": {}}
            for c, v in zip(b["columns"], r):
                if v not in (None, "") and c["type"] != "total":
                    row["cells"][c["id"]] = clean_cell(c, v)
            b["rows"].append(row)
    elif btype == "leaderboard":
        b.update({"source": "", "nameCol": "", "scoreCol": "", "order": "desc", "top": 10})
    elif btype == "stat":
        b.update({"source": "", "col": "", "agg": "count", "prefix": "", "suffix": ""})
    elif btype == "counter":
        b.update({"value": 0, "step": 1, "goal": None, "label": text(cfg.get("label"), 40)})
    elif btype == "timer":
        b.update({"mode": "countdown", "duration": 600, "target": None, "startedAt": None,
                  "elapsed": 0, "running": False})
    elif btype == "checklist":
        b["items"] = [{"id": new_id("i"), "text": text(t, 200), "done": False} for t in cfg.get("items", [])]
    elif btype == "notes":
        b["text"] = text(cfg.get("text"), MAX_TEXT)
    elif btype == "announce":
        b.update({"text": text(cfg.get("text"), 300) or "Welcome!", "style": "accent"})
    elif btype == "link":
        b["items"] = [{"id": new_id("l"), "label": text(l, 60), "url": url(u)} for l, u in cfg.get("items", [])]
    return b


def clean_cell(col, v):
    t = col["type"]
    if v is None or v == "":
        return None
    if t == "number":
        return number(v)
    if t == "rating":
        return integer(v, 0, 5)
    if t == "check":
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "y", "x", "done")
        return bool(v)
    if t == "choice":
        s = text(v, 40)
        return s if s in col.get("options", []) else None
    if t == "date":
        s = text(v, 10)
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", s):
            raise OpError("Dates must look like 2026-12-31.")
        return s
    if t == "time":
        s = text(v, 5)
        if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", s):
            raise OpError("Times must look like 14:30.")
        return s
    if t == "link":
        return url(v)
    if t == "total":
        return None
    return text(v, 1000)


# ---------------------------------------------------------------- lookups
def find_page(doc, pid):
    for p in doc["pages"]:
        if p["id"] == pid:
            return p
    raise OpError("That page no longer exists.")


def find_block(doc, bid, btype=None):
    for p in doc["pages"]:
        for b in p["blocks"]:
            if b["id"] == bid:
                if btype and b["type"] not in (btype if isinstance(btype, tuple) else (btype,)):
                    raise OpError("Wrong kind of box.")
                return p, b
    raise OpError("That box no longer exists (someone may have deleted it).")


def find(items, iid, what="item"):
    for i, x in enumerate(items):
        if x["id"] == iid:
            return i, x
    raise OpError(f"That {what} no longer exists.")


def move_in(lst, idx, to):
    to = max(0, min(len(lst) - 1, to))
    lst.insert(to, lst.pop(idx))


def row_total(block, row, col):
    s = 0
    for cid in col.get("sources", []):
        v = row["cells"].get(cid)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            s += v
    return round(s, 6)


def cell_value(block, row, col):
    if col["type"] == "total":
        return row_total(block, row, col)
    return row["cells"].get(col["id"])


def all_blocks(doc):
    for p in doc["pages"]:
        for b in p["blocks"]:
            yield p, b


# ---------------------------------------------------------------- ops
EVENT_TEXT = {"name": 80, "tagline": 160, "date": 40, "venue": 120, "organiser": 80, "currency": 6}
ADMIN_OPS = {"doc.import", "doc.template", "event.public"}


def apply_op(doc, op, who="someone", admin=False):
    """Apply one op to doc in place. Returns a short description for the history."""
    if not isinstance(op, dict):
        raise OpError("Bad request.")
    kind = op.get("op")
    if kind in ADMIN_OPS and not admin:
        raise OpError("Only an organiser (admin PIN) can do that.")
    fn = OPS.get(kind)
    if not fn:
        raise OpError("Unknown action.")
    msg = fn(doc, op)
    doc["version"] += 1
    doc["updated"] = now_ms()
    if msg:
        doc["history"].append({"t": doc["updated"], "who": text(who, 60), "msg": text(msg, 200)})
        del doc["history"][:-HISTORY]
    return msg


def op_event_update(doc, op):
    ev = doc["event"]
    changed = []
    for k, n in EVENT_TEXT.items():
        if k in op:
            ev[k] = text(op[k], n)
            changed.append(k)
    if "name" in op and not ev["name"]:
        ev["name"] = "My event"
    if "logo" in op:
        logo = op["logo"] or ""
        if logo and (not isinstance(logo, str) or len(logo) > MAX_LOGO
                     or not re.match(r"^data:image/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+$", logo)):
            raise OpError("The logo must be a PNG, JPG, WEBP or GIF under 100 KB.")
        ev["logo"] = logo
        changed.append("logo")
    return "Changed event details (" + ", ".join(changed) + ")" if changed else None


def op_event_public(doc, op):
    doc["event"]["publicView"] = bool(op.get("value"))
    return "Public view turned " + ("on" if doc["event"]["publicView"] else "off")


def op_theme(doc, op):
    th = doc["event"]["theme"]
    if "preset" in op:
        th["preset"] = choice(op["preset"], PRESETS)
        th.update({"accent": "", "bg": "", "surface": "", "text": ""})
    for k in ("accent", "bg", "surface", "text"):
        if k in op:
            th[k] = colour(op[k], "")
    if "font" in op:
        th["font"] = choice(op["font"], FONTS)
    if "pattern" in op:
        th["pattern"] = choice(op["pattern"], PATTERNS)
    if "radius" in op:
        th["radius"] = integer(op["radius"], 0, 28)
    if "density" in op:
        th["density"] = choice(op["density"], ["compact", "comfy", "roomy"])
    if "mode" in op:
        th["mode"] = choice(op["mode"], ["auto", "dark", "light"])
    if "animate" in op:
        th["animate"] = bool(op["animate"])
    return "Changed the theme"


def op_page_add(doc, op):
    if len(doc["pages"]) >= MAX_PAGES:
        raise OpError(f"At most {MAX_PAGES} pages.")
    p = {"id": new_id("p"), "name": text(op.get("name"), 40) or "New page", "blocks": []}
    doc["pages"].append(p)
    op["_id"] = p["id"]
    return f"Added page {p['name']}"


def op_page_rename(doc, op):
    p = find_page(doc, op.get("page"))
    old, p["name"] = p["name"], text(op.get("name"), 40) or p["name"]
    return f"Renamed page {old} to {p['name']}"


def op_page_delete(doc, op):
    if len(doc["pages"]) <= 1:
        raise OpError("An event needs at least one page.")
    i, p = find(doc["pages"], op.get("page"), "page")
    doc["pages"].pop(i)
    return f"Deleted page {p['name']}"


def op_page_move(doc, op):
    i, p = find(doc["pages"], op.get("page"), "page")
    move_in(doc["pages"], i, i + integer(op.get("by"), -50, 50))
    return None


def op_block_add(doc, op):
    page = find_page(doc, op.get("page"))
    if len(page["blocks"]) >= MAX_BLOCKS:
        raise OpError(f"At most {MAX_BLOCKS} boxes on a page. Add another page.")
    b = make_block(op.get("type"), op.get("title"))
    if b["type"] in ("leaderboard", "stat"):
        src = next((x for _, x in all_blocks(doc) if x["type"] == "table"), None)
        if src:
            b["source"] = src["id"]
            nums = [c for c in src["columns"] if c["type"] in ("number", "total")]
            if b["type"] == "leaderboard":
                b["nameCol"] = src["columns"][0]["id"]
                b["scoreCol"] = (nums[-1]["id"] if nums else "")
    page["blocks"].append(b)
    op["_id"] = b["id"]
    return f"Added {b['type']} box {b['title']} on {page['name']}"


BLOCK_FIELDS = {
    "title": lambda v, b: text(v, 80) or b["title"],
    "width": lambda v, b: integer(v, 1, 3),
    "order": lambda v, b: choice(v, ["desc", "asc"]),
    "top": lambda v, b: integer(v, 1, 100),
    "agg": lambda v, b: choice(v, AGGS),
    "prefix": lambda v, b: text(v, 8),
    "suffix": lambda v, b: text(v, 12),
    "step": lambda v, b: number(v, 0.000001, 1e9) or 1,
    "goal": lambda v, b: number(v),
    "label": lambda v, b: text(v, 40),
    "text": lambda v, b: text(v, 300 if b["type"] == "announce" else MAX_TEXT),
    "style": lambda v, b: choice(v, ["accent", "info", "warning", "success", "plain"]),
    "mode": lambda v, b: choice(v, ["countdown", "stopwatch", "until"]),
    "duration": lambda v, b: integer(v, 1, 7 * 86400),
    "target": lambda v, b: integer(v, 0, 10 ** 14) if v else None,
    "hidden": lambda v, b: bool(v),
}
BLOCK_ALLOWED = {
    "table": {"title", "width", "hidden"},
    "leaderboard": {"title", "width", "order", "top", "hidden"},
    "stat": {"title", "width", "agg", "prefix", "suffix", "hidden"},
    "counter": {"title", "width", "step", "goal", "label", "hidden"},
    "timer": {"title", "width", "mode", "duration", "target", "hidden"},
    "checklist": {"title", "width", "hidden"},
    "notes": {"title", "width", "text", "hidden"},
    "announce": {"title", "width", "text", "style", "hidden"},
    "link": {"title", "width", "hidden"},
}


def op_block_update(doc, op):
    _, b = find_block(doc, op.get("block"))
    patch = op.get("set")
    if not isinstance(patch, dict):
        raise OpError("Bad request.")
    allowed = BLOCK_ALLOWED[b["type"]]
    for k, v in patch.items():
        if k in allowed:
            b[k] = BLOCK_FIELDS[k](v, b)
        elif k in ("source", "nameCol", "scoreCol", "col") and b["type"] in ("leaderboard", "stat"):
            if k == "source":
                if v:
                    find_block(doc, v, "table")
                b["source"] = v or ""
                for key in ("nameCol", "scoreCol", "col"):
                    if key in b:
                        b[key] = ""
            else:
                b[k] = text(v, 20)
        else:
            raise OpError(f"'{k}' cannot be changed on this box.")
    if b["type"] == "timer" and "mode" in patch:
        b.update({"startedAt": None, "elapsed": 0, "running": False})
    if "text" in patch and b["type"] == "notes":
        return f"Edited notes in {b['title']}"
    return f"Changed box {b['title']}"


def op_block_delete(doc, op):
    page, b = find_block(doc, op.get("block"))
    page["blocks"].remove(b)
    for _, x in all_blocks(doc):
        if x.get("source") == b["id"]:
            x["source"] = ""
    return f"Deleted box {b['title']}"


def op_block_move(doc, op):
    page, b = find_block(doc, op.get("block"))
    if op.get("toPage") and op["toPage"] != page["id"]:
        dest = find_page(doc, op["toPage"])
        if len(dest["blocks"]) >= MAX_BLOCKS:
            raise OpError("That page is full.")
        page["blocks"].remove(b)
        dest["blocks"].append(b)
        return f"Moved {b['title']} to {dest['name']}"
    i = page["blocks"].index(b)
    if "to" in op:
        move_in(page["blocks"], i, integer(op.get("to"), 0, MAX_BLOCKS))
    else:
        move_in(page["blocks"], i, i + integer(op.get("by"), -MAX_BLOCKS, MAX_BLOCKS))
    return None


def op_block_duplicate(doc, op):
    page, b = find_block(doc, op.get("block"))
    if len(page["blocks"]) >= MAX_BLOCKS:
        raise OpError("This page is full.")
    nb = copy.deepcopy(b)
    nb["id"] = new_id("b")
    nb["title"] = text(b["title"] + " (copy)", 80)
    if nb["type"] == "table":
        ids = {}
        for c in nb["columns"]:
            ids[c["id"]] = c["id"] = new_id("c")
        for c in nb["columns"]:
            if c["type"] == "total":
                c["sources"] = [ids[s] for s in c.get("sources", []) if s in ids]
        for r in nb["rows"]:
            r["id"] = new_id("r")
            r["cells"] = {ids[k]: v for k, v in r["cells"].items() if k in ids}
        if op.get("empty"):
            nb["rows"] = []
    for it in nb.get("items", []) or []:
        it["id"] = new_id("i")
    page["blocks"].insert(page["blocks"].index(b) + 1, nb)
    op["_id"] = nb["id"]
    return f"Duplicated {b['title']}"


# ---- table
def op_col_add(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    if len(b["columns"]) >= MAX_COLS:
        raise OpError(f"At most {MAX_COLS} columns.")
    c = make_column(op.get("name"), op.get("type", "text"), op.get("options"))
    if c["type"] == "total":
        c["sources"] = [x["id"] for x in b["columns"] if x["type"] == "number"]
    b["columns"].append(c)
    op["_id"] = c["id"]
    return f"Added column {c['name']} to {b['title']}"


def op_col_update(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    _, c = find(b["columns"], op.get("col"), "column")
    if "name" in op:
        c["name"] = text(op["name"], 60) or c["name"]
    if "options" in op:
        opts = op["options"]
        if not isinstance(opts, list):
            raise OpError("Options must be a list.")
        c["options"] = list(dict.fromkeys(t for t in (text(o, 40) for o in opts[:50]) if t))
    if "sources" in op:
        nums = {x["id"] for x in b["columns"] if x["type"] == "number"}
        if not isinstance(op["sources"], list):
            raise OpError("Bad request.")
        c["sources"] = [s for s in op["sources"] if s in nums]
    if "type" in op and op["type"] != c["type"]:
        new_t = choice(op["type"], COLUMN_TYPES)
        c["type"] = new_t
        if new_t == "choice" and not c.get("options"):
            seen = []
            for r in b["rows"]:
                v = r["cells"].get(c["id"])
                if v not in (None, "") and str(v)[:40] not in seen:
                    seen.append(str(v)[:40])
            c["options"] = seen[:50] or ["Yes", "No"]
        if new_t == "total":
            c["sources"] = [x["id"] for x in b["columns"] if x["type"] == "number"]
        for r in b["rows"]:  # convert existing values; drop what cannot convert
            v = r["cells"].pop(c["id"], None)
            if v is None or new_t == "total":
                continue
            try:
                nv = clean_cell(c, v if not isinstance(v, bool) else ("yes" if v else ""))
            except OpError:
                nv = None
            if nv not in (None, ""):
                r["cells"][c["id"]] = nv
    if "width" in op:
        c["w"] = integer(op["width"], 60, 600)
    return f"Changed column {c['name']} in {b['title']}"


def op_col_delete(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    if len(b["columns"]) <= 1:
        raise OpError("A table needs at least one column.")
    i, c = find(b["columns"], op.get("col"), "column")
    b["columns"].pop(i)
    for r in b["rows"]:
        r["cells"].pop(c["id"], None)
    for x in b["columns"]:
        if x["type"] == "total":
            x["sources"] = [s for s in x.get("sources", []) if s != c["id"]]
    for _, x in all_blocks(doc):
        if x.get("source") == b["id"]:
            for k in ("nameCol", "scoreCol", "col"):
                if x.get(k) == c["id"]:
                    x[k] = ""
    return f"Deleted column {c['name']} from {b['title']}"


def op_col_move(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    i, _c = find(b["columns"], op.get("col"), "column")
    move_in(b["columns"], i, i + integer(op.get("by"), -MAX_COLS, MAX_COLS))
    return None


def op_row_add(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    rows = op.get("rows")
    if rows is None:
        rows = [op.get("cells") or {}]
    if not isinstance(rows, list) or len(rows) > 1000:
        raise OpError("Add at most 1000 rows at once.")
    if len(b["rows"]) + len(rows) > MAX_ROWS:
        raise OpError(f"A table can hold {MAX_ROWS} rows.")
    cols = {c["id"]: c for c in b["columns"]}
    names = {c["name"].strip().lower(): c for c in b["columns"]}
    added = []
    for cells in rows:
        if not isinstance(cells, dict):
            raise OpError("Bad request.")
        row = {"id": new_id("r"), "cells": {}}
        for k, v in cells.items():
            c = cols.get(k) or names.get(str(k).strip().lower())
            if c and c["type"] != "total":
                try:
                    cv = clean_cell(c, v)
                except OpError:
                    if len(rows) == 1:
                        raise
                    cv = None  # bulk import: skip bad cells instead of failing everything
                if cv not in (None, ""):
                    row["cells"][c["id"]] = cv
        added.append(row)
    pos = op.get("after")
    if pos:
        i, _r = find(b["rows"], pos, "row")
        b["rows"][i + 1:i + 1] = added
    else:
        b["rows"].extend(added)
    op["_id"] = added[0]["id"] if added else None
    return f"Added {len(added)} row{'s' if len(added) != 1 else ''} to {b['title']}"


def op_cell(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    _, r = find(b["rows"], op.get("row"), "row")
    _, c = find(b["columns"], op.get("col"), "column")
    if c["type"] == "total":
        raise OpError("Totals are worked out automatically.")
    old = r["cells"].get(c["id"])
    v = clean_cell(c, op.get("value"))
    if v in (None, ""):
        r["cells"].pop(c["id"], None)
    else:
        r["cells"][c["id"]] = v
    first = b["columns"][0]
    label = r["cells"].get(first["id"]) if first["id"] != c["id"] else old
    label = str(label) if label not in (None, "") else "a row"
    return f"{b['title']}: {label} / {c['name']}: {fmt(old)} -> {fmt(v)}"


def fmt(v):
    if v is None or v == "":
        return "blank"
    if v is True:
        return "yes"
    if v is False:
        return "no"
    return str(v)[:40]


def op_row_delete(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    ids = op.get("rows") or [op.get("row")]
    if not isinstance(ids, list):
        raise OpError("Bad request.")
    ids = set(ids)
    before = len(b["rows"])
    b["rows"] = [r for r in b["rows"] if r["id"] not in ids]
    n = before - len(b["rows"])
    if not n:
        raise OpError("That row no longer exists.")
    return f"Deleted {n} row{'s' if n != 1 else ''} from {b['title']}"


def op_row_move(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    i, _r = find(b["rows"], op.get("row"), "row")
    move_in(b["rows"], i, i + integer(op.get("by"), -MAX_ROWS, MAX_ROWS))
    return None


def op_rows_clear(doc, op):
    _, b = find_block(doc, op.get("block"), "table")
    n = len(b["rows"])
    b["rows"] = []
    return f"Cleared {n} rows from {b['title']}"


# ---- counter / timer / checklist / links
def op_counter(doc, op):
    _, b = find_block(doc, op.get("block"), "counter")
    old = b["value"]
    if "set" in op:
        b["value"] = number(op["set"]) or 0
    else:
        b["value"] = number((b["value"] or 0) + (number(op.get("by")) or 0)) or 0
    return f"{b['title']}: {fmt(old)} -> {fmt(b['value'])}"


def op_timer(doc, op):
    _, b = find_block(doc, op.get("block"), "timer")
    act = choice(op.get("action"), ["start", "pause", "reset"])
    t = now_ms()
    if act == "start" and not b["running"]:
        b["running"], b["startedAt"] = True, t
    elif act == "pause" and b["running"]:
        b["elapsed"] += t - (b["startedAt"] or t)
        b["running"], b["startedAt"] = False, None
    elif act == "reset":
        b.update({"running": False, "startedAt": None, "elapsed": 0})
    return f"Timer {b['title']}: {act}"


def op_item_add(doc, op):
    _, b = find_block(doc, op.get("block"), ("checklist", "link"))
    if len(b["items"]) >= MAX_ITEMS:
        raise OpError("This list is full.")
    if b["type"] == "checklist":
        it = {"id": new_id("i"), "text": text(op.get("text"), 200) or "New task", "done": False}
    else:
        it = {"id": new_id("l"), "label": text(op.get("label"), 60) or "Link", "url": url(op.get("url"))}
    b["items"].append(it)
    return f"Added to {b['title']}: {it.get('text') or it.get('label')}"


def op_item_update(doc, op):
    _, b = find_block(doc, op.get("block"), ("checklist", "link"))
    _, it = find(b["items"], op.get("item"))
    if b["type"] == "checklist":
        if "text" in op:
            it["text"] = text(op["text"], 200) or it["text"]
        if "done" in op:
            it["done"] = bool(op["done"])
            return f"{b['title']}: {'ticked' if it['done'] else 'unticked'} {it['text']}"
    else:
        if "label" in op:
            it["label"] = text(op["label"], 60) or it["label"]
        if "url" in op:
            it["url"] = url(op["url"])
    return f"Edited {b['title']}"


def op_item_delete(doc, op):
    _, b = find_block(doc, op.get("block"), ("checklist", "link"))
    i, it = find(b["items"], op.get("item"))
    b["items"].pop(i)
    return f"Removed from {b['title']}: {it.get('text') or it.get('label')}"


def op_item_move(doc, op):
    _, b = find_block(doc, op.get("block"), ("checklist", "link"))
    i, _it = find(b["items"], op.get("item"))
    move_in(b["items"], i, i + integer(op.get("by"), -MAX_ITEMS, MAX_ITEMS))
    return None


# ---- whole document
def op_template(doc, op):
    from evo_templates import build
    new = build(op.get("template"), keep_theme=None)
    keep = op.get("keepDetails")
    ev = doc["event"]
    doc["pages"] = new["pages"]
    if not keep:
        doc["event"].update({k: new["event"][k] for k in ("name", "tagline")})
    doc["event"]["theme"] = new["event"]["theme"] if not op.get("keepTheme") else ev["theme"]
    return f"Started from the {op.get('template')} template"


def op_import(doc, op):
    data = op.get("doc")
    clean = validate_doc(data)
    hist = doc["history"]
    doc.clear()
    doc.update(clean)
    doc["history"] = hist
    return "Imported an event file"


OPS = {
    "event.update": op_event_update, "event.public": op_event_public, "theme": op_theme,
    "page.add": op_page_add, "page.rename": op_page_rename, "page.delete": op_page_delete,
    "page.move": op_page_move,
    "block.add": op_block_add, "block.update": op_block_update, "block.delete": op_block_delete,
    "block.move": op_block_move, "block.duplicate": op_block_duplicate,
    "col.add": op_col_add, "col.update": op_col_update, "col.delete": op_col_delete, "col.move": op_col_move,
    "row.add": op_row_add, "cell": op_cell, "row.delete": op_row_delete, "row.move": op_row_move,
    "rows.clear": op_rows_clear,
    "counter": op_counter, "timer": op_timer,
    "item.add": op_item_add, "item.update": op_item_update, "item.delete": op_item_delete,
    "item.move": op_item_move,
    "doc.template": op_template, "doc.import": op_import,
}


# ---------------------------------------------------------------- import / validation
def validate_doc(data):
    """Rebuild a document from untrusted JSON (an import or a file on disk).

    Every value goes through the same cleaning as a normal op, so an edited
    or hostile file cannot put anything strange into the event."""
    if not isinstance(data, dict) or not isinstance(data.get("pages"), list):
        raise OpError("That is not an Evo System event file.")
    out = new_doc()
    ev_in = data.get("event") if isinstance(data.get("event"), dict) else {}
    tmp = {"event": out["event"], "pages": [], "history": [], "version": 0, "updated": 0}
    op_event_update(tmp, {k: ev_in[k] for k in list(EVENT_TEXT) + ["logo"] if k in ev_in})
    out["event"]["publicView"] = bool(ev_in.get("publicView"))
    th = ev_in.get("theme") if isinstance(ev_in.get("theme"), dict) else {}
    try:
        op_theme(tmp, {k: th[k] for k in ("preset", "font", "pattern", "radius", "density", "mode", "animate") if k in th})
        op_theme(tmp, {k: th[k] for k in ("accent", "bg", "surface", "text") if k in th})
    except OpError:
        pass
    pages = []
    for p in data["pages"][:MAX_PAGES]:
        if not isinstance(p, dict):
            continue
        page = {"id": new_id("p"), "name": text(p.get("name"), 40) or "Page", "blocks": []}
        for b in (p.get("blocks") or [])[:MAX_BLOCKS]:
            nb = _import_block(b)
            if nb:
                page["blocks"].append(nb)
        pages.append(page)
    if not pages:
        raise OpError("That file has no pages.")
    out["pages"] = pages
    # re-link leaderboards / stats to tables by their old ids
    idmap = {}
    for p_in, p_out in zip([p for p in data["pages"][:MAX_PAGES] if isinstance(p, dict)], pages):
        good = [b for b in (p_in.get("blocks") or [])[:MAX_BLOCKS] if isinstance(b, dict) and b.get("type") in BLOCK_TYPES]
        for b_in, b_out in zip(good, p_out["blocks"]):
            idmap[str(b_in.get("id"))] = b_out
    for _, b in all_blocks(out):
        if b["type"] in ("leaderboard", "stat"):
            src = idmap.get(str(b.get("source")))
            b["source"] = src["id"] if src and src["type"] == "table" else ""
            if src and b["source"]:
                cmap = src.get("_colmap", {})
                for k in ("nameCol", "scoreCol", "col"):
                    if k in b:
                        b[k] = cmap.get(str(b[k]), "")
            else:
                for k in ("nameCol", "scoreCol", "col"):
                    if k in b:
                        b[k] = ""
    for _, b in all_blocks(out):
        b.pop("_colmap", None)
    return out


def _import_block(b):
    if not isinstance(b, dict) or b.get("type") not in BLOCK_TYPES:
        return None
    t = b["type"]
    nb = make_block(t, b.get("title") or t.capitalize())
    try:
        nb["width"] = integer(b.get("width"), 1, 3, 3 if t == "table" else 1)
    except OpError:
        pass
    nb["hidden"] = bool(b.get("hidden"))
    if t == "table":
        cols, cmap = [], {}
        for c in (b.get("columns") or [])[:MAX_COLS]:
            if not isinstance(c, dict):
                continue
            nc = make_column(c.get("name"), c.get("type") if c.get("type") in COLUMN_TYPES else "text",
                             c.get("options") if isinstance(c.get("options"), list) else None)
            cmap[str(c.get("id"))] = nc["id"]
            nc["_src"] = c.get("sources") if isinstance(c.get("sources"), list) else []
            cols.append(nc)
        if not cols:
            cols = [make_column("Name")]
        for nc in cols:
            src = nc.pop("_src")
            if nc["type"] == "total":
                nc["sources"] = [cmap[str(s)] for s in src if str(s) in cmap]
        nb["columns"] = cols
        nb["_colmap"] = cmap
        byid = {c["id"]: c for c in cols}
        rows = []
        for r in (b.get("rows") or [])[:MAX_ROWS]:
            if not isinstance(r, dict) or not isinstance(r.get("cells"), dict):
                continue
            row = {"id": new_id("r"), "cells": {}}
            for k, v in r["cells"].items():
                c = byid.get(cmap.get(str(k)))
                if c and c["type"] != "total":
                    try:
                        cv = clean_cell(c, v)
                    except OpError:
                        cv = None
                    if cv not in (None, ""):
                        row["cells"][c["id"]] = cv
            rows.append(row)
        nb["rows"] = rows
        return nb
    keys = BLOCK_ALLOWED[t] - {"title", "width", "hidden"}
    for k in keys:
        if k in b:
            try:
                nb[k] = BLOCK_FIELDS[k](b[k], nb)
            except OpError:
                pass
    if t in ("leaderboard", "stat"):
        for k in ("source", "nameCol", "scoreCol", "col"):
            if k in b and isinstance(b[k], str):
                nb[k] = b[k][:20]
    if t == "counter":
        try:
            nb["value"] = number(b.get("value")) or 0
        except OpError:
            nb["value"] = 0
    if t == "timer":
        try:
            nb["elapsed"] = integer(b.get("elapsed"), 0, 10 ** 12, 0)
        except OpError:
            pass
    if t == "checklist":
        nb["items"] = [{"id": new_id("i"), "text": text(i.get("text"), 200) or "Task", "done": bool(i.get("done"))}
                       for i in (b.get("items") or [])[:MAX_ITEMS] if isinstance(i, dict)]
    if t == "link":
        items = []
        for i in (b.get("items") or [])[:MAX_ITEMS]:
            if isinstance(i, dict):
                try:
                    items.append({"id": new_id("l"), "label": text(i.get("label"), 60) or "Link", "url": url(i.get("url"))})
                except OpError:
                    pass
        nb["items"] = items
    return nb


# ---------------------------------------------------------------- computed views
def leaderboard_rows(doc, b):
    """[(rank, name, score)] for a leaderboard box, ties share a rank."""
    if not b.get("source"):
        return []
    try:
        _, src = find_block(doc, b["source"], "table")
    except OpError:
        return []
    cols = {c["id"]: c for c in src["columns"]}
    nc, sc = cols.get(b.get("nameCol")), cols.get(b.get("scoreCol"))
    if not nc or not sc:
        return []
    out = []
    for r in src["rows"]:
        name = cell_value(src, r, nc)
        score = cell_value(src, r, sc)
        if name in (None, "") or not isinstance(score, (int, float)) or isinstance(score, bool):
            continue
        out.append((str(name), score))
    out.sort(key=lambda x: x[1], reverse=b.get("order", "desc") == "desc")
    ranked, prev, rank = [], None, 0
    for i, (n, s) in enumerate(out[: b.get("top", 10)]):
        if s != prev:
            rank, prev = i + 1, s
        ranked.append((rank, n, s))
    return ranked


def stat_value(doc, b):
    if not b.get("source"):
        return None
    try:
        _, src = find_block(doc, b["source"], "table")
    except OpError:
        return None
    agg = b.get("agg", "count")
    if agg == "count":
        return len(src["rows"])
    col = next((c for c in src["columns"] if c["id"] == b.get("col")), None)
    if not col:
        return None
    vals = [cell_value(src, r, col) for r in src["rows"]]
    if agg == "checked":
        return sum(1 for v in vals if v is True)
    nums = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not nums:
        return 0 if agg == "sum" else None
    return round({"sum": sum(nums), "avg": sum(nums) / len(nums), "min": min(nums), "max": max(nums)}[agg], 4)
