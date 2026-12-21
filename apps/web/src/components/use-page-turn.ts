import { useDrag } from '@use-gesture/react'
import { useLayoutEffect, useRef, type RefObject, type TouchEventHandler } from 'react'

export function pageTurnKey(e: KeyboardEvent) {
  if (e.defaultPrevented || e.altKey || e.metaKey || e.ctrlKey) return 0
  const target = e.target
  if (target instanceof HTMLElement) {
    if (target.isContentEditable || target.closest('select, input, textarea')) return 0
    // 空格保留按钮激活、展开详情等原生操作。
    if (e.key === ' ' && target.closest('button, summary, a, [role="button"]')) return 0
  }
  if (e.key === ' ') return e.shiftKey ? -1 : 1
  if (e.shiftKey) return 0
  if (e.key === 'ArrowLeft' || e.key === 'PageUp') return -1
  if (e.key === 'ArrowRight' || e.key === 'PageDown') return 1
  return 0
}

export function usePageTurn(
  viewport: RefObject<HTMLDivElement | null>,
  manual: string,
  num: number,
  go: (n: number) => void,
  blocked: boolean,
) {
  const previous = useRef({ manual, num })
  const swipe = useRef<{ prev: boolean; next: boolean } | null>(null)

  // 在手势开始前区分横向平移和翻页，避免右滑同时触发浏览器后退。
  useLayoutEffect(() => {
    const area = viewport.current!
    const update = () => {
      const zoomed = (window.visualViewport?.scale ?? 1) > 1
      area.toggleAttribute('data-swipe', !zoomed && area.scrollWidth <= area.clientWidth)
    }
    const observer = new ResizeObserver(update)
    observer.observe(area)
    observer.observe(area.querySelector('article')!)
    window.visualViewport?.addEventListener('resize', update)
    update()
    return () => {
      observer.disconnect()
      window.visualViewport?.removeEventListener('resize', update)
    }
  }, [viewport])

  useLayoutEffect(() => {
    const from = previous.current
    previous.current = { manual, num }
    swipe.current = null
    const step = num - from.num
    if (from.manual !== manual || Math.abs(step) !== 1) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const animation = viewport.current?.querySelector('article')?.animate(
      [
        { transform: `translateX(${step * 8}px)`, opacity: 0.8 },
        { transform: 'none', opacity: 1 },
      ],
      { duration: 150, easing: 'ease-out' },
    )
    return () => animation?.cancel()
  }, [viewport, manual, num])

  const onTouchStartCapture: TouchEventHandler<HTMLDivElement> = (e) => {
    swipe.current = null
    if (e.touches.length !== 1 || !e.currentTarget.hasAttribute('data-swipe')) return

    // 只看起手时的位置，避免同一次滑动既滚到表格边缘又翻页。
    const table = e.target instanceof Element && e.target.closest('.tablewrap')
    swipe.current = {
      prev: !table || table.scrollLeft <= 1,
      next: !table || table.scrollWidth - table.clientWidth - table.scrollLeft <= 1,
    }
  }

  useDrag<TouchEvent>(
    ({ last, event, movement: [dx, dy] }) => {
      if (!last || event.type !== 'touchend' || !swipe.current || event.touches.length) return
      if (Math.abs(dx) < 60 || Math.abs(dx) < Math.abs(dy) * 1.5) return
      if (!(dx < 0 ? swipe.current.next : swipe.current.prev)) return
      if (document.querySelector('[role="dialog"]') || window.getSelection()?.type === 'Range')
        return
      go(num + (dx < 0 ? 1 : -1))
    },
    {
      target: viewport,
      enabled: !blocked && typeof window !== 'undefined' && 'ontouchstart' in window,
      pointer: { touch: true, keys: false },
    },
  )

  return onTouchStartCapture
}
