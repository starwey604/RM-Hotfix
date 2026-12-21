"""Collect the public technical assessment articles without executing Nuxt or HTML."""

import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from .fetch_manuals import BBS, EVENTS, HUB
from .layout import BASE

ROOT = Path(__file__).resolve().parents[1]
EMPTY_RECT = [0, 0, 0, 0]


def discover(html, season):
    found = {event: {} for event in EVENTS}
    for title, post in re.findall(r'title:\s*"([^"]*)",\s*postsId:\s*(\d+)', html):
        event = title.split(" ")[0]
        if (
            event in EVENTS
            and title.startswith(f"{event} {season} ")
            and "比赛规则文件" not in title
        ):
            found[event][post] = title
    if any(not v for v in found.values()):
        raise ValueError("资料中心缺少技术评审目录")
    return found


def plain(tag):
    from bs4 import Comment, NavigableString

    def parts(node):
        if isinstance(node, Comment):
            return
        if isinstance(node, NavigableString):
            yield str(node)
            return
        if node.name == "img":
            yield "〔示意图见原帖〕"
        for child in node.children:
            yield from parts(child)
        if node.name in ("p", "br", "li"):
            yield "\n"

    return "\n".join(
        " ".join(line.split())
        for line in "".join(parts(tag)).splitlines()
        if line.strip()
    )


def table(tag):
    rows = []
    until = {}
    trs = tag.find_all("tr")
    if not trs or tag.find("table"):
        raise ValueError("不支持空表或嵌套表")
    for i, tr in enumerate(trs):
        row = []
        col = 0
        for td in tr.find_all(["td", "th"], recursive=False):
            while until.get(col, 0) > i:
                col += 1
            w, h = (int(td.get(a, 1)) for a in ("colspan", "rowspan"))
            if not (1 <= w <= 256 and 1 <= h <= len(trs) - i):
                raise ValueError("非法合并单元格")
            for j in range(col, col + w):
                if until.get(j, 0) > i:
                    raise ValueError("表格重叠")
                until[j] = i + h
            row.append(
                {
                    "col": col,
                    "colspan": w,
                    "rowspan": h,
                    "text": plain(td),
                    "header": td.name == "th",
                }
            )
            col += w
        rows.append(row)
    return {"type": "table", "columns": len(until), "rows": rows}


def parse_html(html):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for el in soup.select("script,style,iframe,template"):
        el.decompose()
    blocks = []

    def visit(node):
        for tag in node.children:
            name = tag.name
            if not name:
                if plain(tag):
                    blocks.append({"type": "paragraph", "text": plain(tag)})
                continue
            if name == "table":
                blocks.append(table(tag))
            elif name in ("ul", "ol", "div", "section", "article", "body", "html"):
                visit(tag)
            elif text := plain(tag):
                if re.fullmatch("h[1-6]", name):
                    blocks.append(
                        {"type": "heading", "level": int(name[1]), "text": text}
                    )
                else:
                    blocks.append(
                        {"type": "item" if name == "li" else "paragraph", "text": text}
                    )

    visit(soup)
    return blocks


def collect(season):
    with urlopen(HUB, timeout=25) as r:
        sources = discover(r.read().decode(), season)
    result = {}
    for event, posts in sources.items():
        articles = []
        for post, title in posts.items():
            req = Request(BBS + "/developers-server/rest/posts/info/" + post, data=b"")
            with urlopen(req, timeout=25) as r:
                reply = json.load(r)
            data = reply["data"]
            if (
                not reply["success"]
                or str(data["id"]) != post
                or data["title"] != title
            ):
                raise ValueError(f"资料中心目录与帖子不符 {post}")
            blocks = parse_html(data["htmlContent"])
            if blocks and blocks != [{"type": "paragraph", "text": "后续更新"}]:
                articles.append(
                    {
                        "post": post,
                        "title": title,
                        "updated_at": data["updateAt"],
                        "blocks": blocks,
                    }
                )
        if not articles:
            raise ValueError(f"{event} 没有可用正文")
        result[event + "A"] = {"season": season, "event": event, "articles": articles}
    return result


def compile_book(path, *, expected=None):
    raw = path.read_bytes()
    data = json.loads(raw)
    season = data["season"]
    code = data["event"] + "A"
    digest = hashlib.md5(raw, usedforsecurity=False).hexdigest()
    if path.stem != code or (expected or BASE[code]) != digest:
        raise ValueError(f"请核对 {path} 快照及答疑定位")
    pages = []
    sections = []
    for n, a in enumerate(data["articles"], 1):
        pid = a["post"]
        title = a["title"].split(f"{season} ")[1].split(" ")[0]
        blocks = []
        stack = {}
        for idx, b in enumerate(
            [{"type": "heading", "level": 0, "text": title}, *a["blocks"]]
        ):
            bid = f"p{pid}.b{idx + 1}"
            if b["type"] == "heading":
                level = b["level"] + 1
                stack = {k: v for k, v in stack.items() if k < level}
                sections.append(
                    {
                        "id": bid,
                        "parent": stack.get(max(stack, default=0)),
                        "level": level,
                        "title": b["text"],
                        "page": n,
                        "bbox": EMPTY_RECT,
                    }
                )
                stack[level] = bid
            if b["type"] == "table":
                b["label"] = sections[-1]["title"]
                for row in b["rows"]:
                    for cell in row:
                        cell["bbox"] = EMPTY_RECT
                b["text"] = "\n".join(
                    "\t".join(c["text"] for c in row) for row in b["rows"]
                )
            blocks.append(
                dict(
                    b,
                    id=bid,
                    bbox=EMPTY_RECT,
                    section=stack[max(stack)],
                    runs=[],
                    sha256=hashlib.sha256(b["text"].encode()).hexdigest(),
                )
            )
        pages.append(
            {
                "post_id": pid,
                "pdf_page": n,
                "printed_page": n,
                "width": 0,
                "height": 0,
                "image": "",
                "blocks": blocks,
                "url": f"{HUB}/{pid}?source=7",
                "updated_at": a["updated_at"],
            }
        )
    date = (
        max(datetime.fromisoformat(a["updated_at"]) for a in data["articles"])
        .astimezone(timezone(timedelta(hours=8)))
        .date()
        .isoformat()
    )
    version = "V" + date.replace("-", ".")
    return {
        "id": f"{season}-{code}-{version}-{digest}",
        "season": season,
        "code": code,
        "version": version,
        "title": "技术评审",
        "source": {
            "kind": "bbs",
            "md5": digest,
            "file": path.name,
            "url": HUB,
            "page": HUB,
            "date": date,
        },
        "sections": sections,
        "pages": pages,
        "rules": {},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=2027)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/bbs")
    args = parser.parse_args()
    for code, obj in collect(args.season).items():
        path = args.output / str(args.season) / (code + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
        path.write_bytes(raw)
        print(
            path,
            hashlib.md5(raw, usedforsecurity=False).hexdigest(),
            len(obj["articles"]),
            "posts",
        )


if __name__ == "__main__":
    main()
