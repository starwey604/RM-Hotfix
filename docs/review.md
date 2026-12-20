# 答疑人工复核指南

收到批次后，直接用支持 Markdown 预览的编辑器打开批次目录里的 `review.md`。阅读复核单无需安装 Python，也无需任何 API key。生成批次的人见[首次安装与试跑](#首次安装与试跑)。

## 先核对材料

- 核对批次名、赛季、手册版本与交接的快照。先看重点组 `focus`，再看常规组 `quick`。两组都要审，包括模型建议跳过的题。若队列题数与交接不符或本次命令失败，先查明原因。
- 每题先读原问题和官方答复，再核对模型建议。点击标题下的链接可看 `cases/<公示编号>.json`。其中 `judgments` 记录各轮判断，片段编号从 1 开始。`change` 是候选批注。附件题或缺正文时可能没有草稿，按轻流 ID 回查原始材料。
- 在对应版本的阅读器或 PDF 中查条号、印刷页和原文。复核单只列手册摘录。表头、判罚、例外、跨页内容与引用的其他章节都可能改变结论。历史答疑要核对赛项和对象，不能代替本题的官方引文。

## 逐单元作决定

1. **核范围。** 确认赛项、机器人、部件、比赛阶段和行为。报名、获奖和评审要求也在收录范围内，只有转引时先核对被引答复。一个答复涉及多个独立要求时逐项处理，条件、否定和例外要跟着主结论。
2. **核位置。** 首选同一对象和行为的具体条款或表格。比赛规则 RMUC、RMUL 与参赛手册 RMUCP、RMULP 可能有相同条号，考核细则查相应的 RMUCA、RMULA 原帖及表格，另查共用制作规范 RMU、通信协议 RMUP。只保留有独立查阅价值的参考位置。
3. **核时效。** 区分解释、官方仍在评估、明确生效的修订。遇到“将更新”或“以新版为准”时，单独核实现在能否执行。新版手册到达时按[换版复核](updates.md#新手册到达时)操作。
4. **核原文。** 子问题可以整理，答复片段必须连续且逐字相符。检查是否漏答或概括过度。例如 #760 可以使用交换机，但还要写清硬件须满足规范，与官方 RJ45 接口通信须遵守通信协议。

在批次目录里另建 `decisions.md`，按下表记录。批处理重跑会刷新 `review.md`，不会读取或覆盖人工意见。跨快照以轻流 ID 为准。没有草稿时单元填“整题”。

| 轻流 ID / 公示编号 / 单元 | 决定 | 手册版本、条号或页码 | 官方引文与理由 | 修正内容或待补材料 |
| --- | --- | --- | --- | --- |
|  | 通过 / 修正 / 跳过 / 待补证 |  |  |  |

通过的单元可以准备发布。修正后再核对一次。跳过项记录原因，避免重复送审。缺图、引用不符、条文冲突或生效时间不明的单元保留待办。交接时汇总四类数量，核对是否覆盖全部题。复核单、快照、附件和人工意见可能含个人信息，均留在私有存储。

## 维护者发布清单

1. 先对照最新快照和当前手册，确认审阅后输入没有变化。只把已审核的 `change` 内容整理到 `data/changes/2027/qa-<轻流 ID>.json`。保留已有单元 ID，按[变更文件说明](workflow.md#2-变更文件)核对摘要、偏移和引文。仅将已批准单元和整条状态设为 `published`。**发布任何一个单元都会公开完整问答**，先检查全文是否适合公开。不要复制整份复核包。
2. 按[事件发布规则](updates.md#第一阶段使用指南)区分新增、历史补录、答复编辑和撤回。下例适用于全部为新增的批次。预览会覆盖全仓，确认没有意外条目才执行写入。

```sh
python -m rm_hotfix.events --qa data/qa/latest.json
python -m rm_hotfix.events --qa data/qa/latest.json --write
python -m rm_hotfix.effects
```

3. 核对[已有生效记录](../data/effects/2027.json)。同一要求补充来源，独立变化才新增 ID。排除项写理由，有疑问先保留待核对。详见[生效变动复核](updates.md#第二阶段使用指南)。
4. 按[阅读版答疑补充流程](supplements.md)核对变动段落，复查来源、适用条件和颜色。遇到相反答复时，核对原问题的赛项、时间和条件，按[冲突答复](updates.md#冲突答复)登记争议或补录澄清。移除已失效的补充文件，按需加入本次批准的整理内容。
5. 按[收录清单维护](updates.md#收录清单维护)同步本次公示快照的采集时间、总数和各分类编号，随本次变更一起提交收录清单。对空正文、未理解或要求补充材料的原答核对[疑惑答复](updates.md#疑惑答复)，明确整题或部分问点。若需在前端展示示意图，再按[轻流附图](workflow.md#轻流附图)登记来源。
6. 运行以下校验。检查阅读器、动态和统计，确认无误后仅暂存本次批准的变更、对应新事件、行内补充、冲突登记和生效记录。用 `git diff --cached` 核对内容后提交并推送，确认远端接收后登记进度。

```sh
python -m rm_hotfix.publish --check --qa data/qa/latest.json
python -m rm_hotfix.publish
python -m unittest discover -s tests
git diff --check
git status --short
```

## 首次回填历史答疑

每日任务只对比监测基线，历史回填另用 [backfill](../rm_hotfix/backfill.py) 在本机运行。按公示编号升序选题，以轻流 ID 排除 `data/changes/2027/` 内已登记的记录。以下示例回填到 #746。已生成的历史记录必须按[历史补录](updates.md#第一阶段使用指南)处理，避免发出几百条新消息。

```sh
python -m rm_hotfix.backfill --batch history --through 746
# 检查题数和请求上限后才执行付费分析
python -m rm_hotfix.backfill --batch history --through 746 --workers 4 --live
```

有可信的同一快照旧批次时，可在预览与执行时都加 `--reuse experiment`。仅复用原文、手册版本、位置、引文和状态通过校验的草稿。复用前核实上下文和提示词版本，评测参考标注不参与判断。附图题进入重点组。若需模型读图，先按[图文复核流程](workflow.md#轻流附图)下载图片。文字旧稿不能替代本轮图文复核。并发数只控制同时运行的题数。失败后检查 `progress.json`，用相同参数显式续跑，已完成的题和已落盘的阶段可复用。输入变更时新建批次。

以命令成功结束为准。最终检查 `summary.json`、`queue.json` 和 `review.md`。总 token 含复用部分。AI 代审意见和待补材料保持私有，不能直接用作发布批准。

## 首次安装与试跑

在有仓库读取权限的工作区打开项目根目录。Linux 环境需要 Git LFS、Python 3.12（含 venv）以及 Poppler 的 `pdftohtml`。仅处理答疑时不需要 Node、浏览器和 Cloudflare 凭据。

```sh
git status --short --branch
git lfs install --local
git lfs pull
git lfs fsck --objects --pointers HEAD
git lfs ls-files
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-vectors.txt
python -m rm_hotfix.build
python -m unittest discover -s tests
```

确认 2027 的 6 份现行和 2 份历史 PDF 与 2026 的 8 份历史 PDF 均已下载，`git lfs ls-files` 的 16 行都标有星号。构建使用固定版本的 [manifest.json](../data/manuals/2027/manifest.json)，生成 `data/books/` 和 `data/assets/`。新会话重用工作区时，先激活虚拟环境。切换手册或解析器版本后重新构建。上游手册更新见[版本迁移](collection.md#从最新手册切换解析版本)。

### 验证检索，再试跑模型

下面的命令会下载并校验向量模型、抓取轻流快照、查找候选，再预览批次。它们不会调用 DeepSeek。

```sh
python -m rm_hotfix.embeddings
python -m rm_hotfix.fetch_qa
python -m rm_hotfix.agent 613 --retrieval hybrid
python -m rm_hotfix.review --batch run_001 170 374 760
```

检查 #613 的候选是否包含共用通信协议 RMUP。示例批次选择 #170、#374 和 #760，分别检查复合答复、机库结构和自定义终端。公示编号可能变化，若编号缺失，按 `data/qa/latest.json` 重新选择有完整正文且无附件的记录。预览只核对编号和请求上限。

从运行环境的密钥管理器注入 `DEEPSEEK_API_KEY`。本机的 `.env`、向量模型、快照和实验缓存均不随 Git 传输。密钥缺失时可完成上面的步骤，跳过下面的付费阶段。不要在终端、对话或日志中回显密钥。

以下命令会发起付费请求。三题合计最多九次，按当前分流策略通常更少。

```sh
python -m rm_hotfix.review --batch run_001 170 374 760 --live
```

以命令成功退出为准。检查 `.cache/review/run_001/queue.json` 的 `counts`、`usage` 和 `items`。中断后用原批次名和编号重跑，已完成且输入相同的阶段可以复用。输入变化时使用新批次名。切勿将上次成功的队列误作本次结果。
