"""Render a private, read-only Markdown companion to a review queue."""

import html
import re

KINDS = {
    "clarification": "规则解释",
    "under_review": "官方评估中",
    "amendment": "正式修订",
    "review": "待核对",
    "skip": "不关联",
}


def quote(text):
    """Keep external text inside the quotation, including Markdown and raw HTML."""
    lines = []
    for line in (text or "（缺正文）").splitlines():
        escaped = re.sub(
            r"([\\`*_{}\[\]()#+.!|~=-])", r"\\\1", html.escape(line, quote=False)
        )
        lines.append("> " + escaped)
    return "  \n".join(lines)


def render_case(item):
    change = item["change"]
    qa = change["qa"] if change else item["qa"]
    number = item["number"]
    priority = "重点复核" if item["priority"] == "focus" else "常规复核"
    event = change["event"] if change else "赛项见快照"
    yield f"## #{number} · {priority} · {event}"
    yield f"轻流 ID `{qa['id']}` · [查看草稿与各轮判断](cases/{number}.json)"
    yield "**原问题**\n\n" + quote(qa["question"])
    yield "**官方答复**\n\n" + quote(qa["answer"])
    for title, notes in (("需核实", item["reasons"]), ("分流依据", item["signals"])):
        if notes:
            yield f"**{title}**\n\n" + quote("\n".join(notes))
    if item.get("files"):
        yield "**附图解读（模型建议）**\n\n" + quote(item.get("visual"))
        for i, f in enumerate(item["files"], 1):
            source = "提问者" if f["side"] == "question" else "官方答复"
            label = f"附件 {i} · {source}第 {f['index']} 张"
            if not f["sha256"]:
                label += " · 缺图、视频或格式不支持"
            else:
                label += f" · 私有文件 `{f['file']}`"
            yield label
        crop = item.get("crop", {})
        if crop.get("crops"):
            yield "**局部识别，须与原图比对**\n\n" + quote(
                str(crop["crops"]) + "\n" + str(crop["observations"])
            )
    if not change:
        yield "本题没有草稿。请按轻流 ID 回查本批快照、附件和官方原文。"
        return
    excerpts = {x["key"]: x for x in item["excerpts"]}
    for unit in change["units"]:
        yield f"### {unit['id']} · 建议分类为{KINDS[unit['kind']]}"
        yield "**模型整理的问点**\n\n" + quote(unit["focus"])
        yield "**对应答复**\n\n" + quote(unit["answer"])
        for index, target in enumerate(
            [unit["primary_target"], *unit["related_targets"]]
        ):
            if not target:
                yield "未建议关联位置。"
                continue
            key = f"{target['book']}:{target['block']}"
            title = "参考位置" if index else "主位置"
            doc = excerpts.get(key)
            if doc:
                yield f"**{title}** · `{key}` · 印刷第 {doc['page']} 页\n\n" + quote(
                    doc["section"] + "\n" + doc["text"]
                )
            else:
                yield f"**{title}** · `{key}` · 请回查手册原文"
    for ref in item["history"]:
        yield f"**历史线索 #{ref['number']}**"
        if "error" in ref:
            yield quote(ref["error"])
        else:
            note = "（含附件）" if ref["has_attachments"] else ""
            yield quote(
                f"{ref['competition']}{note}\n问：{ref['question']}\n答：{ref['answer']}"
            )


def render_report(summary, packets):
    counts = summary["counts"]
    parts = [
        "# 答疑人工复核单",
        (
            f"重点 {counts.get('focus', 0)} 题 · 常规 {counts.get('quick', 0)} 题"
            f" · 含复用的模型用量 {summary['usage'].get('total_tokens', 0):,} tokens"
        ),
        "两组均需逐题核对。摘录可能截断，请对照完整手册。仅供内部使用。",
        "本文件会重新生成。请在单独的 decisions.md 按轻流 ID 和单元记录通过、修正、跳过或待补证及理由。",
    ]
    by_number = {item["number"]: item for item in packets}
    for entry in summary["items"]:
        parts.extend(render_case(by_number[entry["number"]]))
    return "\n\n".join(parts) + "\n"
