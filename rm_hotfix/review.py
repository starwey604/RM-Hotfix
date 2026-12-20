"""Build a resumable, local review queue from public Q&A numbers."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from . import agent, triage, vision
from .fetch_qa import SOURCE, atomic_write
from .publish import DATA, ROOT, load_books, read, validate_change
from .review_report import render_report


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())


def checkpoint(path, identity, call):
    digest = hashlib.sha256(
        json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()
    if path.exists():
        log = read(path)
        if log.get("input_sha256") != digest:
            raise ValueError(f"{path} 输入已变化，请使用新的批次名")
        return log
    report = call()
    report["input_sha256"] = digest
    save(path, report)
    return report


def packet(first, second, vote=None):
    """Keep the proposed v3 change separate from comparison evidence."""
    if "visual" in first:
        # All image proposals go directly to human review. A text-only vote cannot see the evidence.
        result = dict(first, priority="focus", signals=[], reasons=[])
    else:
        result = triage.prioritize(first, second, vote)
    alternatives = {}
    keys = triage.quoted_keys(first)
    options = {}
    for report in (first, second, vote):
        if report is None:
            continue
        options.update({d["key"]: d for d in report["options"]})
        rows = []
        for entry in report["units"]:
            spec, decision = entry["unit"], entry["decision"]
            keys.update(decision["targets"])
            rows.append(
                {
                    "start": spec["start"],
                    "end": spec["end"],
                    "kind": decision["kind"],
                    "targets": decision["targets"],
                }
            )
        alternatives[report["strategy"]] = rows
    if result["priority"] == "focus":
        keys.update(first["initial"][:3])
    return {
        **{
            k: result[k]
            for k in ("number", "priority", "signals", "reasons", "usage", "change")
        },
        "selected": result["strategy"],
        "judgments": alternatives,
        "history": second["history"] if second else [],
        "excerpts": [options[k] for k in sorted(keys)],
    }


def review_one(record, library, books, blocks, directory, *, image_dir=None):
    n = record["number"]
    image_dir = image_dir or DATA / "qa/answer_images"
    files = vision.sources(record, image_dir)
    missing = not record["question"].strip() or not record["answer"].strip()
    if missing or (files and not any(f["sha256"] for f in files)):
        return {
            "number": n,
            "priority": "focus",
            "signals": [],
            "reasons": [("缺少正文" if missing else "无可用静态图片") + "，未请求模型"],
            "usage": {},
            "change": None,
            "qa": agent.change_header(record, 3)["qa"],
        }
    options = library.shortlist(record, agent.event_for(record), limit=18)
    identity = {
        "qa": agent.change_header(record, 3),
        "source": record["source"],
        "model": agent.MODEL,
        "thinking": "high",
        "options": options,
        "books": {k: b["source"]["md5"] for k, b in books.items()},
        "prompt": agent.SIMPLE_PROMPT,
    }
    if files:
        history = triage.history_for(record, library)
        identity.update(files=files, history=history, vision=vision.PROMPT)
        first = checkpoint(
            directory / "first" / f"{n}.json",
            identity,
            lambda: agent.simple_qa(
                record,
                options,
                library,
                books,
                blocks,
                {"options": options},
                images=vision.parts(files, image_dir),
                history=history,
            ),
        )
        crop = checkpoint(
            directory / "crops" / f"{n}.json",
            {
                "input": first["input_sha256"],
                "regions": first.get("regions"),
                "prompt": vision.CROP_PROMPT,
            },
            lambda: vision.verify(files, image_dir, first.get("regions")),
        )
        first.setdefault("visual", "")
        change = first["change"]
        validate_change(change, change["id"], blocks, {record["id"]: record})
        if change["status"] != "draft" or any(
            u["status"] != "draft" for u in change["units"]
        ):
            raise ValueError("图文复核只接收草稿")
        item = packet(first, None)
        item.update(
            priority="focus",
            history=history,
            visual=first.get("visual", ""),
            files=files,
            crop=crop,
        )
        item["usage"] = Counter(first["usage"]) + Counter(crop.get("usage", {}))
        item["reasons"].append("图示个案，核对来源、标注、适用范围及局部识别结果")
        if any(not f["sha256"] for f in files):
            item["reasons"].append("部分附件缺失或为视频，不能按静态图判定")
        return item
    first = checkpoint(
        directory / "first" / f"{n}.json",
        identity,
        lambda: agent.simple_qa(
            record, options, library, books, blocks, {"options": options}
        ),
    )
    second = None
    if not triage.direct_reason(first):
        whole = len(first["units"]) == 1
        identity.update(
            prompt=triage.WHOLE_PROMPT if whole else triage.LINK_PROMPT,
            history=triage.history_for(record, library),
            options=triage.context_options(record, library, options),
        )
        second = checkpoint(
            directory / "second" / f"{n}.json",
            identity,
            lambda: triage.links(record, options, library, books, blocks, whole=whole),
        )
    vote = None
    if triage.needs_vote(first, second):
        identity.update(
            prompt=triage.VOTE_PROMPT, options=triage.vote_options(first, second)
        )
        vote = checkpoint(
            directory / "vote" / f"{n}.json",
            identity,
            lambda: triage.vote(record, first, second, library, books, blocks),
        )
    for row in (first, second, vote):
        if row:
            change = row["change"]
            validate_change(change, change["id"], blocks, {record["id"]: record})
            if change["status"] != "draft" or any(
                u["status"] != "draft" for u in change["units"]
            ):
                raise ValueError("复核队列只接收草稿")
    return packet(first, second, vote)


def write_queue(directory, packets):
    entries = []
    tokens = Counter()
    for item in packets:
        name = f"cases/{item['number']}.json"
        save(directory / name, item)
        tokens.update(item["usage"])
        entries.append(
            {k: item[k] for k in ("number", "priority", "reasons", "signals")}
            | {"file": name}
        )
    entries.sort(
        key=lambda row: (
            row["priority"] != "focus",
            -len(row["reasons"]),
            row["number"],
        )
    )
    summary = {
        "counts": dict(Counter(row["priority"] for row in entries)),
        "usage": tokens,
        "items": entries,
    }
    atomic_write(directory / "review.md", render_report(summary, packets).encode())
    save(directory / "queue.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", type=int, nargs="*")
    parser.add_argument("--sample", type=Path, help="只从评测集读取编号")
    parser.add_argument(
        "--batch", required=True, help="本地批次名，使用相同名称继续中断的任务"
    )
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[A-Za-z0-9_-]+", args.batch):
        parser.error("批次名仅允许字母、数字、下划线、连字符")
    if bool(args.numbers) == bool(args.sample):
        parser.error("指定一组答疑编号或 --sample")
    numbers = args.numbers or [c["number"] for c in read(args.sample)["cases"]]
    snapshot = read(DATA / "qa/latest.json")
    records = {r["number"]: r for r in snapshot["records"]}
    if (
        snapshot["url"] != SOURCE
        or len(records) != len(snapshot["records"])
        or not numbers
        or len(numbers) != len(set(numbers))
        or not set(numbers) <= records.keys()
    ):
        parser.error("来源或答疑编号不匹配")
    directory = ROOT / ".cache" / "review" / args.batch
    if not args.live:
        print(
            f"预览 {len(numbers)} 题，最多 {len(numbers) * 3} 次请求。加 --live 执行，结果目录 {directory}"
        )
        return
    books, blocks = load_books()
    library = agent.RankedLibrary(books, snapshot["records"], hybrid=True)
    packets = []
    for n in numbers:
        item = review_one(records[n], library, books, blocks, directory)
        packets.append(item)
        print(n, item["priority"], *item["reasons"], flush=True)
    summary = write_queue(directory, packets)
    print(directory / "queue.json", summary["counts"], summary["usage"]["total_tokens"])
    print("人工复核单", directory / "review.md")


if __name__ == "__main__":
    main()
