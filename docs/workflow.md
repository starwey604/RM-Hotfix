# 定时采集、版本控制与静态发布

目标流程为服务器定时采集，Agent 选定变更和证据，Git 记录差异，CI 离线构建静态数据，前端将原文和答疑分开呈现。此仓库已实现数据校验、阅读器和静态构建。定时任务、Agent 和 Cloudflare 部署另行配置。

## 1. 服务器工作区

使用独立检出目录，首次部署以及手册或解析器更新后运行 [完整构建](../README.md#本地重建)。定时任务持有同一把进程锁直到提交和推送完成。启动时检查工作区和分支，先解决上次中断的任务，再拉取远端更新。发生冲突时保留本地结果并报告，避免自动覆盖。

1. 运行 `python -m rm_hotfix.fetch_qa`。按轻流 ID 和问题、回答正文摘要识别新增和编辑。保留上次成功处理的进度，失败重试时不能只比较最近两次采集。
2. Agent 读取 `data/qa/latest.json`、`data/books/*.json` 和已有变更。候选草稿、运行日志和分析进度留在 `.cache/`。需要发布的记录才进入 `data/changes/2027/`。
3. 在工作区执行 `python -m rm_hotfix.publish --check --qa data/qa/latest.json`。此命令不写文件，校验所有有效记录和最新公示的对应关系。已关联答疑被编辑或从面板消失时需重新确认，不能自动沿用。
4. 校验成功后，定时任务只暂存变更目录内的记录。检查暂存差异，无变化时不创建空提交。提交后由定时任务执行常规推送。推送失败时保留提交并重试，不能把下次没有新文件当作没有待推送提交。Agent 无需持有部署凭据。

## 2. 变更文件

参考 [#760 实例](../data/changes/2027/qa-808089643.json) 和 [变更 Schema](../schemas/change-v1.schema.json)。

- 文件名为 `qa-<轻流记录 ID>.json`，答疑编辑时更新同一文件。展示编号用 `qa.number`。多条记录可指向同一原文块，一条记录也可包含多个目标。
- `qa` 只保留 ID、编号、创建时间、原问题和原回答。摘要为 `sha256((question + "\n" + answer).encode("utf-8")).hexdigest()`，不可改写引用。可选的 `summary` 用于非官方解读。正文仍可能带有个人信息，发布前需检查。
- `event` 指适用赛项。目标的 `book` 必须匹配赛项或为共用规范 RMU。将目标手册的 `source.md5`、内容块的 `id` 和 `sha256` 原样复制给 `base_pdf_md5`、`block` 和 `target_sha256`。换版、缺失或内容变化会导致校验失败。
- `kind` 区分 `clarification` 解释、`under_review` 尚在评估、`amendment` 正式修订。类别由整理者判断，校验器不判断条文是否已正式生效。所有类别均作为补充信息，不改写官方 PDF 和原文块。
- `status` 为 `published` 的记录进入索引。撤回时改为 `withdrawn`，保留文件及历史。**撤回不会从 Git 历史中删除原文。** 不要提交私密内容、未审核草稿、原始快照或密钥。

## 3. CI 与前端静态发布

CI 从同一提交读取全部发布输入。构建环境需要 Git LFS、Python 3.12、Poppler、Node.js 26、pnpm 12 和用于浏览器测试的 Chromium。不要在 CI 中重新抓取最新规则或答疑，否则相同提交可能得到不同结果。

```sh
git lfs pull
git lfs fsck --objects --pointers HEAD
python -m pip install -r requirements.txt
python -m rm_hotfix.build
python -m unittest
pnpm --dir apps/web install --frozen-lockfile
pnpm --dir apps/web build
pnpm --dir apps/web test
```

`build` 生成原文、页图并调用 `publish`。日常仅变更答疑且已构建手册时，可单独运行 `python -m rm_hotfix.publish`。发布步骤先验证全部记录，遇错返回非零退出码。只有构建和测试均成功后才切换线上版本。

[Vite 配置](../apps/web/vite.config.ts) 以 `data/assets/` 为静态资源根目录，从 `data/index.json` 读取手册和发布记录，按 `books[code].path` 加载手册。前端将三本手册分别打包，用于本地全文搜索。页图按需读取。答疑按手册、原件摘要、原文块和正文摘要匹配，提问与回答按纯文本渲染。

TanStack Start 在构建期枚举首页、所有印刷页和编号条款，生成带正文的 HTML。条款链接以赛季、手册代号和编号定位。页码和段落 ID 会随版本变化，长期分享优先使用条款链接。更改发布记录后需要重新构建前端，单独替换线上 JSON 不会更新预渲染的正文和随应用打包的索引。

最后将 `apps/web/dist/client/` 作为站点根目录发布到 Cloudflare。托管环境要将无扩展名的请求映射到对应的 `.html` 文件，例如 `/2027/rmuc/rules/R31` 对应 `2027/rmuc/rules/R31.html`。本地 `pnpm --dir apps/web preview` 仅使用静态产物，可用于验证深链接。不要发布 `dist/server/`、整个仓库或原始 `data/`。如果目标构建环境不具备 LFS 或 Poppler，可在独立 CI 环境构建后上传静态产物。回滚时重新部署上一个通过校验的提交。
