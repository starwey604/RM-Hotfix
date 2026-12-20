# RM-Hotfix

将 RoboMaster 中文规则手册解析为可检索、可追溯的 JSON，在对应条款和表格下展示可追溯的[答疑补充](docs/supplements.md)。2027 赛季收录 RMUC、RMUL 比赛规则、机器人制作规范和通信协议 V1.0.0，以及两本参赛手册 V1.1.0。六册共 453 页、413 个目录节点、289 个编号条款。另收录 [BBS 技术评审](docs/collection.md#技术评审网页) 9 篇、19 张表。

[服务器到前端的发布流程](docs/workflow.md) · [Cloudflare Workers 自动部署](docs/workflow.md#cloudflare-workers-自动部署) · [人工复核指南](docs/review.md) · [Cloud Run 每日任务](docs/cloud-run.md) · [实测结果](eval/2027/README.md) · [手册数据格式](docs/book-format.md) · [采集和更新](docs/collection.md) · [更新统计与换版设计](docs/updates.md) · [手册 Schema](schemas/book-v1.schema.json) · [答疑快照](schemas/qa-v1.schema.json) · [单元级注释](schemas/change-v3.schema.json)

## 收录说明

[官方公示](https://qingflow.com/appView/g79clgn1kk02/shareView/g79clh9dkk02)按快照实有条目计数。一个问点已收录就计一条，同题不重复计数。2026-12-20 公示 760 条，收录 680 条。其余 80 条包括整题疑惑 16 条、待官方明确 19 条、本站待核实 21 条和[已跳过 24 条](docs/skipped-sources.md)（如重复提交或技术支持）。

「异常答疑」集中展示本站待核实、疑惑答复（无正文或官方要求补充说明）和冲突答复。仅部分问点有疑惑的仍计入收录，冲突按争议点分组。在更新动态输入 `#编号` 可查收录状态，也可[提交核实依据](CONTRIBUTING.md)。

## 复核一批答疑

DeepSeek 生成草稿和 Markdown 复核单，维护者对照手册逐题决定是否发布。已有批次时，直接打开 `.cache/review/<批次名>/review.md`，按[人工复核指南](docs/review.md)记录意见。指南末尾也有首次安装和三题试跑步骤。

## 本地重建

需要 Git LFS、Python 3.12 和 Poppler 提供的 `pdftohtml`。在仓库根目录执行以下命令。已下载 LFS 原件并安装依赖后，重建和测试可离线运行，无需 Node.js 或模型服务。

```sh
git lfs install --local
git lfs pull
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m rm_hotfix.build
python -m unittest
```

例如读取 RMUC 的 R31 条文和判罚。

```python
import json
from pathlib import Path

book = json.loads(Path("data/books/RMUC.json").read_bytes())
rule = book["rules"]["R31"]
print(rule["body"], rule["penalty"])
```

## 前端阅读器

完成数据重建后，在仓库根目录执行以下命令。前端使用 React、Vite、TanStack Start 静态预渲染、shadcn/ui、Base UI 和 Tailwind CSS 4。项目使用 Node.js 26 和 pnpm 12 在本地验证。

```sh
pnpm --dir apps/web install --frozen-lockfile
pnpm --dir apps/web dev
```

首页展示 RMUC 比赛规则手册封面。左右滑动顶部导航可切换手册和评审原帖。按 Ctrl+K 或 ⌘K 搜索全部资料，点击条款编号即可打开可分享的独立链接。方向键翻页，数字输入框按印刷页码跳转，比赛规则、制作规范和通信协议从 0 开始，参赛手册从 1 开始。书签按浏览器和手册版本保存在本地。

| 示例路径 | 展示内容 |
| --- | --- |
| `/updates` | 更新动态、基础统计、历史答疑和 RSS 订阅 |
| `/versions` | [2026、2027 历史版本对比](docs/updates.md#第三阶段使用指南)、原页核对与答疑迁移样本 |
| `/stats` | 每周动态、活动日历、答疑分布、变动排行、生效依据和异常答疑 |
| `/conflicts` | 异常答疑，默认显示本站待核实条目，支持按赛项和手册筛选 |
| `/conflicts#conflicts` | 冲突答复、后续澄清和对应条款 |
| `/conflicts#doubts` | 疑惑答复，分整题和部分问点，可直达 `/conflicts#qa-634` |
| `/2027/specs/rules/S145?qa=102` | 在阅读版补充或答疑栏查看轻流官方附图 |
| `/rss.xml` | 全部新发布的更新，首次导入的历史问答不推送 |
| `/2027/rmuc/pages/27?block=p28.b5&qa=142` | 表 3-7 下的起飞与通信补充，定位到答疑 #142 |
| `/2027/rmuc/rules/R31` | 超级对抗赛操作间规范和答疑 #580 |
| `/2027/rmul/rules/R31` | 高校联盟赛同编号条款及跨页判罚 |
| `/2027/rmuc-participant/pages/7?block=p7.b5&qa=40` | 超级对抗赛报名条件与主奖项范围 |
| `/2027/rmul-participant/pages/13?block=p13.b4&qa=38` | 联盟赛甲级队伍参赛资格 |
| `/2027/rmuc-assessment/posts/1971755?block=p1971755.b31&qa=292` | 空中系统完整形态考核评分 |
| `/2027/rmul-assessment/posts/1970940?block=p1970940.b12&qa=469` | 联盟赛制作规范展示与自定义终端 |
| `/2027/specs/rules/S153` | 机器人制作规范及关联答疑 |
| `/2027/protocol/pages/46?block=p47.b17` | 通信协议表 2-1，键鼠输入指令的 QoS 和频率 |
| `/2027/rmuc/pages/28?block=p29.b10` | 印刷第 28 页，定位到自定义终端段落 |

生产构建和本地静态预览使用以下命令。测试使用系统 Chromium，默认路径为 `/usr/bin/chromium`，也可以通过 `CHROMIUM` 指定。加上 `--layout` 会在禁用 JavaScript 的浏览器中逐页验证桌面和手机排版。测试截图保存在 `apps/web/.cache/shots/`。

```sh
pnpm --dir apps/web build
pnpm --dir apps/web test --layout
pnpm --dir apps/web preview
```

答疑附图由浏览器从轻流加载。Cloudflare Worker 仅为已登记图片解析临时地址并跳转。纯静态环境没有这个跳转服务，仍可查看正文和官方公示。[附图登记和部署](docs/workflow.md#轻流附图)

### AI 答疑

点击页面顶部的「AI 答疑」，或在目录搜索结果旁带入搜索词。无需密钥就能在浏览器本地查找本赛季已收录的手册、评审资料和答疑。默认搜索全部赛项，不自动附带当前页或选中文字。可手动限定 RMUC 或 RMUL，两者都包含共用制作规范和通信协议。

使用 AI 回答时，填写自己的 DeepSeek API Key。测试连接仅查询模型列表。发送后，浏览器把问题、近期对话及相关文字材料直接发给 DeepSeek，按个人账户计费。密钥和对话仅保存在页面内存中，可清除密钥或刷新页面。请使用独立密钥，只在信任的页面输入。

回答里的编号可跳回资料原文，重新打开「AI 答疑」可继续对话。涉及检录、处罚或图示时请核对原件。模型能引用真实条文，仍可能误判适用条件。详见[检索方式与实测](eval/2027/ask.md)。

## 目录与版本管理

| 路径 | 用途 | 纳入 Git |
| --- | --- | --- |
| `apps/web/` | 阅读器源码、静态构建配置、pnpm 锁文件和浏览器测试 | 是 |
| `rm_hotfix/` | 轻流答疑、手册下载、PDF 版面提取、结构解析与构建入口 | 是 |
| `schemas/` | 版本化 JSON Schema，供数据生产者和前端共用 | 是 |
| `data/manuals/2027/` | [固定清单](data/manuals/2027/manifest.json)与[参赛手册历史清单](data/manuals/2027/history.json) | 清单用 Git，8 份 PDF 用 LFS |
| `data/bbs/2027/` | 两个赛项的技术评审正文与评分表快照 | 是 |
| `data/manuals/2026/` | [历史清单](data/manuals/2026/history.json)与两版四册原件 | 清单用 Git，8 份 PDF 用 LFS |
| `data/migrations/2026/` | 按[单元迁移格式](schemas/migration-v1.schema.json)核对的历史样本 | 是 |
| `eval/2027/` | 参考标注、逐题评分和实验报告 | 是 |
| `.cache/review/` | 分阶段响应、复核队列和本地审阅意见 | 本地 |
| `tests/` | 采集与全书完整性测试，含人工确认的答疑定位摘要 | 是 |
| `docs/` | 数据格式、采集、版本迁移说明 | 是 |
| `data/changes/2027/` | 经过校验的答疑关联，每条答疑一个 JSON | 是 |
| `data/coverage/2027.json` | [收录说明](#收录说明)，公示总数、采集时间和按状态归类的公示编号 | 是 |
| `data/pending/2027.json` | 待核实的公开问答与需要补充的依据 | 是 |
| `data/doubts/2027.json` | [疑惑答复登记](docs/updates.md#疑惑答复)，整题原文及复合题引文 | 是 |
| `data/diagrams/2027.json` | 经复核的附图来源、问点、说明和摘要 | 是 |
| `data/conflicts/2027.json` | [冲突答复登记](docs/updates.md#冲突答复)，按争议点关联答疑版本和单元 | 是 |
| `data/supplements/2027/` | [阅读版答疑整理](docs/supplements.md)，按主要位置合并并关联问答单元 | 是 |
| `data/events/2027/` | 只追加的公开事件，每次发布一个[版本化快照](schemas/event-v1.schema.json) | 是 |
| `data/effects/2027.json` | [生效变动与排除记录](schemas/effects-v1.schema.json)，按独立要求去重 | 是 |
| `data/qa/` | 答疑快照、历史版本和反馈图片 | 本地 |
| `data/books/` | 按手册输出的 JSON 和 `layout/` 原始文字片段 | 本地重建 |
| `data/assets/` | 前端静态数据、发布索引与原页 JPEG | 本地重建 |
| `.cache/geometry/` | 书签、表格线和图片坐标缓存 | 本地重建 |

每条答疑可以拆成多个单元，每个发布单元有一个主要位置和最多两个参考位置。主要位置显示注释，参考位置仅提供跳转。阅读器按公示编号分组展示已发布单元及完整问答。

前端只依赖已发布的 `data/assets/`，日常审核通过后，用 `python -m rm_hotfix.events` 预览，核对后加 `--write` 追加事件。运行 `python -m rm_hotfix.effects` 查看待核对来源，按[生效变动复核流程](docs/updates.md#第二阶段使用指南)更新统计依据。将变更、事件和本次复核过的生效记录一起提交。首次推送前按[自动部署指南](docs/workflow.md#cloudflare-workers-自动部署)配置两个 Actions Secrets 和站点根地址 `RM_HOTFIX_SITE_URL`。推送到 `main` 后，GitHub Actions 从已提交的数据构建网页与十个 RSS 源，通过测试后自动部署到 Cloudflare Workers。参见[事件发布与订阅](docs/updates.md#第一阶段使用指南)。

## 当前边界

- 正文、判罚、插图和复杂表格都保留原页坐标。跨页归属和表格单元格由版面推断，请对照原件核实关键数字与公式。
- 采集器可独立运行。线上 `latest.json` 与入库的 `manifest.json` 分离，避免上游发布新版时改变既有构建结果。
- 本项目为非官方整理。原始手册来自 [RoboMaster 资料中心](https://bbs.robomaster.com/wiki/20204847)，答疑来自[公开面板](https://qingflow.com/appView/g79clgn1kk02/shareView/g79clh9dkk02)。代码尚未指定开源许可证，官方材料与第三方内容的权利归各自权利人。公开发布前请分别确认代码许可和资料再分发范围。
