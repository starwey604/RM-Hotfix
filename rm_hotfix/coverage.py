"""Account for public Q&A numbers without publishing private review material."""

import json
from datetime import datetime

from .updates import CST


def coverage(data, index, qa_path=None):
    path = data / "coverage" / f"{index['season']}.json"
    record = json.loads(path.read_bytes())
    published = {c["qa"]["number"] for c in index["changes"]}
    if len(published) != len(index["changes"]):
        raise ValueError("已收录答疑存在重复公示编号")
    numbers = published.copy()
    groups = {}
    for key in ("pending", "skipped", "partial", "unreviewed", "doubtful", "awaiting"):
        group = record.get(key, [])
        if (
            not isinstance(group, list)
            or not all(type(n) is int and n > 0 for n in group)
            or len(group) != len(set(group))
        ):
            raise ValueError(f"收录清单 {key} 编号无效或重复")
        if key == "partial":
            if not published.issuperset(group):
                raise ValueError("部分收录的答疑必须已有发布记录")
        elif numbers.intersection(group):
            raise ValueError(f"收录清单 {key} 与其他分类重复")
        numbers.update(group)
        groups[key] = sorted(group)
    if len(numbers) != record["total"]:
        raise ValueError("收录清单与公示总数不符，请核对本次变动")
    captured = datetime.fromisoformat(record["fetched_at"])
    if captured.tzinfo is None:
        raise ValueError("收录清单的采集时间缺少时区")
    if qa_path:
        snapshot = json.loads(qa_path.read_bytes())
        source = [r["number"] for r in snapshot["records"]]
        if (
            len(source) != snapshot["total"]
            or len(source) != len(numbers)
            or set(source) != numbers
        ):
            raise ValueError("收录清单与公示快照的编号不符，请核对新增和撤回")
    return {
        "day": captured.astimezone(CST).date().isoformat(),
        "total": len(numbers),
        "last": max(numbers, default=0),
        "published": len(published),
        **groups,
    }
