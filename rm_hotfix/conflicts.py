"""Compare distinct current official answers, keeping a subsequent resolution separate."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

from .updates import location

SCHEMA = Path(__file__).resolve().parents[1] / "schemas/conflicts-v1.schema.json"


def project_conflicts(data, books, updates, events):
    season = updates["season"]
    path = data / "conflicts" / f"{season}.json"
    if not path.exists():
        return []
    ledger = json.loads(path.read_bytes())
    try:
        Draft202012Validator(json.loads(SCHEMA.read_bytes())).validate(ledger)
    except ValidationError as exc:
        raise ValueError(f"冲突记录格式有误，{exc.message}") from exc
    if ledger["season"] != season:
        raise ValueError("冲突记录赛季不一致")
    current = {i["id"] for i in updates["items"] if i.get("number") and i["current"]}
    by_id = {e["id"]: e["snapshot"] for e in events if e["id"] in current}
    pages = {
        (code, b["id"]): p["printed_page"] or 0
        for code, book in books.items()
        for p in book["pages"]
        for b in p["blocks"]
    }

    def source(ref):
        event, uid = ref.split("#")
        snap = by_id.get(event)
        unit = (
            next((u for u in snap["units"] if u["id"] == uid), None) if snap else None
        )
        if not unit:
            raise ValueError(f"冲突来源已变动、撤回或不存在，请重新核实 {ref}")
        t = unit["targets"][0]
        link = location(t, books, pages, season)
        if not link.get("href"):
            raise ValueError(f"冲突来源的手册已换版，请重新核实 {ref}")
        return {
            "number": snap["number"],
            "unit": uid,
            "book": t["book"],
            "block": t["block"],
            "competition": snap["competition"],
            "link": link,
            "focus": unit["focus"],
            "day": snap["created_on"],
            "answer": unit["answer"],
        }

    ids = set()
    seen = set()
    cases = []
    for case in ledger["cases"]:
        group = frozenset(case["sources"])
        if case["id"] in ids or group in seen:
            raise ValueError("重复冲突记录")
        ids.add(case["id"])
        seen.add(group)
        sources = [source(ref) for ref in case["sources"]]
        resolution = source(case["resolution"]) if "resolution" in case else None
        evidence = sources + ([resolution] if resolution else [])
        if len({s["number"] for s in evidence}) != len(evidence):
            raise ValueError("冲突对照与澄清须来自不同答疑")
        scopes = sorted({s[k] for s in evidence for k in ("competition", "book")})
        cases.append(
            case | {"sources": sources, "resolution": resolution, "scopes": scopes}
        )
    return cases


def counts(cases, scope):
    scoped = [case for case in cases if scope == "all" or scope in case["scopes"]]
    result = {
        k: sum(c["status"] == k for c in scoped)
        for k in ("open", "resolved", "possible")
    }
    return result | {"total": result["open"] + result["resolved"]}


def conflict_links(cases, supplements):
    """Use precise unit references so unrelated subquestions never inherit a warning."""
    stated = {
        r for notes in supplements.values() for note in notes for r in note["refs"]
    }
    links = []
    for case in cases:
        refs = [f"{s['number']}.{s['unit']}" for s in case["sources"]]
        if overlap := stated.intersection(refs):
            raise ValueError(
                f"争议中的原答不可直接归纳为补充，请核实 {sorted(overlap)}"
            )
        if s := case["resolution"]:
            refs.append(f"{s['number']}.{s['unit']}")
        links.append(
            {
                "id": case["id"],
                "title": case["title"],
                "status": case["status"],
                "refs": refs,
            }
        )
    return links
