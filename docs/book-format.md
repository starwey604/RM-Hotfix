# RM-Hotfix 文档格式 v1

每份 PDF 对应一份 UTF-8 JSON，使用 [JSON Schema 2020-12](../schemas/book-v1.schema.json) 校验。原始材料保存在 [manuals/2027](../data/manuals/2027/)。本次基于官方中文版 V1.0.0，未修改官方条文。

| 文件 | PDF 页数 | 目录节点 | 编号条款 | 判罚 | 表格片段 | 图片片段 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `RMUC.json` | 144 | 129 | 64 | 64 | 74 | 72 |
| `RMUL.json` | 68 | 91 | 47 | 47 | 36 | 27 |
| `RMU.json` 制作规范 | 91 | 79 | 160 | 0 | 32 | 62 |
| `RMUP.json` 通信协议 | 85 | 49 | 0 | 0 | 118 | 2 |

跨页或分类行可以将一个表拆成多个片段。表格片段总计包含 4,089 个单元格，包含 105 个优先展示原版裁切的复杂片段。所有 292 个图表标题都有匹配的图或表。图片片段数还包含无图号的图片。

通信协议没有 R/S 编号的条款。其 96 个 PDF 书签中，49 个作为章节，47 个表题可在阅读器的表格标签页定位。通信协议中的代码示例保留原页裁切供阅读，检索文本不保证代码缩进。

## 如何读取

在仓库根目录运行 `python -m rm_hotfix.build` 后，以下文件均相对于 `data/books/`。

- 文档的 `id` 包含赛季、赛项或共享手册代号、版本和 PDF 摘要。块与章节 ID 在所属文档内唯一。外部引用请组合文档 ID 和块 ID。正文摘要用于校验引用，换版后需重新匹配。
- `sections` 是按书签顺序排列的树，`parent` 指向父节点。标题和级别来自 PDF 书签，`page` 从 1 开始，`bbox` 对应正文标题。
- `pages` 按文件顺序排列。封面的 `pdf_page` 为 1，`printed_page` 为空。印刷第 28 页在 PDF 第 29 页。图片路径相对 `data/assets/`，前端可将此目录作为静态资源根目录。
- `blocks` 记录原页内阅读顺序。每块有类型、文本、所属章节、矩形、文字片段索引和文本 SHA-256。矩形为左、上、右、下，单位为近似 PDF 点，左上角为原点。图和部分公式只保留视觉含义，不能仅依赖其文本。封面标题来自附件文件名。页眉、页脚不计入正文。
- `layout/<代号>.json` 保存字体和 Poppler 原始文字片段。每块的 `runs` 指向同页 `runs` 的零基序号。每个原始片段按左、上、宽、高、字体 ID、文字排列。原始片段的宽高与块的右下坐标有区别。
- `rules.R31` 等索引含起始页、章节、首段正文 `body`、判罚 `penalty` 和有序块引用 `blocks`。首段跨页时拼接续段。要取得完整上下文，请按引用读取列表、提示和表格等从属内容。归属范围按相邻编号和章节边界推断，需结合原页复核。同名编号在 RMUC、RMUL 中独立。
- `continues` 是推断出的上一页前段 ID。表格按行存储单元格，`col` 从 0 开始，`rowspan` 和 `colspan` 表示覆盖格数。合并单元格只记录左上格。复杂公式、含图片或列间文本混合的表格、流程图等使用 `facsimile` 标注，按来源坐标呈现。表格的列归属、公式上下标和图中标注需要按原页核实。封面、封底和原书目录按整页呈现。

例如从根目录打印一项规则及其完整上下文。

```python
import json
from pathlib import Path

book = json.loads(Path("data/books/RMUC.json").read_bytes())
rule = book["rules"]["R31"]
blocks = {b["id"]: b for page in book["pages"] for b in page["blocks"]}
print(rule["body"], rule["penalty"])
for key in rule["blocks"]:
    print(key, blocks[key]["type"], blocks[key]["text"])
```
