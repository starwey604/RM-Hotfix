import { useEffect, useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { ArrowUpRight, History, Search } from 'lucide-react'
import { Hint } from '@/components/hint'
import { ManualNav } from '@/components/manual-nav'
import { manuals, type Code } from '@/lib/catalog'
import raw from '../../../../data/assets/versions/index.json?raw'
import base from '@/updates.css?url'
import style from '@/versions.css?url'

type Edition = { version: string; date: string; url: string; md5: string; length: number }
type Pair = {
  id: string
  season: number
  code: Code
  old: Edition
  new: Edition
  questions: number
  sample: number
  path: string
  review: Record<string, number>
}
type Side = { label: string; path: string; pages: number[]; runs: [string, boolean][] }
type Row = {
  id: string
  coverage?: 'new' | 'existing' | 'unknown'
  reviewed_on?: string
  newEdition?: Edition
  state: string
  old: Side | null
  new: Side | null
  kind?: string
  number?: number
  unit?: string
  focus?: string
  reason?: string
  remaining?: string
  answer?: string
  quote?: string
  competition?: Code
}
type Archive = { id: string; cases: Row[]; rows: Row[] }
const { pairs }: { pairs: Pair[] } = JSON.parse(raw)
const initial = pairs.find((p) => p.code === 'RMU') ?? pairs[0]
const outcomes: Record<string, string> = {
  incorporated: '已覆盖',
  partial: '部分覆盖',
  supplemental: '仍需补充',
  superseded: '已被取代',
  unresolved: '待核对',
}
const comparisons: Record<string, string> = {
  edited: '文字有变',
  moved: '编号或路径有变',
  inspect: '需看原页',
  old_only: '仅匹配到旧版',
  new_only: '仅匹配到新版',
  same: '文字相同',
}
const labels = { ...outcomes, ...comparisons }
const sides = ['old', 'new'] as const

export const Route = createFileRoute('/versions')({
  head: () => ({
    meta: [{ title: '历史版本对比 · RM Hotfix' }],
    links: [
      { rel: 'stylesheet', href: base },
      { rel: 'stylesheet', href: style },
    ],
  }),
  component: Versions,
})

function Passage({
  edition,
  side,
  images,
}: {
  edition: Edition
  side: Side | null
  images: boolean
}) {
  const [page, setPage] = useState(side?.pages[0] ?? 1)
  return (
    <div className="passage">
      <div className="edition">
        <b>{edition.version}</b>
        {edition.date}
        <a href={edition.url + '#page=' + page} target="_blank" rel="noreferrer">
          PDF <ArrowUpRight size={14} />
        </a>
      </div>
      {!side ? (
        <p>无唯一对应位置</p>
      ) : (
        <>
          <h3>{side.label}</h3>
          {side.path && side.path !== side.label && <small>{side.path}</small>}
          <div className="folio">第 {side.pages.join('、')} 页</div>
        </>
      )}
      {images || (side && !side.runs.some(([s]) => s)) ? (
        <>
          <div className="page-nav">
            <button disabled={page <= 1} onClick={() => setPage(page - 1)}>
              上一页
            </button>
            <span>
              {page} / {edition.length}
            </span>
            <button disabled={page >= edition.length} onClick={() => setPage(page + 1)}>
              下一页
            </button>
          </div>
          <a href={'/pages/' + edition.md5 + '/' + page + '.jpg'} target="_blank" rel="noreferrer">
            <img
              alt={edition.version + ' 原件第 ' + page + ' 页'}
              src={'/pages/' + edition.md5 + '/' + page + '.jpg'}
            />
          </a>
        </>
      ) : (
        <p>{side?.runs.map(([s, d], i) => (d ? <mark key={i}>{s}</mark> : s))}</p>
      )}
    </div>
  )
}

function title(r: Row) {
  if (r.focus) return '#' + r.number + ' · ' + r.unit
  if (r.old && r.new && r.old.label !== r.new.label) return r.old.label + ' → ' + r.new.label
  return r.old?.label ?? r.new?.label
}

function Review({ data, pair, selected }: { data: Archive; pair: Pair; selected: string }) {
  const [qa, setQa] = useState(selected ? selected.startsWith('qa-') : !!data.cases.length)
  const [kind, setKind] = useState('')
  const [state, setState] = useState('')
  const [search, setSearch] = useState('')
  const [images, setImages] = useState(false)
  const source = qa ? data.cases : data.rows
  const options = qa ? outcomes : comparisons
  const q = search.trim().toLowerCase()
  const rows = source.filter(
    (r) =>
      (!state || state === r.state) &&
      (!kind || r.kind === kind) &&
      (!q ||
        [
          title(r),
          r.focus,
          r.answer,
          r.reason,
          ...sides.flatMap((k) => [r[k]?.path, r[k]?.runs.map(([s]) => s).join('')]),
        ]
          .join(' ')
          .toLowerCase()
          .includes(q)),
  )
  const row = rows.find((r) => r.id === selected) ?? rows[0]
  function reset() {
    setSearch('')
    setKind('')
    setState('')
  }
  useEffect(() => {
    if (!selected) return
    const next = selected.startsWith('qa-')
    setQa(next)
    if (!rows.some((r) => r.id === selected)) reset()
  }, [selected])
  return (
    <>
      <div className="compare-bar">
        <div>
          {['答疑迁移', '手册对比'].map((label, i) => (
            <button
              key={label}
              aria-pressed={qa === (i === 0)}
              onClick={() => {
                reset()
                setQa(i === 0)
                location.hash = pair.id + '/' + ((i ? data.rows : data.cases)[0]?.id ?? '')
              }}
            >
              {label} <strong>{i ? data.rows.length : data.cases.length}</strong>
            </button>
          ))}
        </div>
        <label>
          <Search size={16} />
          <input
            type="search"
            aria-label="搜索对比记录"
            placeholder="搜索条号、正文或答疑"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
      </div>
      <div className="compare-filters">
        {!qa && (
          <select aria-label="内容类型" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">全部内容</option>
            <option value="rule">编号条款</option>
            <option value="section">章节正文</option>
            <option value="visual">图表</option>
          </select>
        )}
        {Object.entries({ '': '全部', ...options }).map(([key, name]) => (
          <button key={key} aria-pressed={state === key} onClick={() => setState(key)}>
            {name}{' '}
            <b>
              {source.filter((r) => (!kind || r.kind === kind) && (!key || r.state === key)).length}
            </b>
          </button>
        ))}
      </div>
      <p className="compare-note">
        {qa ? (
          <>
            抽查 {pair.questions} 条答疑
            <Hint label="抽查说明">结论只用于历史回放，不作为现行规则</Hint>
          </>
        ) : (
          <>
            按正文相似度配对
            <Hint label="配对说明">
              <ul>
                <li>只出现在一侧不等于条款被增删</li>
                <li>图表、公式和引用以原页为准</li>
              </ul>
            </Hint>
          </>
        )}
      </p>
      {selected && !data.cases.concat(data.rows).some((r) => r.id === selected) ? (
        <p>此版本无该记录</p>
      ) : !row ? (
        <p>
          无匹配记录 <button onClick={reset}>清空筛选</button>
        </p>
      ) : (
        <div className="compare-grid">
          <div className="compare-list">
            {rows.map((r) => (
              <a
                key={r.id}
                href={'#' + pair.id + '/' + r.id}
                aria-current={row === r ? 'true' : undefined}
              >
                <div>
                  <strong>{title(r)}</strong>
                  <span data-state={r.state}>{labels[r.state]}</span>
                </div>
                <p>
                  {r.focus ||
                    (r.old ?? r.new)?.runs
                      .map(([s]) => s)
                      .join('')
                      .slice(0, 75) ||
                    '查看原页'}
                </p>
              </a>
            ))}
          </div>
          <div className="compare-detail">
            <div className="compare-tools">
              <a href={'#' + pair.id + '/' + row.id} title="记录链接">
                {title(row)} <ArrowUpRight size={14} />
              </a>
              <span data-state={row.state}>{labels[row.state]}</span>
              <button onClick={() => setImages(!images)}>{images ? '查看文字' : '查看原页'}</button>
            </div>
            {row.focus && (
              <section className="opinion">
                <h2>{row.focus}</h2>
                <p>
                  <b>{row.competition} 答复</b>
                  {row.answer}
                </p>
                <p>
                  <b>核对依据</b>
                  {row.reason}
                </p>
                {row.reviewed_on && (
                  <small>
                    复核于 {row.reviewed_on}
                    {row.coverage &&
                      ' · ' +
                        { new: '这次写入', existing: '旧版已有', unknown: '首次覆盖版本不详' }[
                          row.coverage
                        ]}
                    {row.kind === 'under_review' && ' · 当时仍在评估'}
                  </small>
                )}
                {row.remaining && (
                  <p className="remaining">
                    <b>仍需保留</b>
                    {row.remaining}
                  </p>
                )}
                {row.quote && (
                  <details>
                    <summary>新版引文</summary>
                    {row.quote}
                  </details>
                )}
              </section>
            )}
            <div className="passages">
              {sides.map((key) => (
                <Passage
                  key={row.id + key}
                  side={row[key]}
                  edition={(key === 'new' && row.newEdition) || pair[key]}
                  images={images}
                />
              ))}
            </div>
          </div>
        </div>
      )}
    </>
  )
}

function Versions() {
  const [pair, setPair] = useState(initial)
  const [selected, setSelected] = useState('')
  const [data, setData] = useState<Archive>()
  const seasonPairs = pairs.filter((p) => p.season === pair.season)
  const totals = Object.entries(outcomes).map(([k, title]) => ({
    title,
    n: seasonPairs.reduce((sum, p) => sum + (p.review[k] ?? 0), 0),
  }))
  const [error, setError] = useState('')
  useEffect(() => {
    function read() {
      const [id, key] = location.hash.slice(1).split('/')
      const found = id ? pairs.find((p) => p.id === id) : initial
      setError(found ? '' : '未找到该版本')
      if (found) setPair(found)
      setSelected(key || '')
    }
    read()
    window.addEventListener('hashchange', read)
    return () => window.removeEventListener('hashchange', read)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    fetch('/' + pair.path, { signal: controller.signal })
      .then((r) => r.json())
      .then((value) => {
        if (value.id !== pair.id) throw Error()
        if (!controller.signal.aborted) setData(value)
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('版本数据读取失败')
      })
    return () => controller.abort()
  }, [pair])
  return (
    <div className="news versions">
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
            历史版本对比 <span>{pair.season} 赛季</span>
          </h1>
          <select
            aria-label="历史手册"
            value={pair.id}
            onChange={(e) => {
              location.hash = e.target.value
            }}
          >
            {pairs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.season} · {manuals[p.code].title} · {p.old.version} → {p.new.version}
              </option>
            ))}
          </select>
        </div>
        <details className="compare-summary">
          <summary>
            本季样本 · {seasonPairs.length} 本手册，{pair.sample} 条答疑，
            {totals.reduce((n, t) => n + t.n, 0)} 个单元
          </summary>
          <p>{totals.map((t) => t.title + ' ' + t.n).join('　')}</p>
          <p>
            按各册文件日期筛选
            <Hint label="样本说明">样本来自事后抓取，不代表当时的全部答疑或正式修改次数</Hint>
          </p>
        </details>
        {error ? (
          <p role="alert">
            {error} <a href="/versions">回到默认版本</a>
          </p>
        ) : data?.id === pair.id ? (
          <Review key={pair.id} data={data} selected={selected} pair={pair} />
        ) : (
          <p>正在读取历史版本…</p>
        )}
      </main>
    </div>
  )
}
