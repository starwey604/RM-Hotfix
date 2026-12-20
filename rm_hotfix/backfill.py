"""Build a private historical review queue, oldest first.

Example: python -m rm_hotfix.backfill --batch history --through 746 --reuse experiment
Preview first. Add --live to process pending questions. Repeat the same command to
resume. Only reuse trusted, reviewed input batches from the same snapshot.
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from jsonschema import Draft202012Validator

from . import agent, review, triage
from .layout import BASE


def select(snapshot, through, excluded):
    rows = snapshot["records"]
    if (
        snapshot["url"] != review.SOURCE
        or len({r["number"] for r in rows}) != len(rows)
        or len({r["id"] for r in rows}) != len(rows)
    ):
        raise ValueError("快照来源异常或编号重复")
    selected = [r for r in rows if r["number"] <= through and r["id"] not in excluded]
    return sorted(selected, key=lambda r: r["number"])


def fingerprint(snapshot, through, excluded):
    """Bind resumes to analysis inputs, including context from older published Q&A."""
    fields = (
        "number",
        "id",
        "created_at",
        "source",
        "competition",
        "question",
        "answer",
        "question_files",
        "answer_files",
    )
    inputs = {
        "model": agent.MODEL,
        "books": BASE,
        "prompts": [
            agent.SIMPLE_PROMPT,
            triage.WHOLE_PROMPT,
            triage.LINK_PROMPT,
            triage.VOTE_PROMPT,
        ],
        "records": [
            [r["id"] in excluded, *(r[k] for k in fields)]
            for r in select(snapshot, through, set())
        ],
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def load_packet(path, record, blocks, validator):
    packet = review.read(path)
    change = packet["change"]
    if packet["number"] != record["number"] or not change:
        raise ValueError(f"{path} 缺少对应草稿")
    validator.validate(change)
    if change["status"] != "draft" or any(
        u["status"] != "draft" for u in change["units"]
    ):
        raise ValueError(f"{path} 不是草稿")
    review.validate_change(change, change["id"], blocks, {record["id"]: record})
    return packet


def prepare(rows, directory, reuse, blocks):
    """Validate all cache hits before allowing any paid requests."""
    validator = Draft202012Validator(
        review.read(review.ROOT / "schemas/change-v3.schema.json")
    )
    packets, pending = {}, []
    for row in rows:
        n = row["number"]
        files = review.vision.sources(row, review.DATA / "qa/answer_images")
        if (
            (files and not any(f["sha256"] for f in files))
            or not row["question"].strip()
            or not row["answer"].strip()
        ):
            packets[n] = review.review_one(row, None, None, None, None)
            continue
        if files:
            # Visual checkpoints include image hashes, older text-only packets do not.
            pending.append(row)
            continue
        local = directory / "cases" / f"{n}.json"
        source = reuse / "cases" / f"{n}.json" if reuse else local
        if local.exists() or source.exists():
            packets[n] = load_packet(
                local if local.exists() else source, row, blocks, validator
            )
        else:
            pending.append(row)
    return packets, pending


def process(directory, rows, packets, pending, analyze, workers):
    """Persist successes immediately. A failed question is left for explicit resume."""
    failed = {}
    status = directory / "progress.json"

    def record_progress():
        review.save(
            status, {"total": len(rows), "ready": len(packets), "failed": failed}
        )

    def run_one(row):
        packet = analyze(row)
        review.save(directory / "cases" / f"{row['number']}.json", packet)
        return packet

    record_progress()
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futures = {pool.submit(run_one, r): r["number"] for r in pending}
        for future in as_completed(futures):
            n = futures[future]
            if exc := future.exception():
                failed[n] = type(exc).__name__
            else:
                packets[n] = future.result()
            record_progress()
            print(n, failed.get(n, "完成"), f"{len(packets)}/{len(rows)}", flush=True)
    finally:
        pool.shutdown(cancel_futures=True)
    if failed:
        raise RuntimeError(f"未完成 {sorted(failed)}，排查后使用相同参数续跑")
    ordered = [packets[r["number"]] for r in rows]
    result = review.write_queue(directory, ordered)
    counts = Counter(
        u["kind"] for item in ordered if item["change"] for u in item["change"]["units"]
    )
    stats = {
        "questions": len(rows),
        "without_draft": sum(p["change"] is None for p in ordered),
        "priority": result["counts"],
        "units": counts,
        "usage_including_reused": result["usage"],
    }
    review.save(directory / "summary.json", stats)
    return stats


def main():
    import fcntl

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, required=True, help="截止公示编号（含）")
    parser.add_argument("--batch", required=True, help="独立的本地批次名")
    parser.add_argument("--reuse", help="从已核对的同一快照复用历史批次草稿")
    parser.add_argument("--workers", type=int, default=4, help="并发题数")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.through < 1 or args.workers < 1:
        parser.error("截止编号和并发题数须为正整数")
    if args.reuse == args.batch or not all(
        re.fullmatch(r"[A-Za-z0-9_-]+", name)
        for name in [args.batch, args.reuse or "none"]
    ):
        parser.error("批次名须不同，只允许字母、数字、下划线和连字符")
    root = review.ROOT / ".cache/review"
    directory = root / args.batch
    reuse = root / args.reuse if args.reuse else None
    if reuse and not (reuse / "cases").is_dir():
        parser.error("未找到待复用批次")
    snapshot = review.read(review.DATA / "qa/latest.json")
    excluded = {
        review.read(p)["qa"]["id"]
        for p in (review.DATA / "changes/2027").glob("*.json")
    }
    rows = select(snapshot, args.through, excluded)
    if not rows:
        parser.error("没有待回填的历史记录")
    identity = fingerprint(snapshot, args.through, excluded)
    directory.mkdir(exist_ok=True, parents=True)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        source = directory / "source.json"
        if source.exists() and review.read(source)["sha256"] != identity:
            parser.error("批次输入已变化，请使用新批次名")
        if not source.exists() and (directory / "queue.json").exists():
            parser.error("目标目录已有其他队列，请使用新批次名并用 --reuse 指定旧批次")
        books, blocks = review.load_books()
        packets, pending = prepare(rows, directory, reuse, blocks)
        print(
            f"共 {len(rows)} 题，待分析 {len(pending)} 题，最多 {3 * len(pending)} 次付费请求"
        )
        if not args.live:
            return
        review.save(source, {"sha256": identity})
        library = None
        if pending:
            agent.api_key()
            library = agent.RankedLibrary(books, snapshot["records"], hybrid=True)

        def analyze(record):
            return review.review_one(record, library, books, blocks, directory)

        print(process(directory, rows, packets, pending, analyze, args.workers))


if __name__ == "__main__":
    main()
