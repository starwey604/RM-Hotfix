import { useState } from 'react'
import { Dialog } from '@base-ui/react/dialog'
import { Link } from '@tanstack/react-router'
import { ArrowUpRight, Maximize2, X } from 'lucide-react'
import { destination, notesFor, pathFor, season, type Block, type Page } from '@/lib/library'
import { cn } from '@/lib/utils'
import { Crop } from './crop'
import { Button } from './ui/button'
import type { LocationProps } from './reader'

interface PaperProps extends LocationProps {
  zoom: number
  raw: boolean
  showNotes: (block: string) => void
}
interface Detail {
  page: Page
  block: Block
}

function Original({ page, focus }: Pick<LocationProps, 'page' | 'focus'>) {
  const block = page.blocks.find((b) => b.id === focus)
  const [x, y, r, b] = block?.bbox ?? [0, 0, 0, 0]
  return (
    <div className="original" style={{ aspectRatio: page.width + '/' + page.height }}>
      <img src={'/' + page.image} alt={'PDF 第 ' + page.pdf_page + ' 页'} />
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
            <Crop page={p} block={b} />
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
                      {cell.text}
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
        {b.text}
      </>
    )
  }

  return (
    <article
      style={{ '--zoom': zoom / 100 } as React.CSSProperties}
      aria-label={book.code + ' ' + book.title}
    >
      {raw ? (
        <Original page={page} focus={focus} />
      ) : (
        parts.map(({ source, blocks }) => (
          <div className="paper" key={source.pdf_page}>
            <div className="running">
              <span>
                {book.code} {season}　{book.title}
              </span>
              <i>{book.version}</i>
            </div>
            {source !== page ? (
              <Link className="from-page" {...destination(book, source.pdf_page, blocks[0].id)}>
                {focus} 续文 · 查看第 {source.printed_page} 页
              </Link>
            ) : (
              section && first.type !== 'heading' && <h2 className="continued">{section.title}</h2>
            )}
            {blocks.map((b) => {
              const numbers = [...new Set(notesFor(book, b.id).map((n) => '#' + n.qa.number))]
              return (
                <div
                  key={b.id}
                  id={'block-' + b.id}
                  className={cn(
                    'paper-block',
                    b.type,
                    focus === b.id && 'target',
                    numbers.length > 0 && 'linked',
                    b.facsimile && 'raster',
                  )}
                >
                  {content(b, source)}
                  {numbers.length > 0 && (
                    <button onClick={() => showNotes(b.id)} className="footnote">
                      答疑 {numbers.length > 2 ? numbers.length + ' 条' : numbers.join(' · ')}
                      <ArrowUpRight />
                    </button>
                  )}
                </div>
              )
            })}
            <footer>
              <span>{book.source.date} 发布</span>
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
              <Crop {...detail} />
            </Dialog.Popup>
          </Dialog.Portal>
        )}
      </Dialog.Root>
    </article>
  )
}
