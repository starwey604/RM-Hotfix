# 每日采集与私有复核单

Cloud Scheduler 每天北京时间 09:00 向 Cloud Run Jobs 的 `jobs:run` 发送 OAuth POST 请求，区域为 `us-central1`。Scheduler 成功仅代表请求被接收。还要查看 Cloud Run 执行结果和当天的文件。部署命令中的 `PROJECT_ID` 指独立的私有 Google Cloud 项目。

## 维护者每天看什么

在已授权的终端、仓库根目录运行以下命令，或在 Cloud Storage 的私有桶里打开 `2027/runs/北京时间日期/`。

```sh
export PROJECT_ID=你的项目ID
deploy/cloud-run/fetch.sh
# 指定日期时使用 deploy/cloud-run/fetch.sh 2026-12-20
```

文件下载到 `.cache/review/cloud-YYYY-MM-DD/`。下载不会改动 `decisions.md`。

- `run.json` 是程序核对出的新增、编辑、本次未见、重点和常规题号等统计。`summary.txt` 是 Codex 写的中文交接摘要。数字以 JSON 为准。
- 有新增或编辑时，打开 `review.md`，按[人工复核指南](review.md)审阅。对应的 `queue.json`、`cases/` 和 `snapshot.json` 在同一目录。没有变化时只生成运行记录和摘要。
- 云端只准备待审材料。未见 ID 须核实，不自动撤回。审核、发布状态和跳过理由由维护者在私有记录中管理。草稿完成不代表批准。任务没有 GitHub 写权限，不会提交或部署前端。

## 采集边界

[每日入口](../rm_hotfix/daily.py)采集 2027 轻流公示。以轻流 ID 为键，比较问题、答复、赛项、来源和附件的摘要。公示号重排不触发模型。每天处理所有新增和编辑，没有题数上限。新版代码会为新增或编辑的记录下载公示附图至私有目录，按来源标注并将可用静态图发送给 DeepSeek。图文草稿和最多一次局部识别统一进入重点复核，原图留在私有批次的 `answer_images/`。缺正文或附件均不可用时不调用模型。无附件题最多三次调用。修改代码后须重建并更新 Job 镜像才会生效。运行时限为两小时。大批量变更可能增加模型费用或超时。

- 初次部署从已确认的历史快照生成 `2027/progress.json`，使用 `books=rm_hotfix.layout.BASE`、`seen=rm_hotfix.daily.fingerprints(基线记录)`。要留给首次试跑的记录从基线里排除。用 `gcloud storage cp --if-generation-match=0` 初始化一次。历史基线仅用于检测后续变化，不等于历史题均已复核。进度丢失或书籍摘要不符时任务会停止。
- 每题完成即保存私有缓存。整批文件写完才推进采集进度。中断后重新触发，可复用已完成的同输入题目，未完成题可能重新付费。快照里未见的 ID 保留原摘要。当天草稿完成后重跑只补缺失的摘要，次日才重新抓取。历史复核单保留在原日期目录。
- 镜像固定六册手册和两组 BBS 技术评审快照。新版 PDF 或网页快照仍须按[换版流程](updates.md#新手册到达时)人工处理，再更新基线版本和镜像。没有自动更新镜像、同步审核结论或发送通知。

## Codex 登录和隔离

只在维护者控制的私有运行环境使用这套登录流程。不要将会话交给公开仓库的 CI、PR 或未经审核的代码。项目开源时把私有执行端与公开发布端分离。按 [OpenAI 私有自动化指南](https://learn.chatgpt.com/docs/auth/ci-cd-auth) 另建会话，避免同一份凭据被两台机器刷新。

1. 在可信设备用单独的空目录设置 `CODEX_HOME`。执行 `codex -c 'cli_auth_credentials_store="file"' login`，通过浏览器登录 ChatGPT。用 `codex login status` 确认。不要复制日常桌面的登录文件。
2. 确认云端没有执行中的任务。用 `gcloud secrets versions add rmh-codex --data-file="$CODEX_HOME/auth.json" --project="$PROJECT_ID"` 保存。完成后安全移除本次专用的本地副本，不再用该会话在本机运行，也不要用 `logout` 撤销云端会话。DeepSeek 密钥放在单独的 `rmh-deepseek` 中。禁止打印、提交凭据或嵌入镜像。
3. 每次执行从 Secret Manager 取最新会话，写入权限为 0600 的临时文件。Codex 自行刷新。若内容变化，即使摘要失败也尝试写回新的 Secret 版本。直接挂载静态密钥无法保存新会话。会话失效、刷新时进程被强杀或保存失败后，需要重新登录。定期核对旧版本并停用已淘汰的凭据。
4. Cloud Run 每次执行只有一个任务。另用 Cloud Storage [对象版本前提条件](https://docs.cloud.google.com/storage/docs/request-preconditions)创建独占锁，防止不同执行同时使用会话。正常结束删除本次创建的锁，异常退出超过三小时才可接管。修改任务超时时同步调整锁时限。
5. Codex 固定使用 `--model gpt-6.3-astra` 和 `model_reasoning_effort="high"`，没有配置降级模型。使用[任务说明](../deploy/cloud-run/instructions.md)和数值统计写交接摘要。工作目录为空，禁用 shell、插件、子代理及网页搜索。原问答、模型草稿和 DeepSeek 密钥不会传入提示词。统计和采集由 Python 控制。

## 验证登录会话

在没有运行中的任务时，可用下列命令从新的容器恢复会话，发出一次简短的 Codex 请求。它会占用 ChatGPT 的 Codex 额度，不抓取轻流、不调用 DeepSeek、不改动当天复核单。检查本次执行日志中的模型、推理强度和 `Codex session verified`。只有 CLI 返回的型号和推理强度字段可以写入日志，原始输出不外发。该参数只覆盖单次执行。

```sh
gcloud run jobs execute rmh-daily --project="$PROJECT_ID" --region=us-central1 --args=--check-model --wait
```

## 部署与排障

Google Cloud 需启用 Cloud Run、Artifact Registry、Secret Manager、Cloud Storage、IAM 和 Cloud Scheduler。使用私有桶 `${PROJECT_ID}-private`，启用统一桶级权限并禁止公开访问。运行身份 `rmh-run` 只需该桶的 objectUser、两个 Secret 的 secretAccessor 和 Codex Secret 的 secretVersionAdder。调度身份 `rmh-clock` 仅需目标 Job 的 run.invoker。两个账号均无需导出长期密钥。

本地准备八份 JSON、校验过的 BGE 编码器和索引，安装 Docker 和 uv，设置 `CODEX_BINARY` 为 Linux x86_64 原生 Codex CLI 0.179.0 可执行文件。执行 `deploy/cloud-run/build.sh`。从旧镜像迁移时，暂停调度并备份 `2027/progress.json`，核对新资料后只更新 `books` 为新版 `rm_hotfix.layout.BASE`，保留已有 `seen` 和交接进度。使用对象代际条件写入，部署匹配的镜像并试跑后恢复调度。脚本只将明确列出的文件交给 Docker。依赖锁来自 Python 3.12 和仓库两份 requirements 加上 `deploy/cloud-run/requirements.txt`。先审查镜像，再推送到私有仓库并按摘要部署。

```sh
export REGION=us-central1
gcloud run jobs deploy rmh-daily --project="$PROJECT_ID" --region="$REGION" \
  --image="$IMAGE_BY_DIGEST" --service-account="rmh-run@$PROJECT_ID.iam.gserviceaccount.com" \
  --set-env-vars="PROJECT_ID=$PROJECT_ID,BUCKET=$PROJECT_ID-private" \
  --cpu=2 --memory=4Gi --tasks=1 --parallelism=1 --max-retries=0 --task-timeout=7200s
gcloud run jobs add-iam-policy-binding rmh-daily --project="$PROJECT_ID" --region="$REGION" \
  --member="serviceAccount:rmh-clock@$PROJECT_ID.iam.gserviceaccount.com" --role=roles/run.invoker
# 仅首次创建定时器时执行
gcloud scheduler jobs create http rmh-morning --project="$PROJECT_ID" --location="$REGION" \
  --schedule="0 9 * * *" --time-zone=Asia/Shanghai --http-method=POST \
  --uri="https://run.googleapis.com/v2/projects/$PROJECT_ID/locations/$REGION/jobs/rmh-daily:run" \
  --oauth-service-account-email="rmh-clock@$PROJECT_ID.iam.gserviceaccount.com" \
  --headers="Content-Type=application/json" --message-body='{}' --max-retry-attempts=0
```

按 [Google 官方调度指南](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule)检查调度身份和区域。下面的命令分别用于查看执行结果、手动触发、暂停和恢复。手动触发也可能产生费用。

```sh
gcloud run jobs executions list --job=rmh-daily --project="$PROJECT_ID" --region=us-central1 --limit=5
gcloud scheduler jobs run rmh-morning --project="$PROJECT_ID" --location=us-central1
gcloud scheduler jobs pause rmh-morning --project="$PROJECT_ID" --location=us-central1
gcloud scheduler jobs resume rmh-morning --project="$PROJECT_ID" --location=us-central1
```
