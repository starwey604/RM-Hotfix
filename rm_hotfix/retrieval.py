"""Local manual retrieval: keyword ranking, optional vector fusion and citation checks."""

import itertools
import math
import re
from collections import Counter

from .layout import allowed_books

SOURCE_LABELS = {
    "RMU": "制作规范",
    "RMUP": "通信协议",
    "RMUCP": "参赛手册",
    "RMULP": "参赛手册",
    "RMUCA": "技术评审",
    "RMULA": "技术评审",
}


def compact(s):
    return re.sub(r"\W", "", s.lower())


def pairs(s):
    return set(itertools.pairwise(s))


def rule_labels(text):
    return set(re.findall(r"(?<![A-Z0-9])[RS]\d+(?![A-Z0-9])", text.upper()))


class Library:
    def __init__(self, books, records):
        self.records = {r["number"]: r for r in records}
        self.docs = {}
        self.terms = {}
        self.tables = set()
        self.parents = {}
        self.owners = {}
        self.members = {}
        self.sections = {}
        df = Counter()
        for code, book in books.items():
            sections = {s["id"]: s for s in book["sections"]}
            for page in book["pages"]:
                for b in page["blocks"]:
                    if (
                        b["type"] in {"contents", "cover", "back", "heading"}
                        or not b["text"].strip()
                    ):
                        continue
                    key = code + ":" + b["id"]
                    if b["type"] == "table":
                        self.tables.add(key)
                    if b.get("rule"):
                        owner = code + ":" + b["rule"]
                        self.owners[key] = owner
                        self.members.setdefault(owner, []).append(key)
                        if b["type"] in {
                            "item",
                            "paragraph",
                            "note",
                            "penalty",
                            "example",
                        }:
                            self.parents[key] = owner
                    title = sections.get(b["section"], {}).get("title", "")
                    text = b["text"]
                    if b["type"] == "rule":
                        rule = book["rules"][b["id"]]
                        text = rule["body"] + (rule["penalty"] or "")
                    self.docs[key] = {
                        "key": key,
                        "section": title,
                        "page": page["printed_page"],
                        "text": text,
                    }
                    self.sections.setdefault((code, title), []).append(key)
                    words = pairs(compact(title)) | pairs(compact(text))
                    self.terms[key] = (words, compact(text), compact(title))
                    df.update(words)
        self.weights = {
            k: math.log((1 + len(self.docs)) / (1 + freq)) for k, freq in df.items()
        }

    def anchor(self, key):
        """Preserve tables and illustrations as distinct reading destinations."""
        return self.parents.get(key, key)

    def excerpt(self, key, words, limit):
        text = self.docs[key]["text"]
        if len(text) <= limit:
            return text
        lines = text.splitlines()
        if len(lines) > 2:
            scores = [
                sum(
                    self.weights.get(w, 0) for w in sorted(pairs(compact(line)) & words)
                )
                for line in lines
            ]
            best = sorted(range(1, len(lines)), key=lambda i: -scores[i])[:3]
            text = "\n".join([lines[0], *(lines[i] for i in sorted(best))])
        if len(text) <= limit:
            return text
        windows = [text[i : i + limit] for i in range(0, len(text), limit // 2)]
        return (
            max(
                windows,
                key=lambda s: sum(
                    self.weights.get(w, 0) for w in sorted(pairs(compact(s)) & words)
                ),
            )
            + "…"
        )

    def shortlist(self, record, event, limit=12):
        """Rank full text, then spend the excerpt budget on distinct destinations."""
        query = record["question"] + "\n" + record["answer"]
        labels = rule_labels(query)
        pages = {int(p) for p in re.findall(r"(\d{1,3})\s*页", query)}
        words = pairs(compact(query))
        answer = pairs(compact(record["answer"]))
        groups = {}
        for key, (terms, body, title) in self.terms.items():
            code, block = key.split(":")
            if code not in allowed_books(event):
                continue
            matched = sorted(terms & words)
            if not matched and block not in labels:
                continue
            doc = self.docs[key]
            weight = sum(
                self.weights[w] * (1.55 if w in answer else 1) for w in matched
            )
            weight /= 1 + min(len(body), 300 if key in self.tables else 900) / 420
            title_words = pairs(title)
            score = weight + 0.18 * sum(
                self.weights[w] for w in matched if w in title_words
            )
            if record["source"].startswith(SOURCE_LABELS.get(code, "规则手册")):
                score *= 1.10
            if doc["page"] in pages:
                score += 18
            if block in labels:
                score += 10000
            groups.setdefault(self.anchor(key), []).append((score, key))
        # Downweight repeated sections so one term does not fill the shortlist.
        seen = Counter()

        def priority(k):
            section = (k.split(":")[0], self.docs[k]["section"])
            seen[section] += 1
            return max(groups[k])[0] / (1 + 0.18 * (seen[section] - 1))

        ranked = sorted(groups, key=lambda k: -max(groups[k])[0])
        ranked.sort(key=priority, reverse=True)
        return [
            self.bundle(key, [k for _, k in sorted(groups[key], reverse=True)], words)
            for key in ranked[:limit]
        ]

    def bundle(self, key, hits, words):
        doc = dict(self.docs[key], text=self.excerpt(key, words, 360))
        details = [k for k in hits if k != key][:3]
        if details:
            doc["details"] = {k: self.excerpt(k, words, 160) for k in details}
        if key in self.owners and self.owners[key] != key:
            doc["rule"] = self.owners[key]
        return doc

    def conflicts(self, record, event, targets):
        """Only official answer citations can block a proposed annotation."""
        answer = record["answer"]
        # R1–R9 are also used in participant manuals. Resolve citations in context.
        selected = {self.owners.get(key, key) for key in targets}
        participant = event + "P"
        cited = {
            (
                "RMU"
                if label.startswith("S")
                else participant
                if "参赛手册" in answer
                or (participant + ":" + label in selected and "比赛规则" not in answer)
                else event
            )
            + ":"
            + label
            for label in rule_labels(answer)
        }
        issues = []
        for key in sorted(cited):
            if key not in self.docs:
                issues.append(f"答复引用 {key}，当前手册不存在该编号")
            elif key not in selected:
                issues.append(f"答复引用 {key}，所选位置未覆盖该条")
        # Catch a wrong citation even if the model simply copied it.
        if len(cited) == 1 and cited <= self.docs.keys():
            key = next(iter(cited))
            group = "".join(self.docs[k]["text"] for k in self.members[key])
            phrases = {
                s[i : i + 7]
                for s in re.findall(r"[\u4e00-\u9fff]{7,}", answer)
                for i in range(len(s) - 6)
            }
            for phrase in sorted(phrases):
                if phrase in group:
                    continue
                others = {
                    k
                    for k in self.members
                    if k.startswith(key.split(":")[0] + ":")
                    and phrase in self.docs[k]["text"]
                }
                if len(others) == 1:
                    issues.append(
                        f"答复引用 {key}，但“{phrase}”见 {next(iter(others))}，需核实"
                    )
                    break
        return issues

    def search(self, allowed, query, book=None, page=None):
        tokens = [compact(t) for t in query.split() if compact(t)]
        words = pairs(compact(query))
        labels = set(re.findall(r"(?<![A-Z0-9])[RS]\d+(?![A-Z0-9])", query.upper()))
        results = []
        for key, doc in self.docs.items():
            code, block = key.split(":")
            if (
                code not in allowed
                or (book and code != book)
                or (page and doc["page"] != page)
            ):
                continue
            terms, body, title = self.terms[key]
            score = sum(self.weights[g] for g in sorted(terms & words))
            score += sum(10 for t in tokens if t in title or t in body)
            if score or block in labels or page:
                results.append(((block in labels, score), doc))
        hits = []
        for _, doc in sorted(results, key=lambda item: item[0], reverse=True)[:6]:
            text = doc["text"]
            if len(text) > 310:
                pivot = max((text.lower().find(t) for t in tokens), default=-1)
                start = min(len(text) - 310, max(0, pivot - 90))
                text = ("…" if start else "") + text[start : start + 310] + "…"
            hits.append(dict(doc, text=text))
        return hits

    def section(self, allowed, key):
        doc = self.docs.get(key)
        code = key.partition(":")[0]
        if not doc or code not in allowed:
            return []
        keys = self.sections[code, doc["section"]]
        pos = keys.index(key)
        return [
            self.docs[k]
            if k == key
            else dict(self.docs[k], text=self.docs[k]["text"][:400])
            for k in keys[max(0, pos - 2) : pos + 3]
        ]

    def history(self, before, numbers):
        results = []
        for n in numbers:
            r = self.records.get(n)
            if n >= before or not r:
                results.append({"number": n, "error": "未找到此前答疑"})
                continue
            results.append(
                {
                    "number": n,
                    "competition": r["competition"],
                    "question": r["question"],
                    "answer": r["answer"],
                    "has_attachments": bool(r["answer_files"] or r["question_files"]),
                }
            )
        return results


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
