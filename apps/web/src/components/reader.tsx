import { ManualNav } from './manual-nav'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from '@tanstack/react-router'
import {
  Bookmark,
  BookmarkCheck,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  ArrowUpRight,
  Download,
  FileText,
  Menu,
  MessageSquareText,
  Minus,
  PanelLeft,
  Plus,
  Rss,
} from 'lucide-react'
import {
  bookForPath,
  destination,
  pageKey,
  pageTitle,
  pathFor,
  type Book,
  type Page,
} from '@/lib/library'
import { Button } from './ui/button'
import { Directory } from './directory'
import { Paper } from './paper'
import { References } from './references'
import { pageTurnKey, usePageTurn } from './use-page-turn'

export interface LocationProps {
  book: Book
  page: Page
  focus?: string
  qaNumber?: number
}
const storageKey = 'rm-hotfix:bookmarks'
const legacyKey = 'rm-hotfix:bookmarks:v1'

function useBookmarks(id: string) {
  const [marks, setMarks] = useState<string[]>([])
  const [storageError, setError] = useState(false)
  useEffect(() => {
    try {
      const legacy = localStorage.getItem(legacyKey)
      if (legacy !== null && localStorage.getItem(storageKey) === null) {
        localStorage.setItem(storageKey, legacy)
        localStorage.removeItem(legacyKey)
      }
      const saved = JSON.parse(localStorage.getItem(storageKey) ?? '[]')
      if (Array.isArray(saved)) setMarks(saved)
    } catch {
      setError(true)
    }
  }, [])
  const bookmarked = marks.includes(id)
  function toggle() {
    const next = bookmarked ? marks.filter((m) => m !== id) : [...marks, id]
    setMarks(next)
    try {
      localStorage.setItem(storageKey, JSON.stringify(next))
    } catch {
      setError(true)
    }
  }
  return { marks, storageError, bookmarked, toggle }
}

export function Reader({ book, page, focus, qaNumber }: LocationProps) {
  const [raw, setRaw] = useState(false)
  const [zoom, setZoom] = useState(100)
  const [collapsed, setCollapsed] = useState(false)
  const [drawer, setDrawer] = useState('')
  const [selection, setSelection] = useState<{ block: string; number?: number }>()
  const [query, setQuery] = useState('')
  const [panel, setPanel] = useState('章节')
  const input = useRef<HTMLInputElement>(null)
  const viewport = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()
  // 跨册加载时地址已更新，旧手册仍在屏幕上。防止翻页操作跳回旧册。
  const targetBook = useLocation({ select: (location) => bookForPath(location.pathname) })
  const switching = !!targetBook && targetBook !== book.code
  const num = page.pdf_page
  const max = book.pages.length
  const bbs = book.source.kind === 'bbs'
  const offset = 1 - (book.pages[0].printed_page ?? 0)
  const display = num - offset
  const { marks, storageError, bookmarked, toggle } = useBookmarks(pageKey(book, page))
  const active = page.blocks.find((b) => b.id === focus) ?? page.blocks[0]
  const parents = pathFor(book, active.section)
  const asOriginal = (p: Page) =>
    !bbs && (raw || ['cover', 'back', 'contents'].includes(p.blocks[0].type))
  const showingRaw = asOriginal(page)
  const next = book.pages[num]
  const close = () => setDrawer('')
  const go = useCallback(
    (n: number) => {
      if (!switching && Number.isInteger(n) && n >= 1 && n <= book.pages.length) {
        setDrawer('')
        void navigate(destination(book, n))
      }
    },
    [book, navigate, switching],
  )
  const onTouchStartCapture = usePageTurn(viewport, book.id, num, go, !!drawer)

  useLayoutEffect(() => {
    const area = viewport.current!
    area.scrollTop = 0
    const target = area.querySelector<HTMLElement>(showingRaw ? '.box' : '.target')
    if (target) {
      const offset = target.getBoundingClientRect().top - area.getBoundingClientRect().top
      if (offset > area.clientHeight * 0.52)
        area.scrollTop = offset - Math.min(130, area.clientHeight * 0.22)
    }
  }, [page, focus, showingRaw])
  useLayoutEffect(() => {
    const area = viewport.current!
    area.scrollLeft = (area.scrollWidth - area.clientWidth) / 2
  }, [zoom, page, showingRaw, collapsed])

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (document.querySelector('[role="dialog"]') || e.isComposing) return
      if (e.key === 'Escape') {
        setDrawer('')
        setQuery('')
        input.current?.blur()
        return
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCollapsed(false)
        setDrawer(window.matchMedia('(max-width:950px)').matches ? 'nav' : '')
        requestAnimationFrame(() => input.current?.focus())
        return
      }
      if (drawer) return
      const step = pageTurnKey(e)
      if (!step) return
      e.preventDefault()
      if (!e.repeat) go(num + step)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, num, drawer])

  useLayoutEffect(() => setSelection(undefined), [page, focus, qaNumber])

  function showNotes(block: string, number?: number) {
    setSelection({ block, number })
    if (window.matchMedia('(max-width:1200px)').matches) setDrawer('aside')
    requestAnimationFrame(() => {
      const aside = document.querySelector('aside')
      if (number) {
        const entry = aside?.querySelector<HTMLDetailsElement>(`details[data-qa="${number}"]`)
        if (entry) entry.open = true
      }
      aside?.scrollTo(0, 0)
    })
  }
  return (
    <div id="app">
      <header>
        <button
          className="mobile icon"
          aria-label="打开目录"
          onClick={() => {
            setCollapsed(false)
            setDrawer('nav')
          }}
        >
          <Menu />
        </button>
        <ManualNav
          book={book}
          onSelect={() => {
            setQuery('')
            setPanel('章节')
            close()
          }}
        />
        <Link
          to="/updates"
          className="updates-link"
          aria-label="更新动态"
          title="更新动态与 RSS 订阅"
        >
          <Rss />
          <span>更新动态</span>
        </Link>
        <a
          className="pdf"
          href={page.url ?? book.source.url}
          rel="noopener"
          target="_blank"
          title={bbs ? '打开官方原帖' : '打开官方 PDF'}
        >
          {bbs ? <ArrowUpRight /> : <Download />}
          <span>{bbs ? '官方原帖' : '官方 PDF'}</span>
        </a>
        <button
          className="mobile icon"
          aria-label="查看本页信息"
          onClick={() => setDrawer('aside')}
        >
          <MessageSquareText />
        </button>
      </header>
      <div className={collapsed ? 'shell collapsed' : 'shell'}>
        {drawer && <button className="shade" aria-label="关闭面板" onClick={close} />}
        <Directory
          {...{
            book,
            page,
            focus,
            query,
            setQuery,
            panel,
            setPanel,
            marks,
            storageError,
            input,
            close,
          }}
          open={drawer === 'nav'}
        />
        <main>
          <div className="tools">
            <Button
              variant="ghost"
              size="icon"
              className="icon fold-nav"
              title="切换目录"
              onClick={() => setCollapsed(!collapsed)}
            >
              <PanelLeft />
            </Button>
            <div className="crumbs">
              <span>{parents[0]?.title ?? pageTitle(book, page)}</span>
              {parents.length > 1 && (
                <>
                  <ChevronRight />
                  <strong>{parents.at(-1)?.title}</strong>
                </>
              )}
            </div>
            {!bbs && (
              <div className="modes">
                <button
                  className={!raw ? 'on' : ''}
                  aria-pressed={!raw}
                  onClick={() => setRaw(false)}
                >
                  <BookOpen />
                  阅读版
                </button>
                <button className={raw ? 'on' : ''} aria-pressed={raw} onClick={() => setRaw(true)}>
                  <FileText />
                  原页
                </button>
              </div>
            )}
            <div className="scale">
              <Button
                variant="ghost"
                size="icon-sm"
                className="icon"
                aria-label="缩小"
                disabled={zoom <= 70}
                onClick={() => setZoom(zoom - 10)}
              >
                <Minus />
              </Button>
              <button title="重置缩放" onClick={() => setZoom(100)}>
                {zoom}%
              </button>
              <Button
                variant="ghost"
                size="icon-sm"
                className="icon"
                aria-label="放大"
                disabled={zoom >= 180}
                onClick={() => setZoom(zoom + 10)}
              >
                <Plus />
              </Button>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className={bookmarked ? 'icon saved' : 'icon'}
              title={bookmarked ? '删除书签' : '添加书签'}
              aria-pressed={bookmarked}
              onClick={toggle}
            >
              {bookmarked ? <BookmarkCheck /> : <Bookmark />}
            </Button>
            <button className="icon tablet" title="查看本页信息" onClick={() => setDrawer('aside')}>
              <MessageSquareText />
            </button>
          </div>
          <div className="viewport" ref={viewport} onTouchStartCapture={onTouchStartCapture}>
            <Paper
              {...{ book, page, focus, zoom, showNotes }}
              raw={showingRaw}
              nextOriginal={next && asOriginal(next) ? next : undefined}
            />
          </div>
          <div className="pager" aria-busy={switching}>
            <Button
              variant="ghost"
              size="icon"
              className="icon"
              title="上一页"
              aria-keyshortcuts="ArrowLeft PageUp Shift+Space"
              disabled={switching || num <= 1}
              onClick={() => go(num - 1)}
            >
              <ChevronLeft />
            </Button>
            <input
              key={display}
              type="number"
              disabled={switching}
              aria-label={bbs ? '帖子序号' : offset ? '印刷页码，0 为封面' : '印刷页码'}
              min={1 - offset}
              max={max - offset}
              defaultValue={display}
              onBlur={(e) => {
                if (e.currentTarget.valueAsNumber !== display)
                  go(e.currentTarget.valueAsNumber + offset)
                e.currentTarget.value = String(display)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') e.currentTarget.blur()
              }}
              onFocus={(e) => e.currentTarget.select()}
            />
            <span>/　{max - offset}</span>
            <Button
              variant="ghost"
              size="icon"
              className="icon"
              title="下一页"
              aria-keyshortcuts="ArrowRight PageDown Space"
              disabled={switching || num >= max}
              onClick={() => go(num + 1)}
            >
              <ChevronRight />
            </Button>
            <input
              type="range"
              disabled={switching}
              aria-label="翻页进度"
              min={1}
              max={max}
              value={num}
              onChange={(e) => go(e.target.valueAsNumber)}
              style={{ '--progress': ((num - 1) / (max - 1)) * 100 + '%' } as React.CSSProperties}
            />
            <small>
              {bbs ? '原帖' : 'PDF'} 第 {num} / {max} {bbs ? '篇' : '页'}
            </small>
          </div>
        </main>
        <References
          {...{ book, page, focus, close }}
          noteBlock={selection?.block}
          qaNumber={selection ? selection.number : qaNumber}
          showPage={() => setSelection({ block: '' })}
          open={drawer === 'aside'}
        />
      </div>
    </div>
  )
}
