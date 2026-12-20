"""Offline release scenarios. No live Q&A, PDF downloads or real ledger writes."""

import copy
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from rm_hotfix.events import load_events, pending, validate
from rm_hotfix.updates import artifacts, site_origin, timeline

ROOT = Path(__file__).resolve().parents[1]


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.directory = self.data / "events/2027"
        self.directory.mkdir(parents=True)
        self.change = json.loads(
            (ROOT / "data/changes/2027/qa-804149208.json").read_bytes()
        )
        self.index = {"season": 2027, "changes": []}
        self.books = {
            "RMUC": {
                "version": "V1.0.0",
                "source": {
                    "md5": self.change["units"][0]["primary_target"]["base_pdf_md5"]
                },
                "pages": [{"printed_page": 129, "blocks": [{"id": "R31"}]}],
                "rules": {"R31": {}},
            },
            "RMUP": {
                "version": "V1.0.0",
                "source": {"md5": "a" * 32},
                "pages": [],
                "rules": {},
            },
        }
        self.record(baseline=True)
        self.index["changes"].append(self.change)
        env = patch.dict(os.environ, RM_HOTFIX_SITE_URL="https://rm.example.org/")
        env.start()
        self.addCleanup(env.stop)

    def record(self, **kwargs):
        events = load_events(self.data, 2027)
        additions = pending(self.data, self.books, self.index, events, **kwargs)
        for event in additions:
            with (self.directory / (event["id"] + ".json")).open("x") as f:
                json.dump(event, f)
        return additions

    def build(self):
        return artifacts(self.data, self.books, self.index)

    def feed(self, name="rss.xml"):
        return ET.fromstring(self.build()[1][name]).findall("channel/item")

    def test_baseline_and_backfill_are_silent(self):
        self.record(backfill=["804149208"])
        updates, feeds = self.build()
        self.assertEqual(len(feeds), 10)
        self.assertEqual([i["type"] for i in updates["items"]], ["qa.backfill"])
        self.assertTrue(
            all(not ET.fromstring(f).findall("channel/item") for f in feeds.values())
        )
        with self.assertRaisesRegex(ValueError, "基线"):
            self.record(baseline=True)

    def test_single_entry_per_question_and_stable_rebuild(self):
        with self.assertRaisesRegex(ValueError, "缺少发布事件"):
            self.build()
        self.change["units"][0]["focus"] = "设备 A & B <img>"
        self.change["units"][0]["answer"] = "<script>unsafe</script>"
        self.change["units"][1]["kind"] = "amendment"
        self.change["qa"]["question"] = "PRIVATE_QUESTION"
        (event,) = self.record()
        first = self.build()
        self.assertEqual(self.record(), [])
        self.assertEqual(first, self.build())
        self.assertNotIn("PRIVATE_QUESTION", str(first))
        self.assertEqual(len(first[0]["items"][0]["units"]), 5)
        for name in ["rss.xml", "rss/rmuc.xml", "rss/important.xml"]:
            (item,) = self.feed(name)
            self.assertEqual(item.findtext("guid"), event["id"])
            self.assertEqual(item.find("guid").get("isPermaLink"), "false")
            self.assertTrue(item.findtext("pubDate").endswith("GMT"))
            self.assertEqual(
                item.findtext("link"), "https://rm.example.org/updates#" + event["id"]
            )
            self.assertIn(
                "https://rm.example.org/2027/rmuc/rules/R31",
                item.findtext("description"),
            )
            self.assertNotIn("<script>", item.findtext("description"))
            self.assertIn("&lt;img&gt;", item.findtext("description"))
        self.assertEqual(self.feed("rss/rmul.xml"), [])
        self.assertEqual(self.feed("rss/protocol.xml"), [])

    def test_manual_link_only_for_exact_edition_pair(self):
        self.index["changes"].clear()
        self.books["RMUP"]["version"] = "V1.1.0"
        self.books["RMUP"]["source"]["md5"] = "b" * 32
        (event,) = self.record()
        pair = {
            "season": 2027,
            "code": "RMUP",
            "old": {"md5": "a" * 32},
            "new": {"md5": "b" * 32},
            "id": "pair",
            "review": {"partial": 1},
        }
        updates, feeds = artifacts(self.data, self.books, self.index, [pair])
        self.assertEqual(updates["items"][0]["comparison"], "/versions#pair")
        (entry,) = ET.fromstring(feeds["rss.xml"]).findall("channel/item")
        self.assertEqual(entry.findtext("guid"), event["id"])
        self.assertIn("/versions#pair", entry.findtext("description"))
        self.assertIn("部分覆盖 1", entry.findtext("description"))
        pair["old"]["md5"] = "c" * 32
        self.assertNotIn(
            "comparison",
            timeline(self.data, self.books, self.index, [pair])["items"][0],
        )

    def test_manual_release_replacement_and_competition_scope(self):
        self.index["changes"].clear()
        self.books["RMUP"]["source"]["md5"] = "b" * 32
        self.assertEqual(self.record()[0]["type"], "manual.replaced")
        self.books["RMUP"]["version"] = "V1.1.0"
        self.books["RMUP"]["source"]["md5"] = "c" * 32
        self.assertEqual(self.record()[0]["type"], "manual.released")
        for name in (
            "rss.xml",
            "rss/important.xml",
            "rss/protocol.xml",
            "rss/rmuc.xml",
            "rss/rmul.xml",
        ):
            items = self.feed(name)
            self.assertEqual(len(items), 2)
            self.assertIn("V1.0.0 → V1.1.0", items[0].findtext("title"))
        self.assertEqual(self.feed("rss/specs.xml"), [])

    def test_archive_edits_and_annotation_correction(self):
        self.record()
        self.change["units"][0]["focus"] = "另一种表述"
        self.assertEqual(self.record()[0]["type"], "annotation.corrected")
        self.assertEqual(len(self.feed()), 1)
        self.change["qa"]["answer"] = "新答复"
        self.change["units"][0]["answer"] = "新答复"
        with self.assertRaisesRegex(ValueError, "--edited"):
            self.record()
        (event,) = self.record(edited=["804149208"])
        self.assertEqual(event["revision"], 3)
        new, old = self.feed()
        self.assertNotEqual(new.findtext("guid"), old.findtext("guid"))
        self.assertNotIn("新答复", old.findtext("description"))
        self.assertIn("新答复", new.findtext("description"))
        self.assertEqual(sum(i["current"] for i in self.build()[0]["items"]), 1)
        self.change["qa"]["answer"] += " "
        self.record(corrected=["804149208"])
        self.assertEqual(len(self.feed()), 2)

    def test_missing_is_not_withdrawn(self):
        self.record()
        self.index["changes"].clear()
        with self.assertRaisesRegex(ValueError, "缺失"):
            self.record()
        path = self.data / "changes/2027/qa-804149208.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"status": "withdrawn"}))
        with self.assertRaisesRegex(ValueError, "--withdrawn"):
            self.record()
        self.record(withdrawn=["804149208"])
        self.assertEqual(self.record(), [])
        self.assertEqual(self.feed()[0].findtext("category"), "答疑撤回")
        self.assertFalse(
            any(i["units"] or i["current"] for i in self.build()[0]["items"])
        )

    def test_reject_invalid_ledger(self):
        (event,) = self.record()
        for edit in (
            {"revision": 3},
            {"type": "qa.updated"},
            {"published_at": "2027-02-30T01:00:00Z"},
            {"season": 2026},
        ):
            with self.assertRaises(ValueError):
                validate([event | edit], 2027)
        bad = copy.deepcopy(event)
        bad["snapshot"]["email"] = "private"
        with self.assertRaises(ValueError):
            validate([bad], 2027)
        with self.assertRaises(ValueError):
            validate([event, event], 2027)
        with self.assertRaises(ValueError):
            validate([event | {"id": "2027-qa-804149208-rev2", "revision": 2}], 2027)

    def test_old_link_does_not_jump_to_new_pdf(self):
        self.record()
        new_md5 = "f" * 32
        self.books["RMUC"]["source"]["md5"] = new_md5
        for unit in self.change["units"]:
            unit["primary_target"]["base_pdf_md5"] = new_md5
        self.record()
        data = timeline(self.data, self.books, self.index)
        original = next(i for i in data["items"] if i["type"] == "qa.published")
        self.assertNotIn("href", original["units"][0]["links"][0])
        self.assertEqual(len(self.feed()), 2)

    def test_invalid_origin(self):
        for bad in [
            "https://token@rm.example.org",
            "https://rm.example.org/blog",
            "file:///tmp",
        ]:
            with (
                patch.dict(os.environ, RM_HOTFIX_SITE_URL=bad),
                self.assertRaises(ValueError),
            ):
                site_origin()
