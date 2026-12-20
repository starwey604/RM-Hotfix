import { createFileRoute, useHydrated } from '@tanstack/react-router'
import { ArrowUpRight, ChartColumn } from 'lucide-react'
import { ManualNav } from '@/components/manual-nav'
import { codes, manuals, type Code } from '@/lib/catalog'
import { conflictLabels, questionByNumber, sourceQA } from '@/lib/library'
import raw from '../../../../data/assets/data/stats.json?raw'
import base from '@/updates.css?url'
import style from '@/conflicts.css?url'

type Evidence = {
  number: number
  competition: Code
  day: string
  focus: string
  answer: string
  link: { label: string; href: string }
}
type Dispute = {
  id: string
  title: string
  note: string
  status: keyof typeof conflictLabels
  scopes: string[]
  sources: Evidence[]
  resolution: Evidence | null
}
const { season, conflicts }: { season: number; conflicts: Dispute[] } = JSON.parse(raw)

export const Route = createFileRoute('/conflicts')({
  validateSearch: (s: Record<string, unknown>) => ({ scope: codes.find((c) => c === s.scope) }),
  head: () => ({
    links: [
      { rel: 'stylesheet', href: base },
      { rel: 'stylesheet', href: style },
    ],
    meta: [
      { title: '答复冲突 · RM Hotfix' },
      { name: 'description', content: '对照同一争议点的官方答复，追踪后续澄清与适用范围。' },
    ],
  }),
  component: Conflicts,
})

function Answer({ item, resolution = false }: { item: Evidence; resolution?: boolean }) {
  const qa = questionByNumber(item.number)!
  const href = item.link.href + (item.link.href.includes('?') ? '&' : '?') + 'qa=' + item.number
  return (
    <div className={resolution ? 'comparison-answer resolved-answer' : 'comparison-answer'}>
      <div className="source-line">
        <b>
          {resolution && '官方澄清 · '}#{item.number}
        </b>
        <span>
          {item.competition} · {item.day}
        </span>
      </div>
      <p>{item.focus}</p>
      <blockquote>{item.answer}</blockquote>
      <details>
        <summary>查看完整问答</summary>
        <p>{qa.question}</p>
        <blockquote>{qa.answer}</blockquote>
      </details>
      <a href={href}>
        {item.link.label} <ArrowUpRight />
      </a>
    </div>
  )
}

function Conflicts() {
  const hydrated = useHydrated()
  const search = Route.useSearch()
  const scope = hydrated ? search.scope : undefined
  const cases = conflicts.filter((c) => !scope || c.scopes.includes(scope))
  const count = (status: Dispute['status']) => cases.filter((c) => c.status === status).length
  return (
    <div className="news conflict-page">
      <header>
        <ManualNav />
        <a href="/stats" className="updates-link">
          <ChartColumn />
          统计分析
        </a>
      </header>
      <main>
        <div className="news-heading">
          <h1>
            答复冲突 <span>{season} 赛季</span>
          </h1>
          <select
            aria-label="筛选赛项与手册"
            value={scope ?? 'all'}
            onChange={(e) =>
              window.location.assign(
                e.target.value === 'all' ? '/conflicts' : '/conflicts?scope=' + e.target.value,
              )
            }
          >
            <option value="all">全部赛项与手册</option>
            {codes.map((code) => (
              <option key={code} value={code}>
                {manuals[code].title}
              </option>
            ))}
          </select>
        </div>
        <p className="comparison-intro">
          同一争议点只计一组。已澄清的保留历史，待辨析的单独列出。问点由本站整理，引文来自
          <a href={sourceQA}>官方答疑</a>。日期为提问创建日。
        </p>
        <div className="comparison-summary">
          <b>共 {count('open') + count('resolved')} 组</b>
          <span>待澄清 {count('open')}</span>
          <span>已澄清 {count('resolved')}</span>
          {count('possible') > 0 && <span>另有 {count('possible')} 组待辨析</span>}
        </div>
        {cases.map((c) => (
          <section className="news-box comparison" id={c.id} key={c.id}>
            <h2>
              <span data-status={c.status}>{conflictLabels[c.status]}</span>
              <a href={'#' + c.id}>{c.title}</a>
            </h2>
            <p>{c.note}</p>
            <div className="comparison-grid">
              {c.sources.map((s) => (
                <Answer key={s.number} item={s} />
              ))}
            </div>
            {c.resolution && <Answer item={c.resolution} resolution />}
          </section>
        ))}
        {!cases.length && <p>当前范围暂无登记记录。</p>}
      </main>
    </div>
  )
}
