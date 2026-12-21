# 维护手册

本文面向维护者，覆盖从采集到发布的完整流程。字段定义见[数据格式](data-model.md)，计数规则见[更新、订阅与统计口径](updates.md)。

## 每日自动发布

[云端任务](deployment.md#cloud-run-每日采集)会提交新增答疑。维护者先拉取最新的 `main`，再查看当天的 `run.json`。重点查看 `pending`（本站待核实）、`edits`（已有答疑编辑）和 `missing`（本次未见）。`published` 已经入库，可用 `commit` 核对部署结果。维护者确认待核实题后，按下方步骤补录并同步移除待核实登记。生效变动和相反答复仍需单独核实。

## 手动流程

```mermaid
flowchart LR
  A["采集快照"] --> B["生成复核单"]
  B --> C["人工复核"]
  C --> D["写入变更"]
  D --> E["追加事件"]
  E --> F["更新登记表与补充"]
  F --> G["校验、提交、推送"]
```

1. 同步仓库（`git pull --ff-only`），确认没有未完成的批次。手册或解析器有变化时先 `python -m rm_hotfix.build`。
2. `python -m rm_hotfix.fetch_qa` 抓取公示快照。按轻流 ID 与上次处理的记录比较，找出新增和变化的条目。
3. 生成复核单，见[答疑草稿生成](review-agent.md)。也可以直接使用 Cloud Run 每日任务的产物，见[部署](deployment.md#cloud-run-每日采集)。
4. 按下文[人工复核](#人工复核)逐单元决定。
5. 按[发布](#发布)写入数据、校验并推送。推送到 `main` 后由 CI 自动部署。

同一工作区的采集和批处理串行执行。快照、复核单、附件和人工意见可能含个人信息，全部留在私有存储。

## 人工复核

用支持 Markdown 预览的编辑器打开批次目录下的 `review.md`，阅读不需要 Python 或密钥。

### 核对材料

- 核对批次名、手册版本与快照。先看重点组 `focus`，再看常规组 `quick`，两组都要审，包括模型建议跳过的题。
- 每题先读原问题和官方答复，再看模型建议。标题下的链接指向 `cases/<公示编号>.json`，其中 `judgments` 记录各轮判断，`change` 是候选变更。附件题或缺正文的题可能没有草稿。
- 在阅读器或 PDF 中核对条号、印刷页和原文。复核单只有摘录，表头、判罚、例外、跨页内容和引用的其他章节都可能改变结论。历史答疑要核对赛项和对象，不能替代本题的官方原文。

### 逐单元决定

1. **范围**：确认赛项、机器人、部件、比赛阶段和行为。报名、获奖和技术评审也在收录范围内。一个答复涉及多个独立要求时逐项处理，条件、否定和例外跟随主结论。
2. **位置**：首选约束同一对象和行为的具体条款或表格。比赛规则与参赛手册可能有相同条号；考核细则查对应的技术评审原帖。参考位置只保留有独立查阅价值的。
3. **时效**：区分解释、官方仍在评估和已生效的修订。遇到「将更新」「以新版为准」时，单独确认现在能否执行。
4. **原文**：子问题可以整理，答复片段必须连续且逐字相符，不能漏答或概括过度。例如 #760 允许使用交换机，但还要求硬件满足规范，与官方 RJ45 接口的通信遵守通信协议。

在批次目录另建 `decisions.md` 记录决定。重跑批处理会刷新 `review.md`，但不会读取或覆盖 `decisions.md`。

| 轻流 ID / 公示编号 / 单元 | 决定 | 手册版本、条号或页码 | 官方引文与理由 | 修正内容或待补材料 |
| --- | --- | --- | --- | --- |
|  | 通过 / 修正 / 跳过 / 待补证 |  |  |  |

缺图、引用不符、条文冲突或生效时间不明的单元保留待办。跨快照以轻流 ID 为准。

## 发布

1. **变更文件**：确认审阅后快照没有变化，把通过的草稿整理为 `data/changes/<赛季>/qa-<轻流 ID>.json`。保留已有单元 ID，只把通过的单元和整条设为 `published`。发布前确认完整问答适合公开。
2. **事件**：先预览，确认没有意外条目再写入。答复正文变化或撤回时需要显式参数，见[事件类型](updates.md#事件类型)。

   ```sh
   python -m rm_hotfix.events --qa data/qa/latest.json
   python -m rm_hotfix.events --qa data/qa/latest.json --write
   ```

3. **生效变动**：`python -m rm_hotfix.effects` 列出尚未处理的 `amendment` 单元和手册换版。按[生效变动格式](data-model.md#生效变动)更新 `data/effects/`；有疑问时两边都不写，来源会留在下次输出中。
4. **阅读版补充**：本次涉及的段落按[阅读版补充](#阅读版补充)重新生成并复核。位置已无来源的补充文件直接删除。
5. **登记表**：按[收录清单](#收录清单)同步分类；遇到相反答复时按[冲突答复](updates.md#冲突答复)登记；需要展示附图时按[附图登记](#附图登记)处理。
6. **校验并提交**：

   ```sh
   python -m rm_hotfix.publish --check --qa data/qa/latest.json
   python -m rm_hotfix.publish
   python -m unittest
   git diff --check
   ```

   在本地阅读器中检查批注、更新动态和统计。只暂存本次批准的变更、新事件、补充和登记表，用 `git diff --cached` 核对后提交并推送。

## 阅读版补充

阅读版在原文和判罚之后显示编辑整理的陈述，每条末尾的编号链接到原答。颜色只是阅读提示，不代表官方认定的处罚等级。

| 标识 | 用于 | 核对要点 |
| --- | --- | --- |
| 蓝色「释义」 | 术语、机制、计算口径 | 解释准确，不额外创设义务 |
| 黄色「补充」 | 例外、允许范围、具体要求、检录条件 | 写清机器人、操作、时间和适用前提 |
| 红色「风险」 | 官方明确提及的违规、判罚、安全、损坏或失效后果 | 保留「可能」「最高」「视情况」等限定；普通禁止事项用黄色 |

```sh
python -m rm_hotfix.supplements          # 检查变动，准备输入
python -m rm_hotfix.supplements --live   # 为缺少有效草稿的位置请求 DeepSeek
python -m rm_hotfix.supplements RMUC-p28.b5 --refresh --live --out .cache/air-review   # 重跑指定位置
```

脚本把同一主要位置的已发布单元一起交给模型，每个位置请求一次。工作目录默认 `.cache/supplements/`，`inputs/`、`drafts/`、`usage/` 按同名文件对应，结构校验失败的草稿在 `invalid/`。

复核时从手册和原问答独立核对每条结论。例如 #142 的「暂无时长限制」只指起飞时长，不能引申为续航不受限制。共用手册上的答疑，提问人选择的赛项不能单独证明适用范围。预告、评估中、有冲突或依赖缺失图片的内容不写成现行要求，放入 `omitted` 并写明原因。复核后的文件放进 `data/supplements/<赛季>/`，参考[表 3-7 的示例](../data/supplements/2027/RMUC-p28.b5.json)。

补充文件不产生事件，也不计入正式变动。来不及复核的段落可以暂不提供文件，阅读器仍能查看原答。

## 收录清单

每次发布同步更新 `data/coverage/<赛季>.json`：从当前快照取 `fetched_at` 和 `total`，按轻流 ID 对照复核结果，在清单中填写公示编号。

| 字段 | 填写条件 |
| --- | --- |
| `pending` | 已有答复，本站需核实图示、适用条件或前后版本；同步维护 `data/pending/` |
| `doubtful` | 整题属于疑惑答复（`empty` 或 `unclear`）；同步维护 `data/doubts/` |
| `awaiting` | 只有建议、转引或官方未明确 |
| `skipped` | 整题跳过，见下方标准 |
| `partial` | 已收录，但仍有问点待补证；补证完成后移除 |
| `unreviewed` | 已采集，尚未复核 |

已收录数由发布数据计算，不需要填写。各分类互斥。`publish --check --qa` 会核对整份编号集合，避免漏掉新增或撤回的条目。

整题跳过的标准：

- 重复提交，或需要重新选择分类、核实身份；
- 只有反馈、进度咨询、技术支持或售后；
- 超出规则、参赛手册和技术评审的范围；
- 只询问资料的预计发布时间，没有实质答复。

来自贡献者的核实建议不会自动发布，维护者核对后再更新对应条目。

## 附图登记

答疑附图默认不在站点展示。确有必要时：

1. `python -m rm_hotfix.fetch_qa --images` 下载附图到私有目录，排除含个人信息、商品订单或与规则无关的截图。
2. 用 `answers` 预览登记项，序号在提问侧和答复侧分别从 1 开始，末尾列出关联的已发布单元（整题疑惑可省略）：

   ```sh
   python -m rm_hotfix.answers 102 answer 1 '隔离模块与裁判系统的连接示意' u1
   ```

3. 核对后把输出加入 `data/diagrams/<赛季>.json`，运行 `publish --check --qa`。

站点通过 Worker 跳转到轻流原图，见[答疑附图跳转](deployment.md#答疑附图跳转)。公示重排或原图修改后，重新生成受影响的登记项。

## 批量复核旧答疑

`backfill` 按公示编号从小到大挑选尚未登记的答疑，生成与日常相同格式的复核单：

```sh
python -m rm_hotfix.backfill --batch history --through 746                       # 预览题数
python -m rm_hotfix.backfill --batch history --through 746 --workers 4 --live    # 付费生成
```

中断后用相同参数重跑，已完成的阶段会复用。`--reuse <批次>` 可复用同一快照下已核对过的旧批次草稿。复核通过后按[发布](#发布)正常写入，生成的是普通的 `qa.published` 事件。

## 手册与技术评审更新

### 同步官方资料

```sh
python -m rm_hotfix.fetch_manuals --list          # 只查看最新版本和下载地址
python -m rm_hotfix.fetch_manuals --season 2027   # 下载并校验，生成 latest.json
python -m rm_hotfix.fetch_bbs --season 2027       # 抓取技术评审到 .cache/bbs/2027/
diff -ru data/bbs/2027 .cache/bbs/2027
```

`fetch_manuals` 从资料中心发现赛季页面，按大小、MD5 和文件头校验下载。`latest.json` 记录在线同步结果；`manifest.json` 固定当前解析的版本，同步不会改动它。资料中心的页面结构或文件命名变化时可能需要调整脚本。

### 切换到新版本

1. 保留旧版 PDF 和全部已发布记录，在独立工作区解析新版本。需要核对并调整：
   - `rm_hotfix/layout.py` 中的版本摘要和编号范围；
   - `rm_hotfix/parse_books.py` 中的目录页、流程图坐标和跨页表格处理；
   - `tests/` 中的页数、章节、条款、判罚和人工标注引用。
2. 生成迁移清单。假定旧版书在 `data/books`，新版书在 `.cache/candidate/books`，未变的手册也要放入新版目录：

   ```sh
   python -m rm_hotfix.migrate --old data/books --new .cache/candidate/books \
     --changes data/changes/2027 --output .cache/migration/first
   ```

3. 检查 `diff/*.json` 中的全书对应关系，复制 `migration.json` 为复核文件，按[迁移记录](data-model.md#迁移记录)逐单元填写，再次运行并加 `--reviewed`：

   ```sh
   python -m rm_hotfix.migrate --old data/books --new .cache/candidate/books \
     --changes data/changes/2027 --reviewed .cache/migration/review.json \
     --output .cache/migration/checked
   ```

4. `drafts/` 只包含仍需补充和部分覆盖的剩余内容，全部为草稿状态。逐条复核后再写入变更目录。
5. 更新 `manifest.json`、`layout.py` 和测试，重新构建。新增 PDF 用 Git LFS 提交，提交前用 `git lfs ls-files` 核对。推送后 `events` 会为换版生成 `manual.released` 或 `manual.replaced` 事件。

迁移的判断原则：

- 只要文件摘要变化就重新对齐，即使版本号相同。
- 主要位置、参考位置、上位定义和例外都要核对。旧答复依赖的其他章节变化时，即使原段落完全相同也要复核。
- 新版遗漏不等于撤回，文字相似也不能证明适用条件一致。「已覆盖」「已被取代」「待核对」都不能当作官方撤回处理。
- 历史链接绑定具体版本，不把旧页码直接指向新版。

技术评审快照更新时，把核对后的文件复制到 `data/bbs/<赛季>/`，在 `layout.py` 更新对应摘要，同样按上述流程检查受影响的答疑和补充。

### 历史版本对比

`/versions` 展示同赛季两版手册的逐条对比和答疑迁移样本，数据来自 `data/manuals/<赛季>/history.json` 与 `data/migrations/`。`build` 会自动解析历史版本；单独运行：

```sh
python -m rm_hotfix.history
python -m rm_hotfix.versions
python -m rm_hotfix.fetch_qa --season 2026                        # 可选：重新抓取历史公示
python -m rm_hotfix.versions --qa .cache/qa/2026/latest.json --check
```

对齐算法先按条款主句匹配，再比较附注和判罚；未编号正文按章节分组，图表单列。非完全匹配要求双向首选且与次选有足够差距。拆分、合并和图中变化仍需人工复核。历史回放不产生事件。
