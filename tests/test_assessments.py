"""Offline source, table and event isolation checks for the new publications."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rm_hotfix import fetch_bbs, fetch_manuals
from rm_hotfix.layout import allowed_books
from rm_hotfix.retrieval import Library
from rm_hotfix.updates import location

ROOT = Path(__file__).resolve().parents[1]


class AssessmentTests(unittest.TestCase):
    def test_discover(self):
        items = [
            ("RMUC 2027 比赛规则文件", 1),
            ("RMUL 2026 完整形态考核细则", 2),
            ("RMUC 2027 规则测评", 3),
            ("RMUL 2027 完整形态考核细则", 4),
            ("RMU 2027 通信协议", 5),
        ]
        html = ",".join(f'title:"{name}",postsId:{i}' for name, i in items)
        self.assertEqual(
            fetch_bbs.discover(html, 2027),
            {"RMUC": {"3": items[2][0]}, "RMUL": {"4": items[3][0]}},
        )
        with self.assertRaises(ValueError):
            fetch_bbs.discover(html, 2026)

    def test_text_and_grid(self):
        blocks = fetch_bbs.parse_html("""
        <h2>考核</h2><script>bad()</script><p>前<strong>言</strong><br>要点</p>
        <ul><li><p>条件一</p></li></ul><table><tbody>
        <tr><th rowspan="2">兵种</th><th colspan="2">要求</th></tr>
        <tr><td><p>必做</p><p>拍摄</p></td><td><img src="private"/></td></tr>
        </tbody></table>""")
        self.assertEqual(
            [b["type"] for b in blocks], ["heading", "paragraph", "item", "table"]
        )
        self.assertEqual(blocks[1]["text"], "前言\n要点")
        self.assertEqual(blocks[3]["columns"], 3)
        first, second = blocks[3]["rows"]
        self.assertEqual((first[0]["rowspan"], first[1]["colspan"]), (2, 2))
        self.assertTrue(first[0]["header"])
        self.assertEqual((second[0]["col"], second[0]["text"]), (1, "必做\n拍摄"))
        self.assertNotIn("private", str(blocks))
        self.assertIn("原帖", second[1]["text"])
        with self.assertRaises(ValueError):
            fetch_bbs.parse_html('<table><tr><td rowspan="2">错误</td></tr></table>')

    def test_snapshot_and_post_addresses(self):
        for code, count, tables, post in [
            ("RMUCA", 7, 13, "1971755"),
            ("RMULA", 2, 6, "1970940"),
        ]:
            path = ROOT / f"data/bbs/2027/{code}.json"
            b = fetch_bbs.compile_book(path)
            self.assertGreaterEqual(len(b["pages"]), count)
            items = [block for p in b["pages"] for block in p["blocks"]]
            self.assertEqual(len(items), len({x["id"] for x in items}))
            self.assertGreaterEqual(sum(x["type"] == "table" for x in items), tables)
            self.assertTrue(
                all(p["url"].endswith(p["post_id"] + "?source=7") for p in b["pages"])
            )
            page = next(p for p in b["pages"] if p["post_id"] == post)
            block = next(x["id"] for x in page["blocks"] if x["type"] == "table")
            result = location(
                {"book": code, "block": block, "md5": b["source"]["md5"]},
                {code: b},
                {(code, block): page["printed_page"]},
                2027,
            )
            self.assertIn("/posts/" + post + "?block=" + block, result["href"])
            with TemporaryDirectory() as tmp:
                modified = Path(tmp) / path.name
                modified.write_bytes(path.read_bytes() + b" ")
                with self.assertRaises(ValueError):
                    fetch_bbs.compile_book(modified)

    def test_pinned_participant_editions(self):
        directory = ROOT / "data/manuals/2027"
        archive = json.loads((directory / "history.json").read_bytes())
        for event in ("RMUC", "RMUL"):
            versions = [m for m in archive["manuals"] if m["event"] == event]
            items = [
                {"name": m["name"], "md5": m["md5"], "src": m["url"], "len": m["size"]}
                for m in versions
            ]
            latest = fetch_manuals.select(items, event, 2027, "participant")
            self.assertEqual(latest["version"], "V1.1.0")
            self.assertEqual(
                fetch_manuals.select(
                    items, event, 2027, "participant", version_filter="V1.0.0"
                )["version"],
                "V1.0.0",
            )
            self.assertIn(event + "A", allowed_books(event))
            self.assertIn(event + "P", allowed_books(event))
            other = "RMUC" if event == "RMUL" else "RMUL"
            self.assertNotIn(other + "P", allowed_books(event))
            self.assertNotIn(other + "A", allowed_books(event))
            with self.assertRaises(ValueError):
                fetch_manuals.select(items, other, 2027, "participant")

    def test_rule_number_disambiguation(self):
        library = Library({}, [])
        library.docs = {k: {"text": "报名"} for k in ("RMUL:R1", "RMULP:R1")}
        library.members = {k: [k] for k in library.docs}
        self.assertFalse(
            library.conflicts({"answer": "见参赛手册 R1"}, "RMUL", ["RMULP:R1"])
        )
        self.assertTrue(
            library.conflicts({"answer": "见比赛规则 R1"}, "RMUL", ["RMULP:R1"])
        )
