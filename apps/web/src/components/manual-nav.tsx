import { Link } from '@tanstack/react-router'
import icon from '@/logo.svg?inline'
import { books, destination, sectionBlock, type Book } from '@/lib/library'
import { manuals } from '@/lib/catalog'

export function ManualNav({ book, onSelect }: { book?: Book; onSelect?: () => void }) {
  return (
    <>
      <a className="brand" href="/">
        <img src={icon} alt="" />
        RM Hotfix
      </a>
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
                onSelect?.()
              }}
            >
              {(b.code === 'RMUC' || b.code === 'RMUL') && <b>{b.code}</b>}
              {manuals[b.code].title}
            </Link>
          )
        })}
      </nav>
    </>
  )
}
