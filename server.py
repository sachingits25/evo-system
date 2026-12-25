"""Evo System server: run with  py server.py  (Windows) or  python3 server.py

Only the Python standard library is needed. Install openpyxl for Excel export.
Settings come from environment variables (all optional):
  PORT / EVO_PORT     port to listen on (default 8765)
  EVO_HOST            address to listen on (default 0.0.0.0 = phones on your Wi-Fi can connect)
  EVO_DATA            folder for the event data (default ./data)
  EVO_PIN             editor PIN (default: random, saved in data/pins.json)
  EVO_ADMIN_PIN       organiser PIN (default: random, saved in data/pins.json)
  EVO_TRUST_LOCAL     1 (default) = this computer is always an organiser; 0 = always ask for a PIN
"""
import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import socket
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import evo_core as core
import evo_excel
import evo_templates

APP_VERSION = "1.0.0"
BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
DATA_DIR = os.path.abspath(os.environ.get("EVO_DATA") or os.path.join(BASE, "data"))
DOC_FILE = os.path.join(DATA_DIR, "event.json")
PIN_FILE = os.path.join(DATA_DIR, "pins.json")
SESS_FILE = os.path.join(DATA_DIR, "sessions.json")
XLSX_FILE = os.path.join(DATA_DIR, "event.xlsx")
BACKUPS = os.path.join(DATA_DIR, "backups")
ARCHIVE = os.path.join(DATA_DIR, "archive")
PORT = int(os.environ.get("PORT") or os.environ.get("EVO_PORT") or 8765)
HOST = os.environ.get("EVO_HOST") or "0.0.0.0"
TRUST_LOCAL = os.environ.get("EVO_TRUST_LOCAL", "1") != "0"
KEEP_BACKUPS = 300
MAX_BODY = 2 * 1024 * 1024
SESSION_DAYS = 7
COOKIE = "evo_session"

LOCK = threading.RLock()
DOC = None
APPLIED = deque(maxlen=3000)          # op ids already applied: a retried request is never applied twice
APPLIED_SET = set()
SESSIONS = {}                         # sha256(token) -> {role, exp, dev, ip, last}
FAILS = {}
GLOBAL_FAILS = deque()
PINS = {}
XLSX_DIRTY = threading.Event()
LAST_BACKUP = [0.0]


# ---------------------------------------------------------------- storage
def atomic_write(path, data: bytes):
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(20):  # Windows: a reader (antivirus, Excel) can hold the file for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (attempt + 1))
    os.replace(tmp, path)


def load_doc():
    os.makedirs(BACKUPS, exist_ok=True)
    if os.path.exists(DOC_FILE):
        try:
            with open(DOC_FILE, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict) or not isinstance(raw.get("pages"), list):
                raise ValueError("not an event")
            raw.setdefault("history", [])
            raw.setdefault("version", 1)
            return raw
        except (ValueError, OSError) as e:
            bad = DOC_FILE + f".broken-{int(time.time())}"
            os.replace(DOC_FILE, bad)
            print(f"  event.json could not be read ({e}); kept it as {os.path.basename(bad)}.")
            newest = sorted(f for f in os.listdir(BACKUPS) if f.endswith(".json"))
            for name in reversed(newest):
                try:
                    with open(os.path.join(BACKUPS, name), encoding="utf-8") as f:
                        doc = json.load(f)
                    print(f"  Restored the newest good backup: {name}")
                    return doc
                except (ValueError, OSError):
                    continue
    doc = evo_templates.build("competition")
    doc["history"].append({"t": core.now_ms(), "who": "Evo System", "msg": "Created a sample event"})
    return doc


def persist(force_backup=False):
    raw = json.dumps(DOC, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    atomic_write(DOC_FILE, raw)
    t = time.time()
    if force_backup or t - LAST_BACKUP[0] > 20:
        LAST_BACKUP[0] = t
        stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{DOC['version']}"
        atomic_write(os.path.join(BACKUPS, f"event-{stamp}.json"), raw)
        names = sorted(f for f in os.listdir(BACKUPS) if f.endswith(".json"))
        for old in names[:-KEEP_BACKUPS]:
            try:
                os.remove(os.path.join(BACKUPS, old))
            except OSError:
                pass
    XLSX_DIRTY.set()


def excel_worker():
    while True:
        XLSX_DIRTY.wait()
        time.sleep(2)  # gather a burst of edits into one write
        XLSX_DIRTY.clear()
        if not evo_excel.HAVE_XLSX:
            continue
        with LOCK:
            snapshot = json.loads(json.dumps(DOC))
        try:
            data = evo_excel.build_xlsx(snapshot)
            try:
                atomic_write(XLSX_FILE, data)
            except PermissionError:  # the organiser has it open in Excel
                atomic_write(XLSX_FILE.replace(".xlsx", "_COPY.xlsx"), data)
        except Exception as e:  # never let Excel stop the event
            print("  Excel save skipped:", e)


# ---------------------------------------------------------------- PINs and sessions
def load_pins():
    pins = {}
    try:
        with open(PIN_FILE, encoding="utf-8") as f:
            pins = json.load(f)
    except (OSError, ValueError):
        pass
    if not isinstance(pins, dict):
        pins = {}
    for role, env in (("editor", "EVO_PIN"), ("admin", "EVO_ADMIN_PIN")):
        if os.environ.get(env):
            pins[role] = os.environ[env].strip()
        if not str(pins.get(role) or "").strip():
            pins[role] = f"{secrets.randbelow(10 ** 6):06d}" if role == "editor" else f"{secrets.randbelow(10 ** 8):08d}"
    if pins["editor"] == pins["admin"]:
        pins["admin"] = f"{secrets.randbelow(10 ** 8):08d}"
    atomic_write(PIN_FILE, json.dumps(pins, indent=2).encode())
    return pins


def load_sessions():
    try:
        with open(SESS_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        return {k: v for k, v in raw.items() if isinstance(v, dict) and v.get("exp", 0) > time.time()}
    except (OSError, ValueError):
        return {}


def save_sessions():
    try:
        atomic_write(SESS_FILE, json.dumps(SESSIONS).encode())
    except OSError:
        pass


def hash_token(tok):
    return hashlib.sha256(tok.encode()).hexdigest()


def device(ua):
    ua = ua or ""
    os_ = ("iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Android" if "Android" in ua
           else "Windows" if "Windows" in ua else "Mac" if "Macintosh" in ua else "Linux" if "Linux" in ua else "Device")
    br = ("Edge" if "Edg/" in ua else "Samsung" if "SamsungBrowser" in ua else "Chrome" if "Chrome/" in ua or "CriOS" in ua
          else "Firefox" if "Firefox" in ua or "FxiOS" in ua else "Safari" if "Safari" in ua else "")
    return f"{os_} {br}".strip()


def login_blocked(ip):
    t = time.time()
    while GLOBAL_FAILS and GLOBAL_FAILS[0] < t - 300:
        GLOBAL_FAILS.popleft()
    mine = [x for x in FAILS.get(ip, []) if x > t - 300]
    FAILS[ip] = mine
    if len(mine) >= 6:
        return "Too many wrong PINs. Wait 5 minutes."
    if len(GLOBAL_FAILS) >= 60:
        return "Login is paused for a few minutes because of too many wrong PINs."
    return None


ROLE_RANK = {"none": 0, "viewer": 1, "editor": 2, "admin": 3}


# ---------------------------------------------------------------- http
STATIC = {
    "/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/style.css": "style.css",
    "/manifest.webmanifest": "manifest.webmanifest", "/sw.js": "sw.js", "/favicon.svg": "icons/icon.svg",
    "/icons/icon.svg": "icons/icon.svg", "/icons/icon-192.png": "icons/icon-192.png",
    "/icons/icon-512.png": "icons/icon-512.png", "/icons/maskable-512.png": "icons/maskable-512.png",
}
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "connect-src 'self'; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
       "form-action 'self'")


class Handler(BaseHTTPRequestHandler):
    server_version = "Evo"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # ---- helpers
    def forwarded(self):
        h = self.headers
        return bool(h.get("CF-Connecting-IP") or h.get("X-Forwarded-For") or h.get("Forwarded") or h.get("X-Real-IP"))

    def client_ip(self):
        return (self.headers.get("CF-Connecting-IP") or (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                or self.client_address[0])

    def is_local(self):
        return TRUST_LOCAL and self.client_address[0] in ("127.0.0.1", "::1") and not self.forwarded()

    def is_https(self):
        return (self.headers.get("X-Forwarded-Proto") == "https" or bool(self.headers.get("CF-Connecting-IP")))

    def send(self, code, body: bytes, ctype="application/json; charset=utf-8", extra=None, cache="no-store"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, code, obj, extra=None):
        self.send(code, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), extra=extra)

    def token(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE and v:
                return v
        return None

    def session(self):
        tok = self.token()
        s = SESSIONS.get(hash_token(tok)) if tok else None
        if s and s.get("exp", 0) > time.time():
            s["last"] = time.time()
            s["ip"] = "this computer" if self.is_local() else self.client_ip()
            return s
        return None

    def role(self):
        if self.is_local():
            return "admin"
        s = self.session()
        if s:
            return s["role"]
        with LOCK:
            public = DOC["event"].get("publicView")
        return "viewer" if public else "none"

    def who(self):
        s = self.session()
        if s:
            return s.get("name") or s.get("dev") or "someone"
        return "organiser (this computer)" if self.is_local() else "someone"

    def body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise core.OpError("Bad request.")
        if size > MAX_BODY:
            raise core.OpError("That is too large to send (2 MB limit).")
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            raise core.OpError("Bad request.")
        try:
            data = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            raise core.OpError("Bad request.")
        if not isinstance(data, dict):
            raise core.OpError("Bad request.")
        return data

    def need(self, role):
        if ROLE_RANK[self.role()] < ROLE_RANK[role]:
            self.json(401 if role != "admin" else 403,
                      {"ok": False, "error": "Organiser PIN needed." if role == "admin" else "PIN needed."})
            return False
        return True

    # ---- GET
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path, _, query = self.path.partition("?")
        q = parse_qs(query)
        if path in STATIC:
            return self.static(STATIC[path])
        if path == "/healthz":
            return self.json(200, {"ok": True, "version": APP_VERSION})
        if path == "/api/me":
            role = self.role()
            with LOCK:
                ev = DOC["event"]
                info = {"name": ev["name"], "tagline": ev["tagline"], "theme": ev["theme"], "logo": ev["logo"]}
            s = self.session()
            return self.json(200, {"ok": True, "role": role, "event": info, "app": APP_VERSION,
                                   "name": (s or {}).get("name", ""), "local": self.is_local(),
                                   "excel": evo_excel.HAVE_XLSX})
        if path == "/api/state":
            if not self.need("viewer"):
                return
            role = self.role()
            try:
                since = int((q.get("v") or ["0"])[0])
            except ValueError:
                since = 0
            with LOCK:
                if since == DOC["version"]:
                    return self.json(200, {"ok": True, "same": True, "version": DOC["version"], "now": core.now_ms()})
                out = dict(DOC)
                if role == "viewer":
                    out = {k: v for k, v in DOC.items() if k != "history"}
                body = json.dumps({"ok": True, "doc": out, "role": role, "now": core.now_ms()},
                                  ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            return self.send(200, body)
        if path == "/api/templates":
            return self.json(200, {"ok": True, "templates": evo_templates.listing(),
                                   "blocks": core.BLOCK_TYPES, "columns": core.COLUMN_TYPES,
                                   "presets": core.PRESETS, "fonts": core.FONTS, "patterns": core.PATTERNS})
        if path.startswith("/api/export."):
            if not self.need("editor"):
                return
            with LOCK:
                snap = json.loads(json.dumps(DOC))
            name = "".join(ch if ch.isalnum() or ch in "-_ " else "" for ch in snap["event"]["name"]).strip() or "event"
            name = name.replace(" ", "_")[:40]
            if path == "/api/export.json":
                return self.send(200, json.dumps(snap, ensure_ascii=False, indent=1).encode("utf-8"),
                                 "application/json; charset=utf-8",
                                 {"Content-Disposition": f'attachment; filename="{name}.evo.json"'})
            if path == "/api/export.xlsx":
                try:
                    data = evo_excel.build_xlsx(snap)
                except RuntimeError as e:
                    return self.json(501, {"ok": False, "error": str(e)})
                return self.send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 {"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
            if path == "/api/export.csv.zip":
                return self.send(200, evo_excel.build_csv_zip(snap), "application/zip",
                                 {"Content-Disposition": f'attachment; filename="{name}-tables.zip"'})
        if path == "/api/sessions":
            if not self.need("admin"):
                return
            mine = hash_token(self.token() or "-")
            rows = [{"id": k[:12], "role": v["role"], "dev": v.get("dev", ""), "name": v.get("name", ""),
                     "ip": v.get("ip", ""), "last": int(v.get("last", 0) * 1000), "me": k == mine}
                    for k, v in SESSIONS.items() if v.get("exp", 0) > time.time()]
            rows.sort(key=lambda r: -r["last"])
            return self.json(200, {"ok": True, "sessions": rows, "pins": PINS if self.is_local() else None})
        return self.send(404, b'{"ok":false,"error":"Not found"}')

    def static(self, rel):
        full = os.path.join(WEB, rel)
        try:
            with open(full, "rb") as f:
                data = f.read()
        except OSError:
            return self.send(404, b"Not found", "text/plain")
        ctype = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".html": "text/html; charset=utf-8", ".webmanifest": "application/manifest+json",
                 ".svg": "image/svg+xml", ".png": "image/png"}.get(os.path.splitext(rel)[1]) \
            or mimetypes.guess_type(rel)[0] or "application/octet-stream"
        cache = "no-cache" if rel.endswith((".html", ".js", ".css", ".webmanifest")) else "public, max-age=86400"
        extra = {"Service-Worker-Allowed": "/"} if rel == "sw.js" else None
        self.send(200, data, ctype, extra, cache)

    # ---- POST
    def do_POST(self):
        path = self.path.partition("?")[0]
        try:
            data = self.body()
        except core.OpError as e:
            return self.json(400, {"ok": False, "error": str(e)})
        if path == "/api/login":
            return self.login(data)
        if path == "/api/logout":
            tok = self.token()
            if tok:
                SESSIONS.pop(hash_token(tok), None)
                save_sessions()
            return self.json(200, {"ok": True}, {"Set-Cookie": f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"})
        if path == "/api/name":
            s = self.session()
            if s:
                s["name"] = core.text(data.get("name"), 40)
                save_sessions()
            return self.json(200, {"ok": True})
        if path == "/api/op":
            return self.op(data)
        if path == "/api/sessions/revoke":
            if not self.need("admin"):
                return
            target = str(data.get("id") or "")
            mine = hash_token(self.token() or "-")
            gone = [k for k in SESSIONS if (target == "all" and k != mine) or (target and k[:12] == target)]
            for k in gone:
                SESSIONS.pop(k, None)
            save_sessions()
            return self.json(200, {"ok": True, "removed": len(gone)})
        if path == "/api/pins":
            if not self.need("admin"):
                return
            new = {}
            for role in ("editor", "admin"):
                v = str(data.get(role) or "").strip()
                if v:
                    if not v.isdigit() or not 4 <= len(v) <= 12:
                        return self.json(400, {"ok": False, "error": "PINs must be 4 to 12 digits."})
                    new[role] = v
            merged = {**PINS, **new}
            if merged["editor"] == merged["admin"]:
                return self.json(400, {"ok": False, "error": "The editor and organiser PINs must be different."})
            PINS.update(new)
            atomic_write(PIN_FILE, json.dumps(PINS, indent=2).encode())
            mine = hash_token(self.token() or "-")
            for k in [k for k in SESSIONS if k != mine]:  # everyone else must log in with the new PIN
                SESSIONS.pop(k, None)
            save_sessions()
            return self.json(200, {"ok": True})
        if path == "/api/archive":
            if not self.need("admin"):
                return
            with LOCK:
                os.makedirs(ARCHIVE, exist_ok=True)
                name = time.strftime("%Y%m%d-%H%M%S")
                atomic_write(os.path.join(ARCHIVE, f"event-{name}.json"),
                             json.dumps(DOC, ensure_ascii=False).encode("utf-8"))
            return self.json(200, {"ok": True, "file": f"data/archive/event-{name}.json"})
        return self.json(404, {"ok": False, "error": "Not found"})

    def login(self, data):
        ip = self.client_ip()
        blocked = login_blocked(ip)
        if blocked:
            return self.json(429, {"ok": False, "error": blocked})
        pin = str(data.get("pin") or "").strip()
        role = None
        for r in ("admin", "editor"):
            if pin and hmac.compare_digest(pin.encode(), str(PINS[r]).encode()):
                role = r
        if not role:
            FAILS.setdefault(ip, []).append(time.time())
            GLOBAL_FAILS.append(time.time())
            time.sleep(0.4)
            return self.json(401, {"ok": False, "error": "Wrong PIN."})
        tok = secrets.token_urlsafe(32)
        SESSIONS[hash_token(tok)] = {"role": role, "exp": time.time() + SESSION_DAYS * 86400,
                                     "dev": device(self.headers.get("User-Agent")), "ip": ip,
                                     "last": time.time(), "name": core.text(data.get("name"), 40)}
        save_sessions()
        secure = "; Secure" if self.is_https() else ""
        cookie = f"{COOKIE}={tok}; Path=/; Max-Age={SESSION_DAYS * 86400}; HttpOnly; SameSite=Strict{secure}"
        return self.json(200, {"ok": True, "role": role}, {"Set-Cookie": cookie})

    def op(self, data):
        if not self.need("editor"):
            return
        admin = self.role() == "admin"
        oid = str(data.get("id") or "")[:64]
        op = data.get("op")
        with LOCK:
            if oid and oid in APPLIED_SET:
                return self.json(200, {"ok": True, "dup": True, "version": DOC["version"]})
            try:
                trial = json.loads(json.dumps(DOC))  # apply to a copy: a failed op changes nothing
                core.apply_op(trial, op, self.who(), admin)
            except core.OpError as e:
                return self.json(400, {"ok": False, "error": str(e)})
            except Exception as e:  # a bug must never take the event down
                print("  op failed:", repr(e))
                return self.json(500, {"ok": False, "error": "That did not work. Nothing was changed."})
            DOC.clear()
            DOC.update(trial)
            if oid:
                if len(APPLIED) == APPLIED.maxlen:
                    APPLIED_SET.discard(APPLIED[0])
                APPLIED.append(oid)
                APPLIED_SET.add(oid)
            try:
                persist(force_backup=isinstance(op, dict) and op.get("op") in ("doc.import", "doc.template",
                                                                                  "page.delete", "block.delete",
                                                                                  "rows.clear"))
            except OSError as e:
                return self.json(500, {"ok": False, "error": f"Saved in memory but not on disk: {e}"})
            return self.json(200, {"ok": True, "version": DOC["version"], "id": op.get("_id") if isinstance(op, dict) else None})


# ---------------------------------------------------------------- start
def lan_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith("127."))


def setup():
    global DOC, PINS, SESSIONS
    os.makedirs(DATA_DIR, exist_ok=True)
    DOC = load_doc()
    PINS = load_pins()
    SESSIONS = load_sessions()
    persist(force_backup=True)


def main():
    setup()
    threading.Thread(target=excel_worker, daemon=True).start()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    srv.daemon_threads = True
    print()
    print("  EVO SYSTEM", APP_VERSION, "is running. Keep this window open.")
    print(f"  On this computer:   http://localhost:{PORT}")
    for ip in lan_ips():
        print(f"  Phones on the same Wi-Fi:  http://{ip}:{PORT}")
    print(f"  Editor PIN (volunteers):   {PINS['editor']}")
    print(f"  Organiser PIN (you):       {PINS['admin']}")
    print(f"  Saving to: {DATA_DIR}")
    if not evo_excel.HAVE_XLSX:
        print("  Excel export is off. Turn it on with:  py -m pip install openpyxl")
    print("  Press Ctrl+C to stop.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped. Everything is saved.")
        with LOCK:
            persist(force_backup=True)


if __name__ == "__main__":
    if "--version" in sys.argv:
        print(APP_VERSION)
    else:
        main()
