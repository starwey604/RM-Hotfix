"""Prepare static, version-bound reader data from reviewed historical pairs."""

import argparse
from collections import Counter
from pathlib import Path

from .compare import compare, fragments
from .fetch_qa import HOST, VIEWS
from .history import ARCHIVE, manifests, write_json
from .migrate import check_target, digest, drafts, plan, validate_report
from .parse_books import load
from .pdf_assets import ROOT


def editions(manifest):
    catalog = load(manifest)
    season = catalog["season"]
    pairs = {v: {} for v in [catalog["from"], catalog["to"]]}
    for m in catalog["manuals"]:
        code, version = m["code"], m["version"]
        p = ARCHIVE / str(season) / version / f"{code}.json"
        if not p.is_file():
            raise ValueError(f"缺少 {p}，请先运行 python -m rm_hotfix.history")
        book = load(p)
        if (
            code in pairs[version]
            or book["id"] != f"{season}-{code}-{version}-{m['md5']}"
            or book["source"]["md5"] != m["md5"]
            or book["source"]["url"] != m["url"]
        ):
            raise ValueError(f"{p} 与历史清单不匹配")
        pairs[version][code] = book
    old, new = pairs.values()
    if old.keys() != new.keys() or not old:
        raise ValueError("历史手册不配对")
    return old, new


def case_side(books, ref):
    block = ref["block"]
    book = books[ref["book"]]
    for page in book["pages"]:
        for item in page["blocks"]:
            if item["id"] == block:
                path = next(
                    (
                        s["title"]
                        for s in book["sections"]
                        if s["id"] == item["section"]
                    ),
                    "",
                )
                return {
                    "id": block,
                    "label": item.get("label") or item.get("rule") or path,
                    "path": path,
                    "pages": [page["pdf_page"]],
                    "text": check_target(books, ref),
                }
    raise ValueError(f"未找到历史原文 {block}")


def display(row):
    a, b = row["old"], row["new"]
    marks = fragments(a["text"] if a else "", b["text"] if b else "")
    for side, runs in zip((a, b), marks, strict=True):
        if side:
            side["runs"] = runs
            side.pop("text")
            side.pop("blocks", None)
    return row


def metadata(book):
    return {
        "version": book["version"],
        "md5": book["source"]["md5"],
        "date": book["source"]["date"],
        "url": book["source"]["url"],
        "length": len(book["pages"]),
    }


def replay(report, old, new, snapshot):
    """Recreate the reviewed sample from public records without exporting raw questions."""
    records = {q["id"]: q for q in snapshot["records"]}
    changes = {}
    for r in report["units"]:
        q = records[r["qa_id"]]
        code = r["old"][0]["book"]
        event = {"RMUC": "超级对抗赛", "RMUL": "高校联盟赛"}[r["competition"]]
        if (
            not q["competition"].startswith(event)
            or q["question_files"]
            or q["answer_files"]
            or not old[code]["source"]["date"]
            <= q["created_at"][:10]
            <= q["updated_at"][:10]
            < new[code]["source"]["date"]
        ):
            raise ValueError(f"#{r['number']} 超出无附件历史样本范围")
        qa = {k: q[k] for k in ("id", "number", "created_at", "question", "answer")}
        change = changes.setdefault(
            q["id"],
            {
                "schema_version": 3,
                "id": "qa-" + q["id"],
                "qa": qa,
                "qa_sha256": digest(q["question"] + "\n" + q["answer"]),
                "event": r["competition"],
                "status": "published",
                "units": [],
            },
        )
        change["units"].append(
            {
                "id": r["unit"],
                "status": "published",
                "kind": r["kind"],
                "focus": r["focus"],
                "answer": r["answer"],
                "evidence": r["answer"],
                "start": q["answer"].index(r["answer"]),
                "primary_target": r["old"][0],
                "related_targets": r["old"][1:],
            }
        )
    result = plan(old, new, changes.values(), reviewed=report)
    kept = sum(len(c["units"]) for c in drafts(result, changes.values()))
    print(f"核验 {len(changes)} 条答疑，保留 {kept} 个草稿单元")


def build_pair(path, check, snapshot=None):
    catalog = load(path)
    season = catalog["season"]
    old, new = editions(path)
    migration = ROOT / "data/migrations" / str(season) / "review.json"
    report = load(migration)
    counts = validate_report(report, old, new)
    if snapshot is not None:
        replay(report, old, new, snapshot)
    result = []
    for code in old:
        before, after = old[code], new[code]
        pair_id = f"{season}-{code}-{before['source']['md5']}-{after['source']['md5']}"
        rows = compare(before, after)
        for row in rows:
            side = row["old"] or row["new"]
            row["kind"] = side["kind"]
            row["id"] = ("old-" if row["old"] else "new-") + side["id"]
        cases = []
        for unit in report["units"]:
            if unit["old"][0]["book"] != code:
                continue
            item = {
                k: unit[k]
                for k in (
                    "qa_id",
                    "competition",
                    "state",
                    "focus",
                    "answer",
                    "number",
                    "unit",
                    "reason",
                    "quote",
                )
            }
            for field in ("remaining", "coverage", "reviewed_on", "kind"):
                if field in unit:
                    item[field] = unit[field]
            item["id"] = f"qa-{unit['qa_id']}-{unit['unit']}"
            item["old"] = case_side(old, unit["old"][0])
            item["new"] = case_side(new, unit["new"][0]) if unit["new"] else None
            if unit["new"] and unit["new"][0]["book"] != code:
                item["newEdition"] = metadata(new[unit["new"][0]["book"]])
            cases.append(item)
        summary = {
            "id": pair_id,
            "season": season,
            "code": code,
            "old": metadata(before),
            "new": metadata(after),
            "states": dict(Counter(r["state"] for r in rows)),
            "review": dict(Counter(r["state"] for r in cases)),
            "questions": len({r["qa_id"] for r in cases}),
            "sample": len({r["qa_id"] for r in report["units"]}),
            "path": f"versions/{pair_id}.json",
        }
        if not check:
            payload = {
                "id": pair_id,
                "cases": [display(r) for r in cases],
                "rows": [display(r) for r in rows],
            }
            write_json(ROOT / "data/assets" / summary["path"], payload)
        result.append(summary)
    print(
        f"{season} 历史回放，{len(result)} 本手册，{len(report['units'])} 个复核单元",
        counts,
    )
    return result


def build_versions(check=False, qa_path=None):
    pairs = []
    snapshot = load(qa_path) if qa_path else None
    matched = False
    for path in manifests():
        season = load(path)["season"]
        same_season = False
        if snapshot and season in VIEWS:
            app, view, *_ = VIEWS[season]
            same_season = snapshot["url"] == f"{HOST}/appView/{app}/shareView/{view}"
        matched |= same_season
        pairs.extend(build_pair(path, check, snapshot if same_season else None))
    if snapshot and not matched:
        raise ValueError("该公示快照没有对应赛季的历史清单")
    if not check:
        write_json(
            ROOT / "data/assets/versions/index.json",
            {"schema_version": 1, "pairs": pairs},
        )
    return pairs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa", type=Path, help="核对历史公示快照并回放答疑迁移")
    parser.add_argument("--check", action="store_true", help="仅检查，不更新静态文件")
    args = parser.parse_args()
    build_versions(args.check, args.qa)
