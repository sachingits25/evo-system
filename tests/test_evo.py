"""Run with:  py -m unittest discover tests   (no extra packages needed)"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import evo_core as core  # noqa: E402
import evo_excel  # noqa: E402
import evo_templates  # noqa: E402


def first(doc, btype):
    return next(b for _, b in core.all_blocks(doc) if b["type"] == btype)


class Core(unittest.TestCase):
    def setUp(self):
        self.doc = evo_templates.build("competition")
        self.t = first(self.doc, "table")

    def ap(self, op, admin=False):
        return core.apply_op(self.doc, op, "tester", admin)

    def test_every_template_is_valid_and_round_trips(self):
        for key in evo_templates.TEMPLATES:
            d = evo_templates.build(key)
            again = core.validate_doc(json.loads(json.dumps(d)))
            self.assertEqual(len(again["pages"]), len(d["pages"]), key)
            for (_, a), (_, b) in zip(core.all_blocks(d), core.all_blocks(again)):
                self.assertEqual(a["type"], b["type"])
                if a["type"] == "leaderboard":
                    self.assertEqual(core.leaderboard_rows(d, a), core.leaderboard_rows(again, b), key)
                if a["type"] == "stat":
                    self.assertEqual(core.stat_value(d, a), core.stat_value(again, b), key)

    def test_total_column_and_leaderboard(self):
        lb = first(self.doc, "leaderboard")
        self.assertEqual(core.leaderboard_rows(self.doc, lb)[0][1:], ("Team Beta", 42))
        r1 = next(c for c in self.t["columns"] if c["name"] == "Round 1")
        alpha = self.t["rows"][0]
        self.ap({"op": "cell", "block": self.t["id"], "row": alpha["id"], "col": r1["id"], "value": "19"})
        self.assertEqual(core.leaderboard_rows(self.doc, lb)[0][1:], ("Team Alpha", 43))

    def test_ties_share_rank(self):
        d = evo_templates.build("sports")
        lb = first(d, "leaderboard")
        self.assertEqual([r[0] for r in core.leaderboard_rows(d, lb)], [1, 1, 1, 1])

    def test_cell_types_are_cleaned(self):
        tid = self.t["id"]
        cid = self.ap({"op": "col.add", "block": tid, "name": "When", "type": "date"}) and self.t["columns"][-1]["id"]
        row = self.t["rows"][0]["id"]
        with self.assertRaises(core.OpError):
            self.ap({"op": "cell", "block": tid, "row": row, "col": cid, "value": "next tuesday"})
        self.ap({"op": "cell", "block": tid, "row": row, "col": cid, "value": "2026-03-14"})
        num = next(c for c in self.t["columns"] if c["name"] == "Round 2")["id"]
        self.ap({"op": "cell", "block": tid, "row": row, "col": num, "value": "1,250.5"})
        self.assertEqual(self.t["rows"][0]["cells"][num], 1250.5)
        for bad in ("NaN", "inf", "abc"):
            with self.assertRaises(core.OpError):
                self.ap({"op": "cell", "block": tid, "row": row, "col": num, "value": bad})

    def test_links_cannot_run_scripts(self):
        lid = self.ap({"op": "col.add", "block": self.t["id"], "name": "Site", "type": "link"}) and self.t["columns"][-1]["id"]
        row = self.t["rows"][0]["id"]
        self.ap({"op": "cell", "block": self.t["id"], "row": row, "col": lid, "value": "javascript:alert(1)"})
        self.assertTrue(self.t["rows"][0]["cells"][lid].startswith("https://"))
        self.ap({"op": "cell", "block": self.t["id"], "row": row, "col": lid, "value": "example.com"})
        self.assertEqual(self.t["rows"][0]["cells"][lid], "https://example.com")

    def test_change_column_type_converts_values(self):
        col = next(c for c in self.t["columns"] if c["name"] == "College")
        self.ap({"op": "col.update", "block": self.t["id"], "col": col["id"], "type": "choice"})
        self.assertIn("North College", col["options"])
        self.ap({"op": "col.update", "block": self.t["id"], "col": col["id"], "type": "number"})
        self.assertTrue(all(col["id"] not in r["cells"] for r in self.t["rows"]))

    def test_delete_column_unlinks_leaderboard_and_totals(self):
        lb = first(self.doc, "leaderboard")
        total = self.t["columns"][-1]
        r1 = self.t["columns"][2]
        self.ap({"op": "col.delete", "block": self.t["id"], "col": r1["id"]})
        self.assertNotIn(r1["id"], total["sources"])
        self.ap({"op": "col.delete", "block": self.t["id"], "col": total["id"]})
        self.assertEqual(lb["scoreCol"], "")
        self.assertEqual(core.leaderboard_rows(self.doc, lb), [])

    def test_bulk_rows_by_name_skip_bad_cells(self):
        self.ap({"op": "row.add", "block": self.t["id"], "rows": [
            {"team": "Delta", "Round 1": "7"}, {"Team": "Echo", "Round 1": "oops"}]})
        names = [r["cells"].get(self.t["columns"][0]["id"]) for r in self.t["rows"]]
        self.assertIn("Delta", names)
        self.assertIn("Echo", names)

    def test_limits(self):
        with self.assertRaises(core.OpError):
            self.ap({"op": "row.add", "block": self.t["id"], "rows": [{}] * 1001})
        with self.assertRaises(core.OpError):
            self.ap({"op": "page.delete", "page": "nope"})
        doc = core.new_doc()
        with self.assertRaises(core.OpError):
            core.apply_op(doc, {"op": "page.delete", "page": doc["pages"][0]["id"]})

    def test_admin_only_ops(self):
        with self.assertRaises(core.OpError):
            self.ap({"op": "doc.template", "template": "quiz"})
        self.ap({"op": "doc.template", "template": "quiz"}, admin=True)
        self.assertEqual(self.doc["event"]["name"], "Quiz Night")

    def test_unknown_and_malformed_ops(self):
        for bad in (None, [], {"op": "eval"}, {"op": "cell"}, {"op": "block.update", "block": self.t["id"], "set": {"rows": []}},
                    {"op": "theme", "accent": "red"}, {"op": "event.update", "logo": "data:text/html;base64,AAAA"}):
            with self.assertRaises(core.OpError, msg=repr(bad)):
                self.ap(bad)

    def test_import_rejects_junk_and_cleans_values(self):
        with self.assertRaises(core.OpError):
            core.validate_doc({"hello": 1})
        evil = {"event": {"name": "<script>x</script>" * 20, "theme": {"preset": "nope", "accent": "javascript:"}},
                "pages": [{"name": "P", "blocks": [{"type": "table", "columns": [{"id": 1, "name": "A", "type": "number"}],
                                                    "rows": [{"cells": {"1": "12"}}, {"cells": {"1": "x"}}, "junk"]},
                                                   {"type": "shell"}, {"type": "link", "items": [{"label": "a", "url": "javascript:1"}]}]}]}
        d = core.validate_doc(evil)
        self.assertLessEqual(len(d["event"]["name"]), 80)
        t = first(d, "table")
        self.assertEqual(len(t["rows"]), 2)
        self.assertEqual(list(t["rows"][0]["cells"].values()), [12])
        self.assertEqual(len(d["pages"][0]["blocks"]), 2)
        self.assertTrue(first(d, "link")["items"][0]["url"].startswith("https://"))

    def test_duplicate_table_gets_new_ids(self):
        self.ap({"op": "block.duplicate", "block": self.t["id"]})
        page = self.doc["pages"][0]
        copy_ = page["blocks"][page["blocks"].index(self.t) + 1]
        self.assertNotEqual(copy_["columns"][0]["id"], self.t["columns"][0]["id"])
        tot = copy_["columns"][-1]
        self.assertEqual(len(tot["sources"]), 3)
        self.assertTrue(all(s in {c["id"] for c in copy_["columns"]} for s in tot["sources"]))

    def test_timer_and_counter(self):
        pid = self.doc["pages"][0]["id"]
        self.ap({"op": "block.add", "page": pid, "type": "counter"})
        c = self.doc["pages"][0]["blocks"][-1]
        self.ap({"op": "counter", "block": c["id"], "by": 5})
        self.ap({"op": "counter", "block": c["id"], "by": -2})
        self.assertEqual(c["value"], 3)
        tm = first(self.doc, "timer")
        self.ap({"op": "timer", "block": tm["id"], "action": "start"})
        self.assertTrue(tm["running"])
        self.ap({"op": "timer", "block": tm["id"], "action": "pause"})
        self.assertFalse(tm["running"])

    def test_history_is_kept_short(self):
        c = first(self.doc, "timer")
        for _ in range(core.HISTORY + 20):
            self.ap({"op": "timer", "block": c["id"], "action": "reset"})
        self.assertEqual(len(self.doc["history"]), core.HISTORY)

    def test_csv_and_excel_block_formula_injection(self):
        r = self.t["rows"][0]
        self.ap({"op": "cell", "block": self.t["id"], "row": r["id"], "col": self.t["columns"][1]["id"], "value": "=HYPERLINK(\"x\")"})
        z = evo_excel.build_csv_zip(self.doc)
        self.assertGreater(len(z), 100)
        if evo_excel.HAVE_XLSX:
            import io
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(evo_excel.build_xlsx(self.doc)))
            ws = wb["Scoreboard"]
            self.assertTrue(str(ws["B2"].value).startswith("'="))


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ.update({"EVO_DATA": cls.tmp.name, "EVO_PIN": "2468", "EVO_ADMIN_PIN": "13579135", "EVO_PORT": "0"})
        import importlib
        import server
        cls.srv_mod = importlib.reload(server)
        cls.srv_mod.setup()
        from http.server import ThreadingHTTPServer
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), cls.srv_mod.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def call(self, path, body=None, cookie=None, remote=True, ctype="application/json"):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data)
        if data is not None:
            req.add_header("Content-Type", ctype)
        if remote:  # pretend to be a phone coming through the public link
            req.add_header("X-Forwarded-For", "203.0.113.7")
        if cookie:
            req.add_header("Cookie", cookie)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def login(self, pin):
        code, headers, body = self.call("/api/login", {"pin": pin, "name": "Tester"})
        self.assertEqual(code, 200, body)
        return headers["Set-Cookie"].split(";")[0]

    def test_static_and_headers(self):
        code, headers, body = self.call("/")
        self.assertEqual(code, 200)
        self.assertIn(b"app.js", body)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.call("/../server.py")[0], 404)
        self.assertEqual(self.call("/manifest.webmanifest")[0], 200)

    def test_pin_required_for_remote(self):
        self.assertEqual(self.call("/api/state")[0], 401)
        self.assertEqual(self.call("/api/op", {"op": {"op": "page.add"}})[0], 401)
        self.assertEqual(self.call("/api/export.json")[0], 401)
        self.assertEqual(self.call("/api/login", {"pin": "0000"})[0], 401)

    def test_local_is_organiser(self):
        code, _, body = self.call("/api/me", remote=False)
        self.assertEqual(json.loads(body)["role"], "admin")

    def test_editor_can_edit_but_not_admin_ops(self):
        ck = self.login("2468")
        code, _, body = self.call("/api/state", cookie=ck)
        doc = json.loads(body)["doc"]
        pid = doc["pages"][0]["id"]
        code, _, body = self.call("/api/op", {"id": "t1", "op": {"op": "page.add", "name": "Judges"}}, ck)
        self.assertEqual(code, 200, body)
        v = json.loads(body)["version"]
        # same op id again is ignored (a phone retrying on bad Wi-Fi)
        code, _, body = self.call("/api/op", {"id": "t1", "op": {"op": "page.add", "name": "Judges"}}, ck)
        self.assertTrue(json.loads(body).get("dup"))
        self.assertEqual(json.loads(body)["version"], v)
        code, _, body = self.call("/api/op", {"op": {"op": "doc.template", "template": "quiz"}}, ck)
        self.assertEqual(code, 400)
        self.assertEqual(self.call("/api/sessions", cookie=ck)[0], 403)
        self.assertEqual(self.call("/api/pins", {"editor": "1111"}, ck)[0], 403)
        self.assertEqual(self.call("/api/op", {"op": {"op": "block.add", "page": pid, "type": "notes"}}, ck)[0], 200)
        # wrong content type is refused (blocks cross-site form posts)
        self.assertEqual(self.call("/api/op", {"op": {"op": "page.add"}}, ck, ctype="text/plain")[0], 400)

    def test_failed_op_changes_nothing(self):
        ck = self.login("13579135")
        _, _, body = self.call("/api/state", cookie=ck)
        before = json.loads(body)["doc"]["version"]
        code, _, _ = self.call("/api/op", {"op": {"op": "cell", "block": "nope", "row": "x", "col": "y", "value": 1}}, ck)
        self.assertEqual(code, 400)
        _, _, body = self.call("/api/state", cookie=ck)
        self.assertEqual(json.loads(body)["doc"]["version"], before)

    def test_public_view_is_read_only(self):
        admin = self.login("13579135")
        self.call("/api/op", {"op": {"op": "event.public", "value": True}}, admin)
        code, _, body = self.call("/api/state")
        self.assertEqual(code, 200)
        self.assertNotIn("history", json.loads(body)["doc"])
        self.assertEqual(self.call("/api/op", {"op": {"op": "page.add"}})[0], 401)
        self.call("/api/op", {"op": {"op": "event.public", "value": False}}, admin)
        self.assertEqual(self.call("/api/state")[0], 401)

    def test_exports(self):
        ck = self.login("2468")
        code, headers, body = self.call("/api/export.json", cookie=ck)
        self.assertEqual(code, 200)
        core.validate_doc(json.loads(body))
        self.assertEqual(self.call("/api/export.csv.zip", cookie=ck)[0], 200)
        if evo_excel.HAVE_XLSX:
            self.assertEqual(self.call("/api/export.xlsx", cookie=ck)[0], 200)

    def test_saved_to_disk(self):
        ck = self.login("2468")
        self.call("/api/op", {"op": {"op": "event.update", "tagline": "Saved!"}}, ck)
        with open(os.path.join(self.tmp.name, "event.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["event"]["tagline"], "Saved!")
        self.assertTrue(os.listdir(os.path.join(self.tmp.name, "backups")))


if __name__ == "__main__":
    unittest.main()
