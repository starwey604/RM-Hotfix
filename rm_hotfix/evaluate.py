"""Offline, paired scoring of simple-mode runs. References never enter the model prompt."""

import argparse
from collections import Counter
from pathlib import Path

from .agent_units import fragments
from .layout import SHARED_BOOKS
from .publish import load_books, read, validate_change


def primary(unit):
    target = unit["primary_target"]
    return f"{target['book']}:{target['block']}" if target else None


def match(unit, prediction, *, original=False):
    """The caller pairs equal fragment spans. Secondary targets never earn credit."""
    if prediction is None or prediction["kind"] != unit["kind"]:
        return False
    accepted = unit["accepted_primaries"]
    if not accepted:
        return primary(prediction) is None
    return primary(prediction) in (accepted[:1] if original else accepted)


def by_span(units, length):
    result = {}
    cursor = 1
    for unit in units:
        start, end = unit["start"], unit["end"]
        if start != cursor or not start <= end <= length:
            raise ValueError("片段不连续、重复或越界")
        result[start, end] = unit
        cursor = end + 1
    if cursor != length + 1:
        raise ValueError("未覆盖完整答复")
    return result


def score_case(case, report):
    change = report["change"]
    if (
        case["number"] != report["number"]
        or case["number"] != change["qa"]["number"]
        or case["qa_sha256"] != change["qa_sha256"]
        or report["strategy"] != "simple"
    ):
        raise ValueError("答疑、正文摘要或处理模式不匹配")
    parts = fragments(change["qa"]["answer"])
    length = len(parts)
    gold = by_span(case["units"], length)
    spans = by_span([row["unit"] for row in report["units"]], length)
    predictions = dict(zip(spans, change["units"], strict=True))
    for (start, end), unit in predictions.items():
        if unit["answer"].strip() != "".join(parts[start - 1 : end]).strip():
            raise ValueError("预测片段与答复不一致")
    result = Counter(
        questions=1, reference=len(gold), predicted=len(spans), **report["usage"]
    )
    for original, name in [(True, "original"), (False, "accepted")]:
        hits = sum(
            not report.get("invalid")
            and match(unit, predictions.get(span), original=original)
            for span, unit in gold.items()
        )
        result[name] = hits
        result[name + "_whole"] = int(hits == len(gold) == len(spans))
    return result


def validate_reference(case, change, blocks):
    n = case["number"]
    for unit in case["units"]:
        targets = unit["accepted_primaries"]
        if (
            not isinstance(targets, list)
            or unit["kind"]
            not in {
                "skip",
                "review",
                "under_review",
                "clarification",
                "amendment",
            }
            or bool(targets) == (unit["kind"] in {"skip", "review"})
            or len(targets) != len(set(targets))
            or any(
                tuple(key.split(":", 1)) not in blocks
                or key.partition(":")[0] not in (change["event"], *SHARED_BOOKS)
                for key in targets
            )
            or (len(targets) > 1 and not unit.get("reason"))
        ):
            raise ValueError(f"#{n} 参考主位置无效")


def evaluate(reference, directories):
    books, blocks = load_books()
    if reference["books"] != {k: v["source"]["md5"] for k, v in books.items()}:
        raise ValueError("手册版本与评测集不匹配")
    totals = [Counter() for _ in directories]
    seen = set()
    for case in reference["cases"]:
        n = case["number"]
        if n in seen:
            raise ValueError(f"重复答疑 #{n}")
        seen.add(n)
        previous = None
        for directory, total in zip(directories, totals, strict=True):
            report = read(directory / f"{n}.json")
            change = report["change"]
            validate_change(change, change["id"], blocks)
            validate_reference(case, change, blocks)
            # Compare actual excerpts too when the runner recorded them.
            signature = (report["initial"], report.get("options"))
            if previous is not None and signature != previous:
                raise ValueError(f"#{n} 候选不一致")
            previous = signature
            total.update(score_case(case, report))
    if not seen:
        raise ValueError("评测集为空")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("directories", nargs="+", type=Path)
    args = parser.parse_args()
    results = evaluate(read(args.reference), args.directories)
    for path, z in zip(args.directories, results, strict=True):
        print(path, z["total_tokens"], "Token")
        for key in ("original", "accepted"):
            hits, predicted, gold = z[key], z["predicted"], z["reference"]
            print(
                f"{key}  {hits}/{gold}  P {hits / predicted:.2%}  R {hits / gold:.2%}  "
                f"F1 {2 * hits / (predicted + gold):.2%}  整题 {z[key + '_whole']}/{z['questions']}"
            )
