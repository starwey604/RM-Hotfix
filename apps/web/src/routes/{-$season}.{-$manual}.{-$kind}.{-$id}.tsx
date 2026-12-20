import { createFileRoute, notFound, useHydrated } from '@tanstack/react-router'
import { books, pageTitle, pathFor, resolveAddress, season } from '@/lib/library'
import { Reader } from '@/components/reader'

export const Route = createFileRoute('/{-$season}/{-$manual}/{-$kind}/{-$id}')({
  validateSearch: (search: Record<string, unknown>): { block?: string; qa?: number } => ({
    block: typeof search.block === 'string' ? search.block : undefined,
    qa: typeof search.qa === 'number' && Number.isSafeInteger(search.qa) ? search.qa : undefined,
  }),
  loader: ({ params }) => {
    const address = resolveAddress(params)
    if (!address) throw notFound()
    return address
  },
  head: ({ loaderData: data }) => {
    if (!data) return {}
    const book = books.find((b) => b.code === data.code)!
    const page = book.pages[data.num - 1]
    const section = data.rule ? pathFor(book, book.rules[data.rule].section).at(-1) : undefined
    const title = [
      data.rule,
      section?.title ?? pageTitle(book, page),
      book.code,
      season,
      '· RM Hotfix',
    ]
      .filter(Boolean)
      .join(' ')
    const description = data.rule
      ? book.rules[data.rule].body
      : book.title + ' · ' + (page.printed_page ?? '封面')
    return { meta: [{ title }, { name: 'description', content: description }] }
  },
  component: ReaderRoute,
})

function ReaderRoute() {
  const { code, num, rule } = Route.useLoaderData()
  const { block, qa } = Route.useSearch()
  const book = books.find((b) => b.code === code)!
  const page = book.pages[num - 1]
  // 静态页没有查询参数，水合后再定位到具体段落。
  const hydrated = useHydrated()
  const focus = rule ?? (hydrated ? page.blocks.find((b) => b.id === block)?.id : undefined)
  return <Reader book={book} page={page} focus={focus} qaNumber={hydrated ? qa : undefined} />
}
