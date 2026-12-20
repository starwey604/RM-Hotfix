"""Check independently reviewed effects against immutable event evidence."""

import json
from datetime import date
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

SCHEMA = Path(__file__).resolve().parents[1] / "schemas/effects-v1.schema.json"


def sources(events):
    for event in events:
        snap = event["snapshot"]
        if event["type"] in ("manual.released", "manual.replaced"):
            yield event["id"], (event, None)
        if event["type"] != "qa.withdrawn":
            for unit in snap.get("units", []):
                yield event["id"] + "#" + unit["id"], (event, unit)


def position_key(target):
    return target["book"], target["md5"], target["block"]


def check_evidence(effect, available, blocks):
    primary = position_key(effect["primary"])
    scopes = set()
    matched = False
    seen = set()
    citations = []
    for ref in effect["sources"]:
        key = ref["source"]
        if key not in available or key in seen:
            raise ValueError(f"未知或重复的来源 {key}")
        seen.add(key)
        event, unit = available[key]
        snap = event["snapshot"]
        if unit:
            if "block" in ref or ref["quote"] not in unit["answer"]:
                raise ValueError(f"{key} 答复引文不匹配")
            if unit["kind"] == "amendment":
                scopes.add(snap["competition"])
                matched |= any(position_key(t) == primary for t in unit["targets"])
            label = f"答疑 #{snap['number']} · {unit['id']}"
        else:
            if not ref.get("block"):
                raise ValueError(f"{key} 请指定手册原文块")
            code = snap["book"]
            pos = (code, snap["md5"], ref["block"])
            if pos not in blocks or ref["quote"] not in blocks[pos]["text"]:
                raise ValueError(f"{key} 手册引文不匹配")
            scopes.update(["RMUC", "RMUL"] if code in ("RMU", "RMUP") else [code[:4]])
            matched |= pos == primary
            label = f"{code} {snap['version']} · {ref['block']}"
        citations.append({"event": event["id"], "label": label, "quote": ref["quote"]})
    if not matched or primary not in blocks:
        raise ValueError("主位置必须有正式修订单元或换版手册作为依据")
    if primary[0][:4] in ("RMUC", "RMUL"):
        scopes &= {primary[0][:4]}
    if not set(effect["competitions"]) <= scopes:
        raise ValueError("来源无法支持该适用赛项")
    return citations


def review(ledger, season, events, blocks):
    try:
        Draft202012Validator(json.loads(SCHEMA.read_bytes())).validate(ledger)
    except ValidationError as exc:
        raise ValueError(f"生效记录格式错误 {exc.json_path} {exc.message}") from exc
    if ledger["season"] != season:
        raise ValueError("生效记录赛季不符")
    available = dict(sources(events))
    candidates = {
        k
        for k, (_, unit) in available.items()
        if not unit or unit["kind"] == "amendment"
    }
    used = set()
    confirmed = {}
    fingerprints = {}
    for effect in ledger["effects"]:
        ident = effect["effect_id"]
        if not ident.startswith(f"{season}-") or ident in confirmed:
            raise ValueError(f"重复或跨赛季的变动 ID {ident}")
        reviewed = date.fromisoformat(effect["reviewed_on"])
        day = effect["effective_on"]
        if day and date.fromisoformat(day) > reviewed:
            raise ValueError(f"{ident} 复核时尚未生效")

        before, after = (
            "".join((effect[field] or "").split()) for field in ("before", "after")
        )
        if before == after:
            raise ValueError(f"{ident} 前后内容相同")
        key = position_key(effect["primary"]), day, before, after
        if key in fingerprints:
            raise ValueError(f"{ident} 与 {fingerprints[key]} 重复，请合并来源")
        fingerprints[key] = ident
        citations = check_evidence(effect, available, blocks)
        used.update(ref["source"] for ref in effect["sources"])
        confirmed[ident] = {**effect, "sources": citations}
    for entry in ledger["excluded"]:
        key = entry["source"]
        if key not in candidates or key in used:
            raise ValueError(f"排除记录无效或与已确认变动冲突 {key}")
        used.add(key)
    return confirmed, sorted(candidates - used)


def load_review(data, books, season, events):
    ledger = json.loads((data / "effects" / f"{season}.json").read_bytes())
    blocks = {
        (code, book["source"]["md5"], block["id"]): block
        for code, book in books.items()
        for p in book["pages"]
        for block in p["blocks"]
    }
    return review(ledger, season, events, blocks)


def main():
    from .events import load_events
    from .publish import DATA, compile_data
    from .updates import timeline

    books, index = compile_data()
    timeline(DATA, books, index)
    events = load_events(DATA, index["season"])
    confirmed, missing = load_review(DATA, books, index["season"], events)
    available = dict(sources(events))
    for key in missing:
        event, unit = available[key]
        if unit:
            target = unit["targets"][0]
            print(key, target["book"], target["block"], unit["focus"])
            for effect in confirmed.values():
                if effect["primary"] == target:
                    print("  同位置", effect["effect_id"], effect["title"])
        else:
            print(key, event["snapshot"]["version"], "核对手册实质变化")
    print(f"已确认 {len(confirmed)} 项变动，待核对 {len(missing)} 个来源")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
