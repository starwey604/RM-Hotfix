import { useLayoutEffect, useSyncExternalStore } from 'react'
import { contributionGuide, reviewProposal } from '@/lib/repository'
import { QAImages } from '@/components/qa-images'
import { createFileRoute, useHydrated } from '@tanstack/react-router'
import { ArrowUpRight, ChartColumn, GitPullRequest, BookOpen } from 'lucide-react'
import { Hint } from '@/components/hint'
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
type Pending = Omit<Doubt, 'reason' | 'excerpt'> & {
  title: string
  topic: string
  need: string
  excerpt: boolean
}
const {
  season,
  conflicts,
  doubts,
  pending_reviews: pending,
}: {
  season: number
  conflicts: Dispute[]
  doubts: Doubt[]
  pending_reviews: Pending[]
} = JSON.parse(raw)

function watchHash(update: () => void) {
  window.addEventListener('hashchange', update)
  return () => window.removeEventListener('hashchange', update)
}

function groupFor(hash: string) {
  if (
    hash === 'doubts' ||
    hash === 'whole' ||
    hash === 'mixed' ||
    doubts.some((d) => hash === 'qa-' + d.number)
  )
    return 'doubts'
  if (hash === 'conflicts' || conflicts.some((c) => hash === c.id)) return 'conflicts'
  return 'pending'
}

export const Route = createFileRoute('/conflicts')({
  validateSearch: (s: Record<string, unknown>) => ({ scope: codes.find((c) => c === s.scope) }),
  head: () => ({
    links: [
      { rel: 'stylesheet', href: base },
      { rel: 'stylesheet', href: style },
    ],
    meta: [
      { title: '异常答疑 · RM Hotfix' },
      {
        name: 'description',
        content: 'RoboMaster 答疑中的待核实条目、疑惑答复与冲突答复',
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
        <summary>{qa.source_sha256 ? '查看提问摘录与完整答复' : '查看完整问答'}</summary>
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

function PendingReviews({ items }: { items: Pending[] }) {
  return (
    <>
      <div className="review-invite">
        <GitPullRequest aria-hidden="true" />
        <div>
          <strong>帮忙核实一条答疑</strong>
          <p>附上手册版本、条款或图号，在 GitHub 提交 PR</p>
        </div>
        <a href={contributionGuide} target="_blank" rel="noreferrer">
          <BookOpen />
          贡献指南
          <ArrowUpRight />
        </a>
      </div>
      <div className="news-box review-list">
        {items.map((d) => (
          <article key={d.number} id={'qa-' + d.number}>
            <div className="source-line">
              <a href={'#qa-' + d.number}>#{d.number}</a>
              <b>{d.topic}</b>
              <span>
                {d.competition} · {d.created_at.slice(0, 10)}
              </span>
            </div>
            <h2>{d.title}</h2>
            <p>{d.need}</p>
            <div className="review-actions">
              <details>
                <summary>查看原问与答复</summary>
                <div className="review-source">
                  <p>
                    {d.excerpt && <strong>原问节选　</strong>}
                    {d.question}
                  </p>
                  <blockquote>{d.answer}</blockquote>
                  <a href={sourceQA} target="_blank" rel="noreferrer">
                    在官方公示中查找 #{d.number} ↗
                  </a>
                </div>
              </details>
              <a
                href={reviewProposal(season, d.number)}
                target="_blank"
                rel="noreferrer"
                aria-label={'为 #' + d.number + ' 在 GitHub 提交 PR'}
              >
                <GitPullRequest />
                提交 PR
              </a>
            </div>
          </article>
        ))}
        {!items.length && <p className="review-empty">暂无待核实答疑</p>}
      </div>
    </>
  )
}

function Conflicts() {
  const hydrated = useHydrated()
  const search = Route.useSearch()
  const scope = hydrated ? search.scope : undefined
  const hash = useSyncExternalStore(
    watchHash,
    () => window.location.hash.slice(1),
    () => '',
  )
  const group = groupFor(hash)
  useLayoutEffect(() => {
    if (!hydrated || !hash) return
    document.getElementById(hash)?.scrollIntoView({ block: 'start' })
  }, [hydrated, hash, scope])
  const reviews = pending.filter((d) => !scope || d.competition === scope || d.book === scope)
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
            异常答疑 <span>{season} 赛季</span>
          </h1>
          <select
            aria-label="筛选赛项与手册"
            value={scope ?? 'all'}
            onChange={(e) =>
              window.location.assign(
                (e.target.value === 'all' ? '/conflicts' : '/conflicts?scope=' + e.target.value) +
                  '#' +
                  group,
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
        <nav className="answer-nav" aria-label="异常答疑分类">
          {[
            ['pending', '本站待核实', reviews.length + ' 条'],
            ['doubts', '疑惑答复', uncertain.length + ' 条'],
            ['conflicts', '冲突答复', count('open') + count('resolved') + ' 组'],
          ].map(([id, title, total]) => (
            <a
              key={id}
              href={'#' + id}
              id={'tab-' + id}
              aria-current={id === group ? 'page' : undefined}
            >
              {title}
              <b>{total}</b>
            </a>
          ))}
        </nav>
        <section
          className="answer-group"
          id="pending"
          aria-labelledby="tab-pending"
          hidden={hydrated && group !== 'pending'}
        >
          <PendingReviews items={reviews} />
        </section>
        <section
          className="answer-group"
          id="conflicts"
          aria-labelledby="tab-conflicts"
          hidden={hydrated && group !== 'conflicts'}
        >
          <p className="comparison-intro">
            问点由本站整理 · 引文来自<a href={sourceQA}>官方答疑</a> · 日期为提问创建日
            <Hint label="分组说明">
              <ul>
                <li>同一争议点计 1 组</li>
                <li>已澄清的保留历史对照</li>
                <li>待辨析的单独列出，不计入总数</li>
              </ul>
            </Hint>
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
          {!cases.length && <p>暂无记录</p>}
        </section>
        <section
          className="answer-group"
          id="doubts"
          aria-labelledby="tab-doubts"
          hidden={hydrated && group !== 'doubts'}
        >
          <p className="comparison-intro">按官方答复原文区分整题和部分问点</p>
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
                        <p className="empty-reply">快照中无答复</p>
                      ) : (
                        <blockquote>{d.answer}</blockquote>
                      )}
                    </article>
                  ))}
                {!(partial ? mixed : uncertain.length - mixed) && <article>暂无记录</article>}
              </div>
            </section>
          ))}
        </section>
      </main>
    </div>
  )
}
