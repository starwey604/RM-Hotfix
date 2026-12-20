import { useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import {
  Activity,
  ArrowUpRight,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FilePenLine,
  History,
  LibraryBig,
  MessageCircleQuestion,
  MessageSquareText,
  ScrollText,
} from 'lucide-react'
import { Coverage } from '@/components/coverage'
import { Hint } from '@/components/hint'
import { ManualNav } from '@/components/manual-nav'
import { manuals, codes, type Code } from '@/lib/catalog'
import { books } from '@/lib/library'
import raw from '../../../../data/assets/data/stats.json?raw'
import base from '@/updates.css?url'
import style from '@/stats.css?url'

const series = {
  question: { title: '收录答疑', icon: MessageSquareText, unit: '条' },
  effect: { title: '正式生效变动', icon: ScrollText, unit: '次' },
  edit: { title: '官方答复修改', icon: FilePenLine, unit: '次' },
  manual: { title: '手册更新', icon: LibraryBig, unit: '次' },
}
type Kind = keyof typeof series
const kinds = Object.keys(series) as Kind[]
type Row = {
  id: string
  title: string
  kind: Kind
  day: string | null
  scopes: string[]
  href?: string
  before?: string | null
  after?: string | null
  basis?: string
  targets: { name: string; book: Code; href: string }[]
  sources?: { event: string; label: string; quote: string }[]
}
type Rank = { name: string; book: Code; heading: string; href: string; ids: string[] }
type View = {
  doubts: number
  pending_reviews: number
  conflicts: { total: number; open: number; resolved: number; possible: number }
  totals: Partial<Record<Kind, number>>
  weeks: { day: string; ids: string[] }[]
  rankings: Partial<
    Record<'chapters' | 'question' | 'question_other' | 'effect' | 'effect_other', Rank[]>
  >
}
type Scope = 'all' | Code
const data: {
  season: number
  tracking_since: string
  latest_event: string
  pending: number
  views: Record<Scope, View>
  rows: Record<string, Row>
} = JSON.parse(raw)
const byId = (id: string) => data.rows[id]
const dayMs = 86400000
const stamp = (d: number) => new Date(d).toISOString().slice(0, 10)
const short = (d: string) => d.slice(5).replace('-', '/')
const monday = (day: string) => {
  const d = new Date(day)
  return d.getTime() - ((d.getUTCDay() + 6) % 7) * dayMs
}

export const Route = createFileRoute('/stats')({
  head: () => ({
    meta: [
      { title: '统计分析 · RM Hotfix' },
      {
        name: 'description',
        content: 'RoboMaster 规则变动、答疑趋势、热门条款与正式生效依据',
      },
    ],
    links: [
      { rel: 'stylesheet', href: base },
      { rel: 'stylesheet', href: style },
    ],
  }),
  component: Stats,
})

function Records({ ids }: { ids: string[] }) {
  return (
    <div className="stat-records">
      {ids.map(byId).map((r) =>
        r.kind === 'effect' ? (
          <details className="effect-detail" key={r.id}>
            <summary>
              <span>{r.day || '生效日不详'}</span>
              {r.title}
              <ChevronDown />
            </summary>
            <div>
              <p>
                <b>变动前</b>
                {r.before ?? '新增要求'}
              </p>
              <p>
                <b>变动后</b>
                {r.after ?? '已取消'}
              </p>
              <p>
                <b>生效依据</b>
                {r.basis}
              </p>
              <a href={r.targets[0].href}>
                {manuals[r.targets[0].book].title} · {r.targets[0].name}
                <ArrowUpRight />
              </a>
              {r.sources?.map((s) => (
                <blockquote key={s.event + s.label}>
                  {s.quote}
                  <a href={'/updates#' + s.event}>
                    {s.label}
                    <ArrowUpRight />
                  </a>
                </blockquote>
              ))}
            </div>
          </details>
        ) : (
          <a key={r.id} href={r.href}>
            <span>{r.day}</span>
            <strong>{r.title}</strong>
            <ArrowUpRight />
          </a>
        ),
      )}
    </div>
  )
}

function Ranking({
  title,
  entries = [],
  chapters = false,
}: {
  title: string
  entries?: Rank[]
  chapters?: boolean
}) {
  return (
    <section className="news-box stat-rank">
      <h2>
        {title}
        <small>{chapters ? '按题去重' : 'TOP 10'}</small>
      </h2>
      {entries.length === 0 && (
        <div className="stat-blank">
          <ScrollText />
          尚无可核实记录
        </div>
      )}
      {entries.slice(0, 10).map((r, i) => (
        <details key={r.book + r.href + r.name}>
          <summary>
            <b>{String(i + 1).padStart(2, '0')}</b>
            <div>
              <strong>
                {r.book} · {r.name}
              </strong>
              {!chapters && r.heading !== r.name && <small>{r.heading}</small>}
              <div className="rank-track">
                <div style={{ width: (r.ids.length / entries[0].ids.length) * 100 + '%' }} />
              </div>
            </div>
            <em>{r.ids.length}</em>
            <ChevronDown />
          </summary>
          <Records ids={r.ids} />
          {!chapters && (
            <a href={r.href}>
              查看手册原文
              <ArrowUpRight />
            </a>
          )}
        </details>
      ))}
    </section>
  )
}

function Trend({ view }: { view: View }) {
  const weeks = new Map(view.weeks.map((w) => [w.day, w.ids]))
  const first = Math.min(
    monday(data.tracking_since),
    monday(view.weeks[0]?.day ?? data.tracking_since),
  )
  const last = Math.max(
    monday(data.latest_event),
    monday(view.weeks.at(-1)?.day ?? data.latest_event),
  )
  const [offset, setOffset] = useState(0)
  const [calendar, setCalendar] = useState(false)
  const [picked, setPicked] = useState('')
  const [hidden, setHidden] = useState<Kind[]>([])
  const end = last - offset * 7 * dayMs
  const days = Array.from({ length: Math.min(12, 1 + (end - first) / dayMs / 7) }, (_, i) =>
    stamp(end - i * 7 * dayMs),
  ).reverse()
  const active = kinds.filter((k) => !hidden.includes(k))
  const points = days.map((day) => {
    const ids = (weeks.get(day) ?? []).filter((id) => active.includes(byId(id).kind))
    const parts = active.map((kind) => ({
      kind,
      n: ids.filter((id) => byId(id).kind === kind).length,
    }))
    return { day, ids, parts }
  })
  const max = Math.max(2, ...points.map((p) => p.ids.length))
  const dates = points.map(({ day, ids }) =>
    Array.from({ length: 7 }, (_, n) => {
      const date = stamp(Date.parse(day) + n * dayMs)
      return { day: date, ids: ids.filter((id) => byId(id).day === date) }
    }),
  )
  const selected = (calendar ? dates.flat() : points).find((p) => p.day === picked)
  const changeWindow = (delta: number) => {
    setPicked('')
    setOffset(offset + delta)
  }
  return (
    <section className="news-box stat-trend">
      <h2>
        <Activity />
        <span className="stat-modes">
          {['每周动态', '日历'].map((label, i) => (
            <button
              key={label}
              aria-pressed={calendar === !!i}
              onClick={() => {
                setPicked('')
                setCalendar(!!i)
              }}
            >
              {label}
            </button>
          ))}
        </span>
        <span className="week-pager">
          <button
            aria-label="前十二周"
            disabled={Date.parse(days[0]) <= first}
            onClick={() => changeWindow(12)}
          >
            <ChevronLeft />
          </button>
          {short(days[0])} – {short(stamp(end + 6 * dayMs))}
          <button aria-label="后十二周" disabled={!offset} onClick={() => changeWindow(-12)}>
            <ChevronRight />
          </button>
        </span>
      </h2>
      <div className="stat-legend">
        {kinds.map((k) => (
          <button
            key={k}
            aria-pressed={active.includes(k)}
            onClick={() =>
              setHidden(active.includes(k) ? [...hidden, k] : hidden.filter((v) => v !== k))
            }
          >
            <i data-series={k} />
            {series[k].title}
          </button>
        ))}
      </div>
      {calendar ? (
        <div className="stat-calendar">
          <div>
            {Array.from('一二三四五六日').map((d) => (
              <span key={d}>{d}</span>
            ))}
          </div>
          {dates.map((week, i) => (
            <div key={days[i]}>
              {week.map(({ day, ids }) => {
                const tip = day + ' · ' + ids.length + ' 条记录'
                return (
                  <button
                    key={day}
                    aria-label={tip}
                    title={tip}
                    data-level={Math.min(ids.length, 4)}
                    aria-pressed={picked === day}
                    onClick={() => setPicked(day === picked ? '' : day)}
                  >
                    {ids.length || ''}
                  </button>
                )
              })}
              <small>{short(days[i])}</small>
            </div>
          ))}
        </div>
      ) : (
        <div className="stat-bars">
          <div className="stat-scale">
            <span>{max}</span>
            <span>0</span>
          </div>
          {points.map(({ day, ids, parts }) => {
            const tip =
              day + ' 当周，' + parts.map((p) => series[p.kind].title + ' ' + p.n).join('，')
            return (
              <button
                key={day}
                title={tip}
                aria-label={tip}
                aria-pressed={picked === day}
                onClick={() => setPicked(picked === day ? '' : day)}
              >
                <span className="stack" style={{ height: (ids.length / max) * 100 + '%' }}>
                  {ids.length > 0 && <strong>{ids.length}</strong>}
                  {parts
                    .filter((p) => p.n > 0)
                    .map((p) => (
                      <i key={p.kind} data-series={p.kind} style={{ flex: p.n }} />
                    ))}
                </span>
                <small>{short(day)}</small>
              </button>
            )
          })}
        </div>
      )}
      {selected && (
        <div className="stat-picked">
          <b>
            {selected.day} {calendar ? '' : '当周'} · {selected.ids.length} 条记录
          </b>
          <Records ids={selected.ids} />
        </div>
      )}
      <p>
        {calendar ? '点击日期查看明细' : '周一起算 · 点击柱形查看明细'}
        <Hint label="日期口径">
          <ul>
            <li>答疑：提问创建日</li>
            <li>正式变动：生效日</li>
            <li>其他：本站登记日</li>
          </ul>
        </Hint>
      </p>
    </section>
  )
}

function Dashboard({ scope }: { scope: Scope }) {
  const view = data.views[scope]
  const [selected, setSelected] = useState<Kind>()
  const rows = Object.values(data.rows).filter((r) => scope === 'all' || r.scopes.includes(scope))
  const undated = rows.filter((r) => !r.day)
  const effects = rows.filter((r) => r.kind === 'effect')
  const editions = rows.filter((r) => r.kind === 'manual')
  const [other, setOther] = useState(['RMUP', 'RMUCA', 'RMULA'].includes(scope))
  const rank = view.rankings
  return (
    <>
      <div className="news-metrics stat-metrics">
        {kinds.map((k) => {
          const { title, icon: Icon, unit } = series[k]
          return (
            <button
              key={k}
              aria-pressed={selected === k}
              onClick={() => setSelected(selected === k ? undefined : k)}
            >
              <span>
                <Icon />
                {title}
              </span>
              <strong>
                {view.totals[k] ?? (k === 'question' ? 0 : '—')}
                {(view.totals[k] || k === 'question') && <small>{unit}</small>}
              </strong>
            </button>
          )
        })}
        <a
          className="anomaly-metric"
          href={scope === 'all' ? '/conflicts' : '/conflicts?scope=' + scope}
        >
          <span>
            <MessageCircleQuestion />
            异常答疑
            <ArrowUpRight />
          </span>
          <span className="anomaly-counts">
            <span>
              <b>{view.pending_reviews}</b>待核实
            </span>
            <span>
              <b>{view.doubts}</b>疑惑
            </span>
            <span>
              <b>{view.conflicts.total}</b>冲突组
            </span>
          </span>
        </a>
      </div>
      {scope === 'all' && <Coverage />}
      {selected && (
        <section className="news-box stat-selected">
          <h2>
            {series[selected].title}
            <button onClick={() => setSelected(undefined)}>收起</button>
          </h2>
          {!view.totals[selected] && <p>暂无记录</p>}
          <Records ids={rows.filter((r) => r.kind === selected).map((r) => r.id)} />
        </section>
      )}
      <div className="stat-grid">
        <Trend view={view} />
        <Ranking title="答疑章节分布" entries={rank.chapters} chapters />
      </div>
      <div className="stat-subhead">
        <h2>热门位置</h2>
        <div>
          {['编号条款', '章节与图表'].map((t, i) => (
            <button key={t} aria-pressed={other === !!i} onClick={() => setOther(!!i)}>
              {t}
            </button>
          ))}
        </div>
      </div>
      <div className="stat-grid stat-pair">
        <Ranking title="最常被问" entries={other ? rank.question_other : rank.question} />
        <Ranking title="最常被改" entries={other ? rank.effect_other : rank.effect} />
      </div>
      <p className="stat-note">
        仅计主要位置
        <Hint label="排行口径">
          <ul>
            <li>同一题多次提到同一条款，计 1 次</li>
            <li>多份公告指向同一项生效变动，计 1 次</li>
          </ul>
        </Hint>
      </p>
      {effects.length > 0 && selected !== 'effect' && (
        <section className="news-box stat-selected">
          <h2>
            <ScrollText />
            正式变动与依据
          </h2>
          {undated.length > 0 && <p>{undated.length} 项生效日期不详，不计入周趋势</p>}
          <Records ids={effects.map((r) => r.id)} />
        </section>
      )}
      <section className="news-box stat-versions">
        <h2>
          <History />
          手册版本记录
          <a className="stats-link" href="/versions">
            历史版本对比
            <ArrowUpRight />
          </a>
        </h2>
        <div>
          {books
            .filter(
              (b) =>
                scope === 'all' ||
                scope === b.code ||
                (['RMUC', 'RMUL'].includes(scope) &&
                  (['RMU', 'RMUP'].includes(b.code) || b.code.startsWith(scope))),
            )
            .map((b) => (
              <a key={b.id} href={b.source.url}>
                {manuals[b.code].title}
                <b>{b.source.kind ? 'BBS' : b.version}</b>
                <ArrowUpRight />
              </a>
            ))}
        </div>
        <Records ids={editions.map((r) => r.id)} />
        {!editions.length && <p>本季暂无换版</p>}
      </section>
    </>
  )
}

function Stats() {
  const [scope, setScope] = useState<Scope>('all')
  return (
    <div className="news stats-page">
      <header>
        <ManualNav />
        <a href="/updates" className="updates-link">
          <History />
          更新动态
        </a>
      </header>
      <main>
        <div className="news-heading">
          <h1>
            统计分析 <span>{data.season} 赛季</span>
          </h1>
          <select
            aria-label="筛选赛项与手册"
            value={scope}
            onChange={(e) => setScope(e.target.value as Scope)}
          >
            <option value="all">全部赛项与手册</option>
            {codes.map((c) => (
              <option key={c} value={c}>
                {manuals[c].title}
              </option>
            ))}
          </select>
        </div>
        <p className="stat-note">
          跟踪自 {data.tracking_since} · 最近登记 {data.latest_event}
          {data.pending > 0 && ' · ' + data.pending + ' 个来源待核对'}
          <Hint label="统计说明">「—」表示暂无可核实记录</Hint>
        </p>
        <Dashboard key={scope} scope={scope} />
      </main>
    </div>
  )
}
