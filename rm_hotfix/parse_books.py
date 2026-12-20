"""Structure the Chinese 2027 manuals, preserving the original page and run provenance."""

import hashlib
import itertools
import json
import re
from collections import Counter

from jsonschema import Draft202012Validator

from .fetch_bbs import compile_book
from .layout import BASE, layout
from .pdf_assets import CACHE, PDFS, ROOT, sources

OUT = ROOT / "data/books"
CONTENTS = {
    "RMUCP": (3, 5),
    "RMULP": (3, 4),
    "RMUP": (3, 3),
    "RMUC": (4, 12),
    "RMUL": (4, 9),
    "RMU": (3, 9),
}
CAP = re.compile(r"^((?:图|表)\s*\d+-\d+|附录图\s*\d+)")
RULE = re.compile(r"^([RS]\d+)\b")


def load(path):
    return json.loads(path.read_bytes())


def union(rects):
    return [
        round(fn(r[i] for r in rects), 2) for i, fn in enumerate((min, min, max, max))
    ]


def cluster(coords):
    out = []
    for c in sorted(coords):
        if not out or c - out[-1] > 2:
            out.append(c)
    return out


def grids(lines):
    """Reconstruct the Word table grid from ruled separators, including open outer edges."""
    vertical = sorted(
        (r for r in lines if r[3] - r[1] > 9 and r[2] - r[0] < 2), key=lambda r: r[1]
    )
    groups = []
    end = 0
    for v in vertical:
        if v[1] > end + 4:
            groups.append([])
        groups[-1].append(v)
        end = max(end, v[3])
    for vs in groups:
        _, y, _, bottom = union(vs)
        hs = [r for r in lines if r[2] - r[0] > 9 and y - 4 <= r[1] <= bottom + 4]
        if not hs:
            continue
        left, _, right, _ = union(hs)
        xs = cluster([left, right] + [v[0] for v in vs if left < v[0] < right])
        ys = cluster([y, bottom] + [r[1] for r in hs])
        if len(xs) < 3 or right - left < 180:
            continue
        rows, used = [], set()
        for i, (top, bot) in enumerate(itertools.pairwise(ys)):
            row = []
            for j, (x0, x1) in enumerate(itertools.pairwise(xs)):
                if (i, j) in used:
                    continue
                c, k = j + 1, i + 1
                while c < len(xs) - 1 and not any(
                    abs(v[0] - xs[c]) < 2 and v[1] < (top + bot) / 2 < v[3] for v in vs
                ):
                    c += 1
                while k < len(ys) - 1 and not any(
                    abs(h[1] - ys[k]) < 2 and h[0] < (x0 + x1) / 2 < h[2] for h in hs
                ):
                    k += 1
                row.append(
                    {
                        "col": j,
                        "colspan": c - j,
                        "rowspan": k - i,
                        "bbox": [x0, top, xs[c], ys[k]],
                        "text": "",
                    }
                )
                used.update((a, b) for a in range(i, k) for b in range(j, c))
            rows.append(row)
        yield {
            "type": "table",
            "bbox": [left, y, right, bottom],
            "rows": rows,
            "columns": len(xs) - 1,
        }


def clean(t):
    return re.sub(" +", " ", t.replace("\uf06c", "•").replace("\uf0d8", "▸")).strip()


def join(texts):
    out = ""
    for s in texts:
        if out and s and re.search("[a-zA-Z]$", out) and re.match("[a-zA-Z]", s):
            out += " "
        out += s
    return clean(out)


# These flowcharts are vector drawings with positioned text, not embedded images.
# For this edition record the top in points, then use the printed caption as bottom.
CHARTS = {
    "RMUC": {68: 68, 69: 68, 71: 128, 72: 148, 117: 112, 118: 303, 139: 134},
    "RMUL": {32: 68, 33: 194, 34: 342, 35: 146, 46: 112, 47: 284, 64: 134},
}


def parts(page, fonts, geo, contents, back, code, *, charts=CHARTS):
    n = page["pdf_page"]
    runs = page["runs"]
    boxes = [[x, y, x + w, y + h] for x, y, w, h, f, t in runs]

    def make(kind, ids, box=None, **props):
        return dict(
            type=kind,
            runs=ids,
            bbox=box or union([boxes[i] for i in ids]),
            text=join(runs[i][-1] for i in ids),
            **props,
        )

    if n == 1 or contents or back:
        kind = "cover" if n == 1 else "back" if back else "contents"
        return [
            make(
                kind,
                list(range(len(runs))),
                [0, 0, page["width"], page["height"]],
                facsimile=True,
            )
        ]
    blocks = []
    free = set(range(len(runs)))
    images = geo["images"].copy()

    def inside(box, rect):
        x, y, r, b = box
        u, v, w, h = rect
        return x - 1 <= (u + w) / 2 <= r + 1 and y - 1 <= (v + h) / 2 <= b + 1

    def math(i):
        return "Math" in fonts[runs[i][4]]["family"]

    chart_top = charts.get(code, {}).get(n)
    if chart_top:
        bottom = (
            next(
                y
                for x, y, w, h, f, t in runs
                if y > chart_top and CAP.match(t) and "图" in t
            )
            - 3
        )
        ids = [i for i, t in enumerate(runs) if chart_top <= t[1] < bottom]
        free.difference_update(ids)
        blocks.append(make("figure", ids, [46, chart_top, 550, bottom], facsimile=True))
        images = [r for r in images if not chart_top <= r[1] < bottom]
    for grid in grids(geo["lines"]):
        if chart_top and chart_top <= grid["bbox"][1] < bottom:
            continue
        box = grid["bbox"]
        ids = sorted(i for i in free if inside(box, boxes[i]))
        if not ids:
            continue
        free.difference_update(ids)
        pictures = [r for r in images if inside(box, r)]
        images = [r for r in images if r not in pictures]
        cells = [c for row in grid["rows"] for c in row]
        for i in ids:
            x, y, w, h, _, t = runs[i]
            # Some adjacent numbers share a single PDF text run. Preserve the original when ambiguous.
            cell = min(cells, key=lambda c: distance(c["bbox"], x + 2, y + h / 2))
            if code == "RMUP" and n in range(47, 52) and cell["col"] == 0:
                # Word sometimes switches fonts mid-identifier, even inside a topic name.
                cell["text"] += clean(t)
            else:
                cell["text"] = join([cell["text"], t])
            if x + w > cell["bbox"][2] + 4:
                grid["facsimile"] = True
        grid["runs"] = ids
        grid["text"] = "\n".join(
            " | ".join(c["text"] for c in row) for row in grid["rows"]
        )
        if pictures or any(map(math, ids)) or grid["columns"] > 6:
            grid["facsimile"] = True
        blocks.append(grid)

    # Combine the pieces of one figure. Keep tiny marginal hint icons out of the figure index.
    frames = []
    for r in sorted(images, key=lambda r: r[1]):
        x, y, x2, y2 = r
        if x2 - x < 40 and x < 118 and y2 - y < 40:
            continue
        if frames and y <= frames[-1][3] + 4:
            frames[-1] = union([frames[-1], r])
        else:
            frames.append(r)
    for r in frames:
        if r[2] - r[0] < 42 and r[3] - r[1] < 42:
            continue
        ids = sorted(
            i for i in free if inside(r, boxes[i]) and not RULE.match(runs[i][-1])
        )
        free.difference_update(ids)
        blocks.append(make("figure", ids, r, facsimile=True))

    lines = []
    for i in sorted(free):
        x, y, w, h, f, t = runs[i]
        if lines and (
            abs(runs[lines[-1][0]][1] - y) <= 3
            or (
                (math(i) or math(lines[-1][-1])) and abs(runs[lines[-1][0]][1] - y) < 11
            )
        ):
            lines[-1].append(i)
        else:
            lines.append([i])
    last = None
    last_y = -100
    for ids in lines:
        x, y, w, h, f, t = runs[ids[0]]
        s = join(runs[i][-1] for i in ids)
        kind = "paragraph"
        props = {}
        if fonts[f]["color"] == "#333399":
            kind = "heading"
        elif x < 70 and (m := RULE.match(t)):
            kind = "rule"
            props["label"] = m[1]
        elif s.startswith("违规判罚"):
            kind = "penalty"
        elif m := CAP.match(s):
            kind = "caption"
            props["label"] = m[1].replace(" ", "")
        elif re.match(r"^\[\d+\]", s):
            kind = "legend"
        elif s.startswith(("示例", "例如：")):
            kind = "example"
        elif re.match(r"^[•▸]|^\d+[.、](?!\d)", s):
            kind = "item"
        elif any(map(math, ids)):
            kind = "formula"
        elif x >= 100:
            kind = "note"
        if (
            kind in ("paragraph", "note", "formula")
            and last is not None
            and 0 < y - last_y <= 22
            and last["type"]
            in ("rule", "penalty", "paragraph", "note", "example", "item", "formula")
        ):
            last["runs"].extend(ids)
            last["text"] = join([last["text"], s])
            last["bbox"] = union([last["bbox"]] + [boxes[i] for i in ids])
        else:
            last = make(kind, ids, **props)
            blocks.append(last)
        if any(map(math, ids)):
            last["facsimile"] = True
        last_y = y
    ordered = sorted(blocks, key=lambda b: b["bbox"][1])
    # Compound illustrations, numbered keys and their line breaks belong together.
    result = []
    for b in ordered:
        if b["type"] == "caption" and "图" in b["label"]:
            pos = len(result)
            while pos and result[pos - 1]["type"] in (
                "figure",
                "legend",
                "note",
                "paragraph",
                "formula",
            ):
                pos -= 1
            start = next(
                (i for i in range(pos, len(result)) if result[i]["type"] == "figure"),
                None,
            )
            if start is not None and start < len(result) - 1:
                group = result[start:]
                rect = union([v["bbox"] for v in group])
                rect[0] = min(53, rect[0])
                rect[2] = max(542, rect[2])
                ids = sorted(i for v in group for i in v["runs"])
                result[start:] = [make("figure", ids, rect, facsimile=True)]
        # Stacked fractions and subscripts can produce non-monotonic text runs.
        # Retain the entire line region at the original scale.
        prose = ("formula", "item", "note", "paragraph", "example")
        if (
            result
            and b["type"] in prose
            and result[-1]["type"] in prose
            and (
                b["bbox"][1] < result[-1]["bbox"][3] - 3
                or (
                    result[-1]["type"] == "formula"
                    and b["bbox"][1] <= result[-1]["bbox"][3] + 3
                )
            )
        ):
            previous = result.pop()
            b = make("formula", sorted(previous["runs"] + b["runs"]), facsimile=True)
        if b["type"] in prose and b.get("facsimile"):
            b["bbox"][0] = min(54, b["bbox"][0])
            b["bbox"][2] = max(542, b["bbox"][2])
        if (
            result
            and result[-1]["type"] == "penalty"
            and b["type"] == "paragraph"
            and not result[-1]["text"].endswith("。")
        ):
            previous = result.pop()
            b = make("penalty", previous["runs"] + b["runs"])
        result.append(b)
    return result


def distance(box, x, y):
    return max(box[0] - x, 0, x - box[2]) ** 2 + max(box[1] - y, 0, y - box[3]) ** 2


def parse(code, m, raw, *, season=2027, contents=None, charts=CHARTS):
    cache = CACHE / m["md5"]
    toc = load(cache / "toc.json")
    # Protocol bookmarks also include table captions, indexed separately below.
    if season == 2026:
        toc = [t for t in toc if not re.match(r"^(?:表|图|附录图)\s*\d", t[1])]
    elif code == "RMUP":
        toc = [t for t in toc if not t[1].startswith("表 ")]
    section = rule = prior_table = prev = None
    rules = {}
    stack, sections, pages = [], [], []
    book_id = f"{season}-{code}-{m['version']}-{m['md5']}"
    for p in raw["pages"]:
        n = p["pdf_page"]
        start, end = contents or CONTENTS[code]
        blocks = parts(
            p,
            raw["fonts"],
            load(cache / f"{n}.json"),
            start <= n <= end,
            n == len(raw["pages"]),
            code,
            charts=charts,
        )
        assert sorted(i for b in blocks for i in b["runs"]) == list(
            range(len(p["runs"]))
        ), (code, n)
        for j, b in enumerate(blocks):
            typ = b["type"]
            b["id"] = f"p{n}.b{j + 1}"
            if typ == "cover":
                b["text"] = m["name"].removesuffix(".pdf")
            if typ == "heading":
                level, title, page, _ = toc[len(sections)]
                if page != n:
                    raise ValueError((code, n, b["text"], title, page))
                stack = stack[: level - 1]
                section = f"s{len(sections) + 1}"
                sections.append(
                    {
                        "id": section,
                        "parent": stack[-1] if stack else None,
                        "level": level,
                        "title": title,
                        "page": n,
                        "bbox": b["bbox"],
                    }
                )
                stack.append(section)
                b["text"] = title
                rule = None
            if typ in ("contents", "back"):
                section = rule = None
            b["section"] = section
            if typ == "rule":
                b["id"] = rule = b["label"]
                b["text"] = b["text"][len(rule) :].lstrip()
            if rule:
                b["rule"] = rule
            if (
                j == 0
                and prev
                and prev["type"] in ("rule", "penalty", "paragraph", "item")
                and typ == "paragraph"
                and not prev["text"].endswith(tuple("。！？；：）"))
            ):
                b["continues"] = prev["id"]
            if typ == "table":
                if j == 0 and prior_table and prior_table["columns"] == b["columns"]:
                    b["continues"] = prior_table["id"]
                if j and blocks[j - 1]["type"] == "caption":
                    b["label"] = blocks[j - 1]["label"]
                elif "continues" in b and "label" in prior_table:
                    b["label"] = prior_table["label"]
                if season == 2027 and (
                    (code == "RMUC" and 17 <= n <= 20)
                    or (code == "RMUL" and 13 <= n <= 16)
                ):
                    b["label"] = "表2-1"
                if season == 2027 and code == "RMUL" and n == 18:
                    b["label"] = "表3-2"
            if typ == "figure":
                for a in blocks[j + 1 :]:
                    if a["type"] == "caption" and "图" in a["label"]:
                        b["label"] = a["label"]
                    if a["type"] != "legend":
                        break
            if typ == "rule":
                rules[rule] = {
                    "section": section,
                    "page": n,
                    "body": b["text"],
                    "penalty": None,
                    "blocks": [],
                }
            if rule:
                record = rules[rule]
                record["blocks"].append(b["id"])
                if typ == "penalty":
                    record["penalty"] = b["text"]
                if b.get("continues") and prev["type"] in ("rule", "penalty"):
                    field = "body" if prev["type"] == "rule" else "penalty"
                    record[field] += b["text"]
            if (
                code == "RMUP"
                and typ not in ("heading", "caption")
                and (
                    n in range(76, 80)
                    or n >= 82
                    or re.search(r"typedef |message [a-zA-Z]|[{};]", b["text"])
                )
            ):
                b["facsimile"] = True
            b["sha256"] = hashlib.sha256(b["text"].encode()).hexdigest()
        prev = blocks[-1]
        prior_table = blocks[-1] if blocks[-1]["type"] == "table" else None
        pages.append(
            {
                "pdf_page": n,
                "printed_page": p["printed_page"],
                "width": p["width"],
                "height": p["height"],
                "image": f"pages/{m['md5']}/{n}.jpg",
                "blocks": blocks,
            }
        )
    assert len(sections) == len(toc)
    assert [b["label"] for p in pages for b in p["blocks"] if b["type"] == "rule"] == [
        a["label"] for a in raw["starts"]
    ]
    return {
        "schema_version": 1,
        "id": book_id,
        "season": season,
        "code": code,
        "version": m["version"],
        "title": m["title"],
        "source": {k: m[k] for k in ("md5", "file", "page", "url", "date")},
        "sections": sections,
        "pages": pages,
        "rules": rules,
    }


def main():
    validator = Draft202012Validator(load(ROOT / "schemas/book-v1.schema.json"))
    OUT.mkdir(parents=True, exist_ok=True)
    for code in ("RMUCA", "RMULA"):
        book = compile_book(ROOT / "data/bbs/2027" / f"{code}.json")
        validator.validate(book)
        (OUT / f"{code}.json").write_text(
            json.dumps(book, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
    for code, m in sources().items():
        if m["md5"] != BASE[code]:
            raise ValueError("此版解析器只支持已核对的 2027 版本，需复核版面和目录")
        raw = layout(PDFS / m["file"], code)
        book = parse(code, m, raw)
        validator.validate(book)
        path = OUT / "layout"
        path.mkdir(parents=True, exist_ok=True)
        (path / f"{code}.json").write_text(
            json.dumps(
                {"fonts": raw["fonts"], "pages": raw["pages"]}, ensure_ascii=False
            ),
            encoding="utf8",
        )
        print(
            code,
            len(book["pages"]),
            len(book["sections"]),
            Counter(b["type"] for p in book["pages"] for b in p["blocks"]),
        )
        (OUT / f"{code}.json").write_text(
            json.dumps(book, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )


if __name__ == "__main__":
    main()
