import { QAImages } from '@/components/qa-images'
import { Fragment, useState } from 'react'
import { Dialog } from '@base-ui/react/dialog'
import { Link } from '@tanstack/react-router'
import { ArrowUpRight, ChevronDown, Maximize2, X } from 'lucide-react'
import {
  conflicts,
  conflictLabels,
  destination,
  notesFor,
  pathFor,
  season,
  supplementsFor,
  type Supplement,
  type Block,
  type Page,
} from '@/lib/library'
import { cn } from '@/lib/utils'
import { Crop } from './crop'
import { Button } from './ui/button'
import type { LocationProps } from './reader'

interface PaperProps extends LocationProps {
  zoom: number
  raw: boolean
  showNotes: (block: string, number?: number) => void
}
interface Detail {
  page: Page
  block: Block
}

function Original({ page, focus, zoom }: Pick<PaperProps, 'page' | 'focus' | 'zoom'>) {
  const block = page.blocks.find((b) => b.id === focus)
  const [x, y, r, b] = block?.bbox ?? [0, 0, 0, 0]
  return (
    <div className="original" style={{ aspectRatio: page.width + '/' + page.height }}>
      <picture>
        {zoom <= 100 && page.preview && (
          <source media="(max-width: 600px)" type="image/webp" srcSet={'/' + page.preview} />
        )}
        {zoom <= 100 && page.large && <source type="image/webp" srcSet={'/' + page.large} />}
        <img src={'/' + page.image} alt={'PDF 第 ' + page.pdf_page + ' 页'} />
      </picture>
      {block && (
        <div
          className="box"
          style={{
            left: (x / page.width) * 100 + '%',
            top: (y / page.height) * 100 + '%',
            width: ((r - x) / page.width) * 100 + '%',
            height: ((b - y) / page.height) * 100 + '%',
          }}
        />
      )}
    </div>
  )
}

const labels = { info: '释义', condition: '补充', risk: '风险' }

function ReadingNotes({
  notes,
  select,
}: {
  notes: Supplement[]
  select: (number: number) => void
}) {
  const line = (note: Supplement) => {
    const numbers = new Set(note.refs.map((ref) => Number(ref.split('.')[0])))
    return (
      <div className="reading-note" data-tone={note.tone} key={note.refs[0]}>
        <strong>{labels[note.tone]}</strong>
        <div>
          {note.text}
          {[...numbers].map((number) => (
            <button key={number} aria-label={'查看答疑 #' + number} onClick={() => select(number)}>
              #{number}
            </button>
          ))}
          <QAImages refs={note.refs} />
        </div>
      </div>
    )
  }
  const risks = notes.filter((n) => n.tone === 'risk')
  const rest = notes.filter((n) => n.tone !== 'risk')
  const limit = Math.max(3 - risks.length, 0)
  const visible = [...risks, ...rest.slice(0, limit)]
  const more = rest.slice(limit)
  return (
    <div className="reading-notes" role="group" aria-label="答疑补充，非官方整理">
      {visible.map(line)}
      {more.length > 0 && (
        <details>
          <summary>
            <ChevronDown />
            另有 {more.length} 条补充
          </summary>
          {more.map(line)}
        </details>
      )}
    </div>
  )
}

function BlockNotes({
  book,
  id,
  showNotes,
}: Pick<PaperProps, 'book' | 'showNotes'> & { id: string }) {
  const entries = notesFor(book, id)
  const numbers = new Set(entries.map((n) => n.qa.number))
  const refs = new Set(entries.map((n) => n.qa.number + '.' + n.unit.id))
  if (!numbers.size) return null
  const notes = supplementsFor(book, id)
  const cases = conflicts.filter((c) => c.refs.some((ref) => refs.has(ref)))
  return (
    <div className="block-notes" data-block={id}>
      <div className="note-tools">
        {notes.length > 0 && <span>答疑整理</span>}
        <button onClick={() => showNotes(id)} className="footnote">
          {notes.length ? '原答' : '答疑'} {numbers.size} 条
          <ArrowUpRight />
        </button>
      </div>
      {cases.map((c) => (
        <a key={c.id} className="conflict-link" href={'/conflicts#' + c.id}>
          <strong>
            {c.status === 'possible' ? '答复待辨析' : '冲突答复 · ' + conflictLabels[c.status]}
          </strong>
          <span>
            {c.title} <ArrowUpRight />
          </span>
        </a>
      ))}
      {notes.length > 0 && (
        <ReadingNotes notes={notes} select={(number) => showNotes(id, number)} />
      )}
    </div>
  )
}

export function Paper({ book, page, focus, zoom, raw, showNotes }: PaperProps) {
  const [detail, setDetail] = useState<Detail>()
  const first = page.blocks[0]
  const section = pathFor(book, first.section).at(-1)
  const rule = focus && Object.hasOwn(book.rules, focus) ? book.rules[focus] : null
  // 条款直链保留原页上下文，并补齐在后续页的同一条款。普通翻页始终只展示一页。
  const parts = [{ source: page, blocks: page.blocks }]
  if (rule) {
    for (const source of book.pages.slice(page.pdf_page)) {
      const blocks = source.blocks.filter((b) => rule.blocks.includes(b.id))
      if (blocks.length) parts.push({ source, blocks })
    }
  }

  function articleText(text: string, p: Page) {
    if (!p.url) return text
    return text.split('〔示意图见原帖〕').map((piece, i) => (
      <Fragment key={i}>
        {i > 0 && (
          <a className="bbs-diagram" target="_blank" rel="noopener" href={p.url}>
            查看原帖示意图 ↗
          </a>
        )}
        {piece}
      </Fragment>
    ))
  }
  function content(b: Block, p: Page) {
    if (b.type === 'heading')
      return <h2 className={'h' + pathFor(book, b.section).at(-1)?.level}>{b.text}</h2>
    if (b.facsimile)
      return (
        <>
          {b.text && (
            <span className="sr-only">
              {b.label} {b.text}
            </span>
          )}
          <button
            className="picture"
            style={{ width: Math.min(100, (b.bbox[2] - b.bbox[0]) / 4.4) + '%' }}
            aria-label={'放大 ' + (b.label || '原文')}
            onClick={() => setDetail({ page: p, block: b })}
          >
            <Crop page={p} block={b} original={zoom > 100} />
            <Maximize2 />
          </button>
        </>
      )
    if (b.rows)
      return (
        <div className="tablewrap">
          <table>
            <tbody>
              {b.rows.map((row, i) => (
                <tr key={i}>
                  {row.map((cell) => (
                    <td key={cell.col} rowSpan={cell.rowspan} colSpan={cell.colspan}>
                      {articleText(cell.text, p)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    return (
      <>
        {b.type === 'rule' && (
          <Link className="rid" title={'打开条款 ' + b.id} {...destination(book, p.pdf_page, b.id)}>
            {b.label}
          </Link>
        )}
        {articleText(b.text, p)}
      </>
    )
  }

  return (
    <article
      style={{ '--zoom': zoom / 100 } as React.CSSProperties}
      aria-label={book.code + ' ' + book.title}
    >
      {raw ? (
        <Original page={page} focus={focus} zoom={zoom} />
      ) : (
        parts.map(({ source, blocks }) => (
          <div className={source.url ? 'paper bbs-paper' : 'paper'} key={source.pdf_page}>
            <div className="running">
              <span>
                {book.code.slice(0, 4)} {season}　{book.title}
              </span>
              <i>
                {source.url ? (
                  <a href={source.url} target="_blank" rel="noopener">
                    官方原帖 <ArrowUpRight size={14} />
                  </a>
                ) : (
                  book.version
                )}
              </i>
            </div>
            {source !== page ? (
              <Link className="from-page" {...destination(book, source.pdf_page, blocks[0].id)}>
                {focus} 续文 · 查看第 {source.printed_page} 页
              </Link>
            ) : (
              section && first.type !== 'heading' && <h2 className="continued">{section.title}</h2>
            )}
            {blocks.map((b, i) => {
              // Keep an official penalty directly under its rule.
              const defer = b.type === 'rule' && blocks[i + 1]?.type === 'penalty'
              const preceding =
                b.type === 'penalty' && blocks[i - 1]?.type === 'rule' ? blocks[i - 1] : null
              return (
                <Fragment key={b.id}>
                  <div
                    id={'block-' + b.id}
                    className={cn(
                      'paper-block',
                      b.type,
                      focus === b.id && 'target',
                      b.facsimile && 'raster',
                    )}
                  >
                    {content(b, source)}
                  </div>
                  {preceding && <BlockNotes book={book} id={preceding.id} showNotes={showNotes} />}
                  {!defer && <BlockNotes book={book} id={b.id} showNotes={showNotes} />}
                </Fragment>
              )
            })}
            <footer>
              <span>
                {source.updated_at
                  ? source.updated_at.slice(0, 10) + ' 更新（UTC）'
                  : book.source.date + ' 发布'}
              </span>
              <span>{source.printed_page}</span>
            </footer>
          </div>
        ))
      )}
      <Dialog.Root
        open={!!detail}
        onOpenChange={(open) => {
          if (!open) setDetail(undefined)
        }}
      >
        {detail && (
          <Dialog.Portal>
            <Dialog.Backdrop className="zoom-shade" />
            <Dialog.Popup className="zoom-image">
              <div className="zoom-title">
                <Dialog.Title>
                  {detail.page.blocks.find(
                    (c) => c.type === 'caption' && c.label === detail.block.label,
                  )?.text ||
                    detail.block.label ||
                    '原文细节'}
                </Dialog.Title>
                <Dialog.Close
                  render={
                    <Button variant="ghost" size="icon" className="icon" aria-label="关闭大图" />
                  }
                >
                  <X />
                </Dialog.Close>
              </div>
              <Crop {...detail} original />
            </Dialog.Popup>
          </Dialog.Portal>
        )}
      </Dialog.Root>
    </article>
  )
}
