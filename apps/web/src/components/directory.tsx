import { AskButton } from '@/ask/entry'
import { InstallAppButton } from './pwa'
import { AnnouncementButton } from './announcement'
import { useEffect, useMemo, useRef, useState, useLayoutEffect } from 'react'
import { Link, useNavigate } from '@tanstack/react-router'
import { BookOpen, ChevronRight, Search, X } from 'lucide-react'
import github from '@/github.svg?inline'
import {
  bookHits,
  getBook,
  texts,
  blockName,
  books,
  destination,
  lookup,
  pageKey,
  pageTitle,
  pathFor,
  season,
  sectionBlock,
  type Hit,
} from '@/lib/library'
import { repository } from '@/lib/repository'
import { cn } from '@/lib/utils'
import type { LocationProps } from './reader'

interface DirectoryProps extends LocationProps {
  query: string
  setQuery: (q: string) => void
  panel: string
  setPanel: (p: string) => void
  input: React.RefObject<HTMLInputElement | null>
  open: boolean
  close: () => void
  marks: string[]
  storageError: boolean
}

function excerpt(h: Hit, query: string) {
  const text = blockName(h.block)
  const at = text.toLowerCase().indexOf(query.trim().toLowerCase())
  return at > 16 ? '…' + text.slice(at - 12) : text
}
export function Directory({
  book,
  page,
  focus,
  query,
  setQuery,
  panel,
  setPanel,
  open,
  close,
  marks,
  storageError,
  input,
}: DirectoryProps) {
  const navigate = useNavigate()
  const active = page.blocks.find((b) => b.id === focus) ?? page.blocks[0]
  const selected = useMemo(
    () => pathFor(book, active.section).map((s) => s.id),
    [book, active.section],
  )
  const [expanded, setExpanded] = useState(selected)
  const branches = new Set(book.sections.map((s) => s.parent))
  const tree = useRef<HTMLDivElement>(null)
  // 仅搜索时补齐全部手册，书签只加载确实被收藏的手册。
  const searching = !!query
  const needed = useMemo(
    () =>
      books.filter(
        (b) => searching || (panel === '书签' && marks.some((m) => m.startsWith(b.id + ':'))),
      ),
    [searching, panel, marks],
  )
  const [settled, setSettled] = useState<typeof needed>()
  const missing = needed.some((b) => !texts.has(b.code))
  const loading = missing && needed !== settled
  const failed = missing && needed === settled
  const [submitted, setSubmitted] = useState('')
  useEffect(() => {
    if (!loading) return
    let active = true
    Promise.allSettled(needed.map((b) => texts.load(b.code))).then(() => {
      if (active) setSettled(needed)
    })
    return () => {
      active = false
    }
  }, [needed, loading])
  const hits = useMemo(
    () =>
      missing
        ? []
        : query
          ? lookup(query)
          : panel === '条款'
            ? bookHits(book).filter(
                (h) =>
                  h.block.type ===
                  (book.source.kind === 'bbs'
                    ? 'table'
                    : book.code === 'RMUP'
                      ? 'caption'
                      : 'rule'),
              )
            : [],
    [query, panel, book, missing],
  )
  const favorites =
    missing || searching
      ? []
      : needed
          .map((b) => getBook(b.code))
          .flatMap((b) =>
            b.pages.filter((p) => marks.includes(pageKey(b, p))).map((p) => ({ b, p })),
          )

  useEffect(() => {
    if (!submitted || (loading && query === submitted)) return
    setSubmitted('')
    if (query === submitted && hits[0] && input.current === document.activeElement) {
      const h = hits[0]
      close()
      void navigate(destination(h.book, h.page.pdf_page, h.block.id))
    }
  }, [submitted, query, loading, hits, close, navigate, input])
  const lastBook = useRef(book)
  useLayoutEffect(() => {
    const changed = lastBook.current !== book
    lastBook.current = book
    setExpanded((prev) =>
      changed ? selected : prev.concat(selected.filter((id) => !prev.includes(id))),
    )
  }, [book, selected])
  useLayoutEffect(() => {
    if (!tree.current) return
    const el = tree.current.querySelector('.active')
    if (el) el.scrollIntoView({ block: 'nearest' })
    else tree.current.scrollTop = 0
  }, [page, focus, panel, open, query, expanded])

  function toggle(id: string) {
    setExpanded((prev) => (prev.includes(id) ? prev.filter((k) => k !== id) : [...prev, id]))
  }
  return (
    <div className={cn('sidebar', open && 'reveal')}>
      <div className="book">
        <div>RoboMaster {season}</div>
        <span>{book.source.kind ? 'BBS' : book.version}</span>
        <button className="mobile icon" aria-label="关闭目录" onClick={close}>
          <X />
        </button>
      </div>
      <div className="search">
        <Search />
        <input
          ref={input}
          value={query}
          aria-label="搜索全部手册"
          placeholder="搜索全部手册"
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.nativeEvent.isComposing && query) {
              setSubmitted(query)
            }
          }}
        />
        {query ? (
          <button
            aria-label="清空搜索"
            onClick={() => {
              setQuery('')
              input.current?.focus()
            }}
          >
            <X />
          </button>
        ) : (
          <kbd>Ctrl K</kbd>
        )}
      </div>
      {query ? (
        <div className="found" aria-live="polite">
          全文搜索 ·{' '}
          {failed ? '加载失败，请清空后重试' : loading ? '正在加载手册…' : hits.length + ' 个结果'}{' '}
          <AskButton query={query} close={close} />
        </div>
      ) : (
        <div className="tabs">
          {['章节', '条款', '书签'].map((t) => (
            <button
              key={t}
              aria-pressed={panel === t}
              className={panel === t ? 'on' : ''}
              onClick={() => setPanel(t)}
            >
              {t === '条款' && (book.source.kind === 'bbs' || book.code === 'RMUP') ? '表格' : t}
            </button>
          ))}
        </div>
      )}
      <div className="tree" ref={tree}>
        {query && !loading && !failed && !hits.length && (
          <p className="empty">无结果 · 试试条款编号或更短的关键词</p>
        )}
        {hits.map(({ book: b, block, page: p }) => (
          <Link
            key={b.code + block.id}
            {...destination(b, p.pdf_page, block.id)}
            className={cn(
              'hit',
              book === b &&
                block.id ===
                  (query || book.source.kind === 'bbs' || book.code === 'RMUP'
                    ? focus
                    : active.rule) &&
                'active',
            )}
            onClick={close}
          >
            <small>
              {query ? b.code : (block.label ?? pathFor(b, block.section).at(-1)?.title)}　·　第{' '}
              {p.printed_page} 页
            </small>
            <span>
              {query
                ? excerpt({ book: b, block, page: p }, query)
                : (b.rules[block.id]?.body ?? block.text)}
            </span>
          </Link>
        ))}
        {!query && panel === '章节' && (
          <>
            {!book.source.kind && (
              <Link
                {...destination(book, 1)}
                className={cn('entry cover', page.pdf_page === 1 && 'active')}
                onClick={close}
              >
                <BookOpen />
                封面
              </Link>
            )}
            {book.sections
              .filter((s) => pathFor(book, s.parent).every((t) => expanded.includes(t.id)))
              .map((s) => (
                <div
                  key={s.id}
                  className={cn(
                    'entry',
                    active.section === s.id && 'active',
                    s.level === 1 && 'root',
                    selected.includes(s.id) && 'ancestor',
                  )}
                  style={{ paddingLeft: 8 + 14 * (s.level - 1) }}
                >
                  {branches.has(s.id) ? (
                    <button
                      aria-label={'展开或收起' + s.title}
                      aria-expanded={expanded.includes(s.id)}
                      className="fold"
                      onClick={() => toggle(s.id)}
                    >
                      <ChevronRight className={expanded.includes(s.id) ? 'open' : ''} />
                    </button>
                  ) : (
                    <span className="pad" />
                  )}
                  <Link
                    className="title"
                    {...destination(book, s.page, sectionBlock(book, s))}
                    onClick={close}
                  >
                    <span>{s.title}</span>
                    <small>{book.pages[s.page - 1].printed_page}</small>
                  </Link>
                </div>
              ))}
            {!book.source.kind && (
              <Link
                {...destination(book, book.pages.length)}
                className={cn('entry cover', page.pdf_page === book.pages.length && 'active')}
                onClick={close}
              >
                <BookOpen />
                封底
              </Link>
            )}
          </>
        )}
        {!query && panel === '书签' && (
          <>
            {(loading || failed) && (
              <p className="empty">{failed ? '加载失败，请重新打开书签' : '正在加载书签…'}</p>
            )}
            {!failed && !loading && !favorites.length && (
              <p className="empty">暂无书签 · 点击阅读区上方的书签图标添加</p>
            )}
            {favorites.map(({ b, p }) => (
              <Link
                className="hit"
                key={pageKey(b, p)}
                {...destination(b, p.pdf_page)}
                onClick={close}
              >
                <small>
                  {b.code}　·　{p.printed_page ?? '封面'}
                </small>
                <span>{pageTitle(b, p)}</span>
              </Link>
            ))}
          </>
        )}
      </div>
      <div className="disclaimer">
        <span>{storageError ? '浏览器未允许保存书签' : '非官方整理 · 以组委会原文为准'}</span>
        <div className="disclaimer-actions">
          <InstallAppButton onOpen={close} />
          <AnnouncementButton onOpen={close} />
          <a
            className="icon"
            href={repository}
            target="_blank"
            rel="noopener"
            title="在 GitHub 查看项目"
            aria-label="GitHub 项目仓库"
          >
            <img src={github} width="18" alt="" />
          </a>
        </div>
      </div>
    </div>
  )
}
