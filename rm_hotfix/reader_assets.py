"""Build small, independently cacheable reader bundles from validated release data."""

import hashlib
import json
import math
from io import BytesIO

from PIL import Image

from .fetch_qa import atomic_write
from .pdf_assets import ROOT

ASSETS = ROOT / "data/assets"
OUTPUT = ROOT / "data/books/reader"


def write(name, value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    atomic_write(OUTPUT / f"{name}.json", (encoded + "\n").encode())


def webp(image, path, width, quality):
    if image.width > width:
        image = image.resize(
            (width, round(width * image.height / image.width)), Image.Resampling.LANCZOS
        )
    buf = BytesIO()
    image.save(buf, "WEBP", quality=quality)
    atomic_write(path, buf.getvalue())


def reader_page(page):
    # Keep the public JSON and the original JPEG intact. Bump the directory version
    # when changing encoding parameters so cached previews remain safe to reuse.
    blocks = [
        {k: v for k, v in block.items() if k not in ("runs", "sha256")}
        for block in page["blocks"]
    ]
    result = {**page, "blocks": blocks}
    if not page.get("image"):
        return result
    original = ASSETS / page["image"]
    folder = original.parent / "webp-v1"
    folder.mkdir(exist_ok=True)
    preview = folder / (original.stem + ".webp")
    result["preview"] = preview.relative_to(ASSETS).as_posix()
    cover = blocks[0]["type"] in ("cover", "back")
    if cover:
        large = folder / (original.stem + "-large.webp")
        result["large"] = large.relative_to(ASSETS).as_posix()

    labels = {b["label"] for b in blocks if b["type"] == "caption" and b.get("label")}
    crops = []
    for b in blocks:
        mini = b["type"] != "caption" and b.get("label") in labels
        crop = b.get("facsimile") and b["type"] not in ("cover", "back", "contents")
        if not (mini or crop):
            continue
        geometry = json.dumps([page["width"], page["height"], b["bbox"]])
        key = hashlib.sha256(geometry.encode()).hexdigest()[:16]
        for field, needed, width, quality in (
            ("crop", crop, 1200, 90),
            ("thumb", mini, 180, 75),
        ):
            if not needed:
                continue
            path = folder / f"{original.stem}-{key}-{field}.webp"
            b[field] = path.relative_to(ASSETS).as_posix()
            if not path.exists():
                crops.append((b["bbox"], path, width, quality))

    if crops or not preview.exists() or (cover and not large.exists()):
        with Image.open(original) as image:
            if not preview.exists():
                webp(image, preview, 840, 85)
            if cover and not large.exists():
                webp(image, large, image.width, 86)
            sx, sy = image.width / page["width"], image.height / page["height"]
            for (x, y, r, bottom), path, width, quality in crops:
                box = (
                    int(x * sx),
                    int(y * sy),
                    math.ceil(r * sx),
                    math.ceil(bottom * sy),
                )
                webp(image.crop(box), path, width, quality)
    return result


def first_link(book):
    page, heading = book["pages"][0], None
    if book["code"] in ("RMUC", "RMUL", "RMU", "RMUP"):
        start = next(
            (s for s in book["sections"] if s["title"].startswith("1 ")),
            book["sections"][0],
        )
        page = book["pages"][start["page"] - 1]
        heading = next(
            (
                b["id"]
                for b in page["blocks"]
                if b["type"] == "heading" and b["section"] == start["id"]
            ),
            None,
        )
    return {"page": page["printed_page"], "post": page.get("post_id"), "block": heading}


def compile_reader(books, index):
    OUTPUT.mkdir(exist_ok=True)
    catalog = {
        key: index[key]
        for key in ("season", "qa_url", "coverage", "conflicts", "diagrams")
    }
    catalog["books"] = {}
    blocks = {}
    for code, book in books.items():
        catalog["books"][code] = {
            "code": code,
            "id": book["id"],
            "source": book["source"],
            "version": book["version"],
            "length": len(book["pages"]),
            "start": first_link(book),
        }
        for p in book["pages"]:
            for b in p["blocks"]:
                blocks[code, b["id"]] = (p, b)
        write(code, {**book, "pages": [reader_page(p) for p in book["pages"]]})

    # Carry just the destination and label for cross-book references.
    def reference(target):
        code = target["book"]
        page, block = blocks[code, target["block"]]
        return {
            "book": code,
            "block": block["id"],
            "page": page["printed_page"],
            "post": page.get("post_id"),
            "rule": block["id"] in books[code]["rules"],
            "text": block["text"],
            "label": block.get("label"),
        }

    notes = {
        code: {"id": book["id"], "annotations": [], "questions": {}}
        for code, book in books.items()
    }
    conflict_numbers = {
        int(ref.split(".")[0]) for c in index["conflicts"] for ref in c["refs"]
    }
    catalog["questions"] = {}
    for change in index["changes"]:
        qa = change["qa"]
        if qa["number"] in conflict_numbers:
            catalog["questions"][qa["number"]] = qa
        for order, unit in enumerate(change["units"]):
            target = unit["primary_target"]
            bundle = notes[target["book"]]
            bundle["questions"][qa["number"]] = qa
            bundle["annotations"].append(
                {
                    "qa": qa["number"],
                    "event": change["event"],
                    "order": order,
                    "unit": {
                        k: unit[k]
                        for k in ("id", "focus", "kind", "answer")
                        if k in unit
                    },
                    "book": target["book"],
                    "block": target["block"],
                    "related": [reference(t) for t in unit["related_targets"]],
                }
            )
    for code, bundle in notes.items():
        prefix = code + "-"
        bundle["supplements"] = {
            k[len(prefix) :]: v
            for k, v in index["supplements"].items()
            if k.startswith(prefix)
        }
        write("notes-" + code, bundle)
    write("index", catalog)
