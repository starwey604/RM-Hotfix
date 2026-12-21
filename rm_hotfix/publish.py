"""Validate reviewed Q&A changes and assemble static frontend data offline."""

import argparse
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

from .answers import diagrams, doubts, pending_reviews
from .conflicts import conflict_links
from .coverage import coverage
from .fetch_qa import SOURCE, atomic_write
from .layout import BASE, allowed_books
from .reader_assets import compile_reader
from .statistics import statistics
from .supplements import compile_notes
from .updates import artifacts
from .versions import build_versions

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read(path):
    return json.loads(path.read_bytes())


def validate_change(change, stem, blocks, snapshot=None):
    qa = change["qa"]
    if stem != change["id"] or stem != "qa-" + qa["id"]:
        raise ValueError("文件名、变更 ID 与答疑 ID 不一致")
    text = qa["question"] + "\n" + qa["answer"]
    if hashlib.sha256(text.encode()).hexdigest() != change["qa_sha256"]:
        raise ValueError("问答正文与摘要不符")
    if change["status"] == "withdrawn":
        return
    if snapshot is not None:
        source = snapshot.get(qa["id"])
        if not source:
            raise ValueError("公示快照中未找到相同问答")
        if "source_sha256" in qa:
            # A reviewed excerpt may omit a link-bearing introduction only.
            full = source["question"]
            original = full + "\n" + source["answer"]
            prefix = full.removesuffix(qa["question"])
            if (
                not full.endswith(qa["question"])
                or not prefix.endswith("\n")
                or not any(url in prefix for url in ("https://", "http://"))
                or hashlib.sha256(original.encode()).hexdigest() != qa["source_sha256"]
            ):
                raise ValueError("提问摘录与公示快照不符")
            source = dict(
                source, question=qa["question"], source_sha256=qa["source_sha256"]
            )
        if any(source[k] != v for k, v in qa.items()):
            raise ValueError("公示快照中未找到相同问答")
        expected = {"RMUC": "超级对抗赛", "RMUL": "高校联盟赛"}[change["event"]]
        if not source["competition"].startswith(expected):
            raise ValueError("公示快照中的赛项与变更不符")
    ids = set()
    for unit in change["units"]:
        if unit["id"] in ids:
            raise ValueError("重复单元编号")
        ids.add(unit["id"])
        start = unit["start"]
        if (
            not qa["answer"].startswith(unit["answer"], start)
            or unit["evidence"] not in unit["answer"]
        ):
            raise ValueError("单元答复或引文与官方原文不符")
        if unit["status"] != "withdrawn":
            primary = unit["primary_target"]
            targets = ([primary] if primary else []) + unit["related_targets"]
            if len({(t["book"], t["block"]) for t in targets}) != len(targets):
                raise ValueError("主要位置与参考位置不能重复")
            validate_targets(targets, change["event"], blocks)


def validate_targets(targets, event, blocks):
    for target in targets:
        code, key = target["book"], target["block"]
        if code not in allowed_books(event):
            raise ValueError("赛项与手册不符")
        if target["base_pdf_md5"] != BASE[code]:
            raise ValueError(f"{code} 手册已换版，请重新定位")
        if blocks.get((code, key)) != target["target_sha256"]:
            raise ValueError(f"{code} {key} 目标缺失或原文已改变")


def load_books(data=DATA):
    books, blocks = {}, {}
    for code, digest in BASE.items():
        book = read(data / "books" / f"{code}.json")
        if book["code"] != code or book["source"]["md5"] != digest:
            raise ValueError(f"{code} 构建产物与预期版本不一致")
        books[code] = book
        for page in book["pages"]:
            for block in page["blocks"]:
                blocks[code, block["id"]] = hashlib.sha256(
                    block["text"].encode()
                ).hexdigest()
    return books, blocks


def compile_data(data=DATA, qa_path=None):
    books, blocks = load_books(data)
    snapshot = None
    if qa_path:
        snapshot = {q["id"]: q for q in read(qa_path)["records"]}
    validator = Draft202012Validator(read(ROOT / "schemas/change.schema.json"))
    changes = []
    directory = data / "changes/2027"
    if not directory.is_dir():
        raise ValueError(f"变更目录不存在 {directory}")
    for path in sorted(directory.glob("*.json")):
        try:
            change = read(path)
            validator.validate(change)
            validate_change(change, path.stem, blocks, snapshot)
        except (ValidationError, ValueError) as e:
            raise ValueError(f"{path.name} 校验失败，{e}") from e
        if change["status"] == "published":
            change["units"] = [u for u in change["units"] if u["status"] == "published"]
            if not change["units"]:
                continue
            changes.append(change)
    changes.sort(key=lambda c: c["qa"]["number"], reverse=True)
    return books, {
        "season": 2027,
        "qa_url": SOURCE,
        "books": {
            code: {"id": book["id"], "path": f"data/{code}.json"}
            for code, book in books.items()
        },
        "changes": changes,
    }


def publish(check=False, qa_path=None):
    books, index = compile_data(qa_path=qa_path)
    index["coverage"] = coverage(DATA, index, qa_path)
    questions = doubts(DATA, index, qa_path)
    index["diagrams"] = diagrams(DATA, index, questions, qa_path)
    index["supplements"] = compile_notes(
        books, index, DATA / "supplements" / str(index["season"])
    )
    pairs = build_versions(check=check)
    updates, feeds = artifacts(DATA, books, index, pairs)
    stats = statistics(DATA, books, updates)
    stats["doubts"] = questions
    stats["pending_reviews"] = pending_reviews(DATA, index, qa_path)
    for scope, view in stats["views"].items():
        selected = [
            q for q in questions if scope in {"all", q["competition"], q["book"]}
        ]
        view["pending_reviews"] = sum(
            scope in {"all", q["competition"], q["book"]}
            for q in stats["pending_reviews"]
        )
        view["doubts"] = len(selected)
        view["mixed"] = sum(q["reason"] == "partial" for q in selected)
    index["conflicts"] = conflict_links(stats["conflicts"], index["supplements"])
    if not check:
        compile_reader(books, index)
        dest = DATA / "assets/data"
        dest.mkdir(parents=True, exist_ok=True)
        for path, xml in feeds.items():
            output = DATA / "assets" / path
            output.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(output, xml)
        for name, doc in {
            **books,
            "index": index,
            "updates": updates,
            "stats": stats,
        }.items():
            encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8"
            )
            atomic_write(dest / f"{name}.json", encoded + b"\n")
    if stats["pending"]:
        print(
            f"尚有 {stats['pending']} 个来源待核对，运行 python -m rm_hotfix.effects 查看"
        )
    print(f"已校验 {len(books)} 本手册，{len(index['changes'])} 条发布记录")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="仅校验，不生成文件")
    parser.add_argument("--qa", type=Path, help="与本地最新公示快照逐条核对")
    args = parser.parse_args()
    try:
        publish(args.check, args.qa)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc)) from exc
