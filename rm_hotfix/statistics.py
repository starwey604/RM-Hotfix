"""Build a compact, reproducible activity series and deduplicated rankings."""

from collections import defaultdict
from datetime import date, datetime, timedelta

from .conflicts import counts, project_conflicts
from .effects import load_review, position_key
from .events import load_events
from .updates import CST, MANUALS, location


def describe(target, books, pages, blocks, sections, season):
    code, md5, key = position_key(target)
    book = books[code]
    block = blocks[code, key]
    section = sections.get((code, block.get("section")))
    chapter = section
    while chapter and chapter["parent"]:
        chapter = sections[code, chapter["parent"]]
    heading = section["title"] if section else "其他"
    rule = block.get("rule") or (key if key in book["rules"] else None)
    if rule:
        anchor, name = rule, rule
    elif block.get("label"):
        anchor, name = block["label"], block["label"]
    else:
        anchor = section["id"] if section else key
        name = heading
    link = location(target | {"block": rule or key}, books, pages, season)
    return {
        "key": f"{code}:{md5}:{anchor}",
        "book": code,
        "numbered": bool(rule),
        "name": name,
        "heading": heading,
        "chapter": chapter["title"] if chapter else "其他",
        "href": link["href"],
    }


def aggregate(rows, scope):
    weekly = {}
    totals = defaultdict(int)
    ranks = defaultdict(dict)
    for row in rows:
        if scope != "all" and scope not in row["scopes"]:
            continue
        kind = row["kind"]
        totals[kind] += 1
        if row["day"]:
            day = date.fromisoformat(row["day"])
            monday = (day - timedelta(days=day.weekday())).isoformat()
            weekly.setdefault(monday, []).append(row["id"])
        for target in row["targets"]:
            if scope not in ("all", "RMUC", "RMUL") and target["book"] != scope:
                continue
            series = kind if target["numbered"] else kind + "_other"
            groups = [(series, target["key"], target["name"])]
            if kind == "question":
                groups.append(
                    (
                        "chapters",
                        target["book"] + ":" + target["chapter"],
                        target["chapter"],
                    )
                )
            for group, key, name in groups:
                bucket = ranks[group].setdefault(
                    key,
                    {
                        "name": name,
                        "book": target["book"],
                        "heading": target["heading"],
                        "href": target["href"],
                        "ids": [],
                    },
                )
                # One response may cite the same rule through several units.
                if not bucket["ids"] or bucket["ids"][-1] != row["id"]:
                    bucket["ids"].append(row["id"])
    return {
        "totals": dict(totals),
        "weeks": [{"day": k, "ids": weekly[k]} for k in sorted(weekly)],
        "rankings": {
            group: sorted(
                entries.values(), key=lambda x: (-len(x["ids"]), x["book"], x["name"])
            )
            for group, entries in ranks.items()
        },
    }


def statistics(data, books, updates):
    season = updates["season"]
    events = load_events(data, season)
    conflicts = project_conflicts(data, books, updates, events)
    confirmed, missing = load_review(data, books, season, events)
    pages, blocks, sections = {}, {}, {}
    for code, book in books.items():
        for section in book["sections"]:
            sections[code, section["id"]] = section
        for page in book["pages"]:
            for block in page["blocks"]:
                pages[code, block["id"]] = page["printed_page"] or 0
                blocks[code, block["id"]] = block

    def target(ref):
        return describe(ref, books, pages, blocks, sections, season)

    rows = []
    by_id = {event["id"]: event for event in events}
    for item in updates["items"]:
        event = by_id[item["id"]]
        base = {
            "scopes": item["scopes"],
            "day": item["day"],
            "targets": [],
            "href": "/updates#" + item["id"],
            "title": item["title"],
            "id": item["id"],
        }
        if item.get("number"):
            base["title"] = f"#{item['number']} · {item['title']}"
            if item["current"]:
                targets = {}
                for unit in event["snapshot"]["units"]:
                    ref = unit["targets"][0]
                    point = target(ref)
                    targets[point["key"]] = point
                rows.append(
                    base
                    | {
                        "kind": "question",
                        "id": item["source"],
                        "day": item["created_on"],
                        "targets": list(targets.values()),
                    }
                )
            if item["type"] == "qa.updated":
                rows.append(base | {"kind": "edit"})
        elif item["type"].startswith("manual."):
            rows.append(
                base
                | {"kind": "manual", "title": item["label"] + " · " + item["title"]}
            )
    hidden = {
        item["id"]
        for item in updates["items"]
        if item.get("number") and not item["units"]
    }
    for ident, effect in confirmed.items():
        rows.append(
            {
                "id": ident,
                "kind": "effect",
                "title": effect["title"],
                "scopes": sorted(
                    set(effect["competitions"]) | {effect["primary"]["book"]}
                ),
                "day": effect["effective_on"],
                "targets": [target(effect["primary"])],
                "before": effect["before"],
                "after": effect["after"],
                "basis": effect["basis"],
                "sources": [
                    ref | {"quote": "该答疑已撤回"} if ref["event"] in hidden else ref
                    for ref in effect["sources"]
                ],
            }
        )
    rows.sort(key=lambda r: (r["day"] or "", r["id"]), reverse=True)
    return {
        "schema_version": 1,
        "season": season,
        "tracking_since": datetime.fromisoformat(updates["tracking_since"])
        .astimezone(CST)
        .date()
        .isoformat(),
        "latest_event": max(
            datetime.fromisoformat(e["published_at"]).astimezone(CST).date().isoformat()
            for e in events
        ),
        "pending": len(missing),
        "rows": {r["id"]: r for r in rows},
        "conflicts": conflicts,
        "views": {
            scope: aggregate(rows, scope) | {"conflicts": counts(conflicts, scope)}
            for scope in ["all", *MANUALS]
        },
    }
