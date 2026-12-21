import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { LoaderCircle, RotateCw } from 'lucide-react'
import type { Page } from '@/lib/library'

const mobile = '(max-width: 600px)'
type Status = 'pending' | 'slow' | 'ready' | 'failed'

function preloadNext(next: Page) {
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection
  if (connection?.saveData) return
  const preview = window.matchMedia(mobile).matches ? next.preview : next.large
  if (!preview) return
  const image = new Image()
  image.fetchPriority = 'low'
  image.src = '/' + preview
}

function PageSkeleton({ page }: { page: Page }) {
  const contents = page.blocks[0].type === 'contents'
  const label =
    page.printed_page == null
      ? page.blocks[0].type === 'back'
        ? '封底'
        : '封面'
      : '第 ' + page.printed_page + ' 页'
  return (
    <div className="page-skeleton" role="status">
      <div className={contents ? 'sheet-lines toc' : 'sheet-lines'}>
        <div className="sheet-header" />
        <span className="page-loading">
          <LoaderCircle />
          正在加载{label}
        </span>
        {[76, 62, 84, 70].map((width) => (
          <div className="sheet-section" key={width} aria-hidden="true">
            <i style={{ width: width / 2 + '%' }} />
            {[width, 92, width - 13, width + 5].map((line) => (
              <span key={line}>
                <i style={{ width: (contents ? line / 2 : line) + '%' }} />
              </span>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

interface OriginalProps {
  page: Page
  next?: Page
  focus?: string
  zoom: number
}

export function Original({ page, next, focus, zoom }: OriginalProps) {
  const block = page.blocks.find((b) => b.id === focus)
  const [x, y, r, b] = block?.bbox ?? [0, 0, 0, 0]
  const image = useRef<HTMLImageElement>(null)
  const [status, setStatus] = useState<Status>('pending')
  const [attempt, setAttempt] = useState(0)

  useLayoutEffect(() => {
    const img = image.current!
    let active = true
    const timer = window.setTimeout(() => setStatus('slow'), 150)
    function finish(result: 'ready' | 'failed') {
      if (!active) return
      window.clearTimeout(timer)
      setStatus(result)
    }
    async function loaded() {
      const src = img.currentSrc
      try {
        await img.decode()
        if (src === img.currentSrc) finish('ready')
      } catch {
        // 缩放或旋转屏幕可能让 picture 在解码期间重新选图。
        if (src === img.currentSrc && img.complete) finish(img.naturalWidth ? 'ready' : 'failed')
      }
    }
    const failed = () => finish('failed')
    img.addEventListener('load', loaded)
    img.addEventListener('error', failed)
    // 预渲染页和缓存命中时，图片可能在水合前就已加载。
    if (img.complete) {
      if (img.naturalWidth) void loaded()
      else failed()
    }
    return () => {
      active = false
      window.clearTimeout(timer)
      img.removeEventListener('load', loaded)
      img.removeEventListener('error', failed)
    }
  }, [attempt])

  // 仅预取下一页的预览图，放大时按需加载高清原图。
  const preview = zoom <= 100
  useEffect(() => {
    if (status === 'ready' && next && preview) preloadNext(next)
  }, [status, next, preview])

  return (
    <div
      className="original"
      data-status={status}
      style={{ aspectRatio: page.width + '/' + page.height }}
    >
      <picture key={attempt}>
        {preview && page.preview && (
          <source media={mobile} type="image/webp" srcSet={'/' + page.preview} />
        )}
        {preview && page.large && <source type="image/webp" srcSet={'/' + page.large} />}
        <img ref={image} src={'/' + page.image} alt={'PDF 第 ' + page.pdf_page + ' 页'} />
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
      {status === 'slow' && <PageSkeleton page={page} />}
      {status === 'failed' && (
        <div className="page-error" role="alert">
          <span>页面图片加载失败</span>
          <button
            onClick={() => {
              setStatus('pending')
              setAttempt((n) => n + 1)
            }}
          >
            <RotateCw /> 重新加载
          </button>
        </div>
      )}
    </div>
  )
}
