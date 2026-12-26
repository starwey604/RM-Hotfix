import { useEffect, useMemo, useRef, useState } from 'react'
import { Dialog } from '@base-ui/react/dialog'
import { Link } from '@tanstack/react-router'
import { useChat } from '@ai-sdk/react'
import {
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  KeyRound,
  MessagesSquare,
  Plug,
  Square,
  SquarePen,
  X,
} from 'lucide-react'
import { Button } from '../components/ui/button'
import { books, conflictLabels, coverage, destination, season } from '../lib/library'
import {
  askTransport,
  checkKey,
  evidence,
  messageText,
  normalizeCitations,
  problem,
  references,
  type AskMessage,
} from './agent'
import { library, type Scope, type Source } from './search'
import { McpGuide } from './mcp-guide'
import type { Request } from './entry'
import icon from '@/logo.svg?inline'
import './panel.css'

type Close = () => void
const storageKey = 'rm-hotfix:ask-key'
const examples = [
  '无人机能通过机库和地面机器人通信吗？起飞有什么限制？',
  'RMUC 和 RMUL 的 R31 分别规定了什么？',
  '自定义终端之间可以用交换机通信吗？',
]
const pdf = books.filter((b) => !b.source.kind).length
const posts = books.filter((b) => b.source.kind === 'bbs').reduce((n, b) => n + b.length, 0)
function Citation({
  doc,
  n,
  close,
  inline = false,
}: {
  doc: Source
  n?: number
  close: Close
  inline?: boolean
}) {
  const { book, page, block } = doc.hit
  const dest = destination(book, page.pdf_page, block.id)
  return (
    <Link
      {...dest}
      search={{ ...dest.search, qa: doc.number }}
      title={doc.title}
      onClick={close}
      className={inline ? 'ask-ref' : 'ask-source'}
    >
      {inline ? (
        '[' + n + ']'
      ) : (
        <>
          {n ? <b>[{n}]</b> : doc.number ? <MessagesSquare /> : <BookOpen />}
          <span>{doc.title}</span>
          <ArrowUpRight />
        </>
      )}
    </Link>
  )
}
function Answer({ message, live, close }: { message: AskMessage; live: boolean; close: Close }) {
  const data = evidence(message)
  const text = normalizeCitations(messageText(message), data?.ids ?? [])
  const db = library('全部')
  const source = (n: number) => db.get(data?.ids[n - 1] ?? '')
  const nums = references(text)
  const valid = nums.filter((n) => source(n))
  const disputes = new Set(valid.flatMap((n) => source(n)?.conflict ?? []))
  return (
    <div className="ask-response">
      {data && (
        <details className="ask-trace">
          <summary aria-live="polite">
            {live
              ? text
                ? '正在回答'
                : data.steps.at(-1) + '，正在分析'
              : '查阅了 ' + data.ids.length + ' 处资料'}
            {data.tokens ? ' · ' + data.tokens.toLocaleString() + ' tokens' : ''}
          </summary>
          {data.steps.map((s, i) => (
            <div key={i}>{s}</div>
          ))}
        </details>
      )}
      <div className="ask-answer">
        {text.split(/(\[\d+\])/g).map((chunk, i) => {
          if (i % 2 === 0) return chunk
          const n = Number(chunk.slice(1, -1)),
            doc = source(n)
          return doc ? (
            <Citation key={i} doc={doc} n={n} close={close} inline />
          ) : (
            <span key={i} className="ask-warn">
              [出处无效]
            </span>
          )
        })}
      </div>
      {text && <p className="ask-attribution">AI 生成，仅供参考</p>}
      {!live && !data?.done && <div className="ask-warn">回答已中断，内容可能不完整</div>}
      {data?.done && (!valid.length || nums.length !== valid.length) && (
        <div className="ask-warn">
          {!valid.length ? '无可核对的引用' : '部分引用无法核对'} · 勿据此判断合规
        </div>
      )}
      {[...disputes].map((c) => (
        <Link
          key={c.id}
          className="ask-warn"
          to="/conflicts"
          search={{ scope: undefined }}
          hash={c.id}
          onClick={close}
        >
          冲突答复 · {conflictLabels[c.status]}　{c.title} ↗
        </Link>
      ))}
      {!live && valid.length > 0 && (
        <details className="ask-cites" open={valid.length <= 4}>
          <summary>核对原文 · {valid.length} 处引用</summary>
          {valid.map((n) => {
            const doc = source(n)!
            return (
              <div key={n}>
                <Citation n={n} doc={doc} close={close} />
                {doc.reply && (
                  <blockquote>
                    <b>{doc.pending ? '仍在评估' : '官方回复'}</b>
                    {doc.reply}
                  </blockquote>
                )}
              </div>
            )
          })}
        </details>
      )}
    </div>
  )
}

function readStoredKey() {
  try {
    return localStorage.getItem(storageKey)?.trim() ?? ''
  } catch {
    return ''
  }
}
function writeStoredKey(value: string) {
  try {
    if (value) localStorage.setItem(storageKey, value)
    else localStorage.removeItem(storageKey)
    return true
  } catch {
    return false
  }
}

export default function Ask({ request, close }: { request: Request | null; close: Close }) {
  const [question, setQuestion] = useState(request?.query?.slice(0, 2000) ?? '')
  const [query, setQuery] = useState('')
  const [config, configure] = useState(false)
  const [mcpOpen, setMcpOpen] = useState(false)
  const [key, setKey] = useState(readStoredKey)
  const [storageError, setStorageError] = useState(false)
  const [scope, setScope] = useState<Scope>('全部')
  const [connection, setConnection] = useState('')
  const [testing, setTesting] = useState(false)
  const check = useRef<AbortController | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const stick = useRef(true)
  const settings = useRef({ key, scope })
  const [transport] = useState(() => askTransport(() => settings.current))
  const { messages, status, error, stop, sendMessage, setMessages, clearError, regenerate } =
    useChat<AskMessage>({ transport, experimental_throttle: 50 })
  const busy = status === 'streaming' || status === 'submitted'
  const results = useMemo(
    () => (query ? library(scope).initial(query).slice(0, 4) : []),
    [query, scope],
  )
  useEffect(() => {
    if (request?.query) {
      setQuestion(request.query.slice(0, 2000))
      setMcpOpen(false)
    }
    if (request) stick.current = true
  }, [request])
  useEffect(() => {
    const timer = setTimeout(() => setQuery(question.trim()), 180)
    return () => clearTimeout(timer)
  }, [question])
  useEffect(() => {
    if (!request || !stick.current) return
    const frame = requestAnimationFrame(() => {
      const node = scroll.current
      if (node) node.scrollTop = node.scrollHeight
    })
    return () => cancelAnimationFrame(frame)
  }, [messages, request, busy, error, query])
  useEffect(() => {
    if (config) document.getElementById('ask-secret')?.focus()
  }, [config])
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.storageArea !== localStorage) return
      if (event.key !== null && event.key !== storageKey) return
      const next = event.newValue?.trim() ?? ''
      settings.current.key = next
      setKey(next)
      setStorageError(false)
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])
  function reset() {
    configure(false)
    setMcpOpen(false)
    clearError()
    setMessages([])
    setQuestion('')
    setQuery('')
    input.current?.focus()
  }
  function updateKey(value: string) {
    const next = value.trim()
    check.current?.abort()
    check.current = null
    setTesting(false)
    setConnection('')
    settings.current.key = next
    setKey(next)
    setStorageError(!writeStoredKey(next))
  }
  async function test() {
    const controller = new AbortController()
    check.current = controller
    setTesting(true)
    setConnection('')
    try {
      const result = await checkKey(
        key,
        AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]),
      )
      if (!controller.signal.aborted) setConnection(result)
    } catch (e) {
      if (!controller.signal.aborted) setConnection(problem(e))
    } finally {
      if (!controller.signal.aborted) setTesting(false)
    }
  }
  function submit(retry = false) {
    const text = question.trim()
    if (busy || (!retry && !text)) return
    if (!key) {
      configure(true)
      return
    }
    settings.current = { key, scope }
    configure(false)
    stick.current = true
    if (retry) {
      void regenerate()
      return
    }
    setQuestion('')
    setQuery('')
    void sendMessage({ text })
  }
  function dismiss() {
    if (busy) void stop()
    configure(false)
    setMcpOpen(false)
    close()
  }
  const first = !messages.length
  return (
    <Dialog.Root
      open={!!request}
      onOpenChange={(open) => {
        if (!open) dismiss()
      }}
    >
      <Dialog.Portal>
        <Dialog.Backdrop className="ask-shade" />
        <Dialog.Popup className="ask-panel" initialFocus={input}>
          <div className="ask-head">
            <Dialog.Title>
              <img src={icon} alt="" /> AI 答疑
            </Dialog.Title>
            <button
              className="ask-mcp-btn"
              aria-expanded={mcpOpen}
              onClick={() => {
                setMcpOpen((open) => !open)
                configure(false)
              }}
            >
              <Plug />
              MCP
            </button>
            <button
              className="ask-key"
              aria-expanded={config}
              onClick={() => {
                configure((open) => !open)
                setMcpOpen(false)
              }}
            >
              <KeyRound />
              {key ? '管理密钥' : '配置密钥'}
            </button>
            <button
              className="icon"
              aria-label="新对话"
              title="新对话"
              disabled={busy}
              onClick={reset}
            >
              <SquarePen />
            </button>
            <Dialog.Close className="icon" aria-label="关闭 AI 答疑">
              <X />
            </Dialog.Close>
          </div>
          <Dialog.Description className="sr-only">
            检索本赛季已收录资料，使用自己的 DeepSeek 密钥提问
          </Dialog.Description>
          <div
            className="ask-body"
            ref={scroll}
            onScroll={(e) => {
              const el = e.currentTarget
              stick.current = el.scrollHeight - el.clientHeight - el.scrollTop < 60
            }}
          >
            {mcpOpen ? (
              <McpGuide back={() => setMcpOpen(false)} />
            ) : first ? (
              <div className="ask-start">
                <h2>想查哪条规则？</h2>
                <p>
                  {season} 赛季 · {pdf} 本手册、{posts} 篇技术评审、{coverage.published} 条官方答疑
                </p>
                {!key && (
                  <p>
                    检索无需密钥 · AI 回答需填写 DeepSeek 密钥，也可{' '}
                    <button
                      type="button"
                      className="ask-inline-link"
                      onClick={() => setMcpOpen(true)}
                    >
                      接入本地 Agent（MCP）
                    </button>{' '}
                    免密钥查证
                  </p>
                )}
              </div>
            ) : (
              messages.map((m, i) =>
                m.role === 'user' ? (
                  <div key={m.id} className="ask-question">
                    {messageText(m)}
                  </div>
                ) : (
                  <Answer
                    key={m.id}
                    message={m}
                    live={busy && i === messages.length - 1}
                    close={dismiss}
                  />
                ),
              )
            )}
            {!mcpOpen && status === 'submitted' && <div role="status">正在检索资料…</div>}
            {!mcpOpen && error && (
              <div role="alert" className="ask-warn">
                {error.message} <button onClick={() => submit(true)}>重试</button>
              </div>
            )}
            {!mcpOpen && !busy && query && (
              <div className="ask-hints">
                <p>本地检索 · {scope === '全部' ? '全部赛项' : scope}</p>
                {results.map((doc) => (
                  <Citation key={doc.id} doc={doc} close={dismiss} />
                ))}
                {!results.length && <span>无匹配资料 · 试试条款编号或换个说法</span>}
              </div>
            )}
            {!mcpOpen && first && !query && (
              <div className="ask-hints">
                <p>试试这样问</p>
                {examples.map((q) => (
                  <button
                    key={q}
                    onClick={() => {
                      setQuestion(q)
                      input.current?.focus()
                    }}
                  >
                    {q}
                    <ArrowUpRight />
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="ask-bottom">
            {config && (
              <div className="ask-config">
                <label htmlFor="ask-secret">DeepSeek API Key</label>
                <ul>
                  <li>保存在当前浏览器本地，刷新或重开仍有效；公用设备用完请清除</li>
                  <li>问题、近期对话和相关资料直接发往 DeepSeek</li>
                  <li>按你的 DeepSeek 账户计费</li>
                </ul>
                <input
                  id="ask-secret"
                  type="password"
                  value={key}
                  placeholder="sk-…"
                  autoComplete="off"
                  spellCheck={false}
                  disabled={busy}
                  onChange={(e) => updateKey(e.target.value)}
                />
                <div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!key || testing || busy}
                    onClick={test}
                  >
                    {testing ? '连接中…' : '测试连接'}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={!key || busy}
                    onClick={() => updateKey('')}
                  >
                    清除密钥
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => {
                      configure(false)
                      input.current?.focus()
                    }}
                  >
                    完成
                  </Button>
                </div>
                {storageError && (
                  <p role="status">浏览器未允许本地保存，当前密钥仅在本次页面有效</p>
                )}
                {connection && <p role="status">{connection}</p>}
              </div>
            )}
            {!mcpOpen && (
              <div className="ask-compose">
                <textarea
                  ref={input}
                  aria-label="向 AI 提问"
                  rows={2}
                  maxLength={2000}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder={first ? '输入问题，先在全站查找资料…' : '继续提问…'}
                  onKeyDown={(e) => {
                    if (!e.nativeEvent.isComposing && e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      submit()
                    }
                  }}
                />
                <div>
                  <select
                    aria-label="答疑赛项"
                    disabled={busy}
                    value={scope}
                    onChange={(e) => setScope(e.target.value as Scope)}
                  >
                    <option value="全部">全部赛项</option>
                    <option>RMUC</option>
                    <option>RMUL</option>
                  </select>
                  <span>{busy ? '关闭面板将停止生成' : 'DeepSeek Flash · 深度思考'}</span>
                  {busy ? (
                    <button aria-label="停止回答" className="ask-send" onClick={() => void stop()}>
                      <Square />
                    </button>
                  ) : (
                    <button
                      className="ask-send"
                      disabled={!question.trim()}
                      aria-label={key ? '发送问题' : '配置密钥后提问'}
                      title={key ? '发送问题' : '配置密钥后提问'}
                      onClick={() => submit()}
                    >
                      <ArrowUp />
                    </button>
                  )}
                </div>
              </div>
            )}
            <p className="ask-disclaimer">
              AI 生成内容可能有误，规则与判罚以 RoboMaster 组委会官方发布为准
            </p>
          </div>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
