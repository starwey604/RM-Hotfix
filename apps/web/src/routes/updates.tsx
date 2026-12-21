import { useState } from 'react'
import css from '@/updates.css?url'
import { createFileRoute } from '@tanstack/react-router'
import {
  ArrowUpRight,
  ChartColumn,
  BookOpen,
  Check,
  ChevronDown,
  Copy,
  History,
  MessageSquareText,
  MessageCircleQuestion,
  Rss,
  Search,
  Timer,
  X,
} from 'lucide-react'
import { Coverage, CoverageHint } from '@/components/coverage'
import { ManualNav } from '@/components/manual-nav'
import { Hint } from '@/components/hint'
import { Button } from '@/components/ui/button'
import { books, compact, sourceQA } from '@/lib/library'
import { manuals, type Code } from '@/lib/catalog'
import raw from '../../../../data/assets/data/updates.json?raw'

type Unit = {
  focus: string
  answer: string
  kind: string
  label: string
  links: { book: Code; label: string; href?: string }[]
}
type Entry = {
  id: string
  source: string
  day: string
  type: string
  label: string
  title: string
  number?: number
  competition?: string
  current: boolean
  scopes: string[]
  book?: Code
  articles?: { title: string; href: string }[]
  migration?: string
  comparison?: string
  units: Unit[]
}
type Feed = { id: string; name: string; path: string }
const updates: { season: number; tracking_since: string; items: Entry[]; feeds: Feed[] } =
  JSON.parse(raw)
const start = new Date(Date.parse(updates.tracking_since) + 8 * 3600000).toISOString().slice(0, 10)

export const Route = createFileRoute('/updates')({
  head: () => ({
    links: [{ rel: 'stylesheet', href: css }],
    meta: [
      { title: '更新动态 · RM Hotfix' },
      {
        name: 'description',
        content: 'RoboMaster 规则手册与官方答疑更新动态，按赛项和手册订阅 RSS',
      },
    ],
  }),
  component: Updates,
})

const feedGroups = [
  { name: '', ids: ['all', 'important'] },
  { name: '赛项', ids: ['RMUC', 'RMUL'] },
  { name: '手册与评审', ids: ['RMU', 'RMUP', 'RMUCP', 'RMULP', 'RMUCA', 'RMULA'] },
]
const feedTags: Record<string, string> = {
  important: '修订 · 换版',
  RMUC: '含共用手册',
  RMUL: '含共用手册',
}

function Subscriptions() {
  const [copied, setCopied] = useState('')
  const [fallback, setFallback] = useState('')
  async function copy(feed: Feed) {
    const address = new URL(feed.path, window.location.origin).href
    setFallback('')
    setCopied('')
    try {
      await navigator.clipboard.writeText(address)
      setCopied(feed.id)
    } catch {
      setFallback(address)
    }
  }
  return (
    <section id="subscriptions" className="news-box">
      <h2>
        <Rss /> RSS 订阅
        <Hint label="订阅说明">复制地址，粘贴到任意 RSS 阅读器</Hint>
      </h2>
      {feedGroups.map(({ name, ids }) => (
        <div key={name || 'main'}>
          {name && <div className="feed-group">{name}</div>}
          {updates.feeds
            .filter((feed) => ids.includes(feed.id))
            .map((feed) => (
              <div key={feed.id} className="feed-row">
                <a href={feed.path}>
                  {feed.name}
                  {feedTags[feed.id] && <small className="feed-tag">{feedTags[feed.id]}</small>}
                  <ArrowUpRight />
                </a>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={'复制' + feed.name + '订阅地址'}
                  title="复制订阅地址"
                  onClick={() => copy(feed)}
                >
                  {copied === feed.id ? <Check /> : <Copy />}
                </Button>
              </div>
            ))}
        </div>
      ))}
      <div role="status">
        {copied && '已复制' + updates.feeds.find((f) => f.id === copied)?.name + '订阅地址'}
        {fallback && (
          <>
            请手动复制地址
            <input
              aria-label="订阅地址"
              readOnly
              onFocus={(e) => e.target.select()}
              value={fallback}
            />
          </>
        )}
      </div>
    </section>
  )
}

function Evidence({ unit, number }: { unit: Unit; number?: number }) {
  return (
    <>
      <p>{unit.answer}</p>
      <div className="news-links">
        {unit.links.map((link, i) =>
          link.href ? (
            <a
              key={link.href}
              href={
                i === 0 && number
                  ? link.href + (link.href.includes('?') ? '&' : '?') + 'qa=' + number
                  : link.href
              }
            >
              {link.label}
              <ArrowUpRight />
            </a>
          ) : (
            <span key={link.label}>{link.label}</span>
          ),
        )}
      </div>
    </>
  )
}

function RecordItem({ item }: { item: Entry }) {
  const [first, ...rest] = item.units
  const manual = books.find((b) => b.code === item.book)
  return (
    <li id={item.id} className="news-entry">
      <div className="news-meta">
        {first && <span data-kind={first.kind}>{first.label}</span>}
        <span>{item.label}</span>
        {item.number && (
          <a href={'#' + item.id}>
            {item.competition} · #{item.number}
          </a>
        )}
        {!item.current && item.type !== 'qa.withdrawn' && <small>历史版本</small>}
      </div>
      <h2>{item.title}</h2>
      {first && <Evidence unit={first} number={item.number} />}
      {rest.length > 0 && (
        <details>
          <summary>
            其余 {rest.length} 项答疑 <ChevronDown />
          </summary>
          {rest.map((unit, i) => (
            <div className="news-extra" key={i}>
              <strong>
                {unit.label} · {unit.focus}
              </strong>
              <Evidence unit={unit} number={item.number} />
            </div>
          ))}
        </details>
      )}
      {item.articles?.map((article) => (
        <div className="news-links" key={article.href}>
          <a href={article.href}>
            {article.title} <ArrowUpRight />
          </a>
        </div>
      ))}
      {item.comparison && (
        <>
          <p>{item.migration}</p>
          <div className="news-links">
            <a href={item.comparison}>
              查看版本对比
              <ArrowUpRight />
            </a>
          </div>
        </>
      )}
      {manual && item.current && (
        <div className="news-links">
          <a href={manual.source.url}>
            {manual.source.kind ? '官方资料' : '官方 PDF'} <ArrowUpRight />
          </a>
        </div>
      )}
    </li>
  )
}

function Timeline({ items }: { items: Entry[] }) {
  const groups = new Map<string, Entry[]>()
  for (const item of items) {
    const day = groups.get(item.day) ?? []
    day.push(item)
    groups.set(item.day, day)
  }
  if (!items.length) return null
  return (
    <section className="news-timeline">
      <div className="news-caption">
        发布记录
        <span>北京时间</span>
      </div>
      {[...groups].map(([day, rows]) => (
        <div className="news-day" key={day}>
          <time dateTime={day}>
            {day.slice(5).replace('-', '/')}
            <small>{day.slice(0, 4)}</small>
          </time>
          <ul>
            {rows.map((item) => (
              <RecordItem key={item.id} item={item} />
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}

function Updates() {
  const [scope, setScope] = useState('all')
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('全部')
  const scoped = updates.items.filter((i) => scope === 'all' || i.scopes.includes(scope))
  const current = scoped.filter((i) => i.current && i.number)
  const units = current
    .flatMap((i) => i.units)
    .filter(
      (u) =>
        scope === 'all' ||
        scope === 'RMUC' ||
        scope === 'RMUL' ||
        u.links.some((l) => l.book === scope),
    )
  const newQuestions = new Set(scoped.filter((i) => i.type === 'qa.published').map((i) => i.source))
  const count = (type: string) => scoped.filter((i) => i.type === type).length
  const metrics = [
    { label: '已收录答疑', value: current.length, icon: MessageSquareText, suffix: '条' },
    {
      label: '规则解释',
      value: units.filter((u) => u.kind === 'clarification').length,
      icon: BookOpen,
      suffix: '项',
    },
    {
      label: '官方评估中',
      value: units.filter((u) => u.kind === 'under_review').length,
      icon: Timer,
      suffix: '项',
    },
    {
      label: '手册更新',
      value: count('manual.released') + count('manual.replaced'),
      icon: History,
      suffix: '次',
    },
  ]
  const q = compact(query)
  const exactNumber = /^#\d+$/.test(q)
  const kinds: Record<string, string> = {
    规则解释: 'clarification',
    评估中: 'under_review',
    正式修订: 'amendment',
  }
  const tabs = ['全部', ...Object.keys(kinds), '手册更新', '修改与撤回']
  const visible = scoped.flatMap((item) => {
    if (filter === '手册更新' && !item.book) return []
    if (filter === '修改与撤回' && !['qa.updated', 'qa.withdrawn'].includes(item.type)) return []
    if (exactNumber && '#' + item.number !== q) return []
    const fullMatch =
      !q ||
      exactNumber ||
      (item.number ? String(item.number).includes(q) : compact(item.title).includes(q))
    const matches = item.units.filter(
      (u) =>
        (!kinds[filter] || u.kind === kinds[filter]) &&
        (['all', 'important', 'RMUC', 'RMUL'].includes(scope) ||
          u.links.some((l) => l.book === scope)) &&
        (fullMatch ||
          compact([u.focus, u.answer, ...u.links.map((l) => l.label)].join(' ')).includes(q)),
    )
    if (matches.length) return [{ ...item, title: matches[0].focus, units: matches }]
    return !item.units.length && !kinds[filter] && (fullMatch || compact(item.title).includes(q))
      ? [item]
      : []
  })
  return (
    <div className="news">
      <header>
        <ManualNav />
        <a className="updates-link" href="#subscriptions">
          <Rss />
          订阅 RSS
        </a>
      </header>
      <main>
        <div className="news-heading">
          <h1>
            更新动态 <span>{updates.season} 赛季</span>
          </h1>
          <div className="news-actions">
            <a
              href={scope === 'all' ? '/conflicts' : '/conflicts?scope=' + scope}
              className="stats-link"
            >
              <MessageCircleQuestion />
              异常答疑
            </a>
            <a href="/stats" className="stats-link">
              <ChartColumn />
              统计分析
            </a>
          </div>
          <select
            aria-label="筛选赛项与手册"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
          >
            {updates.feeds
              .filter((f) => f.id !== 'important')
              .map((f) => (
                <option key={f.id} value={f.id}>
                  {f.id === 'all' ? '全部赛项与手册' : f.name}
                </option>
              ))}
          </select>
        </div>
        <dl className="news-metrics">
          {metrics.map(({ label, value, icon: Icon, suffix }) => (
            <div key={label}>
              <dt>
                <Icon />
                {label}
              </dt>
              <dd>
                {value}
                <small>{suffix}</small>
              </dd>
            </div>
          ))}
        </dl>
        {scope === 'all' && <Coverage />}
        <div className="news-grid">
          <div className="news-log">
            <div className="news-controls">
              <div className="news-search">
                <Search />
                <input
                  id="qa-search"
                  type="search"
                  aria-label="搜索更新"
                  placeholder="搜索答疑编号、条款或关键词"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
                {query && (
                  <button aria-label="清空搜索" onClick={() => setQuery('')}>
                    <X />
                  </button>
                )}
              </div>
              <div className="news-tabs">
                {tabs.map((f) => (
                  <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>
                    {f}
                  </button>
                ))}
              </div>
            </div>
            {exactNumber && <CoverageHint number={Number(q.slice(1))} />}
            <Timeline items={visible} />
            {!visible.length && (
              <div className="news-empty">
                暂无符合条件的更新
                <Button
                  variant="outline"
                  onClick={() => {
                    setScope('all')
                    setQuery('')
                    setFilter('全部')
                  }}
                >
                  清除筛选
                </Button>
              </div>
            )}
          </div>
          <div className="news-side">
            <section className="news-box">
              <h2>
                <History /> 跟踪记录
                <small>自 {start}</small>
              </h2>
              <dl>
                {[
                  ['新增答疑', newQuestions.size, '题'],
                  ['答复修改', count('qa.updated'), '次'],
                  ['答疑撤回', count('qa.withdrawn'), '题'],
                  ['同版文件替换', count('manual.replaced'), '次'],
                ].map(([label, value, unit]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>
                      {value}
                      <small>{unit}</small>
                    </dd>
                  </div>
                ))}
              </dl>
            </section>
            <Subscriptions />
            <section className="news-box">
              <h2>
                <BookOpen /> 当前手册
              </h2>
              {books.map((b) => (
                <a className="news-book" key={b.id} href={b.source.url}>
                  {manuals[b.code].title}
                  <span>
                    {b.source.kind ? 'BBS' : b.version}
                    <ArrowUpRight />
                  </span>
                </a>
              ))}
              <a className="news-book" href="/versions">
                历史版本对比
                <ArrowUpRight />
              </a>
              <a className="news-book" href={sourceQA}>
                官方答疑面板
                <ArrowUpRight />
              </a>
            </section>
          </div>
        </div>
      </main>
    </div>
  )
}
