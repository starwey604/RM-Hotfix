"""Edition comparison. Text alignment proposes locations, never legal equivalence."""

import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher


def compact(text):
    return "".join(text.split())


def grams(text):
    return {text[i : i + 2] for i in range(len(text) - 1)}


def sections(book):
    lookup = {s["id"]: s for s in book["sections"]}
    result = {None: ""}
    for key, s in lookup.items():
        names = []
        while s:
            names.append(s["title"])
            s = lookup.get(s["parent"])
        result[key] = " / ".join(reversed(names))
    return result


def parts(book):
    """Group by numbered requirement or unnumbered chapter, separating visual material."""
    paths = sections(book)
    groups = {}
    for page in book["pages"]:
        for block in page["blocks"]:
            typ = block["type"]
            if typ in ("cover", "contents", "back"):
                continue
            section = block.get("section")
            rule = block.get("rule")
            visual = typ in ("table", "figure", "caption")
            kind = "visual" if visual else "rule" if rule else "section"
            anchor = (
                (block.get("label") or block["id"])
                if visual
                else rule or section or block["id"]
            )
            key = (kind, section, anchor)
            if key not in groups:
                heading = paths[section]
                title = heading.split(" / ")[-1] or "未编号正文"
                label = (
                    title if kind == "section" else block.get("label") or rule or title
                )
                groups[key] = {
                    "id": block["id"],
                    "kind": kind,
                    "label": label,
                    "path": heading,
                    "pages": [],
                    "blocks": [],
                    "lines": [],
                    "visual": False,
                }
            group = groups[key]
            if page["pdf_page"] not in group["pages"]:
                group["pages"].append(page["pdf_page"])
            group["blocks"].append(block["id"])
            group["visual"] |= typ in ("figure", "formula") or bool(
                block.get("facsimile")
            )
            if block["text"]:
                group["lines"].append(block["text"])
    result = list(groups.values())
    for g in result:
        g["text"] = "\n".join(g.pop("lines"))
    return result


def align(left, right):
    """Prefer unique verbatim matches. Edited passages require reciprocal, unambiguous similarity."""

    def signature(g):
        return g["kind"], compact(
            g["text"].split("\n", 1)[0] if g["kind"] == "rule" else g["text"]
        )

    counts = Counter(signature(g) for g in left)
    places = defaultdict(list)
    for j, g in enumerate(right):
        places[signature(g)].append(j)
    pairs = {}
    for i, g in enumerate(left):
        sig = signature(g)
        if sig[1] and counts[sig] == 1 and len(places[sig]) == 1:
            pairs[i] = places[sig][0]
    used = set(pairs.values())
    a, b = defaultdict(list), defaultdict(list)
    right_sets = [grams(signature(g)[1]) for g in right]
    for i, g in enumerate(left):
        if i in pairs:
            continue
        tokens = grams(signature(g)[1])
        for j, h in enumerate(right):
            if j in used or h["kind"] != g["kind"]:
                continue
            other = right_sets[j]
            score = 2 * len(tokens & other) / max(1, len(tokens) + len(other))
            if score >= 0.48:
                a[i].append((score, j))
                b[j].append((score, i))

    def best(scores):
        order = sorted(scores, reverse=True)
        if order and (len(order) == 1 or order[0][0] - order[1][0] >= 0.075):
            return order[0][1]

    for i, scores in a.items():
        j = best(scores)
        if j is not None and best(b[j]) == i:
            pairs[i] = j
    return pairs


def fragments(a, b):
    if not a or not b or compact(a) == compact(b):
        return [[a, False]], [[b, False]]
    # Bound the comparison cost of long protocol tables.
    x, y = (
        [a, b] if max(len(a), len(b)) <= 1800 else [s.splitlines(True) for s in (a, b)]
    )
    left, right = [], []
    for tag, i, j, m, n in SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if i < j:
            left.append(["".join(x[i:j]), tag != "equal"])
        if m < n:
            right.append(["".join(y[m:n]), tag != "equal"])
    return left, right


def compare(old, new):
    if (old["code"], old["season"]) != (new["code"], new["season"]):
        raise ValueError("不得跨手册或跨赛季自动对齐")
    left, right = parts(old), parts(new)
    matches = align(left, right)
    used = set(matches.values())

    def pair(a, b):
        if not a or not b:
            state = "old_only" if a else "new_only"
        elif compact(a["text"]) != compact(b["text"]):
            state = "edited"
        elif a["visual"] or b["visual"]:
            state = "inspect"
        elif a["label"] != b["label"] or a["path"] != b["path"]:
            state = "moved"
        else:
            state = "same"
        return {"old": a, "new": b, "state": state}

    rows = [
        pair(g, right[matches[i]] if i in matches else None) for i, g in enumerate(left)
    ]
    rows.extend(pair(None, h) for j, h in enumerate(right) if j not in used)
    return rows


def anchors(book):
    return {block["id"]: block for p in book["pages"] for block in p["blocks"]}


def mapping(old, new, rows):
    """A block suggestion is separate from permission to carry its annotation."""
    old_blocks, new_blocks = anchors(old), anchors(new)
    positions = {}
    for row in rows:
        a, b = row["old"], row["new"]
        if not a or not b:
            continue
        for key in a["blocks"]:
            block = old_blocks[key]
            matches = [
                k
                for k in b["blocks"]
                if new_blocks[k]["type"] == block["type"]
                and new_blocks[k]["sha256"] == block["sha256"]
            ]
            if len(matches) == 1:
                target = matches[0]
            elif key == a["id"]:
                target = b["id"]
            else:
                continue
            safe = (
                row["state"] == "same"
                and len(matches) == 1
                and block["type"] not in ("table", "figure", "formula")
                and not re.search(r"[RS]\d+|见图|见表|附录|参照|详见", block["text"])
            )
            positions[key] = {"block": target, "unchanged": safe}
    return positions
