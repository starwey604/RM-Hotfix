"""Extract PDF geometry and render original pages for the offline reader."""

import hashlib
import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
PDFS = ROOT / "data/manuals/2027"
CACHE = ROOT / ".cache/geometry"
PAGES = ROOT / "data/assets/pages"


def sources():
    index = json.loads((PDFS / "manifest.json").read_bytes())
    seen = {}
    for m in index["manuals"]:
        code = {
            "participant": m["event"] + "P",
            "protocol": "RMUP",
            "rules": m["event"],
            "specs": "RMU",
        }[m["kind"]]
        if code in seen and seen[code]["md5"] != m["md5"]:
            raise ValueError("不同赛项的制作规范不同，请拆分文档标识")
        seen.setdefault(code, m)
    return seen


def rect(r):
    return [round(v, 2) for v in r] if r else None


def extract(code):
    m = sources()[code]
    extract_file(code, m, PDFS / m["file"])


def extract_file(code, m, path, *, render=True):
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError(f"{path.name} 缺少 PDF 内容，请先运行 git lfs pull")
    if hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest() != m["md5"]:
        raise ValueError(path)
    cache = CACHE / m["md5"]
    cache.mkdir(parents=True, exist_ok=True)
    pages = PAGES / m["md5"]
    if render:
        pages.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(path) as doc:
        toc = [
            [level, title, n, round(target["to"].y, 2)]
            for level, title, n, target in doc.get_toc(False)
        ]
        (cache / "toc.json").write_text(json.dumps(toc, ensure_ascii=False))
        for i, p in enumerate(doc, 1):
            jpg = pages / f"{i}.jpg"
            if render and not jpg.exists():
                pix = p.get_pixmap(matrix=pymupdf.Matrix(2.25, 2.25))
                pix.save(str(jpg), jpg_quality=90)
            dest = cache / f"{i}.json"
            if dest.exists():
                continue
            images = [
                rect(im["bbox"]) for im in p.get_image_info() if im["bbox"][3] > 67
            ]
            # The rules use filled, thin rectangles for table borders and callouts.
            lines = []
            if 1 < i < len(doc):
                for drawing in p.get_cdrawings():
                    x, y, x1, y1 = drawing["rect"]
                    if (
                        y >= (65 if code == "RMUP" else 67)
                        and min(x1 - x, y1 - y) < 1.5
                        and max(x1 - x, y1 - y) > 5
                        and drawing.get("fill") == (0, 0, 0)
                    ):
                        lines.append(rect(drawing["rect"]))
            info = {"images": images, "lines": lines}
            dest.write_text(json.dumps(info))
    print(code, len(toc), flush=True)


if __name__ == "__main__":
    for code in sources():
        extract(code)
