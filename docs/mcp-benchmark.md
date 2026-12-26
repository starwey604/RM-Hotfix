# MCP 场景验证与基准测试

本文档记录 RM-Hotfix Remote MCP（`/mcp`，Streamable HTTP）在本地 AI Agent 查证 RoboMaster 复杂规则场景下的对照测试结果与完整复现方法。

## 实验设计

### 对照组设置

两组实验在同一台机器上使用 `dsh`（DeepSeek Harness）`headless` 模式、同一模型（`deepseek-flash` via `deepseek-account`）、同一权限预设（`--permission-mode danger-full-access`）运行，使用独立的 `DSH_HOME` 与独立工作目录隔离，不接触 RM-Hotfix 仓库源码与处理后的 JSON 数据：

| 组别 | 工作目录内容 | 首轮（T1）提示 | 资料来源 |
| --- | --- | --- | --- |
| **Agent A（PDF + 轻流）** | 仅含 2027 赛季 6 本官方现行 PDF 硬链接 | 告知本地 6 本 PDF 及轻流官方答疑公示链接 | 本地 PDF + 轻流公示网页 |
| **Agent B（RM-Hotfix MCP）** | 空目录（零 PDF） | 投喂 AI 答疑面板中的「发给 Agent」提示词 | 本地预览 `http://127.0.0.1:4197/mcp` |

两组均在首轮（T1）完成后沿用各自会话（`--session-id`）依次回答问题 1 与问题 2。

### 测试题目（2 道复合题，共 6 个子问点）

两道题均覆盖多本手册、跨赛项差异以及官方答疑的口径反转或未解决冲突（仅读 PDF 容易漏掉官方修订与冲突）：

**问题 1（重装机器人机械结构、检录与装甲遮挡）：**

> 我们正在设计 2027 赛季的重装机器人，需要一次性确认以下 3 个合规问题，请给出明确结论、适用边界和依据（包括最新官方答疑及是否存在冲突答复）：
> 1. 测量重装机器人最大伸展尺寸时，“机体外边缘”究竟是只按底盘算，还是包含机械臂等所有机械结构？早先听说有答疑说“一定是底盘”，后来有没有变化？
> 2. 用电机参与控制模块化 42mm 发射机构的连接固定机构时，全车断电后是否必须仍保持固连？
> 3. 当模块化 42mm 发射机构还放在工作台上时，是否允许进入重装机器人的装甲模块不可遮挡区域（S130）？在获取/装配过程中，这个要求有没有官方冲突或例外情况？

**问题 2（电控 30V 上限、42mm 发射机构检录演变与空中机器人）：**

> 我们电控和空中组同时有 3 个问题要核对，请结合 2027 赛季手册和最新官方答疑逐一作答，并标明依据：
> 1. 制作规范要求最大工作电压不超过 30V，但我们电调（如 C620）里 MOS 驱动自举/电荷泵引脚对地电压会超过 30V，这会不会直接判违规？请说明官方答疑口径的前后变化和最终判定标准。
> 2. 重装机器人模块化 42mm 发射机构检录时，现在还需不需要在未对接状态下单独给发射机构接外部 30V 电源做耐受测试？另外能不能在 A1/A2 加继电器做专门的检录模式，或用电池降压给测速模块供电？
> 3. RMUC 中空中机器人什么时候可以起飞、有无飞行时长限制？另外空中机器人和机库之间的通信是否必须经过裁判系统，要满足哪条规范？

### 标准核对要点（6 个子问点）

- **Q1.1**：以「机器人所有机械结构」为准（`S68`、`#257 → #529 → #578` 已澄清矛盾，及 `#714` 检录初始姿态整机最外缘）。
- **Q1.2**：不需要（`S66`、`#462` 第 1 问；仍须遵守 `S66` 连接结构限制，及 `#36` 对模块化 42mm 发射机构的磁吸例外）。
- **Q1.3**：存在**未解决冲突（待澄清）**——RMUC `#366`（第 5–6 问：不允许）与 RMUL `#462`（第 2 问：工作台上无需考虑遮挡）口径不一致；须并列说明冲突状态与装配过程中已被工作台/木质结构遮挡的例外边界（`#436`、`#449`、`#522`、`#683` 等）。
- **Q2.1**：不以内部单个元器件引脚对地电位直接判违规（`#190`、`#422` 仍在评估 → `#499/#503/#504/#560` 已澄清，按用电设备供电端与回流端电位差判定，但不得升压/串联作供电、储能或执行机构驱动）。
- **Q2.2**：已取消未对接外接 30V 电源流程（`#300/#303 → #600/#694`）；不允许针对检录设专门检录模式（`#694` 问题 7）；允许电池降压给测速模块供电且模块不得自带电池（`#694` 问题 8、`#354`、`#431`、`S145`）。
- **Q2.3**：比赛开始后即可起飞、暂无飞行时长限制、与机库通信不需经裁判系统但须满足 `S22`（`RMUC 表3-7`、`#142`、`#94`、`#26`、`#133`、`#294` 等）。

## 实测结果（2026-12-26，语料更新至 2026-12-20）

Token 数据取自 `dsh headless --json` 每步 `step_end.usage` 之和，其中 `Total = Uncached Input + Cache Read + Output`。

### 耗时、步数与 Token 对比

| 阶段 | 指标 | Agent A（PDF + 轻流） | Agent B（RM-Hotfix MCP） | 对比（B vs A） |
| --- | --- | ---: | ---: | ---: |
| **T1 初始化/配置** | 耗时 | 2.87 s | 12.44 s | +9.57 s（一次性自动配置） |
| | 步数 / 工具调用 | 2 步 / 1 次 | 7 步 / 11 次 | — |
| | Total Tokens | 11,640 | 91,835 | +80,195 |
| **问题 1** | 耗时 | 195.15 s | **79.22 s** | **-59.4%** |
| | 步数 / 工具调用 | 63 步 / 62 次 bash | **3 步 / 11 次 MCP** | **步数 -95.2%** |
| | Uncached Input | 149,857 | **28,204** | -81.2% |
| | Cache Read | 5,297,920 | **85,120** | -98.4% |
| | Output Tokens | 32,221 | **4,573** | -85.8% |
| | **Total Tokens** | **5,479,998** | **117,897** | **-97.8%（46.5×）** |
| **问题 2** | 耗时 | 73.19 s | **77.23 s** | +5.5%（基本持平） |
| | 步数 / 工具调用 | 20 步 / 19 次 bash | **3 步 / 13 次 MCP** | **步数 -85.0%** |
| | Uncached Input | 60,808 | **25,896** | -57.4% |
| | Cache Read | 4,282,368 | **183,168** | -95.7% |
| | Output Tokens | 14,738 | **4,384** | -70.3% |
| | **Total Tokens** | **4,357,914** | **213,448** | **-95.1%（20.4×）** |
| **两题问答合计**（不含 T1） | **总耗时** | **268.34 s** | **156.45 s** | **-41.7%** |
| | **总步数** | **83 步** | **6 步** | **-92.8%** |
| | **Output 合计** | **46,959** | **8,957** | **-80.9%** |
| | **Total Tokens** | **9,837,912** | **331,345** | **-96.6%（29.7×）** |
| **全程总计**（含 T1 配置） | **总耗时** | **271.21 s** | **168.89 s** | **-37.7%** |
| | **Total Tokens** | **9,849,552** | **423,180** | **-95.7%（23.3×）** |

### 回答正确性对比

| 子问点 | Agent A（PDF + 轻流） | Agent B（RM-Hotfix MCP） | 说明 |
| --- | :---: | :---: | --- |
| **Q1.1** 外边缘定义 | ✅ | ✅ | 均识别 `#257→#529→#578` 与 `#714`；MCP 组附带直链 |
| **Q1.2** 断电固连 | ✅ | ✅ | 均识别 `S66` 与 `#462.u1`；MCP 组补充 `#36` 磁吸例外 |
| **Q1.3** S130 工作台冲突 | ⚠️ | ✅ | A 摘要直接给出“未连接时可不计遮挡”，弱化了 RMUC `#366` 未正式撤回的风险；MCP 组通过 `get_conflicts` 明确标出「待澄清」冲突并并列双方口径 |
| **Q2.1** 30V 与自举 | ✅ | ✅ | MCP 组额外标明 `#422` 拟改条文为 `pending`（仍在评估，不可作生效变更） |
| **Q2.2** 42mm 检录演变 | ✅ | ✅ | 均覆盖外电源取消、禁检录模式、允许电池降压供电 |
| **Q2.3** 空中机器人 | ✅ | ✅ | 均覆盖起飞时机、时长限制、`S22` 与机库内外通信边界 |
| **得分** | **5.5 / 6** | **6 / 6** | MCP 组每条依据均附可点击的原文与冲突记录链接 |

## 关键观察与局限

- **自动配置实测**：Agent B 仅凭 AI 答疑面板中的「发给 Agent」提示词，在 12.44 秒内自行定位当前客户端的 `$DSH_HOME/profiles/headless/cordis.patch.yml`，无损追加 `@deepseek-ai/dsh-mcp-client`（`transport: streamable-http`）配置并调用 `get_overview` 完成连通校验。
- **开销差距来源**：轻流公示为动态前端页面，Agent A 在 Q1 中耗费 62 次 `bash` 调用（195.15 s、548 万 tokens）现场分析前端脚本并拉取全部 760 条公示保存为本地 `qa_all.json`，再把 6 本 PDF 转文本反复 `grep`/`sed`；Q2 虽复用了本地缓存（73.19 s），但大段文本输出仍使 Cache Read 达到 428 万 tokens。相比之下，MCP 服务端（[`server.ts`](../apps/web/src/mcp/server.ts)）以紧凑 JSON 返回结构化条款、答疑原文、冲突标注与直链，并通过 `instructions` 引导按问点并行检索与及时收口，两题各仅用 3 步即完成核对。
- **采样局限**：本实验为 2 道复合题（6 个子问点）的单次采样，用于衡量真实复杂查证工作流的典型开销与体验差异，不能代替大样本统计评测（自动化召回评测见[评测文档](evaluation.md#ai-答疑)）。另外，在无 shell、禁外网或轻流前端结构变更的环境中，基线爬虫路径会直接失效。

## 复现方法

### 前置条件

- 已完成 `python -m rm_hotfix.build` 和 `pnpm --dir apps/web build`；
- 已安装 `dsh`（DeepSeek Harness）并完成登录（或已导出 `DEEPSEEK_API_KEY`）；
- 本机装有 `pdftotext`（供基线 PDF Agent 使用）。

### 1. 启动本地 MCP 预览服务

```sh
cd apps/web
npx vite preview --config preview.config.ts --host 127.0.0.1 --port 4197 --strictPort
```

验证端点可用：

```sh
curl -sS -H 'Accept: text/html' http://127.0.0.1:4197/mcp
```

### 2. 准备两个隔离环境

在临时目录（避免污染仓库与 `~/.dsh`）准备基线目录 `work-pdf`（仅放 6 本现行 PDF 硬链接）和空目录 `work-mcp`，以及各自独立的 `DSH_HOME`：

```sh
BENCH=/tmp/rm-hotfix-mcp-bench
rm -rf "$BENCH"
mkdir -p "$BENCH/work-pdf" "$BENCH/work-mcp" "$BENCH/dsh-home-pdf" "$BENCH/dsh-home-mcp" "$BENCH/logs"

for f in \
  RMUC-rules-V1.0.0-4ff71c2945d578c444ae5b9620e43dfb.pdf \
  RMUL-rules-V1.0.0-d75e932a7d69dd2fa53906dfc67512be.pdf \
  RMU-specs-V1.0.0-39175fdc1c263b10ec44727c5689c329.pdf \
  RMU-protocol-V1.0.0-1ce2ec4322d6eb989122f6b651ef96a1.pdf \
  RMUC-participant-V1.1.0-c84ebb8c1e330e2a063c43e7be5b7627.pdf \
  RMUL-participant-V1.1.0-4b954ef55ed6812acb7c9bc1886dca66.pdf
do
  ln "$PWD/data/manuals/2027/$f" "$BENCH/work-pdf/$f"
done

for h in "$BENCH/dsh-home-pdf" "$BENCH/dsh-home-mcp"; do
  cp -a ~/.dsh/.credentials.yaml ~/.dsh/llm-deepseek ~/.dsh/profiles "$h/" 2>/dev/null || true
  mkdir -p "$h/sessions" "$h/storages" "$h/cache" "$h/attachments"
  # 若使用 dsh 账号登录而非 DEEPSEEK_API_KEY 环境变量，启用账号认证与默认模型
  cat > "$h/profiles/headless/cordis.patch.yml" << 'YAML'
- id: authorization
  disabled: false
- id: credentials
  disabled: false
- id: deepseek-account
  disabled: false
- id: agent-default-model
  config:
    provider: deepseek-account
    model: deepseek-flash
YAML
done
```

### 3. 执行对话并采集 JSONL 日志

每轮使用 `dsh headless --json --permission-mode danger-full-access`，首轮输出中取 `type == "session"` 的 `sessionId`，后续轮次传入 `--session-id <sessionId>`：

```sh
# Agent B 第 1 轮：在空目录中用「发给 Agent」提示词自动配置 MCP
(
  cd "$BENCH/work-mcp"
  DSH_HOME="$BENCH/dsh-home-mcp" dsh headless --json --permission-mode danger-full-access \
    "$(cat prompt-mcp-t1.txt)" > "$BENCH/logs/mcp-t1.jsonl"
)

# 提取 sessionId 后依次提问 Q1、Q2（每次启动会自动加载已写入的 cordis.patch.yml）
SID_MCP=$(python3 -c "import json; print(next(json.loads(l)['sessionId'] for l in open('$BENCH/logs/mcp-t1.jsonl') if json.loads(l).get('type')=='session'))")
(
  cd "$BENCH/work-mcp"
  DSH_HOME="$BENCH/dsh-home-mcp" dsh headless --json --permission-mode danger-full-access \
    --session-id "$SID_MCP" "$(cat prompt-q1.txt)" > "$BENCH/logs/mcp-q1.jsonl"
  DSH_HOME="$BENCH/dsh-home-mcp" dsh headless --json --permission-mode danger-full-access \
    --session-id "$SID_MCP" "$(cat prompt-q2.txt)" > "$BENCH/logs/mcp-q2.jsonl"
)
```

Agent A 按相同方式在 `$BENCH/work-pdf` 与 `DSH_HOME="$BENCH/dsh-home-pdf"` 中运行 T1（告知 6 本 PDF 与轻流链接）及相同的 Q1、Q2。

### 4. 统计 Token 与步数

```sh
python3 - << 'EOF'
import json, pathlib
for p in sorted(pathlib.Path("/tmp/rm-hotfix-mcp-bench/logs").glob("*.jsonl")):
    events = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    usages = [e["usage"] for e in events if e.get("type") == "status" and e.get("phase") == "step_end" and e.get("usage")]
    tools = [e for e in events if e.get("type") == "tool_call"]
    sums = {k: sum(u.get(k, 0) for u in usages) for k in ("inputTokens", "cacheReadTokens", "outputTokens", "totalTokens")}
    print(p.name, f"steps={len(usages)}", f"tools={len(tools)}", sums)
EOF
```
