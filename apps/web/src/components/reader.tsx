import icon from '@/logo.svg?inline'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigate } from '@tanstack/react-router'
import {
  Bookmark,
  BookmarkCheck,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  Images,
  Menu,
  Minus,
  PanelLeft,
  Plus,
} from 'lucide-react'
import {
  books,
  destination,
  pageKey,
  pageTitle,
  pathFor,
  sectionBlock,
  type Book,
  type Page,
} from '@/lib/library'
import { manuals } from '@/lib/catalog'
import { Button } from './ui/button'
import { Directory } from './directory'
import { Paper } from './paper'
import { References } from './references'

export interface LocationProps {
  book: Book
  page: Page
  focus?: string
}
const storageKey = 'rm-hotfix:bookmarks:v1'

function useBookmarks(id: string) {
  const [marks, setMarks] = useState<string[]>([])
  const [storageError, setError] = useState(false)
  useEffect(() => {
    try {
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

export function Reader({ book, page, focus }: LocationProps) {
  const [raw, setRaw] = useState(false)
  const [zoom, setZoom] = useState(100)
  const [collapsed, setCollapsed] = useState(false)
  const [drawer, setDrawer] = useState('')
  const [query, setQuery] = useState('')
  const [panel, setPanel] = useState('章节')
  const input = useRef<HTMLInputElement>(null)
  const viewport = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()
  const num = page.pdf_page
  const max = book.pages.length
  const { marks, storageError, bookmarked, toggle } = useBookmarks(pageKey(book, page))
  const active = page.blocks.find((b) => b.id === focus) ?? page.blocks[0]
  const parents = pathFor(book, active.section)
  const showingRaw = raw || ['cover', 'back', 'contents'].includes(page.blocks[0].type)
  const close = () => setDrawer('')
  const go = useCallback(
    (n: number) => {
      if (Number.isInteger(n) && n >= 1 && n <= book.pages.length) {
        setDrawer('')
        void navigate(destination(book, n))
      }
    },
    [book, navigate],
  )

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
      if (e.target instanceof HTMLInputElement || e.altKey || e.metaKey || e.ctrlKey || drawer)
        return
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight')
        go(num + (e.key === 'ArrowLeft' ? -1 : 1))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, num, drawer])

  function showNotes() {
    if (window.matchMedia('(max-width:1200px)').matches) setDrawer('aside')
    requestAnimationFrame(() =>
      document.querySelector('.notes')?.scrollIntoView({ block: 'nearest' }),
    )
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
        <div className="brand">
          <img src={icon} alt="" />
          RM Hotfix
        </div>
        <nav aria-label="手册">
          {books.map((b) => {
            const start = b.sections.find((s) => s.title.startsWith('1 ')) ?? b.sections[0]
            return (
              <Link
                key={b.code}
                {...destination(b, start.page, sectionBlock(b, start))}
                className={book === b ? 'current' : ''}
                onClick={(e) => {
                  if (book === b) {
                    e.preventDefault()
                    return
                  }
                  setQuery('')
                  setPanel('章节')
                  close()
                }}
              >
                {(b.code === 'RMUC' || b.code === 'RMUL') && <b>{b.code}</b>}
                {manuals[b.code].title}
              </Link>
            )
          })}
        </nav>
        <a
          className="pdf"
          href={book.source.url}
          rel="noopener"
          target="_blank"
          title="打开官方 PDF"
        >
          <Download />
          <span>官方 PDF</span>
        </a>
        <button
          className="mobile icon"
          aria-label="查看本页信息"
          onClick={() => setDrawer('aside')}
        >
          <Images />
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
              <Images />
            </button>
          </div>
          <div className="viewport" ref={viewport}>
            <Paper {...{ book, page, focus, zoom, showNotes }} raw={showingRaw} />
          </div>
          <div className="pager">
            <Button
              variant="ghost"
              size="icon"
              className="icon"
              title="上一页"
              disabled={num <= 1}
              onClick={() => go(num - 1)}
            >
              <ChevronLeft />
            </Button>
            <input
              key={num}
              type="number"
              aria-label="印刷页码，0 为封面"
              min={0}
              max={max - 1}
              defaultValue={num - 1}
              onBlur={(e) => {
                if (e.currentTarget.valueAsNumber !== num - 1) go(e.currentTarget.valueAsNumber + 1)
                e.currentTarget.value = String(num - 1)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') e.currentTarget.blur()
              }}
              onFocus={(e) => e.currentTarget.select()}
            />
            <span>/　{max - 1}</span>
            <Button
              variant="ghost"
              size="icon"
              className="icon"
              title="下一页"
              disabled={num >= max}
              onClick={() => go(num + 1)}
            >
              <ChevronRight />
            </Button>
            <input
              type="range"
              aria-label="翻页进度"
              min={1}
              max={max}
              value={num}
              onChange={(e) => go(e.target.valueAsNumber)}
              style={{ '--progress': ((num - 1) / (max - 1)) * 100 + '%' } as React.CSSProperties}
            />
            <small>
              PDF 第 {num} / {max} 页
            </small>
          </div>
        </main>
        <References {...{ book, page, focus, close }} open={drawer === 'aside'} />
      </div>
    </div>
  )
}
