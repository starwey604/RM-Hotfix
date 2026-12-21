# 部署

站点是纯静态构建，部署在 Cloudflare Workers。每日采集是可选的私有任务，运行在 Google Cloud Run。两者互不依赖：公开仓库的 CI 不接触任何模型或采集凭据。

## Cloudflare Workers

推送到 `main`（或手动运行工作流）后，[GitHub Actions](../.github/workflows/deploy-worker.yml) 依次执行：重建手册、Python 测试、发布校验、前端构建与浏览器测试、Wrangler 打包检查，最后部署。部署任务串行执行；若提交已不是 `main` 的最新提交，则跳过部署。

### 首次配置

1. 在 Cloudflare 控制台确认目标域名（本项目为 `rmhotfix.tech`）已托管且状态为 Active，复制账户的 Account ID。
2. [Wrangler 配置](../apps/web/wrangler.jsonc)指定 Worker 名 `rm-hotfix`，通过 Custom Domain 绑定根域名，Cloudflare 自动创建 DNS 记录并签发证书。默认的 `workers.dev` 地址已关闭。
3. 在 Account API Tokens 用 **Edit Cloudflare Workers** 模板创建令牌，限定到目标账户，并确认对该域名有 **Workers Routes** 写入权限。
4. 在 GitHub 仓库配置变量和密钥：

   ```sh
   repo=starwey604/RM-Hotfix
   gh variable set RM_HOTFIX_SITE_URL -R "$repo" --body 'https://rmhotfix.tech'
   gh secret set CLOUDFLARE_ACCOUNT_ID -R "$repo"
   gh secret set CLOUDFLARE_API_TOKEN -R "$repo"
   ```

`RM_HOTFIX_SITE_URL` 用于生成 RSS 中的绝对链接。更换域名时，同时修改该变量和 `wrangler.jsonc` 的 `routes`。

### 发布与排查

```sh
gh run list -R "$repo" --workflow deploy-worker.yml --limit 3
gh workflow run deploy-worker.yml -R "$repo" --ref main   # 只改了变量或密钥时手动重新发布
```

需要回滚时，在 `main` 上 `git revert` 有问题的提交并推送。

### 本地复现构建

构建环境需要 Git LFS、Python 3.12、Poppler、Node.js 26、pnpm 12 和 Chromium。构建不重新抓取规则或答疑，同一提交得到同样的产物。

```sh
git lfs pull
git lfs fsck --objects --pointers HEAD
python -m pip install -r requirements.txt
RM_HOTFIX_SITE_URL=https://rmhotfix.tech python -m rm_hotfix.build
python -m unittest
python -m rm_hotfix.publish --check
pnpm --dir apps/web install --frozen-lockfile
pnpm --dir apps/web build
pnpm --dir apps/web test --layout   # --layout 另在禁用 JavaScript 的浏览器中逐页检查排版
cd apps/web && npx --yes wrangler@4.176.0 deploy --dry-run
```

前端以 `data/assets/` 为静态资源根目录，构建期预渲染首页、更新动态、统计、全部印刷页、技术评审原帖和编号条款。修改发布数据后必须重新构建前端，单独替换线上 JSON 不会更新预渲染的正文。Worker 用 Static Assets 托管 `dist/client/`，无扩展名的请求映射到对应 HTML，例如 `/2027/rmuc/rules/R31` 对应 `2027/rmuc/rules/R31.html`。

### 浏览器缓存

构建时将 [`_headers`](../apps/web/_headers) 复制到 `dist/client/`，为两个存放版本化资源的目录启用长期缓存。

- `/assets/*` 缓存一年，标记为 `immutable`。Vite 将内容哈希写入文件名，手册或答疑更新后，新 HTML 会引用新的资源地址。
- `/pages/*` 下的手册图片缓存 30 天。PDF 换版会更换路径中的 MD5，裁剪范围变化也会更换图表文件名。变更 WebP 编码参数时，在 [reader_assets.py](../rm_hotfix/reader_assets.py) 中同步递增 `webp-v1` 目录版本。若改变原页 JPG 的渲染方式且需要立即生效，也要更换原图地址。

HTML（包括 `/2027/rmuc/pages/1` 等阅读页）、JSON、RSS 沿用默认的重新验证策略。请勿把固定地址的发布数据放入上述两个目录。`/qa-image/*` 的临时跳转仍由 Worker 单独控制缓存。

首次使用分册加载时，请按上方步骤重建数据。之后仅更新答疑时，运行 `python -m rm_hotfix.publish` 和 `pnpm --dir apps/web build` 即可。发布会复用已生成的 WebP，不需要重新渲染 PDF。

### 答疑附图跳转

轻流原图需要临时签名，因此站点不保存附图。`pnpm build` 把[跳转逻辑](../apps/web/qa-redirect.mjs)和附图登记表写入 `dist/client/_worker.js`，只处理 `/qa-image/*`。Worker 按页读取公开公示（每页 50 条，短暂缓存），核对轻流 ID、公示编号、问答摘要、附件位置、路径摘要、域名和有效期后返回 302，浏览器直接从轻流下载图片。Worker 不下载、存储或转发原图。

纯静态环境没有跳转服务，阅读器会改为显示公示链接。公示重排、原图被修改或轻流限流时同样回退。

## Cloud Run 每日采集

[每日任务](../rm_hotfix/daily.py)每天北京时间 09:00 先同步两个赛项的 BBS 技术评审文章，再抓取轻流公示。DeepSeek 为新增和编辑的答疑准备草稿。仅新轻流 ID 进入 [Codex 终审](../rm_hotfix/final_review.py)。程序核验判定后在临时工作区生成一批数据，推送到 GitHub 的 `main`，触发上面的部署工作流。

- 允许 Codex 修正初审意见。程序按原答片段还原引文，核对候选位置、赛项、版本、引用、阅读补充和事件。通过的题生成批注、更新事件与可用的阅读版补充。评估中的事项不写成现行要求。
- 证据不足的整题进入「异常答疑 → 本站待核实」。疑似私密信息或判定校验失败时仅登记编号等元数据与原文摘要哈希。明确的疑惑答复、待官方明确和跳过沿用既有分类。历史编辑只进私有复核单，未见不撤回。
- [发布程序](../rm_hotfix/delivery.py)只暂存答疑变更、首发事件、阅读版补充和相关登记表。提交前校验来源和已有数据。禁止强制推送。推送失败、模型调用失败、仓库版本不匹配或发现编号冲突时，任务报错且不推进采集进度。处理原因后重新运行，已缓存的结果可复用。推送已完成但进度未写入时会核对已收录条目，避免重复发事件。
- GitHub 接收推送后，部署进度单独看 Actions。CI 失败要修复构建并重新部署，不能通过重置采集进度来重发。

### 技术评审文章同步

每日任务从 `main` 读取 `data/bbs/2027/` 的版本清单和正文，用镜像内的程序重新编译。即使当天没有新增答疑，仍会检查 [BBS 资料中心](https://bbs.robomaster.com/wiki/20204847) 的两个技术评审目录。新文章首次出现实质正文、标题变更、正文和表格（含合并单元格）变化都能触发更新。仅修改更新时间或目录顺序不触发。图片只保留原帖提示，图片文件和外链地址本身的变化不在检测范围。

- 单个赛项独立校验。已挂答疑的文章发生改动时，Codex 对照前后正文、引用单元和阅读版补充。原帖缺失、时间倒退、表格缩减、引用位置结构变化或无法确认兼容时，该赛项保留原版，记录为 `pending`，下次重新比对。网络采集失败时继续处理轻流，最后标记任务失败。
- 可兼容的更新会写入 BBS 快照和版本清单，刷新引用摘要及补充指纹，追加技术评审更新事件。只提交校验通过的数据，不改变官方答疑正文和审核状态。当天的答疑检索使用新文章。变更不需要重新打包镜像。
- `2027/runs/<北京时间日期>/bbs.json` 中可以查到各赛项状态、帖子编号、审核依据及提交号。待核实的原始结构化材料保存在同目录的 `bbs-snapshot.json`。下载任务产物时会一并下载报告。人工处理时对照原帖检查变动，必要时重新定位和改写补充。不要直接替换摘要绕过校验。

只检查文章时使用以下命令。预演使用私有桶 `2027/previews/`，可能消耗 Codex 额度，会验证 Git 推送权限，不写入主分支。正式同步只更新文章与相关数据，不推进答疑采集日期。

```sh
gcloud run jobs execute rmh-daily --region=us-central1 --project="$PROJECT_ID" --args=--check-bbs --wait
gcloud run jobs execute rmh-daily --region=us-central1 --project="$PROJECT_ID" --args=--sync-bbs --wait
```

### 维护者每天看什么

```sh
export PROJECT_ID=你的项目ID
deploy/cloud-run/fetch.sh               # 下载当天产物到 .cache/review/cloud-YYYY-MM-DD/
deploy/cloud-run/fetch.sh 2026-12-20    # 指定日期
```

- `run.json` 记录本次统计、分类题号以及有新增时的 Git 提交号。初审的 `focus` 和 `quick` 不代表人工待办。
- `final.json` 在有新增时记录每题的判定、补充和私有缓存键。完整终审输出存放在私有桶的 `2027/verdicts/<verdict_key>.json`。
- `summary.txt`：Codex 根据 `run.json` 写的中文摘要，数字以 JSON 为准。
- `review.md`、`queue.json`、`cases/`、`snapshot.json`：有变化时生成，复核方法见[维护手册](maintaining.md#人工复核)。

下载不会覆盖已有的 `decisions.md`。本次未见的答疑须人工核实，不会自动撤回。

### 运行方式

- 以轻流 ID 为键，比较问题、答复、赛项、来源和附件的摘要；公示编号重排不触发模型。每天处理全部新增和编辑，没有题数上限，运行时限两小时。
- 每题完成即保存缓存，整批写完才推进进度；中断后重新触发会复用已完成的题。
- 镜像固定六本 PDF 手册。PDF 换版后需按[维护手册](maintaining.md#切换到新版本)更新数据，再重建镜像并更新进度文件中的 `books`。
- 初次部署时，从已确认的快照生成 `2027/progress.json`（`books=rm_hotfix.layout.BASE`，`seen=rm_hotfix.daily.fingerprints(基线记录)`），用 `gcloud storage cp --if-generation-match=0` 写入一次。

### 凭据与隔离

- DeepSeek 密钥存于 Secret Manager 的 `rmh-deepseek`。
- 摘要由 Codex CLI 生成，登录会话存于 `rmh-codex`。在可信设备用独立的 `CODEX_HOME` 执行 `codex -c 'cli_auth_credentials_store="file"' login`，再用 `gcloud secrets versions add rmh-codex --data-file="$CODEX_HOME/auth.json"` 保存，之后不要在本机继续使用该会话。每次执行时会话写入权限 0600 的临时文件，刷新后写回新的 Secret 版本。
- 终审接收公开问答、可用附图、候选条款、相关历史答疑和初审意见。[交接摘要](../deploy/cloud-run/instructions.md)只接收批次统计。两者都在独立临时目录运行，禁用 shell、插件、子代理和网页搜索，不传入 DeepSeek 或 Git 凭据。
- GitHub 仓库使用独立可写 Deploy Key，私钥保存在 `rmh-github`。只向任务身份授予该 Secret 的读取权限。密钥能写整个仓库，路径和分支限制由程序执行。仅在推送阶段使用该密钥。撤销写入时先暂停调度，在 GitHub 仓库 Settings → Deploy keys 删除对应公钥。部署其他仓库时修改 `delivery.REPO` 并使用各自的密钥。
- 用 Cloud Storage 对象前提条件实现独占锁，防止两次执行同时使用会话；异常退出超过三小时后锁可被接管。
- 这套登录流程只能用在维护者控制的私有环境，不要交给公开仓库的 CI 或未经审核的代码。

验证会话（会消耗 Codex 额度，不抓取公示、不调用 DeepSeek）：

```sh
gcloud run jobs execute rmh-daily --project="$PROJECT_ID" --region=us-central1 --args=--check-model --wait
```

用 #760 验证真实采集、草稿、终审和仓库权限，可复用模型缓存。该命令只执行 Git 推送预演，不修改正式分支或每日进度。

```sh
gcloud run jobs execute rmh-daily --project="$PROJECT_ID" --region=us-central1 --args=--check-publish --wait
```

### 部署

需要启用 Cloud Run、Artifact Registry、Secret Manager、Cloud Storage、IAM 和 Cloud Scheduler。

| 资源 | 配置 |
| --- | --- |
| 私有桶 `${PROJECT_ID}-private` | 统一桶级权限，禁止公开访问 |
| 运行身份 `rmh-run` | 桶的 objectUser；以上三个 Secret 的 secretAccessor；`rmh-codex` 的 secretVersionAdder |
| 调度身份 `rmh-clock` | 目标 Job 的 run.invoker |

本地准备好解析后的手册 JSON、校验过的 BGE 编码器和索引，安装 Docker 和 uv，把 `CODEX_BINARY` 指向 Linux x86_64 的 Codex CLI，然后运行 `deploy/cloud-run/build.sh`。审查镜像后推送到私有仓库，按摘要部署：

```sh
export REGION=us-central1
gcloud run jobs deploy rmh-daily --project="$PROJECT_ID" --region="$REGION" \
  --image="$IMAGE_BY_DIGEST" --service-account="rmh-run@$PROJECT_ID.iam.gserviceaccount.com" \
  --set-env-vars="PROJECT_ID=$PROJECT_ID,BUCKET=$PROJECT_ID-private" \
  --cpu=2 --memory=4Gi --tasks=1 --parallelism=1 --max-retries=0 --task-timeout=7200s
gcloud run jobs add-iam-policy-binding rmh-daily --project="$PROJECT_ID" --region="$REGION" \
  --member="serviceAccount:rmh-clock@$PROJECT_ID.iam.gserviceaccount.com" --role=roles/run.invoker
gcloud scheduler jobs create http rmh-morning --project="$PROJECT_ID" --location="$REGION" \
  --schedule="0 9 * * *" --time-zone=Asia/Shanghai --http-method=POST \
  --uri="https://run.googleapis.com/v2/projects/$PROJECT_ID/locations/$REGION/jobs/rmh-daily:run" \
  --oauth-service-account-email="rmh-clock@$PROJECT_ID.iam.gserviceaccount.com" \
  --headers="Content-Type=application/json" --message-body='{}' --max-retry-attempts=0
```

常用操作：

```sh
gcloud run jobs executions list --job=rmh-daily --project="$PROJECT_ID" --region=us-central1 --limit=5
gcloud scheduler jobs run rmh-morning --project="$PROJECT_ID" --location=us-central1
gcloud scheduler jobs pause rmh-morning --project="$PROJECT_ID" --location=us-central1
gcloud scheduler jobs resume rmh-morning --project="$PROJECT_ID" --location=us-central1
```

更换镜像时先暂停调度并备份 `2027/progress.json`，仅在资料版本变化时更新其中的 `books`，保留 `seen` 和交接进度，试跑通过后恢复调度。
