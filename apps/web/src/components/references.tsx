import { useLayoutEffect, useRef } from 'react'
import { Link } from '@tanstack/react-router'
import { CornerDownRight, Table2, X } from 'lucide-react'
import { all, destination, notesFor, pathFor, sectionBlock, sourceQA } from '@/lib/library'
import { cn } from '@/lib/utils'
import { Crop } from './crop'
import type { LocationProps } from './reader'

const kinds = {
  under_review: '评估中 · 仍按原文执行',
  amendment: '规则修订',
  clarification: '规则解释',
}

export function References({
  book,
  page,
  focus,
  open,
  close,
}: LocationProps & { open: boolean; close: () => void }) {
  const aside = useRef<HTMLElement>(null)
  const active = page.blocks.find((b) => b.id === focus) ?? page.blocks[0]
  const parents = pathFor(book, active.section)
  const outline = book.sections.filter((s) => s.page === page.pdf_page && s.level > 2)
  const chapter = book.sections.filter((s) =>
    parents.length ? s.parent === parents[0].id || s.id === parents[0].id : s.level === 1,
  )
  const rules = page.blocks.filter((b) => b.type === 'rule')
  const notes = page.blocks.flatMap((b) => notesFor(book, b))
  const figures = all
    .filter(
      (h) => h.book === book && h.block.type === 'caption' && h.block.section === active.section,
    )
    .map(({ page: p, block: b }) => {
      const crop = p.blocks.find((other) => other.type !== 'caption' && other.label === b.label)
      return { b, p, crop, caption: b.text.replace(/^(?:图|表)\s*\d+-\d+\s*|^附录图\s*\d+\s*/, '') }
    })
  const current =
    figures.find((f) => focus && (f.crop?.id === focus || f.b.id === focus)) ??
    figures.find((f) => f.p === page)
  useLayoutEffect(() => {
    if (aside.current) aside.current.scrollTop = 0
    if (!notes.length)
      aside.current?.querySelector('.selected')?.scrollIntoView({ block: 'nearest' })
  }, [page, focus, open, notes.length])

  return (
    <aside ref={aside} className={open ? 'reveal' : ''}>
      <button className="tablet icon close" aria-label="关闭本页信息" onClick={close}>
        <X />
      </button>
      {notes.length > 0 && (
        <div className="notes">
          <h3>关联答疑</h3>
          {notes.map((a) => (
            <details key={a.qa.id + a.block} open>
              <summary>
                #{a.qa.number}　{kinds[a.kind]}
              </summary>
              <p>{a.qa.answer}</p>
              <small>
                {a.qa.created_at.slice(0, 10)} · {a.event}
              </small>
              <details className="question">
                <summary>查看提问</summary>
                <p>{a.qa.question}</p>
              </details>
            </details>
          ))}
          <a href={sourceQA} rel="noopener" target="_blank">
            查看公示面板 ↗
          </a>
        </div>
      )}
      {rules.length > 0 && (
        <>
          <h3>本页条款</h3>
          {rules.map((b) => (
            <Link
              key={b.id}
              className={cn('brief', b.id === active.rule && 'selected')}
              {...destination(book, page.pdf_page, b.id)}
              onClick={close}
            >
              <b>{b.label}</b>
              <span>{book.rules[b.id].body}</span>
            </Link>
          ))}
        </>
      )}
      {figures.length > 0 && (
        <>
          <h3>
            本节图表 <small>{figures.length}</small>
          </h3>
          {figures.map((f) => (
            <Link
              key={f.b.id}
              className={cn('thumb', f === current && 'selected')}
              {...destination(book, f.p.pdf_page, f.crop?.id ?? f.b.id)}
              onClick={close}
            >
              <span className="mini">
                {f.crop ? <Crop page={f.p} block={f.crop} mini /> : <Table2 />}
              </span>
              <span className="desc">
                <small>{f.b.label}</small>
                {f.caption}
              </span>
            </Link>
          ))}
        </>
      )}
      {!figures.length && !rules.length && (
        <>
          <h3>本章导航</h3>
          {[...chapter, ...outline].map((s) => (
            <Link
              key={s.id}
              className={cn('brief', parents.includes(s) && 'selected')}
              {...destination(book, s.page, sectionBlock(book, s))}
              onClick={close}
            >
              {s.level > 2 && <CornerDownRight />}
              <span>{s.title}</span>
            </Link>
          ))}
        </>
      )}
    </aside>
  )
}
