import type { Block, Page } from '@/lib/library'

export function Crop({ page, block, mini }: { page: Page; block: Block; mini?: boolean }) {
  const [x, y, r, b] = block.bbox
  const w = r - x,
    h = b - y
  return (
    <span
      className="crop"
      role="img"
      aria-label={block.label || block.text || '原图'}
      style={{
        maxWidth: mini ? (44 * w) / h : undefined,
        aspectRatio: w + '/' + h,
        backgroundImage: 'url("/' + page.image + '")',
        backgroundSize: (page.width / w) * 100 + '% ' + (page.height / h) * 100 + '%',
        backgroundPosition:
          (x / (page.width - w || 1)) * 100 + '% ' + (y / (page.height - h || 1)) * 100 + '%',
      }}
    />
  )
}
