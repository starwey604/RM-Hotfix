# 数据格式

所有入库数据均为 UTF-8 JSON，字段定义见 [`schemas/`](../schemas/)（JSON Schema 2020-12）。本文说明各文件的用途和 Schema 表达不了的约束。

| 文件 | Schema | 说明 |
| --- | --- | --- |
| `data/books/<代号>.json` | [book](../schemas/book.schema.json) | 解析后的手册，构建生成 |
| `data/qa/latest.json` | [qa](../schemas/qa.schema.json) | 答疑公示快照，本地保存 |
| `data/changes/<赛季>/qa-<轻流 ID>.json` | [change](../schemas/change.schema.json) | 已复核的答疑变更 |
| `data/events/<赛季>/<事件 ID>.json` | [event](../schemas/event.schema.json) | 发布事件 |
| `data/supplements/<赛季>/<代号>-<块 ID>.json` | [supplement](../schemas/supplement.schema.json) | 阅读版补充 |
| `data/conflicts/<赛季>.json` | [conflicts](../schemas/conflicts.schema.json) | 冲突答复登记 |
| `data/effects/<赛季>.json` | [effects](../schemas/effects.schema.json) | 正式生效变动登记 |
| `data/migrations/<赛季>/review.json` | [migration](../schemas/migration.schema.json) | 换版迁移复核记录 |
| `data/coverage/<赛季>.json` · `data/pending/` · `data/doubts/` · `data/diagrams/` | 由 `publish` 校验 | 收录清单、待核实、疑惑答复、附图登记 |

## 手册代号

| 代号 | 手册 | 适用 |
| --- | --- | --- |
| `RMUC` · `RMUL` | 超级对抗赛 / 高校联盟赛比赛规则 | 各自赛项 |
| `RMU` | 机器人制作规范 | 两赛项共用 |
| `RMUP` | 通信协议 | 两赛项共用 |
| `RMUCP` · `RMULP` | 参赛手册 | 各自赛项 |
| `RMUCA` · `RMULA` | BBS 技术评审 | 各自赛项 |

## 手册

`python -m rm_hotfix.build` 为每本手册生成 `data/books/<代号>.json`。

- **`id`** 由赛季、代号、版本和 PDF 摘要组成。块和章节 ID 只在所属手册内唯一，外部引用应组合手册 ID 与块 ID。
- **`sections`** 按 PDF 书签顺序排列成树，`parent` 指向父节点。
- **`pages`** 按文件顺序排列，`pdf_page` 从 1 开始。`printed_page` 是印刷页码：参赛手册从 1 开始；其余手册封面为空，印刷第 28 页对应 PDF 第 29 页。`image` 是相对 `data/assets/` 的原页图片路径。
- **`blocks`** 按原页阅读顺序排列。每块有类型、文本、所属章节、矩形 `bbox`（左、上、右、下，近似 PDF 点，左上为原点）、文字片段索引 `runs` 和文本 `sha256`。表格按行存储单元格，`col` 从 0 开始，合并单元格只记录左上格。复杂表格、公式和流程图带 `facsimile` 标记，阅读器直接显示原页裁切。`continues` 指向推断出的上一页前段。
- **`rules`** 以条号为键（如 `R31`、`S145`），包含首段正文 `body`、判罚 `penalty` 和从属块列表 `blocks`。从属范围按相邻条号和章节边界推断。R1–R9 在比赛规则和参赛手册中各自独立编号。
- **`layout/<代号>.json`** 保存 Poppler 原始文字片段和字体，块的 `runs` 是同页片段的零基序号。

通信协议没有 R/S 条号，按章节和表格定位。代码示例保留原页裁切，检索文本不保证缩进。

技术评审（`RMUCA`、`RMULA`）复用同一格式：`source.kind` 为 `bbs`，一篇帖子对应一页，`post_id` 用于永久链接。块 ID 形如 `p1970940.b12`，块序号可能随官方编辑变化。版本号取快照中最晚的官方更新日期，格式为 `V年.月.日`；`base_pdf_md5` 绑定快照 JSON 文件的 MD5。

图、公式和部分表格的文本只是近似提取，跨页归属和单元格列归属由版面推断，关键数字请对照原页。

## 答疑快照

`python -m rm_hotfix.fetch_qa` 生成 `data/qa/latest.json`。顶层含面板标题、链接、UTC 抓取时间、总数和按公示编号降序排列的 `records`。

- 用 `id`（轻流 ID）跨快照关联，`number`（公示编号）只用于回查页面，可能随官方重排变化。
- 附件只保留文件名和去掉临时签名的路径。下载的图片按路径的 SHA-256 命名，存在 `data/qa/answer_images/`。
- 记录有新增、变化或消失时，旧快照移入 `history/`。

快照含提问者的学校和战队，只在本地保存，不进入仓库。

## 答疑变更

每条答疑一个文件，`data/changes/<赛季>/qa-<轻流 ID>.json`。一条答疑拆成若干**单元**，每个单元对应官方答复里的一个独立结论。

| 字段 | 约束 |
| --- | --- |
| `id` | `qa-<轻流 ID>`，与文件名一致 |
| `status` | `draft` / `published` / `withdrawn`，整条与各单元分别设置 |
| `event` | `RMUC` 或 `RMUL` |
| `qa` | 轻流 ID、公示编号、创建时间、原问题、原答复，不含提问者信息 |
| `qa_sha256` | `sha256((question + "\n" + answer).encode("utf-8"))` |
| `qa.source_sha256` | 仅在人工摘录时填写，按上式计算未摘录的完整公示摘要。外层 `qa_sha256` 仍校验公开的问答文本 |
| `units[].id` | 条内唯一，首次按 `u1`、`u2` 分配；编辑时同一语义单元保留原 ID |
| `units[].focus` | 编辑整理的子问题 |
| `units[].answer` | 官方答复中连续的原文片段 |
| `units[].start` | 该片段在 `qa.answer` 中的 Unicode 码点偏移，从 0 开始 |
| `units[].evidence` | 片段内的逐字引文 |
| `units[].kind` | 见下表 |
| `units[].primary_target` | 唯一的主要位置，用于正文批注和统计 |
| `units[].related_targets` | 最多两个参考位置，只提供跳转，不与主要位置重复 |

| `kind` | 含义 | 可发布 |
| --- | --- | --- |
| `clarification` | 解释现行规则或判定具体案例 | 是 |
| `under_review` | 官方仍在评估或预告调整，原文继续适用 | 是 |
| `amendment` | 官方明确宣布并已生效的修订 | 是 |
| `review` | 无法可靠定位、缺图、只有转引 | 否 |
| `skip` | 与规则无关 | 否 |

`review` 和 `skip` 单元的 `evidence` 为空、`primary_target` 为 `null`、`related_targets` 为空数组。

位置对象包含 `book`（手册代号）、`block`（块 ID）、`base_pdf_md5`（手册 `source.md5`）和 `target_sha256`（块的 `sha256`）。位置只能指向同赛项的手册或共用的 `RMU`、`RMUP`。

只有 `published` 的单元进入站点。**发布任何一个单元都会公开整个 `qa` 对象**。撤回只影响站点，Git 历史仍保留原文。

当引言含外链且下文保留完整问题时，可人工去掉这段引言，填写 `qa.source_sha256`。公开的提问须从行首连续保留至原文结束，答复须完整保留。使用 `publish --check --qa` 校验原文和摘录。附图登记使用未摘录的公示摘要，阅读器标明提问已摘录。

## 事件

事件 ID 为 `<赛季>-<来源>-rev<修订号>`，来源是 `qa-<轻流 ID>` 或 `manual-<代号>`，修订号从 1 连续递增。快照只记录对外公开的内容：答疑的编号、创建日期、问答摘要、答复摘要和已发布单元；手册的代号、版本和 MD5。事件类型及其对订阅的影响见[更新、订阅与统计口径](updates.md#事件类型)。

## 阅读版补充

每个原文块一个文件，`data/supplements/<赛季>/<代号>-<块 ID>.json`。

- `notes[]`：`tone` 为 `info`（释义）、`condition`（补充）或 `risk`（风险）；`text` 为整理后的陈述；`refs` 列出来源单元，格式为 `<公示编号>.<单元 ID>`，如 `142.u1`。
- `omitted[]`：未整理进 `notes` 的来源及原因。原因会公开，不要写私密信息。
- `fingerprint`：绑定手册版本、原文块、所属条款和完整来源集合。来源或原文变化后旧文件失效，构建拒绝沿用。

该块所有已发布单元必须在 `notes[].refs` 或 `omitted[].ref` 中恰好出现一次。

## 登记表

| 文件 | 内容 |
| --- | --- |
| `data/coverage/<赛季>.json` | 公示快照的抓取时间、总数，以及 `pending`、`doubtful`、`awaiting`、`skipped`、`partial`、`unreviewed` 各分类的公示编号 |
| `data/pending/<赛季>.json` | 本站待核实条目：标题、核实类型、待核问题、原问答、相关手册 `book`（未定时为 `null`）。原问含外链等不宜公开的内容时只取连续摘录并设 `excerpt: true` |
| `data/doubts/<赛季>.json` | 疑惑答复：`empty`、`unclear` 记录整题原问答；`partial` 只记录编号和一段逐字引文 `excerpt` |
| `data/diagrams/<赛季>.json` | 可公开展示的答疑附图：编号、提问 / 答复侧、序号、说明、关联单元、问答与路径摘要 |
| `data/conflicts/<赛季>.json` | 冲突答复：稳定的 `id`、标题、说明、状态，以及至少两条来自不同答疑的来源 `<事件 ID>#<单元 ID>`；已澄清时另有 `resolution` |
| `data/effects/<赛季>.json` | 正式生效变动 `effects` 与排除记录 `excluded` |

分类含义和计数规则见[更新、订阅与统计口径](updates.md)。

### 生效变动

一项能单独改变参赛方合规结论的要求变化记为一条 `effects`：

```json
{
  "effect_id": "2027-effect-001",
  "title": "重量上限调整",
  "competitions": ["RMUC"],
  "primary": {"book": "RMU", "md5": "<手册 MD5>", "block": "S1"},
  "before": "上限为 18 kg",
  "after": "上限为 20 kg",
  "effective_on": "2026-12-20",
  "reviewed_on": "2026-12-22",
  "basis": "答复明确当日生效，后续手册确认同一上限",
  "sources": [
    {"source": "2027-qa-1-rev1#u1", "quote": "现已生效"},
    {"source": "2027-manual-RMU-rev2", "block": "S1", "quote": "上限为 20 kg"}
  ]
}
```

- 新增要求时 `before` 为 `null`，取消要求时 `after` 为 `null`。
- 只有确认已生效但日期不详时，`effective_on` 才为 `null`。尚未生效的预告不登记。
- 来源须指向不可变的事件修订和单元；引用手册时另需 `block`。每条 `quote` 须逐字出现在来源中。
- 同一要求的后续说明追加到原记录的 `sources`，沿用首次的 ID 和生效日。
- 确认不影响合规结论的来源（例如只调整版式）写入 `excluded`，附 `source` 和 `reason`。

## 迁移记录

新版手册到达时，`python -m rm_hotfix.migrate` 生成迁移清单，维护者逐单元填写结论后存为 `review.json`。每个单元记录旧位置、新位置、结论 `state` 与新位置的逐字引文 `quote`：

| `state` | 含义 |
| --- | --- |
| `incorporated` | 新版正文已完整写入，`coverage` 标明是新版写入还是旧版已有 |
| `partial` | 部分写入，`remaining` 记录仍适用的连续答复片段 |
| `supplemental` | 新版未写入，原答复仍适用 |
| `superseded` | 有明确依据表明旧结论已失效 |
| `unresolved` | 条文冲突、定位不唯一或时效不明，待核对 |

旧版与问答身份字段不可修改。保留补充但减少了关联位置时，用 `removed_basis` 说明理由。
