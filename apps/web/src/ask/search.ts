import { allHits, allAnnotations, conflicts, pathFor, type Hit } from '../lib/library'
import { manuals } from '../lib/catalog'
import { createSearchIndex, normalize, type Scope, type SearchDoc } from './corpus'

export type { Scope }
export type Source = SearchDoc & { hit: Hit }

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
      bookCode: book.code,
      blockId: b.id,
      sectionId: b.section,
      exactLabel: normalize(b.label ?? b.id),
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
      bookCode: hit.book.code,
      blockId: hit.block.id,
      sectionId: hit.block.section,
      exactLabel: '#' + qa.number,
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
  return createSearchIndex(docs)
}

let index: ReturnType<typeof build> | undefined
export function library(scope: Scope, hidden?: number) {
  return (index ??= build())(scope, hidden)
}
