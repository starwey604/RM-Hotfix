"""从 RoboMaster 资料中心查找和下载最新正式中文比赛规则、参赛手册、制作规范及通信协议。"""

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from http.client import IncompleteRead
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

BBS = "https://bbs.robomaster.com"
HUB = BBS + "/wiki/20204847"
EVENTS = {"RMUC": "超级对抗赛", "RMUL": "高校联盟赛"}
HOSTS = {
    "hz-rm-bbs-web-prod.oss-cn-hangzhou.aliyuncs.com",
    "bbs-web-static.robomaster.com",
}
TITLES = {
    "rules": "比赛规则手册",
    "participant": "参赛手册",
    "specs": "机器人制作规范手册",
    "protocol": "通信协议",
}
MAX_SIZE = 128 * 1024 * 1024


def discover(html, season=None):
    # 只读 Nuxt 内嵌目录中的标题和帖子编号，不执行网页 JavaScript。
    pages = {}
    for event, year, post in re.findall(
        r'title:\s*"(RMUC|RMUL)\s*(20\d\d)\s*比赛规则文件[^"]*",\s*postsId:\s*(\d+)',
        html,
    ):
        key = int(year), event
        if pages.setdefault(key, post) != post:
            raise ValueError(f"{event} {year} 有多个规则页，请核对目录")
    if not pages:
        raise ValueError("未找到比赛规则文件目录")
    if season is None:
        season = max(year for year, _ in pages)
    missing = [e for e in EVENTS if (season, e) not in pages]
    if missing:
        raise ValueError(
            f"{season} 赛季缺少 {'、'.join(missing)} 规则页，请核对或用 --season 指定赛季"
        )
    result = {event: pages[season, event] for event in EVENTS}
    for post in re.findall(
        rf'title:\s*"RMU\s*{season}\s*通信协议[^"]*",\s*postsId:\s*(\d+)', html
    ):
        if result.setdefault("RMU", post) != post:
            raise ValueError(f"{season} 赛季有多个通信协议页，请核对目录")
    return season, result


def select(files, event, season, kind, *, version_filter=None):
    candidates = {}
    for item in files:
        name = item["name"]
        if TITLES[kind] not in name or any(
            x in name for x in ("前瞻", "预览", "草案", "征求意见")
        ):
            continue
        if not name.lower().endswith(".pdf") or str(season) not in name:
            continue
        if kind in ("rules", "participant") and EVENTS[event] not in name:
            raise ValueError(f"请核对赛项 {name}")
        match = re.search(
            r"V(\d+\.\d+\.\d+)\s*[（(](\d{8})[）)]\.pdf$", name, re.IGNORECASE
        )
        if not match:
            raise ValueError(f"无法确认手册版本或日期 {name}")
        version, stamp = match.groups()
        date = datetime.strptime(stamp, "%Y%m%d").date().isoformat()
        key = tuple(map(int, version.split("."))), date
        if key in candidates and candidates[key]["md5"] != item["md5"]:
            raise ValueError(f"同版本同日期存在不同文件 {name}")
        src = urlsplit(item["src"])
        if src.scheme != "https" or src.netloc not in HOSTS:
            raise ValueError("手册下载域名发生变化，请核对")
        if (
            not re.fullmatch(r"[0-9a-f]{32}", item["md5"])
            or not 0 < item["len"] <= MAX_SIZE
        ):
            raise ValueError(f"附件校验信息异常 {name}")
        candidates[key] = {
            "version": "V" + version,
            "date": date,
            "name": name,
            "url": src._replace(path=quote(src.path, safe="/%")).geturl(),
            "md5": item["md5"],
            "size": item["len"],
        }
    if not candidates:
        raise ValueError(f"未找到 {event} {season} 中文{TITLES[kind]}")
    wanted = [
        k
        for k, v in candidates.items()
        if not version_filter or v["version"] == version_filter
    ]
    if not wanted:
        raise ValueError(f"未找到 {event} {season} {TITLES[kind]} {version_filter}")
    latest = candidates[max(wanted)]
    return {
        **latest,
        "versions": [
            candidates[k]["version"] for k in sorted(candidates, reverse=True)
        ],
    }


def lookup(season, version=None):
    with urlopen(HUB, timeout=25) as response:
        season, pages = discover(response.read().decode("utf-8"), season)
    if season >= 2026 and "RMU" not in pages:
        raise ValueError(f"{season} 赛季未找到 RMU 通信协议页")
    manuals = []
    for event, post in pages.items():
        req = Request(BBS + "/developers-server/rest/posts/info/" + post, data=b"")
        with urlopen(req, timeout=25) as response:
            result = json.load(response)
        if not result["success"] or not result["data"]["title"].startswith(
            f"{event} {season} "
        ):
            raise ValueError(f"{event} 规则页返回异常")
        kinds = (
            ("rules", "specs", "participant") if season >= 2027 else ("rules", "specs")
        )
        for kind in ("protocol",) if event == "RMU" else kinds:
            title = TITLES[kind]
            info = select(
                result["data"]["fileItems"], event, season, kind, version_filter=version
            )
            manuals.append(
                {
                    "event": event,
                    "kind": kind,
                    "title": title,
                    "page": f"{HUB}/{post}?source=7",
                    **info,
                }
            )
    return {"season": season, "hub": HUB, "manuals": manuals}


def verified(path, info):
    if not path.is_file() or path.stat().st_size != info["size"]:
        return False
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            return False
        stream.seek(0)
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == info["md5"]


def download(path, info):
    if verified(path, info):
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        with urlopen(info["url"], timeout=60) as response, tmp.open("wb") as stream:
            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                stream.write(chunk)
                if stream.tell() > info["size"]:
                    raise ValueError("下载超过标注大小")
        if not verified(tmp, info):
            raise ValueError(f"PDF 校验失败 {info['name']}")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def sync(index, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for info in index["manuals"]:
        # 两赛项的制作规范和通信协议使用共用文件名。
        label = info["event"] if info["kind"] in ("rules", "participant") else "RMU"
        info["file"] = f"{label}-{info['kind']}-{info['version']}-{info['md5']}.pdf"
        download(directory / info["file"], info)

    latest = directory / "latest.json"
    if latest.exists():
        previous = json.loads(latest.read_bytes())
        if previous["manuals"] == index["manuals"]:
            print("文件已校验，版本清单未变")
            return
        archive = directory / (
            "index-" + previous["saved_at"].replace(":", "-") + ".json"
        )
        archive.write_bytes(latest.read_bytes())
    index["saved_at"] = datetime.now(UTC).isoformat()
    with NamedTemporaryFile(
        "w", encoding="utf-8", dir=directory, delete=False
    ) as stream:
        json.dump(index, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    Path(stream.name).replace(latest)
    print(f"已保存 {latest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, help="指定赛季，默认取目录中最高年份")
    parser.add_argument(
        "--list", action="store_true", help="仅列出最新版本和下载地址，不写文件"
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/manuals"), help="手册根目录"
    )
    parser.add_argument(
        "--version", help="选择指定的历史版本，如 V1.1.0，单独保存到 versions 子目录"
    )
    args = parser.parse_args()
    try:
        index = lookup(args.season, args.version)
        for entry in index["manuals"]:
            print(entry["event"], entry["name"])
            if args.list:
                print(entry["url"])
        if not args.list:
            directory = args.output / str(index["season"])
            if args.version:
                directory = directory / "versions" / args.version
            sync(index, directory)
    except (OSError, IncompleteRead, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"手册获取失败，未替换版本清单。{exc}")
