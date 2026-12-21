"""Poppler text runs and verified 2027 edition identifiers."""

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ASSESSMENTS = ("RMUCA", "RMULA")


def bbs_pins(data):
    pins = json.loads((data / "bbs/2027/editions.json").read_bytes())
    if set(pins) != set(ASSESSMENTS) or not all(
        re.fullmatch("[0-9a-f]{32}", x) for x in pins.values()
    ):
        raise ValueError("技术评审版本清单无效")
    return pins


BASE = {
    "RMUC": "4ff71c2945d578c444ae5b9620e43dfb",
    "RMUL": "d75e932a7d69dd2fa53906dfc67512be",
    "RMU": "39175fdc1c263b10ec44727c5689c329",
    "RMUP": "1ce2ec4322d6eb989122f6b651ef96a1",
    "RMUCP": "c84ebb8c1e330e2a063c43e7be5b7627",
    "RMULP": "4b954ef55ed6812acb7c9bc1886dca66",
    **bbs_pins(Path(__file__).resolve().parents[1] / "data"),
}
SHARED_BOOKS = ("RMU", "RMUP")
COUNTS = {"RMUCP": 9, "RMULP": 9, "RMUC": 64, "RMUL": 47, "RMU": 160, "RMUP": 0}


def layout(pdf, code, *, rule_count=None, split_footer=False):
    raw = subprocess.check_output(
        ["pdftohtml", "-xml", "-i", "-zoom", "1", "-stdout", pdf]
    )
    pages, starts, fonts = [], [], {}
    for page in ET.fromstring(raw).findall("page"):
        n = int(page.get("number"))
        for f in page.findall("fontspec"):
            fonts[f.get("id")] = f.attrib
        runs, printed = [], None
        if split_footer and n > 1:
            footer = "".join(
                "".join(t.itertext())
                for t in page.findall("text")
                if int(t.get("top")) >= 765
            )
            match = re.search(r"^(\d+)\s*©|版权所有\s*(\d+)\s*$", footer.strip())
            if match:
                printed = int(match[1] or match[2])
        for t in page.findall("text"):
            text = "".join(t.itertext()).strip()
            if not text:
                continue
            x, y, w, h = (int(t.get(k)) for k in ("left", "top", "width", "height"))
            if split_footer and y >= 765:
                continue
            if y > 740 and "©" in text:
                match = re.search(r"^(\d+)\s+©|版权所有\s+(\d+)$", text)
                if match:
                    printed = int(match[1] or match[2])
                continue
            runs.append([x, y, w, h, t.get("font"), text])
        for i, (x, y, w, h, _, text) in enumerate(runs):
            label = re.match(r"^([RS]\d+)\b", text)
            if label and x < 70:
                starts.append(
                    {
                        "label": label[1],
                        "pdf_page": n,
                        "printed_page": printed,
                        "run_index": i,
                        "bbox": [x, y, w, h],
                    }
                )
        pages.append(
            {
                "pdf_page": n,
                "printed_page": printed,
                "width": int(page.get("width")),
                "height": int(page.get("height")),
                "runs": runs,
            }
        )
    if rule_count is None:
        rule_count = COUNTS[code]
    prefix = "S" if code == "RMU" else "R"
    if [s["label"] for s in starts] != [prefix + str(i + 1) for i in range(rule_count)]:
        raise ValueError(f"{code} 编号检查未通过")
    if any(p["printed_page"] is None for p in pages[1:]):
        raise ValueError(f"{code} 页码检查未通过")
    return {"fonts": fonts, "pages": pages, "starts": starts}


def allowed_books(event):
    if event not in ("RMUC", "RMUL"):
        raise ValueError("未知赛项")
    return (event, *SHARED_BOOKS, event + "P", event + "A")
