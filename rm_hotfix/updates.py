"""Project the public event ledger into the timeline and RSS 2.0 feeds."""

import html
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from urllib.parse import quote, urlsplit

from .events import SILENT, load_events, pending, rebind

CST = timezone(timedelta(hours=8))
MANUALS = {
    "RMUC": ("rmuc", "超级对抗赛"),
    "RMUL": ("rmul", "高校联盟赛"),
    "RMU": ("specs", "机器人制作规范"),
    "RMUP": ("protocol", "通信协议"),
    "RMUCP": ("rmuc-participant", "RMUC 参赛手册"),
    "RMULP": ("rmul-participant", "RMUL 参赛手册"),
    "RMUCA": ("rmuc-assessment", "RMUC 技术评审"),
    "RMULA": ("rmul-assessment", "RMUL 技术评审"),
}
FEEDS = {
    "all": ("全部更新", "/rss.xml"),
    **{code: (name, f"/rss/{slug}.xml") for code, (slug, name) in MANUALS.items()},
    "important": ("重要更新", "/rss/important.xml"),
}
LABELS = {
    "baseline": "赛季建档",
    "qa.published": "新增答疑",
    "qa.updated": "答复修改",
    "qa.withdrawn": "答疑撤回",
    "annotation.corrected": "本站整理",
    "manual.released": "手册发布",
    "manual.replaced": "同版替换",
}
KINDS = {"clarification": "规则解释", "under_review": "评估中", "amendment": "正式修订"}


def site_origin():
    origin = (
        os.getenv("RM_HOTFIX_SITE_URL")
        or os.getenv("CF_PAGES_URL")
        or "http://localhost:4173"
    ).rstrip("/")
    url = urlsplit(origin)
    if (
        url.scheme not in ("https", "http")
        or not url.hostname
        or url.username is not None
        or url.path
        or url.query
        or url.fragment
        or any(c.isspace() for c in origin)
    ):
        raise ValueError("RM_HOTFIX_SITE_URL 需要网站根地址")
    return origin


def location(target, books, pages, season):
    code = target["book"]
    book = books[code]
    block = target["block"]
    slug, name = MANUALS[code]
    if book["source"]["md5"] != target["md5"]:
        return {"book": code, "label": name + " · 历史版本"}
    if (code, block) not in pages:
        raise ValueError(f"历史事件的位置不存在 {code} {block}")
    page = pages[code, block]
    if book["source"].get("kind") == "bbs":
        article = book["pages"][page - 1]
        path = f"posts/{article['post_id']}?block={quote(block, safe='')}"
        title = article["blocks"][0]["text"]
    elif block in book["rules"]:
        path, title = "rules/" + quote(block, safe=""), block
    else:
        path, title = f"pages/{page}?block={quote(block, safe='')}", f"第 {page} 页"
    return {
        "book": code,
        "label": f"{name} · {title}",
        "href": f"/{season}/{slug}/{path}",
    }


def project(event, previous, books, pages):
    snap = event["snapshot"]
    kind = event["type"]
    at = event["published_at"]
    result = {
        "id": event["id"],
        "source": event["source"],
        "type": kind,
        "label": LABELS[kind],
        "published_at": at,
        "day": datetime.fromisoformat(at).astimezone(CST).date().isoformat(),
        "units": [],
    }
    if "book" in snap:
        code = snap["book"]
        name = MANUALS[code][1]
        version = snap["version"]
        if previous and kind == "manual.released":
            version = previous["snapshot"]["version"] + " → " + version
        scopes = {code, code[:4]}
        if code in ("RMU", "RMUP"):
            scopes.update(["RMUC", "RMUL"])
        result.update(title=f"{name} {version}", book=code)
        if event.get("articles"):
            result["label"] = "技术评审更新"
            result["articles"] = [
                {
                    "title": ("新增" if a["action"] == "new" else "修订")
                    + " · "
                    + a["title"],
                    "href": f"/{event['season']}/{MANUALS[code][0]}/posts/{a['post']}",
                }
                for a in event["articles"]
            ]
        important = True
    else:
        scopes = {snap["competition"]}
        units = result["units"]
        for unit in snap["units"]:
            links = [
                location(t, books, pages, event["season"]) for t in unit["targets"]
            ]
            scopes.update(link["book"] for link in links)
            units.append(
                {
                    "focus": unit["focus"],
                    "answer": unit["answer"],
                    "links": links,
                    "kind": unit["kind"],
                    "label": KINDS[unit["kind"]],
                }
            )
        important = any(unit["kind"] == "amendment" for unit in units)
        if previous and kind == "qa.updated":
            important |= any(
                u["kind"] == "amendment" for u in previous["snapshot"]["units"]
            )
        result.update(
            number=snap["number"],
            competition=snap["competition"],
            title=units[0]["focus"],
            created_on=snap["created_on"],
        )
    if important:
        scopes.add("important")
    result["scopes"] = sorted(scopes)
    return result


def timeline(data, books, index, pairs=()):
    season = index["season"]
    events = load_events(data, season)
    if pending(data, books, index, events):
        raise ValueError("缺少发布事件，请先预览 python -m rm_hotfix.events")
    pages = {
        (code, block["id"]): page["printed_page"] or 0
        for code, book in books.items()
        for page in book["pages"]
        for block in page["blocks"]
    }
    newest = {
        e["source"]: e["revision"] for e in sorted(events, key=lambda e: e["revision"])
    }
    latest = {}
    items = []
    for event in sorted(
        events, key=lambda e: (e["published_at"], e["revision"], e["id"])
    ):
        source = event["source"]
        if event["revision"] == newest[source] and event["type"] != "qa.withdrawn":
            event = dict(event, snapshot=rebind(event["snapshot"], books))
        item = project(event, latest.get(source), books, pages)
        if "book" in item and source in latest:
            before, after = latest[source]["snapshot"], event["snapshot"]
            for pair in pairs:
                if (
                    pair["season"],
                    pair["code"],
                    pair["old"]["md5"],
                    pair["new"]["md5"],
                ) != (season, item["book"], before["md5"], after["md5"]):
                    continue
                item["comparison"] = "/versions#" + pair["id"]
                counts = pair["review"]
                names = {
                    "incorporated": "已覆盖",
                    "partial": "部分覆盖",
                    "supplemental": "仍需补充",
                    "superseded": "已被取代",
                    "unresolved": "待核对",
                }
                item["migration"] = (
                    "答疑迁移 "
                    + str(sum(counts.values()))
                    + " 个单元，"
                    + "、".join(
                        f"{name} {counts.get(k, 0)}" for k, name in names.items()
                    )
                )
                break
        latest[source] = event
        if not (item["type"] == "baseline" and "book" in item):
            items.append(item)
    items.reverse()
    withdrawn = set()
    for item in items:
        if item["type"] == "qa.withdrawn":
            withdrawn.add(item["source"])
        last = latest[item["source"]]
        item["current"] = item["id"] == last["id"] and item["type"] != "qa.withdrawn"
        if item["source"] in withdrawn:
            item.update(units=[], title=f"答疑 #{item['number']}（已撤回）")
    items.sort(key=lambda i: i["day"], reverse=True)
    return {
        "season": season,
        "tracking_since": min(e["published_at"] for e in events),
        "feeds": [
            {"id": k, "name": label, "path": path} for k, (label, path) in FEEDS.items()
        ],
        "items": items,
    }


def rss(updates, key, origin):
    name, _ = FEEDS[key]
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = "RM Hotfix · " + name
    ET.SubElement(channel, "link").text = origin + "/updates"
    ET.SubElement(
        channel, "description"
    ).text = f"RoboMaster 规则手册与答疑动态 · {name}"
    ET.SubElement(channel, "language").text = "zh-CN"
    remaining = 100
    for entry in updates["items"]:
        if entry["type"] in SILENT or (key != "all" and key not in entry["scopes"]):
            continue
        item = ET.SubElement(channel, "item")
        prefix = (
            f"{entry['competition']} #{entry['number']} · " if entry["units"] else ""
        )
        ET.SubElement(
            item, "title"
        ).text = f"【{entry['label']}】{prefix}{entry['title']}"
        ET.SubElement(item, "link").text = origin + "/updates#" + entry["id"]
        ET.SubElement(item, "guid", isPermaLink="false").text = entry["id"]
        ET.SubElement(item, "pubDate").text = format_datetime(
            datetime.fromisoformat(entry["published_at"]), usegmt=True
        )
        ET.SubElement(item, "category").text = entry["label"]
        parts = []
        for article in entry.get("articles", []):
            href = html.escape(origin + article["href"])
            parts.append(f'<p><a href="{href}">{html.escape(article["title"])}</a></p>')
        if "comparison" in entry:
            link = html.escape(origin + entry["comparison"])
            parts.append(
                f'<p>{html.escape(entry["migration"])}</p><a href="{link}">查看版本对比</a>'
            )
        for unit in entry["units"]:
            parts.append(
                f"<p><b>{unit['label']} · {html.escape(unit['focus'])}</b></p>"
            )
            parts.append(
                "<p>" + html.escape(unit["answer"]).replace("\n", "<br>") + "</p>"
            )
            for link in unit["links"]:
                if "href" in link:
                    parts.append(
                        f'<a href="{html.escape(origin + link["href"])}">{html.escape(link["label"])}</a> '
                    )
        ET.SubElement(item, "description").text = "".join(parts) or html.escape(
            entry["title"]
        )
        remaining -= 1
        if not remaining:
            break
    xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    ET.fromstring(xml)  # Reject illegal XML control characters before deployment.
    return xml


def artifacts(data, books, index, pairs=()):
    updates = timeline(data, books, index, pairs)
    origin = site_origin()
    return updates, {
        path.lstrip("/"): rss(updates, key, origin) for key, (_, path) in FEEDS.items()
    }
