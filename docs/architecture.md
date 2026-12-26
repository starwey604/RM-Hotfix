# 架构

RM-Hotfix 由三部分组成：采集与草稿生成在私有环境运行，新增答疑经 Codex 终审后由程序提交到 Git，历史变更由维护者处理，CI 只读取仓库里已批准的数据，离线构建静态站。

```mermaid
flowchart LR
  subgraph 私有环境
    A["采集<br/>轻流答疑 · 资料中心 PDF · BBS 技术评审"] --> B["草稿<br/>本地检索 + DeepSeek"]
    B --> C["复核单<br/>review.md"]
  end
  C --> D["新增由 Codex 终审，历史编辑交维护者"]
  D --> E["Git 仓库<br/>变更 · 事件 · 登记表"]
  E --> F["CI 离线构建<br/>解析手册 · 校验 · 预渲染"]
  F --> G["Cloudflare Workers<br/>静态站 · RSS"]
```

几条贯穿全局的约束：

- **构建可复现**。手册版本由 `data/manuals/<赛季>/manifest.json` 固定，PDF 原件存于 Git LFS。构建不访问网络，同一提交总是得到同样的站点。
- **答疑只自动收录新增内容**。Codex 给出结构化决定，程序核验原文与手册位置再提交。无法确认的题进入本站待核实。旧答疑不自动修改或撤回。BBS 文章更新时检查旧答疑能否沿用，仅迁移兼容引用。
- **引用可追溯**。每条批注绑定手册 PDF 的 MD5 和原文块的 SHA-256；手册换版或原文变化时，校验会阻止发布，直到重新定位。
- **事件只追加**。每次对外可见的变化都在 `data/events/` 记录一个不可变事件，更新动态页和 RSS 都由事件生成。

## 模块

| 环节 | 模块 | 作用 |
| --- | --- | --- |
| 采集 | `fetch_qa` | 抓取轻流答疑公示，保留有变化的历史快照 |
| | `fetch_manuals` | 从资料中心查找并下载手册 PDF，生成清单 |
| | `fetch_bbs` | 抓取 BBS 技术评审正文与评分表 |
| 解析 | `pdf_assets` · `parse_books` · `layout` | 提取 PDF 版面，结构化为章节、条款、表格和图片，渲染原页 |
| | `build` | 一键重建：解析现行与历史手册，再调用 `publish` |
| | `history` · `compare` · `versions` | 解析历史版本，逐条对齐，生成 `/versions` 数据 |
| 草稿 | `retrieval` · `embeddings` | 关键词检索、可选向量检索与引用冲突检查 |
| | `agent` · `triage` · `vision` | 调用 DeepSeek 生成变更草稿，分流到重点 / 常规复核 |
| | `review` · `review_report` · `backfill` | 批量生成私有复核队列和 Markdown 复核单 |
| | `bbs_sync` | 比对技术评审原帖、核实关联答疑、迁移引用和发布文章事件 |
| | `daily` · `final_review` · `delivery` | 每日采集、终审、校验、推送和交接 |
| | `supplements` | 生成阅读版补充草稿，并在发布时编译已复核的补充 |
| | `migrate` | 新版手册到达时，规划已发布答疑的迁移 |
| 发布 | `publish` | 校验全部发布数据，生成前端静态数据 |
| | `events` | 预览并追加发布事件 |
| | `updates` · `statistics` | 由事件生成更新动态、RSS 和统计数据 |
| | `effects` · `coverage` · `answers` · `conflicts` | 生效变动、收录清单、疑惑答复与附图、冲突答复 |
| 评测 | `evaluate` · `evaluate_triage` | 对照固定参考集离线评分 |

## 阅读器

前端位于 `apps/web/`。发布时，[reader_assets.py](../rm_hotfix/reader_assets.py) 从已校验的手册和答疑生成 `data/books/reader/`。公共目录包含各册入口、版本和来源，正文与答疑按册分别打包。完整的公开 JSON 仍位于 `data/assets/data/`。

Vite 预渲染全部页面。浏览器首次打开阅读页时只加载当前册正文和对应答疑，同册翻页复用已解析的数据。跨册引用带有目标地址和标签，打开链接时再加载目标手册。书签只补齐收藏涉及的手册正文，全文搜索补齐所有正文。打开 AI 答疑时才需要全部手册和答疑。

现行手册的移动端原页、封面、正文图表和侧栏缩略图使用预生成的 WebP。放大时使用高清原页 JPG。官方答疑附图通过 Worker 的 `/qa-image/*` 跳转到轻流原图，站点本身不存储这类附图，详见[部署](deployment.md#答疑附图跳转)。

## AI 答疑

AI 答疑完全在浏览器中运行，站点没有服务端参与。

- **检索**：[`corpus.ts`](../apps/web/src/ask/corpus.ts) 与 [`search.ts`](../apps/web/src/ask/search.ts) 读取与阅读器相同的已发布 JSON，按需建立 BM25 索引（中文二元字组、英文与编号、术语别名），并利用已复核的问点关联在手册和答疑之间互相补充。默认覆盖当前赛季全部手册、技术评审和已收录答疑；限定赛项时保留两本共用手册。不读取图片、历史版本和草稿。
- **模型**：[`agent.ts`](../apps/web/src/ask/agent.ts) 通过 AI SDK 调用 DeepSeek，固定 `deepseek-flash` 并开启高强度思考。只发送当前问题、最近最多六条对话和检索到的资料。模型可调用的工具（搜索手册与答疑、查条款、查整题、读上下文、查冲突）都在本地只读执行，不能访问任意 URL。每题最多三次请求，超时三分钟，不自动重试。
- **引用**：[`panel.tsx`](../apps/web/src/ask/panel.tsx) 只接受本轮检索实际返回的资料编号，并生成阅读器链接；没有引用或引用越界时显示提示。
- **密钥**：用户自己的 DeepSeek API Key 保存在浏览器本地（`localStorage`），不会发送到本站，可随时在面板中清除；对话记录只保存在页面内存中，刷新即清除，费用由用户账户承担。
- **MCP 与 `llms.txt`**：Worker 在 `/mcp` 提供无状态公开只读 Streamable HTTP MCP 服务（[`server.ts`](../apps/web/src/mcp/server.ts) 与 [`http.ts`](../apps/web/src/mcp/http.ts)），复用同一套 [`corpus.ts`](../apps/web/src/ask/corpus.ts) BM25 检索核心，从静态资源 `data/mcp-corpus.json` 按需加载语料并在 Isolate 内存缓存。对外暴露 `get_overview`、`search_rules`、`search_qa`、`get_rule`、`get_qa`、`get_section`、`get_conflicts` 七个只读工具，不调用任何大模型。构建期同时生成静态 `/llms.txt`。AI 答疑面板内置 [`mcp-guide.tsx`](../apps/web/src/ask/mcp-guide.tsx) 提供「发给 Agent」提示词、各客户端命令/JSON 配置与连通性测试。

实测表现见[评测](evaluation.md#ai-答疑)。

## 数据目录

| 路径 | 内容 | 是否入库 |
| --- | --- | --- |
| `data/manuals/<赛季>/` | 手册清单与 PDF 原件 | 清单用 Git，PDF 用 LFS |
| `data/bbs/<赛季>/` | 技术评审快照 | 是 |
| `data/changes/<赛季>/` | 已复核的答疑变更，每条答疑一个文件 | 是 |
| `data/events/<赛季>/` | 发布事件 | 是 |
| `data/supplements/<赛季>/` | 阅读版补充，每个原文块一个文件 | 是 |
| `data/coverage/` · `data/pending/` · `data/doubts/` · `data/diagrams/` · `data/conflicts/` · `data/effects/` | 收录清单、待核实、疑惑答复、附图、冲突答复、生效变动登记表 | 是 |
| `data/migrations/<赛季>/` | 已复核的历史换版迁移样本 | 是 |
| `data/qa/` | 答疑快照与附图 | 否（本地） |
| `data/books/` · `data/assets/` | 解析结果与前端静态数据 | 否（构建生成） |
| `.cache/` | 草稿、复核批次、几何与向量缓存 | 否（本地） |

各文件的字段见[数据格式](data-model.md)。
