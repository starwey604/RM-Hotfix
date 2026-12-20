import { AskButton } from '@/ask/entry'
import { Link } from '@tanstack/react-router'
import { useLayoutEffect, useRef } from 'react'
import icon from '@/logo.svg?inline'
import { books, destination, sectionBlock, type Book } from '@/lib/library'
import { manuals } from '@/lib/catalog'

export function ManualNav({ book, onSelect }: { book?: Book; onSelect?: () => void }) {
  const rail = useRef<HTMLElement>(null)
  const drag = useRef<{ x: number; left: number; moved: boolean } | undefined>(undefined)
  useLayoutEffect(() => {
    const nav = rail.current!
    function edges() {
      nav.toggleAttribute('data-before', nav.scrollLeft > 1)
      nav.toggleAttribute('data-after', nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 1)
    }
    function reveal() {
      const tab = nav.querySelector<HTMLElement>('.current')
      if (tab) {
        const rect = tab.getBoundingClientRect()
        const bounds = nav.getBoundingClientRect()
        if (rect.left < bounds.left + 16 || rect.right > bounds.right - 16) {
          nav.scrollLeft += rect.left - bounds.left + (rect.width - bounds.width) / 2
        }
      }
      edges()
    }
    function wheel(e: WheelEvent) {
      if (e.ctrlKey || e.shiftKey || Math.abs(e.deltaX) >= Math.abs(e.deltaY)) return
      const left = nav.scrollLeft
      nav.scrollLeft += e.deltaY * (e.deltaMode === 1 ? 16 : 1)
      if (left !== nav.scrollLeft) e.preventDefault()
    }
    reveal()
    const observer = new ResizeObserver(reveal)
    observer.observe(nav)
    nav.addEventListener('scroll', edges)
    nav.addEventListener('wheel', wheel, { passive: false })
    return () => {
      observer.disconnect()
      nav.removeEventListener('scroll', edges)
      nav.removeEventListener('wheel', wheel)
    }
  }, [book])

  return (
    <>
      <a className="brand" href="/">
        <img src={icon} alt="" />
        RM Hotfix
      </a>
      <nav
        aria-label="手册"
        className="manual-rail"
        ref={rail}
        onPointerDown={(e) => {
          drag.current =
            e.pointerType === 'mouse' && e.button === 0
              ? { x: e.clientX, left: e.currentTarget.scrollLeft, moved: false }
              : undefined
        }}
        onPointerMove={(e) => {
          const start = drag.current
          if (!start || e.buttons !== 1 || e.pointerType !== 'mouse') return
          const dx = e.clientX - start.x
          if (!start.moved && Math.abs(dx) < 5) return
          start.moved = true
          e.currentTarget.setPointerCapture(e.pointerId)
          e.currentTarget.scrollLeft = start.left - dx
        }}
        onPointerCancel={() => {
          drag.current = undefined
        }}
        onClickCapture={(e) => {
          if (drag.current?.moved && e.detail) e.preventDefault()
          drag.current = undefined
        }}
      >
        {books.map((b) => {
          const start = b.sections.find((s) => s.title.startsWith('1 ')) ?? b.sections[0]
          const target =
            b.code === 'RMUC' || b.code === 'RMUL' || b.code === 'RMU' || b.code === 'RMUP'
              ? destination(b, start.page, sectionBlock(b, start))
              : destination(b, 1)
          return (
            <Link
              key={b.code}
              {...target}
              draggable={false}
              className={book === b ? 'current' : ''}
              aria-current={book === b ? 'page' : undefined}
              onClick={(e) => {
                if (e.defaultPrevented || book === b) {
                  e.preventDefault()
                  return
                }
                onSelect?.()
              }}
            >
              {(b.code === 'RMUC' || b.code === 'RMUL') && <b>{b.code}</b>}
              {manuals[b.code].title}
            </Link>
          )
        })}
      </nav>
      <AskButton />
    </>
  )
}
