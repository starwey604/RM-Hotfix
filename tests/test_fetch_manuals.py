import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rm_hotfix import fetch_manuals as manuals


def attachment(version, date="20261015"):
    return {
        "name": f"RoboMaster 2027 机甲大师超级对抗赛比赛规则手册 V{version}（{date}）.pdf",
        "src": "https://bbs-web-static.robomaster.com/手册.pdf",
        "md5": "a" * 32,
        "len": 10,
    }


class ManualTests(unittest.TestCase):
    def test_discover_seasons(self):
        html = "".join(
            f'title:"{event} {year} 比赛规则文件 Competition Rules",postsId:{year}{n},'
            for year in (2027, 2026)
            for n, event in enumerate(("RMUC", "RMUL"))
        )
        self.assertEqual(
            manuals.discover(html), (2027, {"RMUC": "20270", "RMUL": "20271"})
        )
        self.assertEqual(manuals.discover(html, 2026)[1]["RMUL"], "20261")
        with self.assertRaises(ValueError):
            manuals.discover(html + 'title:"RMUC 2028 比赛规则文件",postsId:88,')

    def test_select_by_type_and_numeric_version(self):
        files = [
            attachment("1.9.0"),
            attachment("1.10.0", "20261101"),
            attachment("1.10.0"),
            {"name": "2027 参赛手册 V2.0.0（20261217）.pdf"},
            {"name": "2027 比赛规则手册预览版.pdf"},
            {"name": "RoboMaster 2027 University Championship Rule Manual V1.2.0.pdf"},
        ]
        info = manuals.select(files, "RMUC", 2027, "rules")
        self.assertEqual((info["version"], info["date"]), ("V1.10.0", "2026-11-01"))
        with self.assertRaises(ValueError):
            manuals.select(files, "RMUC", 2027, "specs")

    def test_conflicting_files(self):
        first = attachment("1.0.0")
        with self.assertRaises(ValueError):
            manuals.select([first, {**first, "md5": "b" * 32}], "RMUC", 2027, "rules")

    def test_cache_and_invalid_download(self):
        content = b"%PDF-1.7\n"
        info = {
            "name": "test",
            "url": "https://bbs-web-static.robomaster.com/test.pdf",
            "size": len(content),
            "md5": hashlib.md5(content, usedforsecurity=False).hexdigest(),
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(manuals, "urlopen") as request,
        ):
            target = Path(tmp) / "manual.pdf"
            request.return_value = io.BytesIO(b"%PDF-bad\n")
            with self.assertRaises(ValueError):
                manuals.download(target, info)
            self.assertEqual(list(Path(tmp).iterdir()), [])
            request.return_value = io.BytesIO(content)
            manuals.download(target, info)
            manuals.download(target, info)
            self.assertEqual(request.call_count, 2)
            self.assertEqual(target.read_bytes(), content)

    def test_protocol_has_own_season_page_and_chinese_pdf(self):
        html = "".join(
            f'title:"{event} 2027 比赛规则文件",postsId:{i},'
            for i, event in enumerate(("RMUC", "RMUL"))
        )
        html += 'title:"RMU 2026 通信协议",postsId:2,title:"RMU 2027 通信协议 Communication Protocol",postsId:3,'
        season, pages = manuals.discover(html)
        self.assertEqual(pages["RMU"], "3")
        pdf = attachment("1.0.0") | {
            "name": "RoboMaster 2027 机甲大师高校系列赛通信协议 V1.0.0（20261029）.pdf"
        }
        info = manuals.select(
            [pdf, {"name": "2027 Communication Protocol V2.0.0（20261102）.pdf"}],
            "RMU",
            season,
            "protocol",
        )
        self.assertEqual(info["name"], pdf["name"])
        with self.assertRaises(ValueError):
            manuals.discover(html + 'title:"RMU 2027 通信协议",postsId:4,')
