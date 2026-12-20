import { QAImages } from '@/components/qa-images'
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
type Doubt = {
  number: number
  competition: Code
  book: Code | null
  reason: 'empty' | 'unclear' | 'partial'
  excerpt?: string
  created_at: string
  question: string
  answer: string
}
const { season, conflicts, doubts }: { season: number; conflicts: Dispute[]; doubts: Doubt[] } =
  JSON.parse(raw)

export const Route = createFileRoute('/conflicts')({
  validateSearch: (s: Record<string, unknown>) => ({ scope: codes.find((c) => c === s.scope) }),
  head: () => ({
    links: [
      { rel: 'stylesheet', href: base },
      { rel: 'stylesheet', href: style },
    ],
    meta: [
      { title: '冲突答复与疑惑答复 · RM Hotfix' },
      {
        name: 'description',
        content: '对照冲突答复，查阅官方未理解、要求补充材料或正文为空的疑惑答复。',
      },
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
        <QAImages number={item.number} />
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
  const uncertain = doubts.filter((d) => !scope || d.competition === scope || d.book === scope)
  const empty = uncertain.filter((d) => d.reason === 'empty').length
  const mixed = uncertain.filter((d) => d.reason === 'partial').length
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
            答复对照 <span>{season} 赛季</span>
          </h1>
          <select
            aria-label="筛选赛项与手册"
            value={scope ?? 'all'}
            onChange={(e) =>
              window.location.assign(
                (e.target.value === 'all' ? '/conflicts' : '/conflicts?scope=' + e.target.value) +
                  window.location.hash,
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
        <nav className="answer-nav" aria-label="答复分类">
          <a href="#conflicts">
            冲突答复 <b>{count('open') + count('resolved')} 组</b>
          </a>
          <a href="#doubts">
            疑惑答复 <b>{uncertain.length} 条</b>
          </a>
        </nav>
        <h2 className="answer-heading" id="conflicts">
          冲突答复
        </h2>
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
        <h2 className="answer-heading" id="doubts">
          疑惑答复
        </h2>
        <p className="comparison-intro">
          收录公示中答复正文为空，或组委会明确表示未理解、需要补充材料的答疑。部分问点有疑惑时，其他已明确的问点仍计入手册。本站自行判断证据不足的答疑另计。
        </p>
        <div className="comparison-summary">
          <b>共 {uncertain.length} 条</b>
          <span>整题需补充 {uncertain.length - empty - mixed}</span>
          <span>答复正文为空 {empty}</span>
          <a href="#mixed">部分问点 {mixed} ↓</a>
          <a href={sourceQA}>官方公示 ↗</a>
        </div>
        {[false, true].map((partial) => (
          <section key={String(partial)} id={partial ? 'mixed' : 'whole'}>
            <h3>
              {partial ? '部分问点需补充' : '整题未明确'} ·{' '}
              {partial ? mixed : uncertain.length - mixed}
            </h3>
            <div className="news-box doubt-list">
              {uncertain
                .filter((d) => (d.reason === 'partial') === partial)
                .map((d) => (
                  <article id={'qa-' + d.number} key={d.number}>
                    <div className="source-line">
                      <a href={'#qa-' + d.number}>#{d.number}</a>
                      <b>
                        {d.reason === 'empty'
                          ? '答复正文为空'
                          : partial
                            ? '部分问点需补充'
                            : '未理解或需补充'}
                      </b>
                      <span>
                        {d.competition} · {d.created_at.slice(0, 10)}
                      </span>
                    </div>
                    {d.excerpt ? (
                      <>
                        <blockquote>{d.excerpt}</blockquote>
                        <details>
                          <summary>查看完整问答</summary>
                          <p>{d.question}</p>
                          <blockquote>{d.answer}</blockquote>
                        </details>
                      </>
                    ) : (
                      <p>{d.question}</p>
                    )}
                    <QAImages number={d.number} />
                    {partial ? null : d.reason === 'empty' ? (
                      <p className="empty-reply">本次公示快照中未见答复正文。</p>
                    ) : (
                      <blockquote>{d.answer}</blockquote>
                    )}
                  </article>
                ))}
              {!(partial ? mixed : uncertain.length - mixed) && (
                <article>当前范围暂无登记记录。</article>
              )}
            </div>
          </section>
        ))}
      </main>
    </div>
  )
}
