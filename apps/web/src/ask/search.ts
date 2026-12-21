import { allHits, allAnnotations, conflicts, pathFor, type Hit } from '../lib/library'
import { manuals } from '../lib/catalog'

export type Scope = '全部' | 'RMUC' | 'RMUL'
export type Source = {
  id: string
  title: string
  text: string
  hit: Hit
  event?: string
  number?: number
  reply?: string
  pending?: boolean
  section: string
  links: string[]
  conflict?: (typeof conflicts)[number]
}
const aliases = [
  ['无人机', '空中机器人'],
  ['步哨', '哨兵'],
  ['装甲板', '装甲模块'],
  ['发射模块', '发射机构'],
  ['电管', '电源管理模块'],
  ['通讯', '通信'],
  ['多长时间', '时长'],
  ['多久', '时长'],
]
function normalize(text: string) {
  let value = text.normalize('NFKC').toLowerCase().replace(/\s+/g, '')
  for (const [alias, term] of aliases) value = value.replaceAll(alias, term)
  return value
}
const stop = new Set([
  '是否',
  '能否',
  '允许',
  '可以',
  '什么',
  '如何',
  '需要',
  '要求',
  '请问',
  '有无',
  '关于',
  '您好',
  '老师',
  '组委',
  '委会',
  '一个',
  '时候',
  '如果',
  '进行',
  '问题',
  '比如',
  '规则',
  '能不',
  '不能',
  '怎么',
  'rmuc',
  'rmul',
])
function terms(s: string) {
  const tokens: string[] = []
  for (const part of normalize(s).match(/[a-z0-9_]+|[\p{Script=Han}]+/gu) ?? []) {
    if (/^[a-z0-9_]/.test(part)) tokens.push(part)
    else for (let i = 1; i < part.length; i++) tokens.push(part.slice(i - 1, i + 1))
  }
  return tokens.filter((t) => !stop.has(t))
}
function build() {
  const all = allHits()
  const annotations = allAnnotations()
  const docs = new Map<string, Source>()
  const refs = new Map(conflicts.flatMap((c) => c.refs.map((ref) => [ref, c] as const)))
  for (const hit of all) {
    const { book, block: b, page } = hit
    if (['cover', 'back', 'contents', 'figure'].includes(b.type)) continue
    const rule = book.rules[b.id]
    const text = rule ? [rule.body, rule.penalty].filter(Boolean).join('\n') : b.text
    if (!text.trim()) continue
    const id = book.code + ':' + b.id
    const section = pathFor(book, b.section)
      .map((s) => s.title)
      .join(' / ')
    const label = b.label || b.rule || section.split(' / ').at(-1)
    const event = ['RMU', 'RMUP'].includes(book.code) ? undefined : book.code.slice(0, 4)
    docs.set(id, {
      id,
      hit,
      event,
      section,
      title: [manuals[book.code].title, label, page.post_id ? '' : '第' + page.printed_page + '页']
        .filter(Boolean)
        .join(' · '),
      text,
      links: b.rule && b.rule !== b.id ? [book.code + ':' + b.rule] : [],
    })
  }
  for (const { qa, unit, event, book, block, related } of annotations) {
    const primary = docs.get(book + ':' + block)
    const hit = primary?.hit ?? all.find((h) => h.book.code === book && h.block.id === block)
    if (!hit) continue
    const key = qa.number + '.' + unit.id
    const id = 'QA:' + key
    const links = [book + ':' + block, ...related.map((h) => h.book + ':' + h.block)]
    docs.set(id, {
      id,
      hit,
      number: qa.number,
      reply: unit.answer,
      pending: unit.kind === 'under_review',
      event,
      section: primary?.section ?? '',
      conflict: refs.get(key),
      links,
      title: event + ' 答疑 #' + qa.number + ' · ' + (unit.focus || qa.question),
      text: [
        (qa.source_sha256 ? '提问摘录：' : '提问原文：') + qa.question,
        '本问点官方回复：' + unit.answer,
        unit.kind === 'under_review' ? '仍在评估，不能视为生效变更。' : '',
      ]
        .filter(Boolean)
        .join('\n'),
    })
    for (const link of links) docs.get(link)?.links.push(id)
  }
  // BM25 over the same published text as the reader. Build once, after opening Ask.
  const postings = new Map<string, Map<Source, number>>()
  const lengths = new Map<Source, number>()
  let total = 0
  for (const doc of docs.values()) {
    const words = terms(doc.title + ' ' + doc.section + ' ' + doc.text)
    lengths.set(doc, words.length)
    total += words.length
    for (const term of words) {
      let posting = postings.get(term)
      if (!posting) postings.set(term, (posting = new Map()))
      posting.set(doc, (posting.get(doc) ?? 0) + 1)
    }
  }
  const avg = total / docs.size
  function rank(query: string) {
    const scores = new Map<Source, number>()
    const add = (doc: Source, score: number) => scores.set(doc, (scores.get(doc) ?? 0) + score)
    for (const token of new Set(terms(query))) {
      const posting = postings.get(token)
      if (!posting) continue
      const weight = Math.log(1 + (docs.size - posting.size + 0.5) / (posting.size + 0.5))
      for (const [doc, tf] of posting)
        add(doc, (weight * tf * 2.2) / (tf + 1.2 * (0.25 + (0.75 * lengths.get(doc)!) / avg)))
    }
    const exact = new Set(
      normalize(query)
        .replace(/(?:答疑|问题|编号)(\d+)|(\d+)号答疑/g, (_, a, b) => '#' + (a ?? b))
        .match(/#\d+|[rs]\d+|表\d+-\d+/g),
    )
    if (exact.size)
      for (const doc of docs.values()) {
        const label = doc.number
          ? '#' + doc.number
          : normalize(doc.hit.block.label ?? doc.hit.block.id)
        if (exact.has(label)) add(doc, 150)
      }
    return [...scores].sort((a, b) => b[1] - a[1]).map(([doc]) => doc)
  }
  return { docs, rank }
}
let index: ReturnType<typeof build> | undefined
export function library(scope: Scope, hidden?: number) {
  const { docs, rank } = (index ??= build())
  function allowed(doc: Source) {
    return (
      (!doc.event || scope === '全部' || doc.event === scope) &&
      (!doc.number || doc.number !== hidden)
    )
  }
  function get(id: string) {
    const doc = docs.get(id)
    return doc && allowed(doc) ? doc : undefined
  }
  function search(q: string, kind?: 'qa' | 'manual') {
    return rank(q).filter((d) => allowed(d) && (!kind || !!d.number === (kind === 'qa')))
  }
  function linked(doc: Source) {
    return doc.links.flatMap((id) => get(id) ?? [])
  }
  function initial(q: string) {
    const ranked = search(q)
    // Keep a short second question (e.g. 起飞限制) from being lost in a longer first one.
    const parts = q
      .split(/[？?；;\n]/)
      .map((p) => p.trim())
      .filter((p) => p.length >= 4)
    const extra = parts.length > 1 ? parts.slice(1, 4).flatMap((p) => search(p).slice(0, 1)) : []
    const manuals = ranked.filter((d) => !d.number).slice(0, 5)
    const qa = ranked.filter((d) => d.number).slice(0, 5)
    return [
      ...new Set([
        ...ranked.slice(0, 1),
        ...extra,
        ...manuals.slice(0, 1),
        ...qa.slice(0, 1),
        ...ranked.slice(0, 4),
        ...manuals,
        ...qa,
        ...qa.slice(0, 3).flatMap(linked),
        ...manuals.slice(0, 2).flatMap((d) => linked(d).slice(0, 2)),
      ]),
    ]
  }
  function section(id: string) {
    const d = get(id)
    if (!d) return []
    const near = [...docs.values()].filter(
      (s) => !s.number && s.hit.book === d.hit.book && s.hit.block.section === d.hit.block.section,
    )
    const at = near.findIndex((s) => s.hit.block === d.hit.block)
    return near.slice(Math.max(0, at - 4), at + 6)
  }
  return {
    get,
    search,
    initial,
    linked,
    section,
    searchConflicts: () => [...docs.values()].filter((d) => d.conflict && allowed(d)),
    qa: (n: number) => [...docs.values()].filter((d) => d.number === n && allowed(d)),
  }
}
