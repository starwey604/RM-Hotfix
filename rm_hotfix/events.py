"""Record approved public snapshots explicitly. Static builds only read this ledger."""

import argparse
import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

SCHEMA = Path(__file__).resolve().parents[1] / "schemas/event-v1.schema.json"
SILENT = {"baseline", "qa.backfill", "annotation.corrected"}


def snapshots(books, index):
    for code, book in books.items():
        yield (
            f"manual-{code}",
            {
                "book": code,
                "version": book["version"],
                "md5": book["source"]["md5"],
            },
        )
    for change in index["changes"]:
        qa = change["qa"]
        units = []
        # compile_data already removed unpublished units. Never copy the raw record.
        for unit in change.get("units", [change]):
            targets = unit.get("targets") or [unit["primary_target"]]
            units.append(
                {
                    "id": unit["id"] if "units" in change else "u1",
                    "kind": unit["kind"],
                    "focus": unit.get("focus")
                    or change.get("summary")
                    or f"答疑 #{qa['number']}",
                    "answer": unit.get("answer", qa["answer"]),
                    "targets": [
                        {
                            "book": t["book"],
                            "md5": t["base_pdf_md5"],
                            "block": t["block"],
                        }
                        for t in targets
                    ],
                }
            )
        yield (
            change["id"],
            {
                "competition": change["event"],
                "number": qa["number"],
                "created_on": qa["created_at"][:10],
                "qa_sha256": change["qa_sha256"],
                "answer_sha256": hashlib.sha256(qa["answer"].encode()).hexdigest(),
                "units": units,
            },
        )


def transitions(old, snapshot):
    if "book" in snapshot:
        if old is None:
            return {"baseline", "manual.released"}
        if old["snapshot"]["version"] != snapshot["version"]:
            return {"manual.released"}
        return {"manual.replaced"} if old["snapshot"] != snapshot else set()
    if old is None:
        return {"baseline", "qa.backfill", "qa.published"}
    if old["type"] == "qa.withdrawn":
        return {"qa.published"}
    if old["snapshot"] == snapshot:
        return {"qa.withdrawn"}
    if old["snapshot"]["answer_sha256"] != snapshot["answer_sha256"]:
        return {"qa.updated", "annotation.corrected"}
    return {"annotation.corrected"}


def event_id(season, source, revision):
    return f"{season}-{source}-rev{revision}"


def validate(events, season):
    validator = Draft202012Validator(json.loads(SCHEMA.read_bytes()))
    latest = {}
    for event in events:
        try:
            validator.validate(event)
        except ValidationError as exc:
            raise ValueError(f"事件格式错误 {exc.json_path} {exc.message}") from exc
    for event in sorted(events, key=lambda item: item["revision"]):
        source = event["source"]
        snap = event["snapshot"]
        if "book" in snap:
            if source != "manual-" + snap["book"]:
                raise ValueError("手册代号与事件来源不符")
        else:
            date.fromisoformat(snap["created_on"])
            if not source.startswith("qa-") or len(
                {u["id"] for u in snap["units"]}
            ) != len(snap["units"]):
                raise ValueError("答疑来源或单元编号有误")
        datetime.fromisoformat(event["published_at"])
        old = latest.get(source)
        revision = old["revision"] + 1 if old else 1
        if (
            event["season"] != season
            or event["revision"] != revision
            or event["id"] != event_id(season, source, revision)
            or event["type"] not in transitions(old, snap)
            or (old and old["published_at"] > event["published_at"])
        ):
            raise ValueError(f"{source} 版本、事件类型或时间顺序有误")
        latest[source] = event
    return latest


def load_events(data, season):
    events = []
    for path in sorted((data / "events" / str(season)).glob("*.json")):
        item = json.loads(path.read_bytes())
        if not isinstance(item, dict) or path.stem != item.get("id"):
            raise ValueError(f"{path.name} 事件 ID 与文件名不符")
        events.append(item)
    return events


def pending(
    data,
    books,
    index,
    events,
    *,
    baseline=False,
    backfill=(),
    edited=(),
    corrected=(),
    withdrawn=(),
):
    season = index["season"]
    latest = validate(events, season)
    if baseline and events:
        raise ValueError("已有历史，禁止重新初始化基线")
    current = dict(snapshots(books, index))
    decisions = {}
    for ids, action in [
        (backfill, "qa.backfill"),
        (edited, "qa.updated"),
        (corrected, "annotation.corrected"),
        (withdrawn, "qa.withdrawn"),
    ]:
        for ident in ids:
            key = f"qa-{ident}"
            if key in decisions:
                raise ValueError(f"{key} 重复指定操作")
            decisions[key] = action
    additions = []
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    for key in sorted(latest.keys() | current.keys()):
        old = latest.get(key)
        snap = current.get(key)
        action = decisions.pop(key, None)
        if snap is None:
            path = data / "changes" / str(season) / f"{key}.json"
            if (
                not path.exists()
                or json.loads(path.read_bytes())["status"] != "withdrawn"
            ):
                raise ValueError(f"{key} 缺失或不再发布，请检查，不能自动撤回")
            if old["type"] == "qa.withdrawn":
                continue
            if action != "qa.withdrawn":
                raise ValueError(f"{key} 撤回需确认 --withdrawn {key[3:]}")
            snap = old["snapshot"]
        elif old and old["snapshot"] == snap and old["type"] != "qa.withdrawn":
            continue
        elif baseline:
            action = "baseline"
        elif action is None:
            options = transitions(old, snap)
            if not old or old["type"] == "qa.withdrawn":
                action = "manual.released" if "book" in snap else "qa.published"
            elif len(options) == 1:
                action = next(iter(options))
            else:
                raise ValueError(
                    f"{key} 请区分官方修改 --edited {key[3:]} 或整理修正 --corrected {key[3:]}"
                )
        revision = old["revision"] + 1 if old else 1
        additions.append(
            {
                "schema_version": 1,
                "season": season,
                "source": key,
                "revision": revision,
                "id": event_id(season, key, revision),
                "type": action,
                "published_at": now,
                "snapshot": snap,
            }
        )
    if decisions:
        raise ValueError(f"未找到指定的记录 {sorted(decisions)}")
    if additions:
        validate(events + additions, season)
    return additions


def main():
    from .publish import DATA, compile_data

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa", type=Path, help="校验轻流快照")
    parser.add_argument("--write", action="store_true", help="追加记录，默认只预览")
    parser.add_argument("--baseline", action="store_true", help="仅在首次建档时使用")
    for name in ("backfill", "edited", "corrected", "withdrawn"):
        parser.add_argument(f"--{name}", action="append", default=[], metavar="ID")
    args = vars(parser.parse_args())
    write = args.pop("write")
    books, index = compile_data(DATA, args.pop("qa"))
    events = load_events(DATA, index["season"])
    additions = pending(DATA, books, index, events, **args)
    for event in additions:
        snap = event["snapshot"]
        subject = (
            snap["version"]
            if "book" in snap
            else f"#{snap['number']} {len(snap['units'])} 项"
        )
        print(event["type"], event["id"], subject)
        if write:
            directory = DATA / "events" / str(index["season"])
            directory.mkdir(parents=True, exist_ok=True)
            with (directory / (event["id"] + ".json")).open("x", encoding="utf-8") as f:
                json.dump(event, f, ensure_ascii=False, indent=2)
                f.write("\n")
    print("已追加" if write else "预览", len(additions), "条事件")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
