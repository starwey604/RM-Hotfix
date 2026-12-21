"""No network, real model or Git push in these tests."""

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rm_hotfix import bbs_sync, daily, delivery, events, updates
from rm_hotfix.layout import ASSESSMENTS, BASE
from rm_hotfix.publish import DATA, compile_data, read


class SyncTests(unittest.TestCase):
    def setUp(self):
        pins = patch.dict(BASE)
        pins.start()
        self.addCleanup(pins.stop)
        self.sources = {k: read(DATA / "bbs/2027" / f"{k}.json") for k in ASSESSMENTS}
        self.old = self.sources["RMULA"]
        self.new = copy.deepcopy(self.old)

    def test_metadata_only_and_unsafe_changes(self):
        article = self.new["articles"][-1]
        article["updated_at"] = "2099-01-01T00:00:00Z"
        self.new["articles"].reverse()
        self.assertEqual(bbs_sync.compare(self.old, self.new), [])
        table = next(b for b in article["blocks"] if b["type"] == "table")
        table["rows"][1][1]["text"] += "!"
        self.assertEqual(bbs_sync.compare(self.old, self.new)[0]["action"], "edited")
        table["rows"].pop()
        self.assertEqual(bbs_sync.compare(self.old, self.new)[0]["action"], "shortened")
        article["updated_at"] = "2000-01-01T00:00:00Z"
        self.assertEqual(bbs_sync.compare(self.old, self.new)[0]["action"], "older")
        self.new["articles"].remove(article)
        self.assertEqual(bbs_sync.compare(self.old, self.new)[0]["action"], "missing")

    def test_cited_revision_requires_review_and_keeps_qa_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            data = repo / "data"
            for name in (
                "bbs",
                "books",
                "changes",
                "coverage",
                "events",
                "supplements",
                "pending",
                "doubts",
                "effects",
                "conflicts",
                "diagrams",
            ):
                shutil.copytree(DATA / name, data / name)
            article = next(a for a in self.new["articles"] if a["post"] == "1970940")
            article["updated_at"] = "2099-02-01T00:00:00Z"
            table = next(b for b in article["blocks"] if b["type"] == "table")
            table["rows"][1][1]["text"] += "（示例）"
            self.new["articles"].append(
                {
                    "title": "RMUL 2027 新评审",
                    "post": "999999999",
                    "updated_at": article["updated_at"],
                    "blocks": [{"type": "paragraph", "text": "新内容"}],
                }
            )
            sources = self.sources | {"RMULA": self.new}
            prior = events.load_events(data, 2027)
            audit = Mock(return_value={"compatible": False, "reason": "需核实"})
            with patch.object(delivery, "send", return_value="test") as send:
                report = bbs_sync.sync(repo, sources, audit, None)
                self.assertEqual(report["RMULA"]["status"], "pending")
                send.assert_not_called()
                self.assertTrue(audit.call_args.args[0]["references"])
                self.assertEqual(events.load_events(data, 2027), prior)
                audit.return_value = {"compatible": True, "reason": "可保留"}
                result = bbs_sync.sync(repo, sources, audit, None)
                self.assertEqual(result["RMULA"]["status"], "published")
                self.assertEqual(
                    bbs_sync.sync(repo, sources, audit, None)["RMULA"]["status"],
                    "unchanged",
                )
                send.assert_called_once()
            books, index = compile_data(data)
            doc, feeds = updates.artifacts(data, books, index)
            self.assertEqual(len(events.load_events(data, 2027)), len(prior) + 1)
            event = next(
                item
                for item in doc["items"]
                if item.get("articles")
                and any("999999999" in a["href"] for a in item["articles"])
            )
            self.assertEqual(len(event["articles"]), 2)
            self.assertIn(b"posts/999999999", feeds["rss/rmul-assessment.xml"])
            self.assertNotIn(b"posts/999999999", feeds["rss/rmuc-assessment.xml"])
            self.assertTrue(
                all(
                    "href" in link
                    for i in doc["items"]
                    if i["current"]
                    for u in i["units"]
                    for link in u["links"]
                    if link["book"] == "RMULA"
                )
            )

    def test_article_only_does_not_touch_qa_tracking(self):
        old = {
            "books": dict(BASE, RMULA="a" * 32),
            "day": "2026-12-19",
            "seen": {"1": "ok"},
        }
        bucket = Mock()
        state = bucket.get_blob.return_value
        state.generation = 123
        state.download_as_bytes.return_value = daily.encode(old)
        with (
            patch.object(daily.fetch_bbs, "collect", return_value=self.sources),
            patch.object(
                bbs_sync,
                "sync",
                return_value={k: {"status": "unchanged"} for k in ASSESSMENTS},
            ),
        ):
            daily.sync_articles(None, bucket, None, None, "2026-12-21", preview=True)
            state.upload_from_string.assert_not_called()
            daily.sync_articles(None, bucket, None, None, "2026-12-21")
        self.assertEqual(
            json.loads(state.upload_from_string.call_args.args[0]),
            old | {"books": BASE},
        )
        self.assertEqual(
            state.upload_from_string.call_args.kwargs["if_generation_match"], 123
        )
        with self.assertRaises(ValueError):
            daily.verify_editions({"books": dict(BASE, RMUL="a" * 32)})
