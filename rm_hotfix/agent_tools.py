"""Read-only reference tools. Each case gets its own set of visible manual keys."""

import itertools
import json
import math
import re
from collections import Counter

from jsonschema import Draft202012Validator

from .layout import BASE, allowed_books

SCOPE_PROMPT = "报名、资格与奖项查本赛项参赛手册 RMUCP 或 RMULP，技术评审、完整形态考核与评分查本赛项 BBS 细则 RMUCA 或 RMULA，按兵种定位具体表格。同名条号要区分手册。不得跨赛项推断。无实质答复的流程咨询、售后、资料预计发布时间用 skip，引用失配且结论不独立用 review。"
SOURCE_LABELS = {
    "RMU": "制作规范",
    "RMUP": "通信协议",
    "RMUCP": "参赛手册",
    "RMULP": "参赛手册",
    "RMUCA": "技术评审",
    "RMULA": "技术评审",
}


def tool(name, description, properties, *required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(required),
                "additionalProperties": False,
            },
        },
    }


TOOLS = [
    tool(
        "search_rules",
        "检索手册原文。用条号或少量关键短语，空格分隔。可指定手册或印刷页码。RMUP 是共用通信协议，RMU 是共用制作规范，RMUC 和 RMUL 是各自比赛规则。RMUCP、RMULP 为参赛手册，RMUCA、RMULA 为技术评审细则。",
        {
            "query": {"type": "string", "minLength": 1, "maxLength": 120},
            "book": {"enum": list(BASE)},
            "page": {"type": "integer", "minimum": 1, "maximum": 500},
        },
        "query",
    ),
    tool(
        "read_section",
        "按完整 key 阅读所在章节的连续原文。返回该块及附近上下文，含表格，可用新 key 继续阅读。例 RMU:S1。",
        {"key": {"type": "string", "maxLength": 50}},
        "key",
    ),
    tool(
        "get_qa",
        "按答疑展示编号查本条之前的公示问答。附件仅标示存在，未读取图片。注意赛项差异。",
        {
            "numbers": {
                "type": "array",
                "items": {"type": "integer", "minimum": 1},
                "maxItems": 4,
                "minItems": 1,
                "uniqueItems": True,
            }
        },
        "numbers",
    ),
]
SCHEMAS = {
    t["function"]["name"]: Draft202012Validator(t["function"]["parameters"])
    for t in TOOLS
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

    def regroup(self, record, visible, initial):
        groups = {}
        for k in visible:
            groups.setdefault(self.anchor(k), []).append(k)
        for doc in initial:
            groups[doc["key"]].extend(doc.get("details", {}))
        words = pairs(compact(record["question"] + record["answer"]))
        return [
            self.bundle(k, dict.fromkeys(hits), words) for k, hits in groups.items()
        ]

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


class Session:
    def __init__(self, library, event, number, options):
        self.library = library
        self.allowed = allowed_books(event)
        self.number = number
        self.visible = {o["key"]: o for o in options}
        self.trace = []

    def execute(self, call):
        name = call["function"]["name"]
        args = {}
        try:
            args = json.loads(call["function"]["arguments"])
            if name not in SCHEMAS or not SCHEMAS[name].is_valid(args):
                raise ValueError
            if name == "get_qa":
                result = self.library.history(self.number, **args)
            else:
                fn = (
                    self.library.search
                    if name == "search_rules"
                    else self.library.section
                )
                result = fn(self.allowed, **args)
                self.visible.update((doc["key"], doc) for doc in result)
        except (ValueError, TypeError):
            result = [{"error": "工具或参数无效，请按定义重试"}]
        self.trace.append(
            {
                "tool": name,
                "args": args,
                "results": [
                    i.get("key", i.get("number", i.get("error"))) for i in result
                ],
            }
        )
        return {
            "role": "tool",
            "tool_call_id": call["id"],
            "content": json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        }
