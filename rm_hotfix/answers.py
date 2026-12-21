"""Reviewed non-rulings and an allowlist of public, externally served Q&A diagrams."""

import hashlib
import json
import re
from pathlib import Path

from .layout import allowed_books


def load(data, name, season):
    path = data / name / f"{season}.json"
    return json.loads(path.read_bytes()) if path.exists() else []


def doubts(data, index, qa_path=None):
    records = load(data, "doubts", index["season"])
    originals = (
        {q["id"]: q for q in json.loads(qa_path.read_bytes())["records"]}
        if qa_path
        else {}
    )
    published = {c["qa"]["number"]: c for c in index["changes"]}
    result = []
    ids = set()
    for item in records:
        if item["id"] in ids:
            raise ValueError("疑惑答复重复")
        ids.add(item["id"])
        if item["reason"] == "partial":
            change = published.get(item["number"])
            if (
                set(item) != {"number", "id", "reason", "excerpt"}
                or not change
                or change["qa"]["id"] != item["id"]
                or not item["excerpt"].strip()
                or item["excerpt"] not in change["qa"]["answer"]
            ):
                raise ValueError(f"部分疑惑答复引文无效 #{item['number']}")
            codes = {u["primary_target"]["book"] for u in change["units"]}
            result.append(
                change["qa"]
                | item
                | {
                    "competition": change["event"],
                    "book": next(
                        (x for x in allowed_books(change["event"])[1:] if x in codes),
                        None,
                    ),
                }
            )
            continue
        if set(item) != {
            "id",
            "number",
            "question",
            "answer",
            "created_at",
            "competition",
            "book",
            "reason",
        }:
            raise ValueError("疑惑答复字段有误")
        n = item["number"]
        if (
            not item["question"].strip()
            or not item["id"]
            or item["competition"] not in {"RMUC", "RMUL"}
            or item["book"] not in {None, *allowed_books(item["competition"])}
            or item["reason"] != ("unclear" if item["answer"].strip() else "empty")
        ):
            raise ValueError(f"疑惑答复分类错误 #{n}")
        result.append(item)
        if qa_path:
            source = originals.get(item["id"])
            prefix = {"RMUC": "超级对抗赛", "RMUL": "高校联盟赛"}[item["competition"]]
            if (
                not source
                or not source["competition"].startswith(prefix)
                or any(
                    source[k] != item[k]
                    for k in ("question", "answer", "number", "created_at")
                )
            ):
                raise ValueError(f"疑惑答复已变动，请重新核实 #{n}")
    if (
        sorted(x["number"] for x in records if x["reason"] != "partial")
        != index["coverage"]["doubtful"]
    ):
        raise ValueError("疑惑答复与收录清单不一致")
    return result


def pending_reviews(data, index, qa_path=None):
    """Only publish curated fields for whole questions awaiting site review."""
    rows = load(data, "pending", index["season"])
    if sorted(r["number"] for r in rows) != index["coverage"]["pending"]:
        raise ValueError("本站待核实条目与收录清单不一致")
    originals = (
        {q["id"]: q for q in json.loads(qa_path.read_bytes())["records"]}
        if qa_path
        else {}
    )
    fields = {
        "number",
        "id",
        "created_at",
        "competition",
        "book",
        "title",
        "topic",
        "need",
        "question",
        "answer",
        "excerpt",
        "qa_sha256",
    }
    events = {"RMUC": "超级对抗赛", "RMUL": "高校联盟赛"}
    ids = set()
    for item in rows:
        n = item["number"]
        if item.get("withheld") is True:
            # Keep only an identity and a digest when the text cannot be made public.
            if set(item) != {
                "id",
                "number",
                "created_at",
                "competition",
                "qa_sha256",
                "withheld",
            }:
                raise ValueError("待核实占位记录含有额外字段")
            if qa_path:
                source = originals[item["id"]]
                digest = hashlib.sha256(
                    (source["question"] + "\n" + source["answer"]).encode()
                ).hexdigest()
                if (
                    digest != item["qa_sha256"]
                    or source["number"] != n
                    or source["created_at"] != item["created_at"]
                    or not source["competition"].startswith(events[item["competition"]])
                ):
                    raise ValueError("待核实占位记录与原文不一致")
            item.pop("withheld")
            item.update(
                book=None,
                title=f"公示 #{n} 待核实",
                topic="原文核对",
                need="请在官方公示中核对原文及适用范围。",
                question="原问暂不展示",
                answer="答复请查阅官方公示",
                excerpt=False,
            )
            if (
                item["id"] in ids
                or item["competition"] not in events
                or not re.fullmatch("[0-9a-f]{64}", item["qa_sha256"])
            ):
                raise ValueError("待核实占位记录无效")
            ids.add(item["id"])
            continue
        if (
            set(item) != fields
            or item["id"] in ids
            or item["competition"] not in events
            or item["book"] not in {None, *allowed_books(item["competition"])}
            or type(item["excerpt"]) is not bool
            or any(
                not isinstance(item[k], str) or not item[k].strip()
                for k in fields - {"number", "book", "excerpt"}
            )
            or not re.fullmatch("[0-9a-f]{64}", item["qa_sha256"])
        ):
            raise ValueError(f"本站待核实字段有误 #{n}")
        ids.add(item["id"])
        source = originals.get(item["id"]) if qa_path else item
        if qa_path and (
            not source
            or not source["competition"].startswith(events[item["competition"]])
            or any(source[k] != item[k] for k in ("number", "answer", "created_at"))
            or item["question"] not in source["question"]
            or item["excerpt"] != (item["question"] != source["question"])
        ):
            raise ValueError(f"本站待核实原文有变化 #{n}")
        if qa_path or not item["excerpt"]:
            digest = hashlib.sha256(
                (source["question"] + "\n" + source["answer"]).encode()
            ).hexdigest()
            if item["qa_sha256"] != digest:
                raise ValueError(f"本站待核实摘要不匹配 #{n}")
    return rows


def diagrams(data, index, questions, qa_path=None):
    """Bind each image to its reviewed role, attachment position and question revision."""
    qa = {c["qa"]["number"]: c["qa"] for c in index["changes"]} | {
        q["number"]: q for q in questions
    }
    refs = {
        str(c["qa"]["number"]) + "." + u["id"]
        for c in index["changes"]
        for u in c.get("units", [])
    }
    originals = (
        {q["id"]: q for q in json.loads(qa_path.read_bytes())["records"]}
        if qa_path
        else {}
    )
    pages = {
        row["id"]: rank // 50 + 1
        for rank, row in enumerate(
            sorted(originals.values(), key=lambda r: r["number"])
        )
    }
    result = {}
    for item in load(data, "diagrams", index["season"]):
        n, side, pos = item["number"], item["side"], item["position"]
        key = f"{n}-{side}-{pos}"
        if set(item) != {
            "number",
            "side",
            "position",
            "caption",
            "units",
            "page",
            "path_sha256",
            "qa_sha256",
        }:
            raise ValueError(f"附图字段有误 {key}")
        if (
            n not in qa
            or side not in {"question", "answer"}
            or type(pos) is not int
            or pos < 1
            or key in result
            or not item["caption"].strip()
            or type(item["page"]) is not int
            or item["page"] < 1
            or not isinstance(item["units"], list)
            or any(f"{n}.{u}" not in refs for u in item["units"])
            or (not item["units"] and n not in index["coverage"]["doubtful"])
        ):
            raise ValueError(f"无效的附图关联 {key}")
        row = qa[n]
        digest = hashlib.sha256(
            (row["question"] + "\n" + row["answer"]).encode()
        ).hexdigest()
        # The image redirect checks the full public record, even for excerpts.
        if row.get("source_sha256", digest) != item["qa_sha256"] or not re.fullmatch(
            "[0-9a-f]{64}", item["path_sha256"]
        ):
            raise ValueError(f"附图所引答疑有变化 {key}")
        if qa_path:
            files = originals[row["id"]][side + "_files"]
            if (
                pages[row["id"]] != item["page"]
                or pos > len(files)
                or hashlib.sha256(files[pos - 1]["path"].encode()).hexdigest()
                != item["path_sha256"]
                or Path(files[pos - 1]["path"]).suffix.lower()
                not in {".png", ".jpg", ".jpeg", ".webp"}
            ):
                raise ValueError(f"附图来源已变动 {key}")
        result[key] = {
            k: item[k]
            for k in (
                "number",
                "position",
                "side",
                "caption",
                "units",
                "page",
                "path_sha256",
                "qa_sha256",
            )
        } | {"id": row["id"]}
    return result


def image_entry(records, number, side, position, caption, units):
    """Print-ready metadata only. The reader fetches expiring URLs at display time."""
    ordered = sorted(records, key=lambda row: row["number"])
    for rank, row in enumerate(ordered):
        if row["number"] != number:
            continue
        files = row[side + "_files"]
        if position < 1 or position > len(files):
            raise ValueError("附图序号超出范围")
        return {
            "number": number,
            "side": side,
            "position": position,
            "units": units,
            "caption": caption,
            "page": rank // 50 + 1,
            "qa_sha256": hashlib.sha256(
                (row["question"] + "\n" + row["answer"]).encode()
            ).hexdigest(),
            "path_sha256": hashlib.sha256(
                files[position - 1]["path"].encode()
            ).hexdigest(),
        }
    raise ValueError("未找到公示编号")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="预览公示附图登记，核对原图后手动加入清单"
    )
    parser.add_argument("number", type=int)
    parser.add_argument("side", choices=["answer", "question"])
    parser.add_argument("position", type=int)
    parser.add_argument("caption")
    parser.add_argument("units", nargs="*")
    args = parser.parse_args()
    records = json.loads(Path("data/qa/latest.json").read_bytes())["records"]
    try:
        print(
            json.dumps(image_entry(records, **vars(args)), ensure_ascii=False, indent=2)
        )
    except ValueError as exc:
        parser.error(str(exc))
