"""抓取 RMU 规则答疑公开视图，保留有变化的历史快照。"""

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from http.client import IncompleteRead
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

HOST = "https://qingflow.com"
APP = "g79clgn1kk02"
VIEW = "g79clh9dkk02"
SOURCE = f"{HOST}/appView/{APP}/shareView/{VIEW}"
PAGE_SIZE = 50

# 公开视图的字段 ID。不要把接口返回的用户资料或临时签名写进快照。
TEXT_FIELDS = {
    "university": 479990947,
    "team": 479990948,
    "competition": 479990952,
    "source": 479990953,
    "question": 479990955,
    "answer": 479990959,
}
ATTACHMENTS = {"question_files": 479990956, "answer_files": 479990960}
PINNED = 479990966


# 2026 公示 URL 来自该赛季 RMUC 手册「关于答疑」。新赛季不要复用旧字段 ID。
VIEWS = {
    2027: (APP, VIEW, TEXT_FIELDS, ATTACHMENTS, PINNED),
    2026: (
        "c5rf6rkkbs02",
        "c5rf6slgbs02",
        {
            "university": 399539844,
            "team": 399539845,
            "competition": 399539849,
            "source": 399539850,
            "question": 399539852,
            "answer": 399539856,
        },
        {"question_files": 399539853, "answer_files": 399539857},
        402524954,
    ),
}


def request(path, headers=None, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(
        HOST + "/api/" + path,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Referer": HOST + "/",
            **(headers or {}),
        },
    )
    for attempt in range(3):
        try:
            with urlopen(req, timeout=25) as response:
                result = json.load(response)
            break
        except (URLError, TimeoutError, IncompleteRead) as error:
            if isinstance(error, HTTPError) and error.code not in (500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    if result.get("code") != 0 or not isinstance(result.get("data"), dict):
        raise ValueError(
            f"轻流请求失败 {path}，{result.get('message', '响应格式异常')}"
        )
    return result["data"]


def normalize(row, season=2027):
    _, _, text_fields, attachments, pinned = VIEWS[season]
    fields = {q["queId"]: q["values"] for q in row["answers"]}
    info = row["applyBaseInfo"]
    record = {
        "id": str(row["applyId"]),
        "number": int(row["applyNum"]),
        "created_at": info["applyTime"],
        "updated_at": info["lastUpdateTime"],
    }
    for name, key in text_fields.items():
        record[name] = "\n".join(
            v["value"] for v in fields.get(key, []) if v.get("value")
        )
    pins = fields.get(pinned) or []
    record["pinned"] = pins[0]["value"] == "是" if pins else None
    for name, key in attachments.items():
        record[name] = [
            {"name": v.get("otherInfo"), "path": urlsplit(v["value"]).path}
            for v in fields.get(key, [])
            if v.get("value")
        ]
    return record


def save_answer_image(url, directory):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "qingflow.com"
        or not parsed.path.startswith("/api/storage/file/")
    ):
        raise ValueError("反馈图片地址格式异常")
    ext = Path(parsed.path).suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return
    name = hashlib.sha256(parsed.path.encode()).hexdigest() + ext
    dest = directory / "answer_images" / name
    if dest.exists():
        return
    with urlopen(url, timeout=25) as response:
        if not response.headers.get_content_type().startswith("image/"):
            raise ValueError("反馈图片响应格式异常")
        content = response.read(16 * 1024 * 1024 + 1)
    if not content or len(content) > 16 * 1024 * 1024:
        raise ValueError("反馈图片为空或超过 16 MiB")
    dest.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(dest, content)


def cache_images(records, urls, directory):
    """Resolve transient URLs in memory. Missing images must not drop the question."""
    for row in records:
        for file in row["question_files"] + row["answer_files"]:
            url = urls.get(file["path"])
            if not url:
                continue
            try:
                save_answer_image(url, directory)
            except (OSError, IncompleteRead, ValueError):
                print(f"#{row['number']} 附图获取失败，保留复核", file=sys.stderr)


def fetch(image_directory=None, *, season=2027, image_urls=None):
    app, view_id, text_fields, attachments, pinned = VIEWS[season]
    ws = request(f"ws/workspaceAndMemberInfo?type=FORM&key={app}")
    # 与分享页一致的公开路由配置。缺少 qfVersion 时可能返回成功但总数为零。
    headers = {
        "wsId": str(ws["wsId"]),
        "Cookie": f"qfVersion={ws['qfVersion']}; prodwsId={ws['wsId']}",
    }
    view = f"view/{view_id}/apply/"
    config = request(view + "baseInfo", headers)
    visible = {q["queId"] for q in config["queBaseInfos"] if q["beingVisible"]}
    if not {0, pinned, *text_fields.values(), *attachments.values()} <= visible:
        raise ValueError("公示字段有变，请核对字段映射")

    records = []
    seen = set()
    page = 1
    total = None
    while True:
        payload = {
            "filter": {
                "pageSize": PAGE_SIZE,
                "pageNum": page,
                "type": 8,
                "sorts": [
                    {
                        "queId": 0,
                        "isAscend": False,
                        "queType": 8,
                        "sortType": "customFieldSort",
                    }
                ],
                "queries": [],
                "queryKey": None,
            },
            "queryConditionStatus": False,
            "queryConditionExact": False,
            "queryCondition": [],
        }
        data = request(view + "filter", headers, payload)
        if total is None:
            total = int(data["total"])
        if total <= 0 or total != int(data["total"]) or int(data["pageNum"]) != page:
            raise ValueError(f"第 {page} 页总数为空、发生变化或页码异常，请稍后重试")
        if len(data["list"]) != min(PAGE_SIZE, total - len(records)):
            raise ValueError(f"第 {page} 页记录数异常")
        for row in data["list"]:
            item = normalize(row, season)
            if item["id"] in seen or not row["applyId"]:
                raise ValueError(f"第 {page} 页记录 ID 重复或为空")
            seen.add(item["id"])
            records.append(item)
            if image_urls is not None:
                for field in row["answers"]:
                    if field["queId"] in attachments.values():
                        for value in field["values"]:
                            url = value.get("value")
                            if url:
                                image_urls[urlsplit(url).path] = url
            if image_directory is not None:
                for field in row["answers"]:
                    if field["queId"] == attachments["answer_files"]:
                        for value in field["values"]:
                            if value.get("value"):
                                save_answer_image(value["value"], image_directory)
        print(f"第 {page} 页，已抓取 {len(records)}/{total}", file=sys.stderr)
        if len(records) == total:
            break
        page += 1
        time.sleep(0.5)

    if not all(any(r[key] for r in records) for key in ("question", "answer")):
        raise ValueError("未读取到问题或反馈正文")
    return {
        "title": config["formTitle"],
        "url": f"{HOST}/appView/{app}/shareView/{view_id}",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "total": total,
        "records": records,
    }


def atomic_write(path, content):
    with NamedTemporaryFile("wb", dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    Path(tmp.name).replace(path)


def save(snapshot, directory):
    directory.mkdir(parents=True, exist_ok=True)
    latest = directory / "latest.json"
    if latest.exists():
        previous = json.loads(latest.read_text(encoding="utf-8"))
        if previous["url"] != snapshot["url"]:
            raise ValueError("已有快照来自其他页面，请另选输出目录")
        before = {r["id"]: r for r in previous["records"]}
        after = {r["id"]: r for r in snapshot["records"]}
        changed = [
            after[k]["number"]
            for k in after.keys() & before.keys()
            if after[k] != before[k]
        ]
        print(
            f"新增 {len(after.keys() - before.keys())} 条，记录变化 {len(changed)} 条，"
            f"本次未见 {len(before.keys() - after.keys())} 条"
        )
        if changed:
            print("变化记录编号", *sorted(changed, reverse=True))
        if before != after:
            history = directory / "history"
            history.mkdir(exist_ok=True)
            stamp = datetime.fromisoformat(previous["fetched_at"]).strftime(
                "%Y%m%dT%H%M%SZ"
            )
            atomic_write(history / f"{stamp}.json", latest.read_bytes())

    content = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    atomic_write(latest, content.encode("utf-8"))
    print(f"{snapshot['title']}，共 {snapshot['total']} 条，已保存到 {latest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, choices=sorted(VIEWS), default=2027)
    parser.add_argument(
        "--output", type=Path, help="保存目录，历史赛季默认 .cache/qa/<赛季>"
    )
    parser.add_argument(
        "--answer-images", action="store_true", help="另存组委会反馈图片"
    )
    parser.add_argument(
        "--images", action="store_true", help="缓存提问和答复的静态图供本地复核"
    )
    args = parser.parse_args()
    output = args.output or (
        Path("data/qa") if args.season == 2027 else Path(".cache/qa") / str(args.season)
    )
    try:
        urls = {} if args.images else None
        snapshot = fetch(
            output if args.answer_images else None, season=args.season, image_urls=urls
        )
        if urls:
            cache_images(snapshot["records"], urls, output)
        save(snapshot, output)
    except (OSError, IncompleteRead, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"抓取失败，未替换最新快照。{exc}")
