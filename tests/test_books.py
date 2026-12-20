"""Offline integrity checks for the 2027 reader and the extracted document tree."""

import json
import unittest
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/books"
EXPECTED = {
    "RMUC": (144, 129, 64),
    "RMUL": (68, 91, 47),
    "RMU": (91, 79, 160),
    "RMUP": (85, 49, 0),
    "RMUCP": (37, 39, 9),
    "RMULP": (28, 26, 9),
}


def load(path):
    return json.loads(path.read_bytes())


class TestBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A fresh LFS checkout has only the inputs, never the generated pages.
        if (
            not (DATA / "RMUP.json").exists()
            or not (ROOT / "data/assets/pages").exists()
        ):
            from rm_hotfix.build import main

            main()
        cls.books = {code: load(DATA / f"{code}.json") for code in EXPECTED}

    def test_page_coverage(self):
        for code, doc in self.books.items():
            pages, sections, rules = EXPECTED[code]
            self.assertEqual(
                (len(doc["pages"]), len(doc["sections"]), len(doc["rules"])),
                (pages, sections, rules),
            )
            layout = load(DATA / "layout" / f"{code}.json")
            self.assertEqual(len(layout["pages"]), pages)
            seen = set()
            for n, p in enumerate(doc["pages"], 1):
                self.assertEqual(p["pdf_page"], n)
                self.assertEqual(
                    p["printed_page"],
                    n if code in ("RMUCP", "RMULP") else n - 1 if n > 1 else None,
                )
                file = ROOT / "data/assets" / p["image"]
                with file.open("rb") as f:
                    self.assertEqual(f.read(2), b"\xff\xd8")
                    f.seek(-2, 2)
                    self.assertEqual(f.read(), b"\xff\xd9")
                ids = []
                for b in p["blocks"]:
                    self.assertNotIn(b["id"], seen)
                    if "continues" in b:
                        self.assertIn(b["continues"], seen)
                    seen.add(b["id"])
                    ids.extend(b["runs"])
                    self.assertEqual(
                        sha256(b["text"].encode()).hexdigest(), b["sha256"]
                    )
                    x, y, r, bot = b["bbox"]
                    self.assertTrue(
                        0 <= x < r <= p["width"] + 1
                        and 0 <= y < bot <= p["height"] + 1,
                        b,
                    )
                self.assertEqual(
                    sorted(ids), list(range(len(layout["pages"][n - 1]["runs"])))
                )

    def test_sections_rules_and_penalties(self):
        for code, doc in self.books.items():
            blocks = {b["id"]: b for p in doc["pages"] for b in p["blocks"]}
            sections = {s["id"]: s for s in doc["sections"]}
            self.assertEqual(
                [b["section"] for b in blocks.values() if b["type"] == "heading"],
                list(sections),
            )
            for s in sections.values():
                if s["level"] > 1:
                    self.assertEqual(sections[s["parent"]]["level"], s["level"] - 1)
            for b in blocks.values():
                if b["section"]:
                    self.assertIn(b["section"], sections)
            for i, (label, r) in enumerate(doc["rules"].items(), 1):
                self.assertEqual(label, ("S" if code == "RMU" else "R") + str(i))
                self.assertEqual(r["blocks"][0], label)
                self.assertTrue(r["body"])
                for key in r["blocks"]:
                    self.assertEqual(blocks[key]["rule"], label)
                if code in ("RMUC", "RMUL"):
                    self.assertTrue(r["penalty"].endswith("。"), label)
        self.assertIn("0.5m/s", self.books["RMU"]["rules"]["S123"]["body"])
        self.assertIn("120", self.books["RMU"]["rules"]["S130"]["body"])
        self.assertIn("耳机", self.books["RMUC"]["rules"]["R31"]["body"])
        self.assertIn("阵容", self.books["RMUL"]["rules"]["R31"]["body"])

    def test_tables_and_captions(self):
        for doc in self.books.values():
            blocks = [b for p in doc["pages"] for b in p["blocks"]]
            labels = {
                b.get("label") for b in blocks if b["type"] in ("table", "figure")
            }
            for b in blocks:
                if b["type"] == "caption":
                    self.assertIn(b["label"], labels)
                if b["type"] != "table":
                    continue
                grid = [
                    (i + dy, c["col"] + dx)
                    for i, row in enumerate(b["rows"])
                    for c in row
                    for dy in range(c["rowspan"])
                    for dx in range(c["colspan"])
                ]
                self.assertEqual(len(set(grid)), len(grid))
                self.assertEqual(
                    set(grid),
                    {
                        (i, j)
                        for i in range(len(b["rows"]))
                        for j in range(b["columns"])
                    },
                )

    def test_manual_annotations(self):
        by_pdf = {
            d["source"]["md5"]: {b["sha256"] for p in d["pages"] for b in p["blocks"]}
            for d in self.books.values()
        }
        for a in load(ROOT / "tests/fixtures/annotation-targets.json"):
            with self.subTest(number=a["qa_number"]):
                self.assertIn(a["target_sha256"], by_pdf[a["base_pdf_md5"]])

    def test_protocol_topic_table(self):
        pages = self.books["RMUP"]["pages"]
        table = pages[46]["blocks"][-1]
        self.assertEqual(table["label"], "表2-1")
        self.assertEqual(table["rows"][1][0]["text"], "KeyboardMouseControl")
        self.assertEqual([v["text"] for v in table["rows"][1][-2:]], ["1", "75Hz"])
        self.assertEqual(pages[47]["blocks"][0]["continues"], table["id"])
        self.assertIn("最高 qos", pages[47]["blocks"][0]["text"])
