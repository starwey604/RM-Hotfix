import json
import tempfile
import unittest
from pathlib import Path

from rm_hotfix.conflicts import conflict_links, counts, project_conflicts


class ConflictTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        (self.data / "conflicts").mkdir()
        self.books = {
            "RMU": {
                "source": {"md5": "a" * 32},
                "pages": [{"printed_page": 1, "blocks": [{"id": "S1"}]}],
                "rules": {"S1": {}},
            }
        }
        self.events = []
        self.updates = {"season": 2027, "items": []}
        self.refs = []
        for n in range(1, 5):
            event = f"2027-qa-{n}-rev1"
            self.refs.append(event + "#u2")
            snap = {
                "number": n,
                "competition": "RMUL" if n == 1 else "RMUC",
                "created_on": f"2026-12-0{n}",
                "units": [
                    {
                        "id": "u2",
                        "focus": "条件",
                        "answer": f"答复 {n}。",
                        "targets": [{"book": "RMU", "block": "S1", "md5": "a" * 32}],
                    }
                ],
            }
            self.events.append({"id": event, "snapshot": snap})
            self.updates["items"].append({"number": n, "id": event, "current": True})
        self.case = {
            "id": "topic",
            "title": "标题",
            "note": "对照",
            "status": "open",
            "sources": self.refs[:2],
        }

    def project(self, *cases):
        (self.data / "conflicts/2027.json").write_text(
            json.dumps({"schema_version": 1, "season": 2027, "cases": cases})
        )
        return project_conflicts(self.data, self.books, self.updates, self.events)

    def test_count_by_topic_and_scope(self):
        cases = self.project(
            self.case,
            self.case
            | {
                "id": "other",
                "sources": self.refs[1:3],
                "status": "resolved",
                "resolution": self.refs[3],
            },
            self.case | {"id": "check", "sources": self.refs[2:], "status": "possible"},
        )
        self.assertEqual(
            counts(cases, "all"), {"total": 2, "open": 1, "resolved": 1, "possible": 1}
        )
        self.assertEqual(counts(cases, "RMU"), counts(cases, "all"))
        self.assertEqual(counts(cases, "RMUL")["total"], 1)
        self.assertEqual(counts(cases, "RMUP")["total"], 0)
        self.assertEqual(cases[1]["resolution"]["answer"], "答复 4。")
        self.assertEqual(cases[0]["sources"][0]["link"]["href"], "/2027/specs/rules/S1")

    def test_invalid_sources(self):
        with self.assertRaisesRegex(ValueError, "重复冲突"):
            self.project(
                self.case, self.case | {"id": "another", "sources": self.refs[1::-1]}
            )
        with self.assertRaisesRegex(ValueError, "不同答疑"):
            self.project(self.case | {"status": "resolved", "resolution": self.refs[0]})
        with self.assertRaisesRegex(ValueError, "格式"):
            self.project(self.case | {"status": "resolved"})
        self.updates["items"][0]["current"] = False
        with self.assertRaisesRegex(ValueError, "重新核实"):
            self.project(self.case)
        self.updates["items"][0]["current"] = True
        self.books["RMU"]["source"]["md5"] = "b" * 32
        with self.assertRaisesRegex(ValueError, "换版"):
            self.project(self.case)

    def test_only_resolution_can_be_published_as_a_conclusion(self):
        cases = self.project(
            self.case | {"status": "resolved", "resolution": self.refs[2]}
        )
        notes = {"RMU-S1": [{"refs": ["3.u2", "1.u1"]}]}
        self.assertEqual(
            conflict_links(cases, notes)[0]["refs"], ["1.u2", "2.u2", "3.u2"]
        )
        notes["RMU-S1"][0]["refs"].append("1.u2")
        with self.assertRaisesRegex(ValueError, "争议"):
            conflict_links(cases, notes)
