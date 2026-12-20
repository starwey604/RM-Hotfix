# 定时采集、版本控制与静态发布

服务器负责采集和生成草稿，维护者负责复核与发布，Git 记录差异，CI 从已批准的输入离线构建静态站。仓库已实现采集、DeepSeek 分析、人工复核单、数据校验和静态构建。[Cloud Run 每日任务](cloud-run.md)已支持增量采集和私有交接。推送到 `main` 后由 GitHub Actions [自动部署到 Cloudflare Workers](#cloudflare-workers-自动部署)。

## 1. 采集和人工交接

1. **准备工作区。** 首次运行按[安装与试跑](review.md#首次安装与试跑)验证环境。每次运行前检查未完成批次和未推送提交，工作区干净后用 `git pull --ff-only` 同步。手册或解析器更新后重新构建。同一工作区的采集和批处理串行执行，交接后释放锁。
2. **选择批次。** 运行 `python -m rm_hotfix.fetch_qa`。按轻流 ID 与上次已处理记录比较正文摘要、赛项、来源和附件，映射到本次公示编号。首次试跑限定范围。没有新增、编辑或遗留项时结束。公示消失需核实，不自动撤回。
3. **生成待办后停止。** 运行下方批处理。私下交给维护者整份批次目录、对应的快照、手册版本和 Git 提交号。持久保存待办、已确认跳过项和输入摘要，避免下次抓取覆盖唯一副本。临时容器退出前须把这些资料移出容器。生成成功只表示待审，定时任务不直接改发布数据、提交或推送。
4. **人工发布。** 维护者按[人工复核指南](review.md)核对所有题及最新快照，核对[行内答疑补充](supplements.md)，处理事件与生效记录，在独立工作区校验、提交并推送。远端接收后再标记已发布。未决、失败或未推送的项目保留待办。新输入有变化时重新复核。云端只跟踪采集与草稿进度，审核和发布进度由维护者记录。

发现新版手册或同版文件替换时，保留既有线上版本，在独立目录执行[全书对比和答疑迁移](updates.md#新手册到达时)。复核过的历史清单、PDF 原件和迁移记录随代码一起提交。勿提交临时草稿、原始答疑或解析缓存。构建会把历史版本放到 `/versions`，不会从历史回放创建发布事件。

### 批量生成人工复核单

在独立工作区完成构建、抓取、下文的混合检索依赖安装和本地编码器下载。使用 [review.py](../rm_hotfix/review.py) 处理指定的公示编号。批次名仅使用字母、数字、下划线或连字符。先预览，再显式付费调用。

```sh
python -m rm_hotfix.review --batch run_001 170 374 760
python -m rm_hotfix.review --batch run_001 170 374 760 --live
```

每题最多三次 Flash 高强度思考请求，有可用静态图时按[图文流程](#轻流附图)进入重点复核。正文不全或附件均不可用时不向模型发送。请求材料可能包括公开问题和答复、候选原文以及最多四条明确引用的历史答疑。成功响应按阶段保存在 `.cache/review/run_001/`，不记录密钥或思考正文。接口失败会以非零状态退出。用相同编号和批次名重跑，可按输入摘要复用已完成阶段。变更材料或提示词后使用新批次。完整成功后才读取队列，失败时目录可能仍有旧结果。用量包含复用的阶段，不代表本次新增账单。

1. 首轮沿用单条模式和 18 个混合检索候选。单一解释有明确答复条号或连续 16 个规范化字符相符时可直接送审，涉及多个条号、评审范围等情况另行检查。
2. 需要复判时补充相邻正文、相关术语和历史问答，按手册顺序重新排列。复判看不到首轮结论。单项复判读完整答复，复合题可共享证据。按片段比较主位置和类别，相同关联的切分差异不算分歧。
3. 发生实质分歧时用两轮选中的候选、引文命中位置及首轮前四项再独立核对一次。仅当第三次逐片段支持其中一份完整判断时才按多数选择。结构校验失败时不追加这次请求。三次使用相同模型，可能共享同一种错误。
4. [分流脚本](../rm_hotfix/triage.py) 将未解决的分歧、引文冲突、共享片段、缺失上下文、疑似设备不符及生效争议等列入重点复核。保留完整官方问答和 v3 草稿，即使分歧未解决也可保留待复查的主位置建议。未核实的次关联保留在判断日志中。详见[样本、限制和复跑方法](../eval/2027/README.md)。

完成后先读 `.cache/review/run_001/review.md`，按[人工复核指南](review.md)另存决定。原始队列和逐题证据仍保留在同目录的 `queue.json` 与 `cases/`。人工复核无需模型密钥。

### 单条答疑试跑

完成手册构建并抓取公示快照后，在仓库根目录运行 [agent.py](../rm_hotfix/agent.py)。默认只在本地检索候选，不需要密钥。

```sh
python -m rm_hotfix.agent 760
```

要实测 [DeepSeek 接口](https://api-docs.deepseek.com/zh-cn/)，设置环境变量 `DEEPSEEK_API_KEY`，或在仓库根目录的 `.env` 单独写一行 `DEEPSEEK_API_KEY=你的密钥`。环境变量优先。下列命令最多发起一次付费请求，不会自动重试。

```sh
python -m rm_hotfix.agent 760 --live
```

默认 `simple` 用整条问答检索最多 18 个位置，开启 Flash 高强度思考，一次完成分组、定位、分类。模型仅选择输入候选的序号，脚本还原主次位置、原始答复和引文，校验片段按序完整覆盖。无法通过结构校验的结果整体留待人工复核，不自动追加付费请求。此路径不调用工具或独立审核会话。模型仍可能误挂，尤其要核对历史追问和涉及多章的答复。

安装下方的混合检索依赖后可用通信协议答疑试跑。省略 `--live` 仅查看候选。

```sh
python -m rm_hotfix.agent 613 --retrieval hybrid --live
```

#### 单次判断的范围与离线评分

默认提示词要求按答复内容判断范围。报名、奖项和参赛条件查本赛项参赛手册，评审材料和评分查本赛项 BBS 正文及表格。无实质答复的流程咨询、技术支持或单纯的资料预计发布时间跳过。主位置优先选择同一对象和行为的具体规定，次关联只补充有独立查阅价值的位置。范围判断由模型在同一次请求中完成，仍需人工复核。

[回归样本](../eval/2027/recall30.json) 包含 30 条无附件答疑的 42 个参考单元，按题型分层抽样，已经用于调整提示词。人工标注仅供回归比较。每条记录包含问答正文摘要，片段编号从 1 开始，首尾均包含。每个单元的 `accepted_primaries` 列出可接受的主位置，第一项保留原标注。多个位置需注明依据，`skip` 和 `review` 对应空数组。这个列表仅供评分，发布数据仍只有一个主位置。

将每轮的 `simple` 完整报告按答疑编号保存为 `<编号>.json`，每轮一个目录。使用运行日志，不能只用草稿，因为还需片段编号、候选顺序和 Token 统计。例如在已有两份本地结果时运行以下命令，无需密钥。

```sh
python -m rm_hotfix.evaluate eval/2027/recall30.json .cache/recall30/results .cache/primary30/results
```

评分前检查手册版本、问答摘要、片段覆盖和各轮候选顺序。若报告中保存了 `options`，一并比较完整候选内容。片段边界、类别和主位置均一致才得分。输出中的 `original` 只认原标注，`accepted` 接受任一预先列出的等价主位置。次关联不加分，结构校验失败的整题不得分。精确率以预测单元数为分母，召回率以参考单元数为分母。

#### 多阶段流程和旧版对照

通过 `--mode` 显式选择其他处理方式。以下命令会实际调用模型。

```sh
python -m rm_hotfix.agent 611 --live --mode units
python -m rm_hotfix.agent 422 --live --mode tools
python -m rm_hotfix.agent 324 --live --mode audit
python -m rm_hotfix.agent 314 --live --mode route
python -m rm_hotfix.agent 206 --live --mode split
python -m rm_hotfix.agent 206 --live --mode joint
python -m rm_hotfix.agent 206 --live --mode synthesis
```

| 模式 | 行为 | 单条最多请求数 |
| --- | --- | --- |
| `simple`（默认） | 整题检索后直接生成 v3 单元草稿，开启思考 | 1 |
| `baseline` | 仅初始 8 个候选，保留原版提示词 | 1 |
| `control` | 初始候选，增加适用范围和生效状态判断 | 2 |
| `direct` | 对初始候选做短摘录，使用与独立判定相同的提示词 | 2 |
| `tools` | 允许模型调用手册及历史答疑查询工具 | 6 |
| `audit` | 工具查阅后，另一会话读取初判及引用，允许重新查证 | 12 |
| `judge` | 工具查阅后，另一会话只看去重的材料和历史答疑，不看初判 | 8 |
| `route` | 按条款聚合检索，只有初判为 `review` 才查阅工具并独立判定 | 10 |
| `units` | 独立输出各单元的 v3 草稿，初判待复核时最多查一批工具 | 42 |
| `units --verify` | 逐项筛选、独立复核位置、单独判定效力 | 58 |
| `split` | 拆成最多 8 个单元，分别走 `route`，程序合并 | 82 |
| `joint` | 拆分后分别检索，合并候选并对整题走一次 `route` | 12 |
| `synthesis` | 在 `split` 后，只针对各单元已选位置再做一次整题判定 | 84 |

除 `simple`、`route` 和四种拆分模式外，脚本按赛项、条款编号、印刷页码和文本匹配度挑选最多 8 个初始候选。所有模式均调用 `deepseek-flash`。`simple` 始终启用思考，其他模式默认关闭。新增模式每阶段在本地校验失败时最多纠正一次，计入上表。各阶段使用同一模型的不同会话。

#### 单元检索

`simple` 和 `units` 支持三种 `--retrieval` 选项。两种模式都保留完整的官方问答。`units` 预先拆分时尽量合并同一结论的条件与例子。相同片段上的重复问点、仅统一转引或未理解的重复答复会合并。不同问点得到相同的实质答复可以保留多个单元。`split.raw_count` 为拆分成功后、程序去重前的数量。

| 选项 | 手册候选的生成方式 |
| --- | --- |
| `basic` | 原有关键词检索。仍使用当前拆分和判断提示词。 |
| `ranked`（默认） | 关键词检索加入别名，取前 48 个位置，按条号、兵种、模块和比赛阶段等相关性重新排序。 |
| `hybrid` | 另取向量检索前 48 个位置，用倒数排名融合两路结果，再做相同的重排。 |

两种重排都只保留本赛项及共用制作规范和通信协议的位置。`simple` 整题最多 18 个，`units` 每单元最多 12 个。`units` 日志中的 `units[].retrieval` 记录重排前的两路排名和本地查询的分词数，`initial` 记录最终送入初判的候选。工具查阅仍使用原有查询接口。

混合检索需在运行 Agent 的机器上额外安装 CPU 推理依赖，并显式下载一次 [BGE-small-zh-v1.5 的 ONNX 模型](https://huggingface.co/Xenova/bge-small-zh-v1.5)。静态站构建无需这些依赖。

```sh
python -m pip install -r requirements-vectors.txt
python -m rm_hotfix.embeddings
python -m rm_hotfix.agent 550 --mode units --retrieval hybrid
```

最后一条命令用完整问答预览候选。添加 `--live` 后会付费调用模型拆分，再按各单元检索和判定，实际候选可能不同。不同检索模式共用同一份单题日志和草稿路径，比较前需另存。

[本地编码器](../rm_hotfix/embeddings.py)校验固定版本模型的 SHA-256。缺失或损坏时会提示重新下载。首次混合检索按手册原文和章节上下文分窗建索引，存入 `.cache/embeddings/`，输入或模型版本变化后自动重建。查询在本机运行，编码分词数不计入 DeepSeek 的 `usage`。

#### Flash 思考模式

```sh
python -m rm_hotfix.agent 550 --mode units --retrieval hybrid --thinking --live
```

`--thinking` 用于为 `units` 启用思考，`simple` 无需额外开关。该选项在 `units` 下，可与 `--verify` 同用。按 [DeepSeek 思考模式文档](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/) 显式启用 `high` 强度，覆盖拆分、判断和工具请求。每轮输出上限提高至 16,384 Token，含推理。日志文件名在模式后增加 `-thinking`，草稿仍共用同一路径。`usage.reasoning_tokens` 已包含在输出用量中，不要再次加到总量。日志不保存推理正文。配对实验复用拆分时，`split.rounds` 反映原始拆分调用，模型开关只作用于新请求。

#### 单元位置复核

在原有检索方式上添加 `--verify` 即可运行[分阶段判定](../rm_hotfix/agent_verify.py)。默认关闭。下例使用混合检索，会产生多次付费请求。

```sh
python -m rm_hotfix.agent 550 --mode units --retrieval hybrid --verify --live
```

1. `screen` 按候选顺序逐项判断支持、排除或存疑。程序检查数量、选中位置和支持理由的对应关系。只有筛选为 `review` 时才补查一批工具。
2. `verify` 使用新会话读取原始问答、候选和初选位置，不传筛选理由。它可以替换或撤销位置，也能从空提议中补选。补查时可看到新增材料与历史答疑。
3. 有位置时，`classify` 只接收复核选定的主要位置和本题上下文，判断解释、待调整或已修订。证据不足时允许撤回为 `review`，不能改挂到其他位置。程序将原始单元答复写入有位置的单元证据，并继续做引用冲突和发布格式校验。

各阶段的 `result`、候选编号和用量见 `units[].stages`。检查失败会给模型一次修正机会，未通过的单元留待复核。日志后缀为 `-units-verified.json`，草稿与普通单元模式共用路径。独立运行两条命令会分别请求拆分，做配对实验时可向 `split_qa` 传入同一份 `shared_split`，比较两次完整处理用量时各计一次拆分，统计实际请求时只计一次。

#### 分流与拆分

实验模式 `route` 的处理流程如下。

1. 在当前赛项与两本共用手册内检索，按条号、页码、相邻字词稀有程度、答复用词和章节相关性评分，对同一章节的重复命中降权。保留最多 12 个不同位置。表格优先摘录表头和相关行，插图只检索已有的文字。
2. 按解析结果中的 `rule` 把普通下属段落、列表项、注释和判罚合并到主条。表格、插图和图表标题可单独定位。`details` 保存供核对的下属块编号，不代表所有这些段落都受到答疑影响。
3. 首次判定为 `review` 时，才另开工具会话，要求首轮查阅，随后由独立会话根据材料重新判断。历史引用、多目标、`under_review` 本身均不触发工具。初判校验失败会中止该条。`stages[0]` 是优化版初判，汇总用量已包含这一步。
4. 有拟关联目标时，只核对官方回答里的条号。编号不存在、目标未覆盖该编号，或单条引用中的连续七个汉字仅出现在同册另一条主条正文时，记录 `conflicts` 并将最终结果置为 `review`，不再调用工具。这是保守的文本检查，可能误报或漏报。仅顶层 `decision` 和 `change` 是最终建议，阶段记录仅供排查。

四种拆分模式均通过[单元校验](../rm_hotfix/agent_units.py)将模型给出的连续片段编号还原为官方原文。允许多个单元共享片段，所有片段必须覆盖。拆分方案校验失败后允许修正一次，再失败则记录 `split.fallback`，在 `units` 模式中保留为整题待复核，其他模式沿用整题判定。单元问题是自动生成的检索线索，可能错误，不能作为官方证据。`units` 的重排检索用单元问题和对应答复检索，判定时另附完整原题。其他模式的单单元检索沿用原始问题。所有子判断仍然只在初判为 `review` 时调用工具。除单批查询的 `units` 外，若连续五轮均调用工具，直接把材料交给独立判定。

- `units` 每个单元独立检索和判定。仅初判为 `review` 的单元追加一批工具查询并独立复核。单元输出纠正后仍不合法时记为待复核，其他单元继续。模型连接或服务异常会中止。顶层 `change` 是 v3 草稿，同时写入 `.cache/agent/drafts/qa-<轻流 ID>.json`。重复运行会覆盖该草稿，审阅中的修改应另存。
- `split` 的 `units` 分别保留答复片段、候选、分类、引文和用量。整题位置按编号去重，任一单元仍需复核或合计超过三个位置时，整题进入 `review`。不同类别共存时，整题摘要按待更新、修订、解释、跳过的顺序取第一种，完整语义以各单元为准。
- `joint` 在 `plan` 保留拆分方案。保留原题候选，再轮流加入各单元的前六个候选，整题最多 26 个位置。各单元不单独进行模型判定。
- `synthesis` 在多单元、有拟关联位置、没有条号冲突时进行整题复判。仅允许选择单元已选位置，不再调用工具。`merged` 保存程序合并结果。复判能提出整题建议，但无法补回所有单元都遗漏的位置。

`split` 和 `synthesis` 中，单元有未决项或类别混合时不生成发布草稿。最终 `change` 必须使用原始完整问答。各模式顶层 `usage` 已包含拆分、纠错、查询和最终判定，勿与阶段用量重复相加。

[工具实现](../rm_hotfix/agent_tools.py) 只读本地数据。无明确条号时，工具模式首轮要求选择工具，后续轮次由模型决定。模型只可选择初始候选或实际返回的原文块。报告记录各轮用量、工具参数及返回编号，汇总用量包含所有阶段。

- `search_rules` 检索当前赛项及共用规范，按编号、章节标题和相邻字词的稀有程度排序，每次最多 6 条。
- `read_section` 按块编号返回原文及同节前后各至多两块。相邻块会截断，可指定其编号细读。
- `get_qa` 按展示编号查询同一快照中编号更小的答疑，每次至多 4 条。仅发送问题、回答、赛项、编号和附件存在标记。历史回答不能替代当前答疑引文。快照反映当前公示内容，不能还原历史编辑前的状态。

请注意公开正文可能包含个人信息。带附件或缺少正文的记录留待复核。模型选择目标、分类并引用回答，Python 校验目标和引文，按原始快照与手册生成变更。

结果写入 `.cache/agent/qa-<轻流 ID>.json`。旧版 `baseline` 使用该文件名。其他模式在扩展名前追加 `-<模式>`。默认报告以 `-simple-thinking.json` 结尾，v3 草稿写入 `.cache/agent/drafts/qa-<轻流 ID>.json`。同一答疑同模式再次成功运行会覆盖上次报告。仅供审阅的 `decision.note` 可能遗漏条件。例如 #760 的备注概括为允许交换机，实际回答还要求设备满足规范且连接官方 RJ45 接口时遵守通信协议。展示和核对时以 `change.qa.answer` 的原文为准。除 `simple` 和 `units` 模式外，若结果为 `review` 或 `skip`，`change` 为空。其余通过上述检查的结果将按发布格式生成 `change`，仍在本地草稿目录中。脚本不会写入 `data/changes/`、提交或推送。

## 2. 变更文件

参考 [#580 的五个单元](../data/changes/2027/qa-804149208.json) 和 [v3 Schema](../schemas/change-v3.schema.json)。发布索引版本为 3，仍支持读取 [v1 整题记录](../schemas/change-v1.schema.json) 和 [v2 单元记录](../schemas/change-v2.schema.json)。旧格式的所有目标保留原有注释位置。迁移多位置的旧记录时需核对哪个位置应为主。

- 每条答疑存为 `data/changes/2027/qa-<轻流记录 ID>.json`，更新原记录时保留同一个文件。共享的 `qa` 存 ID、展示编号、创建时间、原问题和原回答。`qa_sha256` 按 `sha256((question + "\n" + answer).encode("utf-8")).hexdigest()` 计算。快照中发布者的姓名和联系方式不作为字段导出，问答原文仍可能含个人信息。
- `units[].id` 在该条答疑内唯一，初次按顺序分配 u1、u2 等。编辑既有记录时保留同一语义单元的 ID，重新拆分生成的草稿需要核对映射。统计时使用答疑 ID 和单元 ID 组合去重，不能按挂载位置重复计数。
- `focus` 是编辑整理的子问题，`answer` 必须是官方回答的连续原文。`start` 是该片段在 `qa.answer` 中从 0 开始的 Unicode 码点偏移。`evidence` 只能摘自本片段。阅读器展示子问题与官方原句，完整问答可展开核对。
- `kind` 分为 `clarification` 解释、`under_review` 仍在评估、`amendment` 正式修订、`review` 待复核、`skip` 不关联。后两类必须留空引文和目标且不可发布。类别仍需审阅，未生效的预告不能计为正式修订。
- `primary_target` 是单个主要位置对象，用于正文注释和统计。`related_targets` 是最多两个参考位置的数组，仅在主位置显示跳转。两类位置不能重复。模型内部仍用有序 `targets` 传递候选 key，首项作为主位置，其余作为参考。待复核和跳过的单元须填写 `primary_target: null` 和 `related_targets: []`。
- 主次位置均绑定同赛项规则、参赛手册、评审资料、共用规范 RMU 或共用通信协议 RMUP 的原文块。复制手册的 `source.md5`、块的 `id` 和 `sha256` 到 `base_pdf_md5`、`block` 和 `target_sha256`。手册换版或原文变化会阻止发布。
- 初始整条及单元均为 `draft`。只将已审核的单元和整条的 `status` 置为 `published`。可单独撤回单元或整条，状态为 `withdrawn`。没有已发布单元时，该记录不进入索引。未发布的单元元数据会被过滤，但完整官方问答始终随已发布单元公开。**撤回不会从 Git 历史中删除原文。** 不要提交私密内容、未审核草稿、原始快照或密钥。

## 3. CI 与前端静态发布

### Cloudflare Workers 自动部署

[GitHub Actions 工作流](../.github/workflows/deploy-worker.yml)在推送到 `main` 或手动选择 `main` 运行时构建、测试并发布。部署任务串行执行，最后核对远端分支，过期提交会跳过发布。密钥只传给最后的 `wrangler deploy`。无需配置 DeepSeek、轻流、Cloud Run 或 GitHub PAT，也无需在 Cloudflare 再连接 Git 仓库。

**首次配置**

1. 在 [Workers & Pages](https://dash.cloudflare.com/?to=/:account/workers-and-pages) 选择托管 `rmhotfix.tech` 的账户，复制 [Account ID](https://developers.cloudflare.com/fundamentals/account/find-account-and-zone-ids/)。确认域名状态为 Active，根域名没有冲突的 DNS 记录或其他服务绑定。若有冲突，先确认原服务的迁移方案。
2. [Wrangler 配置](../apps/web/wrangler.jsonc)指定 Worker 名为 `rm-hotfix`。首次部署会创建或更新同名 Worker，通过 [Custom Domain](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/) 绑定根域名 `rmhotfix.tech`，由 Cloudflare 创建 DNS 记录并签发 HTTPS 证书。无需预先添加 A 或 CNAME 记录。配置关闭了默认的 `workers.dev` 地址，不包含 `www.rmhotfix.tech`。
3. 在 [Account API Tokens](https://dash.cloudflare.com/?to=/:account/api-tokens) 选择 **Create Token → Edit Cloudflare Workers**。限制到目标账户，并按[权限说明](https://developers.cloudflare.com/workers/authorization/workers/)确认令牌能够创建和编辑 Worker，且对 `rmhotfix.tech` 区域有 **Workers Routes** 写入权限。已有令牌时直接检查其权限。不要把令牌写进命令行、仓库或前端变量。
4. 用有仓库管理权限的账号登录 `gh`，按提示填写缺少的密钥。`RM_HOTFIX_SITE_URL` 用于生成 RSS 链接。切换域名时需要同时修改此变量和 Wrangler 的 `routes`。

```sh
repo=starwey604/RM-Hotfix
gh auth status
gh variable set RM_HOTFIX_SITE_URL -R "$repo" --body 'https://rmhotfix.tech'
gh secret set CLOUDFLARE_ACCOUNT_ID -R "$repo"
gh secret set CLOUDFLARE_API_TOKEN -R "$repo"
```

**发布与排查**

提交工作流和站点改动后执行 `git push origin main`。在 [Actions](https://github.com/starwey604/RM-Hotfix/actions/workflows/deploy-worker.yml) 或命令行查看结果。首次部署后在 **Workers & Pages → rm-hotfix → Settings → Domains & Routes** 检查域名绑定。待证书生效后检查 [首页](https://rmhotfix.tech/)、[条款深链接](https://rmhotfix.tech/2027/rmuc/rules/R31) 和 [RSS](https://rmhotfix.tech/rss.xml)。

```sh
gh run list -R "$repo" --workflow deploy-worker.yml --limit 3
```

已推送工作流后，若只修改了变量或密钥，可以运行 `gh workflow run deploy-worker.yml -R "$repo" --ref main` 手动重新发布。

若 GitHub 拒绝通过 HTTPS 推送工作流，使用经典 OAuth 令牌的 gh 用户可运行 `gh auth refresh -h github.com -s workflow`，确认 Git 使用该凭据后再推送。若构建失败，查看对应运行日志并修复后推送。需要回滚时，在 `main` 上用 `git revert` 撤销有问题的提交后推送。

### 在本地复现构建

CI 从同一提交读取全部发布输入。Python 构建前将 `RM_HOTFIX_SITE_URL` 设为包含协议的正式站点根地址，供 RSS 生成绝对链接。CI 中不执行 `events --write`。构建环境需要 Git LFS、Python 3.12、Poppler、Node.js 26、pnpm 12 和用于浏览器测试的 Chromium。不要在 CI 中重新抓取最新规则或答疑，否则相同提交可能得到不同结果。

```sh
git lfs pull
git lfs fsck --objects --pointers HEAD
python -m pip install -r requirements.txt -c requirements-vectors.txt Pillow
python -m rm_hotfix.build
python -m unittest
python -m rm_hotfix.publish --check
pnpm --dir apps/web install --frozen-lockfile
pnpm --dir apps/web build
pnpm --dir apps/web test
```

`build` 生成原文、页图并调用 `publish`。日常仅变更答疑且已构建手册、已追加事件时，可单独运行 `python -m rm_hotfix.publish`。发布步骤先验证全部记录，遇错返回非零退出码。只有构建和测试均成功后才切换线上版本。

[Vite 配置](../apps/web/vite.config.ts) 以 `data/assets/` 为静态资源根目录，从 `data/index.json` 读取手册和发布记录，按 `books[code].path` 加载手册。前端将六册手册和两组评审资料分别打包，用于本地全文搜索。页图按需读取。答疑按手册、原件摘要、原文块和正文摘要匹配，提问与回答按纯文本渲染。

TanStack Start 在构建期枚举首页、更新动态、统计分析、所有印刷页、评审原帖和编号条款，生成带正文的 HTML。条款链接以赛季、手册代号和编号定位。页码和段落 ID 会随版本变化，长期分享优先使用条款链接。更改发布记录后需要重新构建前端，单独替换线上 JSON 不会更新预渲染的正文和随应用打包的索引。

构建后可在 `apps/web/` 下运行 `npx --yes wrangler@4.176.0 deploy --dry-run` 检查打包，或用 `npx --yes wrangler@4.176.0 dev --local` 检查路由。Worker 使用 [Static Assets](https://developers.cloudflare.com/workers/static-assets/binding/) 托管 `dist/client/`，无扩展名的请求自动映射到对应的 HTML，例如 `/2027/rmuc/rules/R31` 对应 `2027/rmuc/rules/R31.html`。不要发布 `dist/server/`、整个仓库或原始 `data/`。

## 轻流附图

**私有复核**　安装 `requirements-vectors.txt`，运行 `python -m rm_hotfix.fetch_qa --images`。先检查所选附件和正文是否适合提交给模型。运行 `python -m rm_hotfix.review --batch figures_01 102 220 --live`。图文输入按提问、答复分别标注，JPEG、PNG 和 WebP 静态图去除元数据后缩放、重编码。缺失文件和视频只标记。模型可以圈选最多三处局部，另一次请求独立读图。图文题统一重点复核。核对原图、条件和原文，提问者的图限定场景，历史截图不能替代最新官方判定。尺寸、接线或遮挡无把握时只发布已经明确的问点。

**登记**　排除含个人信息、商品订单和无关截图的附件。下面两条命令各输出一条 JSON 供人工检查。将通过复核的项加入 [2027 附图清单](../data/diagrams/2027.json)。序号在提问侧和答复侧分别从 1 开始。末尾列出对应的已发布单元，整题疑惑省略单元。

```sh
python -m rm_hotfix.answers 102 answer 1 '隔离模块与裁判系统的连接示意' u1
python -m rm_hotfix.answers 242 question 1 '提问中的尺寸图一'
python -m rm_hotfix.publish --check --qa data/qa/latest.json
```

**线上读取**　轻流原图需要临时签名。构建不访问轻流，`pnpm --dir apps/web build` 会把 [跳转逻辑](../apps/web/qa-redirect.mjs) 和清单写入 `dist/client/_worker.js`，并生成只匹配 `/qa-image/*` 的 `_routes.json`。Workers 通过 Wrangler 配置将 `/qa-image/*` 优先交给该脚本处理。构建同时生成 `.assetsignore`，将脚本和 Pages 路由文件排除在公开静态资源之外。阅读器按需请求跳转，Worker 按升序每页 50 条读取公开公示，在内存短暂复用同页解析结果。核对轻流 ID、公示编号、问答摘要、附件位置、路径摘要、域名和有效期后返回 302。浏览器直接向轻流下载图片，轻流会接收浏览器的图片请求。Worker 不下载、存储或转发原图。仓库不保存临时签名。

公示重排、来源被修改、轻流限流或未部署跳转服务时，阅读器保留官方公示入口。核实新快照后重新生成受影响的登记项，再执行发布校验。原始公示快照、私有图片、模型输入和复核意见均不可发布。
