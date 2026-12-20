import { codes, manuals, type Code } from './catalog'

type Target = { book: Code; block: string; base_pdf_md5: string; target_sha256: string }
interface Unit {
  id: string
  focus?: string
  answer: string
  kind: 'under_review' | 'amendment' | 'clarification'
  primary_target: Target
  related_targets: Target[]
}
type Change = {
  event: string
  qa: { id: string; number: number; question: string; answer: string; created_at: string }
} & (
  | { schema_version: 1; kind: Unit['kind']; targets: Target[] }
  | {
      schema_version: 2
      units: (Omit<Unit, 'primary_target' | 'related_targets'> & { targets: Target[] })[]
    }
  | { schema_version: 3; units: Unit[] }
)
export interface Supplement {
  tone: 'info' | 'condition' | 'risk'
  text: string
  refs: string[]
}
export const conflictLabels = { open: '待澄清', resolved: '已澄清', possible: '待辨析' }
interface Index {
  diagrams: Record<
    string,
    {
      number: number
      side: 'question' | 'answer'
      position: number
      caption: string
      units: string[]
    }
  >
  coverage: {
    day: string
    total: number
    last: number
    published: number
    pending: number[]
    doubtful: number[]
    awaiting: number[]
    skipped: number[]
    partial: number[]
    unreviewed: number[]
  }
  conflicts: { id: string; title: string; status: keyof typeof conflictLabels; refs: string[] }[]
  supplements?: Record<string, Supplement[]>
  season: number
  qa_url: string
  books: Record<Code, { id: string; path: string }>
  changes: Change[]
}
export type Box = [number, number, number, number]
export interface Block {
  id: string
  type: string
  text: string
  bbox: Box
  section: string | null
  label?: string
  rule?: string
  facsimile?: boolean
  continues?: string
  sha256: string
  rows?: { col: number; colspan: number; rowspan: number; text: string }[][]
}
export interface Page {
  pdf_page: number
  printed_page: number | null
  width: number
  height: number
  post_id?: string
  url?: string
  updated_at?: string
  image: string
  blocks: Block[]
}
export interface Section {
  id: string
  title: string
  page: number
  parent: string | null
  level: number
  bbox: Box
}
export interface Book {
  code: Code
  id: string
  title: string
  version: string
  source: { kind?: 'bbs'; url: string; date: string; md5: string }
  sections: Section[]
  pages: Page[]
  rules: Record<
    string,
    { body: string; penalty: string | null; section: string; page: number; blocks: string[] }
  >
}
export interface Hit {
  book: Book
  page: Page
  block: Block
}
const files = import.meta.glob<string>(
  ['../../../../data/assets/data/RM*.json', '../../../../data/assets/data/index.json'],
  {
    eager: true,
    query: '?raw',
    import: 'default',
  },
)
const read = (path: string) => JSON.parse(files['../../../../data/assets/' + path])
const feed: Index = read('data/index.json')
export function supplementsFor(book: Book, id: string) {
  return feed.supplements?.[book.code + '-' + id] ?? []
}
export const season = String(feed.season)
export const books: Book[] = codes.map((code) => read(feed.books[code].path))
export const all: Hit[] = books.flatMap((book) =>
  book.pages.flatMap((page) => page.blocks.map((block) => ({ book, page, block }))),
)
export const compact = (s: string) => s.toLowerCase().replace(/\s/g, '')
export const blockName = (b: Block) => [b.type === 'rule' ? b.label : '', b.text].join(' ').trim()
// Legacy records attached a note at every target. Keep those placements on old indexes.
function publishedUnits(change: Change): Unit[] {
  if (change.schema_version === 3) return change.units
  const legacy =
    change.schema_version === 2
      ? change.units
      : [{ id: 'u1', kind: change.kind, targets: change.targets, answer: change.qa.answer }]
  return legacy.flatMap(({ targets, ...unit }) =>
    targets.map((primary_target) => ({
      ...unit,
      primary_target,
      related_targets: [],
    })),
  )
}

const hits = new Map(all.map((hit) => [hit.book.code + ':' + hit.block.id, hit]))
function relatedHit(target: Target) {
  const hit = hits.get(target.book + ':' + target.block)
  if (hit?.book.source.md5 === target.base_pdf_md5 && hit.block.sha256 === target.target_sha256)
    return hit
}

export const annotations = feed.changes.flatMap((change) =>
  publishedUnits(change).map((unit) => ({
    qa: change.qa,
    event: change.event,
    unit,
    ...unit.primary_target,
    related: unit.related_targets.map(relatedHit).filter((hit): hit is Hit => !!hit),
  })),
)
export const diagrams = feed.diagrams
export const coverage = feed.coverage
export const conflicts = feed.conflicts
export const questionByNumber = (number: number) =>
  feed.changes.find((c) => c.qa.number === number)?.qa
export const sourceQA = feed.qa_url
export function lookup(q: string) {
  const query = compact(q)
  if (!query) return []
  return all
    .filter(
      ({ book, block: b }) =>
        b.type !== 'contents' &&
        b.type !== 'cover' &&
        compact(b.type === 'rule' ? b.label + ' ' + book.rules[b.id].body : blockName(b)).includes(
          query,
        ),
    )
    .sort(
      (a, b) =>
        Number(compact(b.block.label || '') === query) -
        Number(compact(a.block.label || '') === query),
    )
}

// A rule includes its tables and continuation blocks, matching the statistics index.
const byBlock = new Map<string, typeof annotations>()
for (const note of annotations) {
  const hit = relatedHit(note)
  if (!hit) continue
  for (const id of new Set([note.block, hit.block.rule])) {
    if (!id) continue
    const key = note.book + ':' + id
    const list = byBlock.get(key) ?? []
    list.push(note)
    byBlock.set(key, list)
  }
}

export function notesFor(book: Book, id: string) {
  return byBlock.get(book.code + ':' + id) ?? []
}

export function pathFor(book: Book, id?: string | null) {
  const result: Section[] = []
  while (id) {
    const s = book.sections.find((s) => s.id === id)
    if (!s) break
    result.unshift(s)
    id = s.parent
  }
  return result
}
export function pageTitle(book: Book, p: Page) {
  return (
    pathFor(book, p.blocks[0].section).at(-1)?.title ??
    (p.pdf_page === 1 ? '封面' : p.blocks[0].type === 'back' ? '封底' : '原书目录')
  )
}
export function sectionBlock(book: Book, s: Section) {
  return book.pages[s.page - 1].blocks.find((b) => b.type === 'heading' && b.section === s.id)?.id
}
export const pageKey = (b: Book, p: Page) => b.id + ':' + p.pdf_page

// 书页链接使用印刷页码。条款链接不绑定版次对应的页码。
export const readerRoute = '/{-$season}/{-$manual}/{-$kind}/{-$id}'
export function destination(book: Book, num: number, block?: string) {
  const rule = block && Object.hasOwn(book.rules, block)
  const page = book.pages[num - 1]
  return {
    to: readerRoute,
    params: {
      season,
      manual: manuals[book.code].slug,
      kind: rule ? 'rules' : page.post_id ? 'posts' : 'pages',
      id: rule ? block : (page.post_id ?? String(page.printed_page ?? 0)),
    },
    search: { block: rule ? undefined : block },
  } as const
}
export function resolveAddress(params: {
  season?: string
  manual?: string
  kind?: string
  id?: string
}) {
  const { manual, kind, id } = params
  if (!params.season && !manual && !kind && !id) {
    return { code: 'RMUC' as const, num: 1, rule: undefined }
  }
  const book = books.find((b) => manuals[b.code].slug === manual)
  if (!book || params.season !== season || !id) return
  if (book.source.kind === 'bbs') {
    const page = book.pages.find((p) => p.post_id === id)
    return kind === 'posts' && page
      ? { code: book.code, num: page.pdf_page, rule: undefined }
      : undefined
  }
  if (kind === 'rules' && Object.hasOwn(book.rules, id))
    return { code: book.code, num: book.rules[id].page, rule: id }
  if (kind === 'pages' && /^(0|[1-9]\d*)$/.test(id)) {
    const page = book.pages.find((p) => (p.printed_page ?? 0) === Number(id))
    if (page) return { code: book.code, num: page.pdf_page, rule: undefined }
  }
}
