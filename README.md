# RM-Hotfix

RoboMaster 规则手册阅读器。把官方 PDF 手册解析成可检索、可追溯的结构化数据，把轻流公示的官方答疑按问点挂到对应条款下，并提供更新动态、RSS 订阅和统计。

线上站点：<https://rmhotfix.tech>

> [!NOTE]
> 本项目为非官方整理。规则与判罚以 [RoboMaster 资料中心](https://bbs.robomaster.com/wiki/20204847) 和[官方答疑公示](https://qingflow.com/appView/g79clgn1kk02/shareView/g79clh9dkk02)为准。

## 功能

| 功能 | 说明 |
| --- | --- |
| 手册阅读 | 比赛规则、制作规范、通信协议、参赛手册与技术评审；原页与阅读版切换；条款直链；全文搜索（Ctrl+K / ⌘K）；本地书签 |
| 答疑批注 | 官方答疑按问点挂在主要条款下，附原文和公示链接；阅读版另有编辑整理的「释义 / 补充 / 风险」提示 |
| 更新动态 | `/updates`，按赛项和手册筛选新增答疑、答复修改、撤回和手册换版 |
| RSS | `/rss.xml` 及按赛项、手册拆分的订阅源，见[订阅地址](docs/updates.md#订阅源) |
| 统计分析 | `/stats`，每周动态、章节分布、热门条款、正式生效变动 |
| 异常答疑 | `/conflicts`，本站待核实、疑惑答复、冲突答复 |
| 历史版本 | `/versions`，同赛季两版手册的逐条对比与答疑迁移样本 |
| AI 答疑 | 浏览器本地检索；填写自己的 DeepSeek API Key 后可生成带引用的回答 |
| MCP 服务 | `/mcp`（Streamable HTTP 公开只读）与 `/llms.txt`，可在 AI 答疑面板一键接入 Claude Code、Cursor、Codex 等本地 Agent |

## 收录说明

站点只收录官方答疑公示中有明确结论的问点。新增答疑由 DeepSeek 起草、Codex 终审，程序校验后自动发布。无法确认的题列入「本站待核实」。同一问点只计一次。每条公示归入下列一类：

| 分类 | 含义 |
| --- | --- |
| 已收录 | 至少一个问点已挂到手册或技术评审的具体位置 |
| 部分收录 | 已收录，但仍有问点待补证 |
| 疑惑答复 | 官方答复为空，或明确表示未理解、需补充材料 |
| 待官方明确 | 只有建议、转引或尚未给出判定 |
| 本站待核实 | 已有答复，本站需核对图示、适用条件或版本 |
| 已跳过 | 重复提交、技术支持、进度咨询等不涉及规则的内容 |
| 待复核 | 已采集，尚未复核 |

各类当前数量见站点「更新动态」页。分类清单保存在 [`data/coverage/`](data/coverage/)，维护方法见[维护手册](docs/maintaining.md#收录清单)。在更新动态的搜索框输入 `#编号` 可查看单条公示的收录状态；对「本站待核实」的条目，欢迎按[贡献指南](CONTRIBUTING.md)提交核实依据。

## 快速开始

需要 Git LFS、Python 3.12、Poppler（提供 `pdftohtml`）。前端另需 Node.js 26、pnpm 12，浏览器测试需要 Chromium。

```sh
git lfs install --local
git lfs pull

python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m rm_hotfix.build        # 解析手册，生成 data/books/ 与 data/assets/
python -m unittest

pnpm --dir apps/web install --frozen-lockfile
pnpm --dir apps/web dev          # 本地开发
pnpm --dir apps/web build        # 静态预渲染
pnpm --dir apps/web test         # 浏览器测试，Chromium 路径可用 CHROMIUM 指定
```

重建和测试全程离线，不需要模型密钥。读取解析结果的最小示例：

```python
import json
from pathlib import Path

book = json.loads(Path("data/books/RMUC.json").read_bytes())
rule = book["rules"]["R31"]
print(rule["body"], rule["penalty"])
```

## 文档

| 文档 | 内容 |
| --- | --- |
| [架构](docs/architecture.md) | 数据流、模块划分、目录结构 |
| [数据格式](docs/data-model.md) | 手册 JSON、答疑变更、事件和各类登记表的字段与约束 |
| [更新、订阅与统计口径](docs/updates.md) | 事件类型、RSS 订阅源、统计与异常答疑的计数规则 |
| [维护手册](docs/maintaining.md) | 采集、人工复核、发布、换版迁移 |
| [答疑草稿生成](docs/review-agent.md) | DeepSeek 草稿流程、检索方式、复核单 |
| [部署](docs/deployment.md) | Cloudflare Workers 静态站与 Cloud Run 每日采集 |
| [评测](docs/evaluation.md) | 草稿流程与 AI 答疑的评测方法和结果 |
| [MCP 场景验证](docs/mcp-benchmark.md) | 本地 Agent 接入 MCP 与原始 PDF/轻流的对照测试与复现方法 |
| [JSON Schema](schemas/) | 全部数据格式的机器可读定义 |

## 目录结构

| 路径 | 内容 |
| --- | --- |
| `rm_hotfix/` | Python：采集、PDF 解析、草稿生成、校验与发布 |
| `apps/web/` | 前端阅读器（React、TanStack Start、Vite、Tailwind CSS） |
| `schemas/` | JSON Schema |
| `data/` | 手册原件（LFS）、技术评审快照、已发布的答疑变更、事件和登记表 |
| `eval/` | 评测参考集与逐题评分 |
| `deploy/` | Cloud Run 每日任务的镜像与脚本 |
| `tests/` | Python 单元测试 |

## 许可

代码以 [ISC 许可证](LICENSE)发布。

官方手册 PDF、技术评审网页快照和答疑原文的权利归大疆 / RoboMaster 组委会及原作者所有（手册标注「© 2026 大疆 版权所有」），不在本项目许可证范围内。
