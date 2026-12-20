"""Plan and review Q&A migrations without mutating the active publication."""

import argparse
import hashlib
from collections import Counter
from datetime import date
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

from .compare import anchors, compare, mapping
from .history import write_json
from .layout import allowed_books
from .parse_books import load
from .pdf_assets import ROOT

STATES = ("incorporated", "partial", "supplemental", "superseded", "unresolved")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def target(book, key):
    block = anchors(book)[key]
    return {
        "book": book["code"],
        "base_pdf_md5": book["source"]["md5"],
        "block": key,
        "target_sha256": digest(block["text"]),
    }


def check_target(books, ref):
    book = books[ref["book"]]
    if ref != target(book, ref["block"]):
        raise ValueError(f"{ref['book']} {ref['block']} 的版本或正文与定位不符")
    return anchors(book)[ref["block"]]["text"]


def validate_case(row, old, new):
    """An approved row is bound to one precise answer revision and both editions."""
    state = row["state"]
    if "reviewed_on" in row:
        date.fromisoformat(row["reviewed_on"])
    if (
        state != "unresolved"
        and not row.get("reviewed_on")
        and any(old[c]["source"]["md5"] != new[c]["source"]["md5"] for c in old)
    ):
        raise ValueError("换版结论缺少复核日期")
    if not row["new"] and row["quote"]:
        raise ValueError("新版引文缺少位置")
    if state not in STATES or not row["reason"].strip() or not row["answer"].strip():
        raise ValueError("缺少迁移状态、依据或答复")
    if row["answer_sha256"] != digest(row["answer"]):
        raise ValueError("答复与复核摘要不符")
    for ref in row["old"]:
        check_target(old, ref)
    if not row["old"] or (not row["new"] and state != "unresolved"):
        raise ValueError("缺少原文位置")
    for refs in (row["old"], row["new"]):
        if len({(t["book"], t["block"]) for t in refs}) != len(refs):
            raise ValueError("重复迁移位置")
        if any(t["book"] not in allowed_books(row["competition"]) for t in refs):
            raise ValueError("迁移位置跨赛项")
    for ref in row["new"]:
        check_target(new, ref)
    if row["new"] and (
        not row["quote"].strip() or row["quote"] not in check_target(new, row["new"][0])
    ):
        raise ValueError("新版引文与原文不符")
    if (state in ("partial", "incorporated")) != ("coverage" in row):
        raise ValueError("仅已覆盖与部分覆盖须标明覆盖来源")
    if (
        state in ("partial", "supplemental")
        and len(row["new"]) < len(row["old"])
        and not row.get("removed_basis", "").strip()
    ):
        raise ValueError("减少关联位置需要说明理由")
    if state == "partial":
        remaining = row.get("remaining", "")
        if (
            not remaining.strip()
            or row["answer"].count(remaining) != 1
            or remaining == row["answer"]
        ):
            raise ValueError("部分覆盖须提供可唯一定位的剩余原答复片段")
    elif row.get("remaining"):
        raise ValueError("仅部分覆盖可指定未覆盖片段")


def validate_report(report, old, new):
    schema = load(ROOT / "schemas/migration-v1.schema.json")
    try:
        Draft202012Validator(schema).validate(report)
    except ValidationError as exc:
        raise ValueError(f"迁移记录格式错误 {exc.json_path} {exc.message}") from exc
    if old.keys() != new.keys():
        raise ValueError("新旧手册范围不符")
    seen = set()
    revisions = {}
    for books, side in [(old, "from"), (new, "to")]:
        if report[side] != {c: b["source"]["md5"] for c, b in books.items()} or any(
            book["season"] != report["season"] or code != book["code"]
            for code, book in books.items()
        ):
            raise ValueError("复核版本与手册不符")
    for row in report["units"]:
        key = (row["qa_id"], row["unit"])
        if key in seen:
            raise ValueError("重复答疑单元")
        identity = (row["number"], row["competition"], row["qa_sha256"])
        if revisions.setdefault(row["qa_id"], identity) != identity:
            raise ValueError("同一答疑的多个单元版本不一致")
        seen.add(key)
        validate_case(row, old, new)
    return dict(Counter(row["state"] for row in report["units"]))


def plan(old, new, changes, reviewed=None, *, comparisons=None):
    if not old or old.keys() != new.keys():
        raise ValueError("请提供换版前后完整的同一组手册")
    positions = {}
    for code, book in old.items():
        rows = compare(book, new[code])
        if comparisons is not None:
            comparisons[code] = rows
        positions[code] = mapping(book, new[code], rows)
    season = next(iter(old.values()))["season"]
    report = {
        "schema_version": 1,
        "season": season,
        "from": {c: b["source"]["md5"] for c, b in old.items()},
        "to": {c: b["source"]["md5"] for c, b in new.items()},
        "units": [],
    }
    approved = {}
    if reviewed is not None:
        validate_report(reviewed, old, new)
        approved = {(r["qa_id"], r["unit"]): r for r in reviewed["units"]}
    validator = Draft202012Validator(load(ROOT / "schemas/change-v3.schema.json"))
    for change in changes:
        if change["status"] != "published":
            continue
        validator.validate(change)
        qa = change["qa"]
        if change["id"] != "qa-" + qa["id"]:
            raise ValueError("答疑 ID 与原始记录不符")
        if change["qa_sha256"] != digest(qa["question"] + "\n" + qa["answer"]):
            raise ValueError("旧答疑原文已变化")
        for u in change["units"]:
            if u["status"] != "published":
                continue
            if (
                not qa["answer"].startswith(u["answer"], u["start"])
                or u["evidence"] not in u["answer"]
            ):
                raise ValueError("单元未引用原答复")
            refs = [u["primary_target"], *u["related_targets"]]
            identity = {
                "qa_id": qa["id"],
                "number": qa["number"],
                "unit": u["id"],
                "competition": change["event"],
                "kind": u["kind"],
                "focus": u["focus"],
                "answer": u["answer"],
                "answer_sha256": digest(u["answer"]),
                "qa_sha256": change["qa_sha256"],
                "old": refs,
            }
            for ref in refs:
                check_target(old, ref)
            key = (qa["id"], u["id"])
            if key in approved:
                row = approved.pop(key)
                if any(row[k] != v for k, v in identity.items()):
                    raise ValueError(f"{key} 复核记录已过期")
            else:
                proposed = []
                unchanged = True
                for ref in refs:
                    code = ref["book"]
                    candidate = positions[code].get(ref["block"])
                    if old[code]["source"]["md5"] == new[code]["source"]["md5"]:
                        proposed.append(ref)
                    elif candidate:
                        proposed.append(target(new[code], candidate["block"]))
                        unchanged &= candidate["unchanged"]
                    else:
                        unchanged = False
                        proposed = []
                        break
                if len({(r["book"], r["block"]) for r in proposed}) != len(proposed):
                    proposed = []
                    unchanged = False
                # A v3 primary/related list alone cannot prove all global dependencies.
                same_set = report["from"] == report["to"]
                state = "supplemental" if same_set else "unresolved"
                reason = (
                    "版本未变化，保留原注释"
                    if same_set
                    else "正文和已知关联未变，需确认定义、适用范围与例外"
                    if unchanged
                    else "位置或内容有变，需对照两版原文"
                    if proposed
                    else "未唯一定位全部主次位置"
                )
                row = {
                    **identity,
                    "new": proposed,
                    "state": state,
                    "reason": reason,
                    "quote": check_target(new, proposed[0]) if proposed else "",
                }
                if not row["quote"].strip():
                    row.update(
                        new=[], quote="", state="unresolved", reason="缺少可核对的文字"
                    )
            report["units"].append(row)
    if approved:
        raise ValueError("复核文件含不属于当前批次的单元")
    validate_report(report, old, new)
    return report


def drafts(report, changes):
    """Export only still-applicable units, never promote them to published."""
    lookup = {(r["qa_id"], r["unit"]): r for r in report["units"]}
    for change in changes:
        if change["status"] != "published":
            continue
        units = []
        for u in change["units"]:
            if u["status"] != "published":
                continue
            row = lookup[change["qa"]["id"], u["id"]]
            if row["state"] not in ("supplemental", "partial"):
                continue
            body = row.get("remaining", u["answer"])
            units.append(
                {
                    **u,
                    "status": "draft",
                    "answer": body,
                    "start": u["start"] + u["answer"].index(body),
                    "evidence": body,
                    "primary_target": row["new"][0],
                    "related_targets": row["new"][1:],
                }
            )
        if units:
            yield {**change, "status": "draft", "units": units}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("old", "new", "changes", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--reviewed", type=Path)
    args = parser.parse_args()

    def books(path):
        return {p.stem: load(p) for p in sorted(path.glob("RM*.json"))}

    changes = []
    for p in sorted(args.changes.glob("*.json")):
        change = load(p)
        if p.stem != change["id"]:
            raise ValueError(f"{p} 文件名与答疑 ID 不符")
        changes.append(change)
    if not changes:
        raise ValueError("没有答疑输入")
    old, new = books(args.old), books(args.new)
    comparisons = {}
    report = plan(
        old,
        new,
        changes,
        load(args.reviewed) if args.reviewed else None,
        comparisons=comparisons,
    )
    args.output.mkdir(parents=True, exist_ok=False)
    write_json(args.output / "migration.json", report)
    for code, rows in comparisons.items():
        write_json(
            args.output / "diff" / f"{code}.json",
            {"from": report["from"][code], "to": report["to"][code], "rows": rows},
        )
    for change in drafts(report, changes):
        write_json(args.output / "drafts" / (change["id"] + ".json"), change)
    print(validate_report(report, old, new))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, ValidationError) as exc:
        raise SystemExit(str(exc)) from exc
