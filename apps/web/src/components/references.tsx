import { QAImages } from '@/components/qa-images'
import { useLayoutEffect, useRef } from 'react'
import { Link } from '@tanstack/react-router'
import { CornerDownRight, Table2, X } from 'lucide-react'
import {
  bookHits,
  linkTo,
  destination,
  notesFor,
  pathFor,
  sectionBlock,
  sourceQA,
} from '@/lib/library'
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
  noteBlock,
  showPage,
  qaNumber,
  open,
  close,
}: LocationProps & { noteBlock?: string; showPage: () => void; open: boolean; close: () => void }) {
  const aside = useRef<HTMLElement>(null)
  const active = page.blocks.find((b) => b.id === focus) ?? page.blocks[0]
  const parents = pathFor(book, active.section)
  const outline = book.sections.filter((s) => s.page === page.pdf_page && s.level > 2)
  const chapter = book.sections.filter((s) =>
    parents.length ? s.parent === parents[0].id || s.id === parents[0].id : s.level === 1,
  )
  const rules = page.blocks.filter((b) => b.type === 'rule')
  const selection = noteBlock ?? focus
  const selected = selection ? notesFor(book, selection) : []
  const onPage = page.blocks.flatMap((b) => notesFor(book, b.id))
  const label = selection && Object.hasOwn(book.rules, selection) ? selection + ' ' : '本段'
  const notes = selected.length ? [...selected] : onPage
  notes.sort(
    (a, b) =>
      Number(b.qa.number === qaNumber) - Number(a.qa.number === qaNumber) ||
      b.qa.number - a.qa.number,
  )
  const groups = new Map<string, typeof notes>()
  for (const note of notes) {
    const group = groups.get(note.qa.id) ?? []
    if (!group.some((n) => n.unit.id === note.unit.id)) group.push(note)
    groups.set(note.qa.id, group)
  }
  const figures = bookHits(book)
    .filter((h) => h.block.type === 'caption' && h.block.section === active.section)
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
  }, [page, focus, noteBlock, qaNumber, open, notes.length])

  return (
    <aside ref={aside} className={open ? 'reveal' : ''}>
      <button className="tablet icon close" aria-label="关闭本页信息" onClick={close}>
        <X />
      </button>
      {notes.length > 0 && (
        <div className="notes" key={[focus, noteBlock, qaNumber].join(':')}>
          <h3>
            {selected.length ? label : '本页'}答疑 <small>{groups.size} 条</small>
            {selected.length > 0 && onPage.some((n) => !selected.includes(n)) && (
              <button className="all-notes" onClick={showPage}>
                本页全部
              </button>
            )}
          </h3>
          {[...groups.values()].map((items, index) => {
            const { qa, event } = items[0]
            const sameKind = items.every((n) => n.unit.kind === items[0].unit.kind)
            return (
              <details key={qa.id} data-qa={qa.number} open={index === 0 || groups.size <= 2}>
                <summary>
                  #{qa.number}　{sameKind ? kinds[items[0].unit.kind] : `${items.length} 项答疑`}
                  <span className="qa-preview">{items[0].unit.focus}</span>
                </summary>
                {items.map(({ unit, related }) => (
                  <div className="qa-unit" key={unit.id}>
                    {!sameKind && <small>{kinds[unit.kind]}</small>}
                    {unit.focus && <b>{unit.focus}</b>}
                    <p>{unit.answer}</p>
                    <QAImages refs={[qa.number + '.' + unit.id]} />
                    {related.length > 0 && (
                      <div className="qa-related">
                        <small>参考原文</small>
                        {related.map((target) => (
                          <Link
                            key={target.book + ':' + target.block}
                            {...linkTo(target.book, target)}
                            onClick={close}
                            title={target.text}
                          >
                            {target.book} ·{' '}
                            {target.label ||
                              '第 ' + target.page + ' 页 · ' + target.text.slice(0, 18)}
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                <small>
                  {qa.created_at.slice(0, 10)} · {event}
                </small>
                <details className="question">
                  <summary>{qa.source_sha256 ? '查看提问摘录与完整答复' : '查看完整问答'}</summary>
                  <small>
                    {qa.source_sha256
                      ? '提问已略去含外链的引言'
                      : '公示原文 · 本页批注仅取上方摘录'}
                  </small>
                  <p>{qa.question}</p>
                  <p>{qa.answer}</p>
                </details>
              </details>
            )
          })}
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
