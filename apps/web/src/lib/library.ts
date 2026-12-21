import { codes, manuals, type Code } from './catalog'
import raw from '../../../../data/books/reader/index.json?raw'

interface LinkTarget {
  page: number | null
  post?: string | null
  block?: string | null
  rule?: boolean
}
interface Unit {
  id: string
  focus?: string
  answer: string
  kind: 'under_review' | 'amendment' | 'clarification'
}
type Annotation = {
  book: Code
  block: string
  order: number
  event: string
  qa: {
    id: string
    number: number
    question: string
    answer: string
    created_at: string
    source_sha256?: string
  }
  unit: Unit
  related: (LinkTarget & { book: Code; block: string; text: string; label?: string | null })[]
}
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
  season: number
  qa_url: string
  books: Record<
    Code,
    Pick<Book, 'code' | 'id' | 'version' | 'source'> & { length: number; start: LinkTarget }
  >
  questions: Record<number, Annotation['qa']>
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
  crop?: string
  thumb?: string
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
  preview?: string
  large?: string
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
const feed: Index = JSON.parse(raw)
export const season = String(feed.season)
export const books = codes.map((code) => feed.books[code])
const files = import.meta.glob<string>('../../../../data/books/reader/{RM*,notes-*}.json', {
  query: '?raw',
  import: 'default',
})
async function read<T>(name: string): Promise<T> {
  const raw = await files['../../../../data/books/reader/' + name + '.json']()
  return JSON.parse(raw)
}

// 同一册的并发导航和搜索复用一次下载及解析。失败后允许重新请求。
function perBook<T>(prepare: (code: Code) => Promise<T>) {
  const loaded = new Map<Code, T>()
  const pending = new Map<Code, Promise<T>>()
  return {
    load(code: Code) {
      if (!pending.has(code)) {
        pending.set(
          code,
          prepare(code)
            .then((value) => {
              loaded.set(code, value)
              return value
            })
            .catch((error) => {
              pending.delete(code)
              throw error
            }),
        )
      }
      return pending.get(code)!
    },
    has: (code: Code) => loaded.has(code),
    get(code: Code) {
      const value = loaded.get(code)
      if (!value) throw Error('手册尚未加载 ' + code)
      return value
    },
  }
}

export const texts = perBook(async (code) => {
  const book = await read<Book>(code)
  if (book.code !== code || book.id !== feed.books[code].id) throw Error('手册版本不一致')
  const hits = book.pages.flatMap((page) => page.blocks.map((block) => ({ book, page, block })))
  return { book, hits }
})

type Notes = {
  id: string
  annotations: (Omit<Annotation, 'qa'> & { qa: number })[]
  questions: Index['questions']
  supplements: Record<string, Supplement[]>
}
const annotated = perBook(async (code) => {
  const [{ book, hits }, data] = await Promise.all([texts.load(code), read<Notes>('notes-' + code)])
  if (book.id !== data.id) throw Error('答疑与手册版本不一致')
  const annotations = data.annotations.map((note) => ({ ...note, qa: data.questions[note.qa] }))
  const blocks = new Map(hits.map(({ block }) => [block.id, block]))
  const byBlock = new Map<string, Annotation[]>()
  // 发布时已校验原文摘要。续文和表格的批注也归入所属条款。
  for (const note of annotations) {
    for (const id of new Set([note.block, blocks.get(note.block)?.rule])) {
      if (!id) continue
      const list = byBlock.get(id) ?? []
      list.push(note)
      byBlock.set(id, list)
    }
  }
  return { book, annotations, supplements: data.supplements, byBlock }
})
export const loadBook = async (code: Code) => (await annotated.load(code)).book
export const getBook = (code: Code) => texts.get(code).book
export const bookHits = (book: Book) => texts.get(book.code).hits
export const loadAll = () => Promise.all(codes.map(loadBook))
export const allHits = () => codes.flatMap((code) => texts.get(code).hits)
export const allAnnotations = () =>
  codes
    .flatMap((code) => annotated.get(code).annotations)
    .sort((a, b) => b.qa.number - a.qa.number || a.order - b.order)
export function supplementsFor(book: Book, id: string) {
  return annotated.get(book.code).supplements[id] ?? []
}
export const compact = (s: string) => s.toLowerCase().replace(/\s/g, '')
export const blockName = (b: Block) => [b.type === 'rule' ? b.label : '', b.text].join(' ').trim()
export const diagrams = feed.diagrams
export const coverage = feed.coverage
export const conflicts = feed.conflicts
export const questionByNumber = (number: number) => feed.questions[number]
export const sourceQA = feed.qa_url
export function lookup(q: string) {
  const query = compact(q)
  if (!query) return []
  return allHits()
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

export function notesFor(book: Book, id: string) {
  return annotated.get(book.code).byBlock.get(id) ?? []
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
  const p = book.pages[num - 1]
  return linkTo(book.code, {
    page: p.printed_page,
    post: p.post_id,
    block,
    rule: !!block && Object.hasOwn(book.rules, block),
  })
}
export function linkTo(code: Code, { page, post, block, rule }: LinkTarget) {
  return {
    to: readerRoute,
    params: {
      season,
      manual: manuals[code].slug,
      kind: rule ? 'rules' : post ? 'posts' : 'pages',
      id: rule ? block! : (post ?? String(page ?? 0)),
    },
    search: { block: rule ? undefined : (block ?? undefined) },
  } as const
}
function manualCode(manual?: string) {
  return manual ? codes.find((code) => manuals[code].slug === manual) : 'RMUC'
}
export function bookForPath(pathname: string) {
  const [, year, slug] = pathname.split('/')
  return !year || year === season ? manualCode(slug) : undefined
}
export async function resolveAddress(params: {
  season?: string
  manual?: string
  kind?: string
  id?: string
}) {
  const { manual, kind, id } = params
  if (!params.season && !manual && !kind && !id) {
    await loadBook('RMUC')
    return { code: 'RMUC' as const, num: 1, rule: undefined }
  }
  const code = manualCode(manual)
  if (!manual || !code || params.season !== season || !id) return
  const book = await loadBook(code)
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
