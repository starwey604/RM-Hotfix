"""Event-scoped first-stage retrieval and reranking for unit decisions."""

import re

from .agent_tools import Library, compact, pairs, rule_labels
from .layout import allowed_books


class RankedLibrary(Library):
    def __init__(self, books, records, *, hybrid=False):
        super().__init__(books, records)
        self.context = {}
        self.types = {}
        for code, book in books.items():
            sections = {s["id"]: s for s in book["sections"]}
            for page in book["pages"]:
                for b in page["blocks"]:
                    key = code + ":" + b["id"]
                    if key not in self.docs:
                        continue
                    names = []
                    section = b["section"]
                    while section in sections:
                        names.append(sections[section]["title"])
                        section = sections[section]["parent"]
                    parent = self.owners.get(key)
                    context = " / ".join(reversed(names[:2]))
                    if parent and parent != key:
                        context += " " + parent + " " + self.docs[parent]["text"][:72]
                    self.context[key] = context
                    self.types[key] = b["type"]
        self.index = None
        if hybrid:
            from .embeddings import VectorIndex

            self.index = VectorIndex(list(self.passages()))

    def passages(self):
        for key, doc in self.docs.items():
            prefix = self.context[key] + " " + key + " "
            text = doc["text"]
            for start in range(0, len(text), 260):
                yield key, prefix + text[start : start + 320]
                if start + 320 >= len(text):
                    break

    def regroup(self, record, visible, initial):
        docs = super().regroup(record, visible, initial)
        for doc in docs:
            doc["section"] = self.context[doc["key"]]
        return docs

    def shortlist(self, record, event, limit=12, *, trace=None):
        query = record["question"] + "\n" + record["answer"]
        labels = rule_labels(query)
        expanded = normalize(query)
        words = pairs(compact(expanded))
        # Distinct destinations in each list, not raw windows, receive reciprocal ranks.
        lexical = super().shortlist(
            {**record, "question": normalize(record["question"])}, event, limit=48
        )
        sparse = {d["key"]: i for i, d in enumerate(lexical, 1)}
        dense = {}
        hits = {d["key"]: list(d.get("details", {})) for d in lexical}
        tokens = 0
        if self.index is not None:
            scores, tokens = self.index.search(expanded)
            for k in sorted(scores, key=scores.get, reverse=True):
                if k.partition(":")[0] not in allowed_books(event):
                    continue
                dest = self.anchor(k)
                if dest not in dense:
                    if len(dense) >= 48:
                        break
                    dense[dest] = len(dense) + 1
                if (
                    dest != k
                    and k not in hits.setdefault(dest, [])
                    and len(hits[dest]) < 3
                ):
                    hits[dest].append(k)
        if trace is not None:
            trace.update(
                lexical=list(sparse), vector=list(dense), embedding_tokens=tokens
            )
        subject = facets(expanded)
        scores = {}
        for key in dict.fromkeys([*sparse, *dense]):
            rank = reciprocal(sparse, key)
            if dense:
                rank = 0.5 * (rank + reciprocal(dense, key))
            context = (
                self.context[key]
                + " "
                + self.docs[key]["text"]
                + " "
                + " ".join(self.docs[k]["text"] for k in hits.get(key, [])[:3])
            )
            rank += affinity(subject, facets(normalize(context)))
            if key.partition(":")[2] in labels:
                rank += 5
            if self.types[key] in {"figure", "caption"} and not re.search(
                r"图|示意|外观", query
            ):
                rank -= 0.16
            if key in self.tables and re.search(
                "参数|尺寸|重量|功率|电压|容量|数量|表格", query
            ):
                rank += 0.08
            code = key.partition(":")[0]
            if code == event + "A" and re.search(
                "考核|技术评审|展示细则|评分|必做项|选做项", query
            ):
                rank += 0.65
            if code == event + "P" and re.search(
                "报名|参赛手册|正式队员|获奖|证书|参赛资格", query
            ):
                rank += 0.65
            scores[key] = rank
        result = []
        for key in sorted(scores, key=scores.get, reverse=True)[:limit]:
            doc = self.bundle(key, hits.get(key, []), words)
            doc["section"] = self.context[key]
            result.append(doc)
        return result


def reciprocal(ranks, key):
    return 11 / (10 + ranks[key]) if key in ranks else 0


def normalize(text):
    for alias, name in (
        ("无人机", "空中机器人"),
        ("装甲板", "装甲模块"),
        ("步哨", "哨兵"),
        ("发射模块", "发射机构"),
        ("电管", "电源管理模块"),
    ):
        text = text.replace(alias, name)
    return text


# Soft matching across entities and stages. A generic rule stays eligible.
FACETS = (
    (
        "重装",
        "步兵",
        "哨兵",
        "空中机器人",
        "机库",
        "飞镖",
        "雷达",
        "英雄",
        "工程机器人",
    ),
    (
        "装甲模块",
        "灯条",
        "发射机构",
        "定位模块",
        "测速模块",
        "电池",
        "电源管理模块",
        "超级电容",
        "自定义终端",
        "相机图传",
        "场地交互模块",
        "能量机关",
        "前哨站",
        "基地",
        "底盘",
    ),
    ("检录", "准备阶段", "比赛过程中", "赛后", "技术评审"),
)


def facets(text):
    return tuple({term for term in group if term in text} for group in FACETS)


def affinity(query, candidate):
    bonus = 0
    for a, b, weight in zip(query, candidate, (0.18, 0.22, 0.10), strict=True):
        if a and b:
            if a & b:
                bonus += weight * len(a & b) / len(a)
            else:
                bonus -= weight
    if not query[0] and candidate[0] and query[1]:
        bonus -= 0.12
    return bonus
