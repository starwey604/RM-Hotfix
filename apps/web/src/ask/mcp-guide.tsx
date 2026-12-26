import { useState } from 'react'
import { ArrowLeft, ArrowUpRight, Check, Copy } from 'lucide-react'
import { Button } from '../components/ui/button'
import { season } from '../lib/library'

type Tab = 'agent' | 'claude' | 'codex' | 'cursor' | 'json'

const tabs: { id: Tab; label: string }[] = [
  { id: 'agent', label: '发给 Agent' },
  { id: 'claude', label: 'Claude Code' },
  { id: 'codex', label: 'Codex' },
  { id: 'cursor', label: 'Cursor' },
  { id: 'json', label: '通用 JSON' },
]

const tools = [
  ['get_overview', '当前赛季、手册版本清单与答疑收录统计'],
  ['search_rules', '关键词或条款编号搜索手册、表格与技术评审'],
  ['search_qa', '关键词或答疑编号搜索官方答疑问点'],
  ['get_rule', '读取完整条款、判罚及关联答疑'],
  ['get_qa', '按编号查看整题原始问答与已收录问点'],
  ['get_section', '展开条款所属章节上下文'],
  ['get_conflicts', '列出冲突答复与后续澄清状态'],
] as const

function parseMcpResponse(text: string, contentType: string) {
  if (contentType.includes('text/event-stream')) {
    for (const line of text.split(/\r?\n/)) {
      if (line.startsWith('data:')) {
        const body = line.slice(5).trim()
        if (body) return JSON.parse(body)
      }
    }
    throw new Error('Empty SSE stream')
  }
  return JSON.parse(text)
}

export function McpGuide({ back }: { back: () => void }) {
  const [tab, setTab] = useState<Tab>('agent')
  const [copied, setCopied] = useState('')
  const [testing, setTesting] = useState(false)
  const [status, setStatus] = useState('')

  const endpoint =
    typeof window !== 'undefined' && window.location.origin.startsWith('http')
      ? window.location.origin + '/mcp'
      : 'https://rmhotfix.tech/mcp'

  const agentPrompt = `请帮我把 RM-Hotfix 的公开只读规则检索服务配置为 MCP Server，方便后续查询 RoboMaster ${season} 赛季规则手册、技术评审文章和官方答疑。

配置信息：
- 名称：rm-hotfix
- 传输方式：Streamable HTTP（公开只读，无需 API Key）
- 地址：${endpoint}

请**只为你当前所处的这一个客户端**完成配置（无需排查或修改其他未使用的工具配置），并保留已有配置条目不覆盖：
- Claude Code：claude mcp add --transport http rm-hotfix ${endpoint}
- Codex：codex mcp add rm-hotfix --url ${endpoint}
- DeepSeek Harness (dsh)：在当前 profile 的 $DSH_HOME/profiles/<profile>/cordis.patch.yml 末尾追加一条 insert 项，挂载 @deepseek-ai/dsh-mcp-client（serverName: rm-hotfix, transport: streamable-http, url: ${endpoint}）
- Cursor / VS Code / Antigravity / Windsurf / Cline 等：在 mcpServers 中添加 { "rm-hotfix": { "url": "${endpoint}" } }
- 若当前客户端仅支持 stdio：可用 npx -y mcp-remote ${endpoint} 桥接

配置完成后，用最少步骤验证连通性并调用 get_overview，简要汇报当前收录的手册与更新日期即可。后续查询规则时，按问点并行调用搜索工具，证据充分即直接给出精炼结论与原文链接，避免重复查同一条资料。`

  const claudeCmd = `claude mcp add --transport http rm-hotfix ${endpoint}`
  const codexCmd = `codex mcp add rm-hotfix --url ${endpoint}`
  const jsonConfig = JSON.stringify(
    {
      mcpServers: {
        'rm-hotfix': {
          url: endpoint,
        },
      },
    },
    null,
    2,
  )
  const cursorDeeplink =
    'cursor://anysphere.cursor-deeplink/mcp/install?name=rm-hotfix&config=' +
    encodeURIComponent(btoa(JSON.stringify({ url: endpoint })))

  const snippet =
    tab === 'agent'
      ? agentPrompt
      : tab === 'claude'
        ? claudeCmd
        : tab === 'codex'
          ? codexCmd
          : jsonConfig

  const hint =
    tab === 'agent'
      ? '把下面这段话直接发给你的本地 AI Agent（Claude Code、Cursor、Codex、Antigravity 等），让它自动完成配置并自检：'
      : tab === 'claude'
        ? '在终端运行下面这行命令即可添加（项目级或全局均可）：'
        : tab === 'codex'
          ? '在终端运行下面这行命令即可写入 Codex 配置：'
          : tab === 'cursor'
            ? '点击下方按钮在 Cursor 中一键安装，或手动把配置写入 .cursor/mcp.json：'
            : '粘贴到 Antigravity、VS Code、Windsurf、Cline 或 Cherry Studio 的 MCP 配置中（仅支持 stdio 的旧客户端可用 npx -y mcp-remote ' +
              endpoint +
              ' 桥接）：'

  async function copy(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(id)
      setTimeout(() => setCopied((cur) => (cur === id ? '' : cur)), 2000)
    } catch {
      setStatus('浏览器未允许写入剪贴板，请手动选中复制。')
    }
  }

  async function testEndpoint() {
    setTesting(true)
    setStatus('')
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json, text/event-stream',
        },
        body: JSON.stringify({
          jsonrpc: '2.0',
          id: 1,
          method: 'initialize',
          params: {
            protocolVersion: '2025-03-26',
            capabilities: {},
            clientInfo: { name: 'rm-hotfix-web', version: '1.0.0' },
          },
        }),
        signal: AbortSignal.timeout(8000),
      })
      if (!response.ok) {
        setStatus('MCP 端点响应异常（HTTP ' + response.status + '）')
        return
      }
      const data = parseMcpResponse(
        await response.text(),
        response.headers.get('content-type') ?? '',
      )
      const name = data?.result?.serverInfo?.name
      setStatus(name ? '已连接 ' + name + ' MCP 服务' : 'MCP 端点已响应，但返回格式异常')
    } catch {
      setStatus('未能连接 /mcp 端点（纯静态本地环境需通过预览或线上域名访问）')
    } finally {
      setTesting(false)
    }
  }

  return (
    <div className="ask-mcp">
      <div className="ask-mcp-top">
        <button type="button" className="ask-mcp-back" onClick={back}>
          <ArrowLeft />
          返回对话
        </button>
        <span className="ask-mcp-badge">Streamable HTTP · 公开只读 · 免密钥</span>
      </div>

      <h3>接入本地 AI Agent（MCP）</h3>
      <p className="ask-mcp-lead">
        把 RM-Hotfix 作为工具接入你本地的 AI 编程或对话客户端，由本地模型直接检索 {season}{' '}
        赛季手册、技术评审和每日更新的官方答疑，无需填写 DeepSeek 密钥。
      </p>

      <div className="ask-mcp-endpoint">
        <code>{endpoint}</code>
        <Button
          size="sm"
          variant="outline"
          aria-label="复制 MCP 地址"
          onClick={() => void copy('endpoint', endpoint)}
        >
          {copied === 'endpoint' ? <Check /> : <Copy />}
          {copied === 'endpoint' ? '已复制' : '复制地址'}
        </Button>
        <Button size="sm" variant="outline" disabled={testing} onClick={() => void testEndpoint()}>
          {testing ? '检测中…' : '测试连接'}
        </Button>
      </div>
      {status && (
        <p role="status" className="ask-mcp-status">
          {status}
        </p>
      )}

      <div className="ask-mcp-tabs" role="tablist" aria-label="MCP 接入方式">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={tab === item.id ? 'active' : undefined}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="ask-mcp-card" role="tabpanel">
        <p>{hint}</p>
        {tab === 'cursor' && (
          <div className="ask-mcp-cursor">
            <a href={cursorDeeplink} className="ask-mcp-install">
              在 Cursor 中一键安装
              <ArrowUpRight />
            </a>
          </div>
        )}
        <pre className={tab === 'agent' ? 'ask-mcp-prompt' : undefined}>
          <code>{snippet}</code>
        </pre>
        <div className="ask-mcp-actions">
          <Button size="sm" onClick={() => void copy('snippet', snippet)}>
            {copied === 'snippet' ? <Check /> : <Copy />}
            {copied === 'snippet'
              ? '已复制'
              : tab === 'agent'
                ? '复制这段话发给 Agent'
                : tab === 'claude' || tab === 'codex'
                  ? '复制命令'
                  : '复制配置'}
          </Button>
          <a href="/llms.txt" target="_blank" rel="noreferrer" className="ask-mcp-llms">
            查看 llms.txt
            <ArrowUpRight />
          </a>
        </div>
      </div>

      <details className="ask-mcp-tools">
        <summary>可调用工具一览（{tools.length} 个只读工具）</summary>
        <ul>
          {tools.map(([name, desc]) => (
            <li key={name}>
              <code>{name}</code>
              <span>{desc}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  )
}
