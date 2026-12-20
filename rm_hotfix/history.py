"""Build isolated historical editions from pinned LFS originals, never from a live feed."""

import argparse
import json

from jsonschema import Draft202012Validator

from .fetch_manuals import verified
from .fetch_qa import atomic_write
from .layout import layout
from .parse_books import load, parse
from .pdf_assets import ROOT, extract_file

ARCHIVE = ROOT / ".cache/history"


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(
        path,
        (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode(),
    )


def prepare(manifest, render=True):
    catalog = load(manifest)
    season = catalog["season"]
    validator = Draft202012Validator(load(ROOT / "schemas/book-v1.schema.json"))
    for m in catalog["manuals"]:
        pdf = manifest.parent / m["file"]
        if not verified(pdf, m):
            raise ValueError(f"{pdf.name} 历史文件校验失败，请核对 Git LFS")
        code = m["code"]
        extract_file(code, m, pdf, render=render)
        raw = layout(pdf, code, rule_count=m["rule_count"], split_footer=True)
        book = parse(code, m, raw, season=season, contents=m["contents"], charts={})
        validator.validate(book)
        if any(p["printed_page"] != p["pdf_page"] for p in book["pages"][1:]):
            raise ValueError(f"{pdf.name} 历史页码不一致")
        write_json(ARCHIVE / str(season) / m["version"] / f"{code}.json", book)


def manifests():
    return sorted((ROOT / "data/manuals").glob("*/history.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--text-only", action="store_true", help="仅解析存档，不渲染原页或发布"
    )
    args = parser.parse_args()
    for path in manifests():
        prepare(path, render=not args.text_only)


if __name__ == "__main__":
    main()
