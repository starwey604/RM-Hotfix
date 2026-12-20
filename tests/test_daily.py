"""Local tests for the daily job. No cloud SDK, network, or credentials needed."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rm_hotfix import daily


def record(number):
    return {**dict.fromkeys(daily.FIELDS, ""), "number": number, "id": str(number)}


def login(value):
    return daily.encode(
        {
            "auth_mode": "chatgpt",
            "tokens": {
                "access_token": value,
                "id_token": "id",
                "refresh_token": "refresh",
            },
        }
    )


class DailyTest(unittest.TestCase):
    def test_no_daily_limit_and_no_automatic_removals(self):
        prior = daily.fingerprints([record(0), record(1), record(2)])
        rows = [record(1) | {"number": 100}, record(2) | {"answer_files": ["new"]}]
        rows += [record(i) for i in range(3, 50)]
        chosen, info = daily.plan(rows, prior)
        self.assertEqual([x["number"] for x in chosen], list(range(2, 50)))
        self.assertEqual(info, {"new": 47, "edited": 1, "missing": ["0"]})
        with self.assertRaises(ValueError):
            daily.plan([record(1), record(1)], prior)

    @patch("rm_hotfix.daily.subprocess.run")
    def test_rotation_even_on_failure(self, run):
        saved = []

        def rotate(cmd, *, env, cwd, **kwargs):
            self.assertNotIn("DEEPSEEK_API_KEY", env)
            self.assertNotIn("OPENAI_API_KEY", env)
            path = Path(env["CODEX_HOME"]) / "auth.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.read_bytes(), login("first"))
            self.assertNotIn(b"refresh", kwargs["input"])
            path.write_bytes(login("second"))
            return subprocess.CompletedProcess(cmd, 1)

        run.side_effect = rotate
        with (
            tempfile.TemporaryDirectory() as home,
            patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test"}),
        ):
            with self.assertRaises(RuntimeError):
                daily.handoff({}, lambda: login("first"), saved.append, home, "summary")
            self.assertEqual(saved, [login("second")])
            self.assertFalse(list(Path(home).iterdir()))

    @patch("rm_hotfix.daily.subprocess.run")
    def test_no_rotation_or_api_key_fallback(self, run):
        def summarize(cmd, *, cwd, **kwargs):
            self.assertEqual(cmd[cmd.index("--model") + 1], "gpt-6.3-astra")
            self.assertIn('model_reasoning_effort="high"', cmd)
            (cwd / "summary.txt").write_bytes(b"done")
            return subprocess.CompletedProcess(
                cmd,
                0,
                stderr=b"model: gpt-6.3-astra\nreasoning effort: high\nuser\nnever-log-this\n",
            )

        run.side_effect = summarize
        with tempfile.TemporaryDirectory() as home:
            save = Mock()
            with patch("builtins.print") as logged:
                self.assertEqual(
                    daily.handoff({}, lambda: login("ok"), save, home, "test"), b"done"
                )
                logged.assert_any_call("Codex", "model: gpt-6.3-astra")
                logged.assert_any_call("Codex", "reasoning effort: high")
                self.assertNotIn("never-log-this", str(logged.call_args_list))
            with self.assertRaises(ValueError):
                daily.handoff({}, lambda: b'{"auth_mode":"apikey"}', save, home, "test")
            save.assert_not_called()
            self.assertEqual(run.call_count, 1)

    @patch("rm_hotfix.daily.handoff")
    @patch("rm_hotfix.daily.fetch_qa.fetch")
    def test_after_codex_failure_resume_without_rebilling(self, fetch, handoff):
        blobs = {}

        class Blob:
            generation = 4

            def __init__(self, name):
                self.name = name

            def exists(self):
                return self.name in blobs

            def download_as_bytes(self, **kwargs):
                return blobs[self.name]

            def upload_from_string(self, data, **kwargs):
                blobs[self.name] = data

        bucket = Mock()
        bucket.blob.side_effect = bucket.get_blob.side_effect = Blob
        rows = [record(45)]
        fetch.return_value = {"records": rows}
        blobs[daily.STATE] = daily.encode(
            {"books": daily.BASE, "seen": daily.fingerprints(rows)}
        )
        handoff.side_effect = [RuntimeError(), b"done"]
        args = (bucket, Mock(), Mock(), "2027-02-04")
        with patch.object(Path, "read_text", return_value="instructions"):
            with self.assertRaises(RuntimeError):
                daily.run(*args)
            daily.run(*args)
            daily.run(*args)
        fetch.assert_called_once()
        self.assertEqual(handoff.call_count, 2)
        self.assertEqual(handoff.call_args.args[0]["awaiting_review"], 0)
        self.assertNotIn("backlog", handoff.call_args.args[0])
        self.assertEqual(json.loads(blobs[daily.STATE])["day"], args[-1])
        self.assertEqual(blobs["2027/runs/2027-02-04/summary.txt"], b"done")
