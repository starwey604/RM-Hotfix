"""Offline checks for historical selection, cache validation and explicit resume."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rm_hotfix import agent, backfill, review


def record(number):
    return {
        "id": str(100000000 + number),
        "number": number,
        "created_at": "2026-12-20T13:42:00",
        "competition": "超级对抗赛",
        "source": "规则手册",
        "question": "什么时候发通知？",
        "answer": "请等后续公告。",
        "answer_files": [],
        "question_files": [],
    }


def packet(row):
    change = agent.change_header(row, 3)
    change.update(
        status="draft",
        units=[
            {
                "id": "u1",
                "status": "draft",
                "kind": "skip",
                "focus": row["question"],
                "start": 0,
                "answer": row["answer"],
                "evidence": "",
                "primary_target": None,
                "related_targets": [],
            }
        ],
    )
    return {
        "number": row["number"],
        "change": change,
        "priority": "quick",
        "usage": {"total_tokens": 10},
        "reasons": [],
        "signals": [],
        "history": [],
        "excerpts": [],
    }


class BackfillTests(unittest.TestCase):
    def test_oldest_first_exclude_existing_by_id_and_detect_collisions(self):
        rows = [record(n) for n in reversed(range(1, 22))]
        snap = {"url": review.SOURCE, "records": rows}
        selected = backfill.select(snap, 20, {record(5)["id"]})
        self.assertEqual(
            [r["number"] for r in selected], [n for n in range(1, 21) if n != 5]
        )
        for changed in ({"id": rows[1]["id"]}, {"number": rows[1]["number"]}):
            with self.assertRaises(ValueError):
                backfill.select(
                    snap | {"records": [rows[0] | changed, rows[1]]}, 21, set()
                )
        with self.assertRaises(ValueError):
            backfill.select(snap | {"url": "other"}, 21, set())

    def test_input_identity_includes_earlier_answer_and_ignores_future_records(self):
        snap = {"url": review.SOURCE, "records": [record(1), record(2)]}
        excluded = {record(1)["id"]}
        before = backfill.fingerprint(snap, 2, excluded)
        snap["records"].insert(0, record(3))
        self.assertEqual(before, backfill.fingerprint(snap, 2, excluded))
        snap["records"][1]["answer"] = "更正历史答复"
        self.assertNotEqual(before, backfill.fingerprint(snap, 2, excluded))

    @patch.object(agent, "complete")
    def test_no_charge_for_attachments_or_valid_reused_drafts(self, complete):
        rows = [
            record(1) | {"question_files": [{}]},
            record(2),
            record(3) | {"answer": ""},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            source = path / "earlier"
            file = source / "cases/2.json"
            item = packet(rows[1])
            review.save(file, item)
            ready, pending = backfill.prepare(rows, path, source, {})
            self.assertEqual(pending, [])
            self.assertIsNone(ready[1]["change"])
            self.assertIsNone(ready[3]["change"])
            self.assertEqual(ready[2], item)
            with self.assertRaises(ValueError):
                backfill.prepare([rows[1] | {"answer": "编辑"}], path, source, {})
            item["change"]["status"] = "published"
            review.save(file, item)
            with self.assertRaises(ValueError):
                backfill.prepare(rows, path, source, {})
            complete.assert_not_called()

    def test_preview_and_snapshot_guard_do_not_run_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            snapshot = {"url": review.SOURCE, "records": [record(1)]}
            review.save(data / "qa/latest.json", snapshot)
            review.save(root / "schemas/change-v3.schema.json", {})
            argv = ["backfill", "--through", "1", "--batch", "demo"]
            with (
                patch.object(review, "ROOT", root),
                patch.object(review, "DATA", data),
                patch.object(review, "load_books", return_value=({}, {})),
                patch.object(agent, "api_key") as key,
                patch.object(agent, "RankedLibrary") as library,
                patch("sys.argv", argv),
                contextlib.redirect_stdout(io.StringIO()) as output,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                backfill.main()
                self.assertIn("最多 3 次付费请求", output.getvalue())
                target = root / ".cache/review/demo"
                self.assertFalse((target / "queue.json").exists())
                review.save(target / "source.json", {"sha256": "stale"})
                argv.append("--live")
                with self.assertRaises(SystemExit):
                    backfill.main()
                key.assert_not_called()
                library.assert_not_called()

    def test_resume_only_missing_packets_and_preserve_review_notes(self):
        rows = [record(n) for n in [1, 2, 3]]
        rows[0]["answer_files"] = [{"name": "test"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            notes = path / "decisions.md"
            notes.write_text("本批次意见")
            ready, pending = backfill.prepare(rows, path, None, {})
            analyze = Mock(side_effect=[agent.APIError("failed"), packet(rows[2])])
            with self.assertRaises(RuntimeError):
                backfill.process(path, rows, ready, pending, analyze, 1)
            self.assertEqual(analyze.call_count, 2)
            self.assertFalse((path / "queue.json").exists())
            self.assertEqual(
                review.read(path / "progress.json")["failed"], {"2": "APIError"}
            )
            ready, pending = backfill.prepare(rows, path, None, {})
            self.assertEqual(pending, [rows[1]])
            stats = backfill.process(path, rows, ready, pending, packet, 1)
            self.assertEqual(stats["without_draft"], 1)
            self.assertEqual(stats["units"], {"skip": 2})
            self.assertEqual(stats["usage_including_reused"]["total_tokens"], 20)
            self.assertEqual(notes.read_text(), "本批次意见")
            self.assertEqual((path / "review.md").read_text().count("## #"), 3)
            self.assertEqual(backfill.prepare(rows, path, None, {})[1], [])
