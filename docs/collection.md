# 数据采集

在仓库根目录执行下列命令。抓取结果会随时间变化。

## 答疑采集

采集[轻流公开的 RMU 2027 规则答疑公示面板](https://qingflow.com/appView/g79clgn1kk02/shareView/g79clh9dkk02)。无需登录。快照字段见 [QA Schema](../schemas/qa-v1.schema.json)。

```sh
python -m rm_hotfix.fetch_qa --answer-images
```

默认写入 `data/qa/latest.json`。可通过 `--output 目录` 指定其他目录。默认只抓取文本和附件元数据。`--answer-images` 仅下载答复图片，`--images` 下载提问和答复两侧图片用于私有复核。运行离线测试用 `python -m unittest tests.test_fetch_qa`。

## 数据和更新

- 顶层包含公示面板标题、原始链接、UTC 抓取时间、总数和 `records` 数组。按公示编号降序排列。用 `id` 跨快照关联，用 `number` 回查原页面。
- 每条记录保留学校、战队、赛事、问题来源、问题、反馈、置顶状态和两侧附件。空反馈保存为空字符串，置顶未填写时为 null。创建和更新时间采用轻流原始值，未附时区，不能据此推算修改次数。
- 附件保留文件名和去掉临时签名的路径，路径仅用于标识文件。启用图片下载时，图片另存为 `answer_images/<路径的 SHA-256 十六进制摘要>.<小写扩展名>`，摘要输入是对应的 `question_files[].path` 或 `answer_files[].path` 的 UTF-8 字节。支持 PNG、JPEG、WebP、GIF，单张上限 16 MiB。仅将核对后的图示加入[附图登记](workflow.md#轻流附图)。下载文件和临时链接都留在公开仓库之外。
- 每次重新抓取所有页面，以便发现旧答疑的修改。检测到新增、变化或本次未见的记录时，旧快照保留在 `history/`，按 UTC 抓取时间命名。本次未见可能源于视图筛选变化。两次抓取间发生又撤回的编辑无法还原。
- 抓取使用分享页的公开请求。先从 `ws/workspaceAndMemberInfo` 读取工作区及版本，核对 `apply/baseInfo` 的展示字段，再逐页请求 `apply/filter`。每页 50 条，页间等待 0.5 秒。轻流调整页面或字段后可能需要更新脚本。空列表、分页数量不符、重复 ID 等情况会中止，保留上次成功的快照。

## 统计口径

[更新统计与手册换版设计](updates.md)定义第一版指标、去重规则和新旧手册之间的单元迁移判定。

答疑数量、答疑记录变化数量、已生效的规则修改数量应分开统计。2026-12-20 的快照中，编号 539、541、566、574、615、661 的反馈完全相同。编号 655 说明某项要求仍在评估。后续合并手册时，建议按赛项、手册版本和条款关联原始答疑，单独标记待确认事项，核实生效依据后再统计正式改动。

## 官方手册同步

从 [RoboMaster 资料中心](https://bbs.robomaster.com/wiki/20204847) 自动发现 RMUC、RMUL 赛季页面，分别查找正式中文版比赛规则手册、参赛手册和机器人制作规范手册，并从独立的 [RMU 通信协议页面](https://bbs.robomaster.com/wiki/20204847/1969151?source=7) 获取协议。手册同步和答疑采集都只依赖 Python 标准库。

```sh
# 仅查看最新赛季的版本和直链，不下载
python -m rm_hotfix.fetch_manuals --list

# 下载并校验最新赛季的 PDF，生成本地清单
python -m rm_hotfix.fetch_manuals

# 固定赛季，和 RMU 2027 答疑配套使用
python -m rm_hotfix.fetch_manuals --season 2027
```

- 默认按资料中心目录的最高赛季年份查找。若新赛季只发布了部分文件，脚本会报错，避免混用不同赛季。可用 `--season` 指定已发布的赛季。
- 按附件名称、赛事和手册种类筛选，按三段版本号数值选择最高版本，同版本取文件名日期最新的一份。范围不含英文版和前瞻版。自 2027 赛季起同时采集 RMUC、RMUL 正式参赛手册，按赛项分别维护。自 2026 赛季起，资料中心应包含独立的 RMU 通信协议页，缺失时停止更新。资料中心页面结构和文件命名变化可能需要调整脚本。
- 默认清单位于 `data/manuals/<赛季>/latest.json`，可用 `--output` 更换根目录。用 `manuals` 中的 `event` 和 `kind` 查找对应赛项的 `rules`、`participant` 或 `specs`。通信协议使用 `event=RMU` 和 `kind=protocol`，解析器与答疑的手册代号为 `RMUP`，供两赛项共用。每条提供官网页、PDF 地址、版本、日期、该页列出的版本号、文件大小、MD5 和相对清单的文件路径。
- 脚本按资料中心提供的大小、MD5 和 PDF 文件头校验下载，复用已校验的本地文件。清单变化时归档旧清单并保留旧 PDF。首次运行只下载各类最新版。清单的 `saved_at` 表示清单写入时间，不代表手册生效时间。

### 技术评审网页

```sh
python -m rm_hotfix.fetch_bbs --season 2027
diff -ru data/bbs/2027 .cache/bbs/2027
```

从资料中心目录发现对应赛项的帖子，排除规则文件下载页。逐篇核对编号和标题，忽略空帖与仅含「后续更新」的占位帖。输出[结构化正文和表格](book-format.md#bbs-技术评审)，无需登录。默认只写入 `.cache/bbs/<赛季>/`。可用 `--output` 指定其他根目录。

核对新增、下线、时间戳与正文后，将需要更新的快照复制到 `data/bbs/2027/`，在 `rm_hotfix/layout.py` 更新对应的摘要。先在独立工作区解析新资料，按[换版流程](updates.md#新手册到达时)检查受影响的答疑、补充和事件。日常离线构建只读已固定快照。

### 指定历史版本

```sh
python -m rm_hotfix.fetch_manuals --season 2026 --version V1.0.0
python -m rm_hotfix.fetch_manuals --season 2026 --version V1.1.0
python -m rm_hotfix.fetch_qa --season 2026
```

指定版次时，要求各册都有该版本，缺失时停止。下载写入 `data/manuals/2026/versions/<版本>/`，保留已有的最新清单、历史清单和 LFS 原件。历史公示使用独立的字段映射与 `.cache/qa/2026/`，默认采集仍使用 2027。见[历史样本与迁移复核](updates.md#第三阶段使用指南)。

### 从最新手册切换解析版本

`latest.json` 记录在线同步结果，`manifest.json` 固定当前解析版本。同步不会改动后者。准备支持新版本时，先保留旧版 PDF，比较两份清单的文件摘要、赛项和发布日期。核对并调整以下内容后再更新固定清单。

- `rm_hotfix/layout.py` 中的版本摘要和编号范围。
- `rm_hotfix/parse_books.py` 中的目录页、流程图坐标和跨页表格处理。
- `tests/` 中的页数、章节、条款、判罚和人工标注引用。

重新构建并运行测试。新增 PDF 使用 Git LFS，提交前用 `git lfs ls-files` 核对。
