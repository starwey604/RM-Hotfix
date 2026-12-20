"""Compare strict spans and per-fragment evidence against fixed offline references."""

import argparse
import csv
from collections import Counter
from pathlib import Path

from .agent_units import fragments
from .evaluate import by_span, match, validate_reference
from .publish import load_books, read, validate_change
from .triage import coverage, direct_reason, needs_vote, prioritize, vote_options


def score(case, report):
    change = report["change"]
    if (
        case["number"] != report["number"]
        or case["number"] != change["qa"]["number"]
        or case["qa_sha256"] != change["qa_sha256"]
    ):
        raise ValueError("答疑或摘要不匹配")
    length = len(fragments(change["qa"]["answer"]))
    gold = by_span(case["units"], length)
    predicted = coverage(report)
    pairs = list(zip(report["units"], change["units"], strict=True))
    counts = Counter(
        questions=1, reference=len(gold), predicted=len(pairs), **report["usage"]
    )
    for (start, end), unit in gold.items():
        if report.get("invalid"):
            continue
        counts["strict"] += any(
            (row["unit"]["start"], row["unit"]["end"]) == (start, end)
            and match(unit, pred)
            for row, pred in pairs
        )
        # One primary and one kind must explain every fragment of this reference.
        allowed = [(unit["kind"], key) for key in unit["accepted_primaries"] or [None]]
        counts["supported"] += any(
            all(predicted[i] == [item] for i in range(start, end + 1))
            for item in allowed
        )
    counts["whole"] = int(counts["supported"] == len(gold))
    counts["strict_whole"] = int(counts["strict"] == len(gold) == len(pairs))
    return counts


def evaluate(reference, first_dir, second_dir, vote_dir=None, *, rows=None):
    books, blocks = load_books()
    if reference["books"] != {k: v["source"]["md5"] for k, v in books.items()}:
        raise ValueError("手册版本与评测集不匹配")
    seen = set()
    totals = {key: Counter() for key in ("simple", "triage", "quick", "focus")}
    for case in reference["cases"]:
        n = case["number"]
        if n in seen:
            raise ValueError("重复编号")
        seen.add(n)
        first = read(first_dir / f"{n}.json")
        validate_change(first["change"], first["change"]["id"], blocks)
        if first["strategy"] != "simple":
            raise ValueError("初判模式不匹配")
        validate_reference(case, first["change"], blocks)
        base = score(case, first)
        totals["simple"].update(base)
        second = None
        if not direct_reason(first):
            second = read(second_dir / f"{n}.json")
            validate_change(second["change"], second["change"]["id"], blocks)
            if second["strategy"] != "links" or second["number"] != n:
                raise ValueError("复判模式或编号不匹配")
        vote = None
        if needs_vote(first, second):
            vote = read((vote_dir or second_dir.parent / "vote") / f"{n}.json")
            validate_change(vote["change"], vote["change"]["id"], blocks)
            if (
                vote["number"] != n
                or vote["strategy"] != "vote"
                or vote["options"] != vote_options(first, second)
            ):
                raise ValueError("争议核对记录不匹配")
        result = prioritize(first, second, vote)
        chosen = score(case, result)
        totals["triage"].update(chosen)
        totals[result["priority"]].update(chosen)
        if rows is not None:
            rows.append(
                {
                    "number": n,
                    "priority": result["priority"],
                    "selected": result["strategy"],
                    "reference": chosen["reference"],
                    "calls": 1 + int(second is not None) + int(vote is not None),
                    **{
                        f"{prefix}_{metric}": count[metric]
                        for prefix, count in (("base", base), ("triage", chosen))
                        for metric in (
                            "predicted",
                            "strict",
                            "supported",
                            "whole",
                            "prompt_tokens",
                            "completion_tokens",
                            "reasoning_tokens",
                            "total_tokens",
                        )
                    },
                }
            )
        print(
            n,
            result["priority"],
            chosen["supported"],
            "/",
            chosen["reference"],
            *result["reasons"],
        )
    if not seen:
        raise ValueError("评测集为空")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    rows = []
    for key, z in evaluate(
        read(args.reference), args.first, args.second, rows=rows
    ).items():
        if z["questions"]:
            print(
                key,
                f"严格 F1 {2 * z['strict'] / (z['predicted'] + z['reference']):.2%}",
                f"原文支持 {z['supported']}/{z['reference']} 整题 {z['whole']}/{z['questions']}",
                z["total_tokens"],
                "tokens",
            )

    if args.csv:
        with args.csv.open("w", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
