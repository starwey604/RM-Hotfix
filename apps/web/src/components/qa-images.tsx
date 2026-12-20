import { useState, useRef, useEffect } from 'react'
import { Dialog } from '@base-ui/react/dialog'
import { Maximize2, X } from 'lucide-react'
import { diagrams, sourceQA } from '@/lib/library'

export function QAImages({ refs, number }: { refs?: string[]; number?: number }) {
  const items = Object.entries(diagrams).filter(
    ([, d]) => number === d.number || d.units.some((id) => refs?.includes(d.number + '.' + id)),
  )
  return items.length ? (
    <div className="qa-images">
      {items.map(([key, d]) => (
        <Diagram
          key={key}
          src={'/qa-image/' + key}
          caption={d.caption}
          label={
            '#' +
            d.number +
            ' · ' +
            (d.side === 'answer' ? '官方答复附图' : '提问者附图') +
            ' ' +
            d.position
          }
        />
      ))}
    </div>
  ) : null
}

function Diagram({ src, label, caption }: { src: string; label: string; caption: string }) {
  const [failed, setFailed] = useState(false)
  const thumbnail = useRef<HTMLImageElement>(null)
  useEffect(() => {
    const img = thumbnail.current
    if (img?.complete && !img.naturalWidth) setFailed(true)
  }, [])
  if (failed)
    return (
      <a className="qa-image-fallback" href={sourceQA} target="_blank" rel="noreferrer">
        {label} 加载失败，查看公示 ↗
      </a>
    )
  return (
    <Dialog.Root>
      <Dialog.Trigger className="qa-thumbnail" aria-label={'放大 ' + label + ' ' + caption}>
        <img
          ref={thumbnail}
          loading="lazy"
          src={src}
          alt={caption}
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
        />
        <span>
          {label} <Maximize2 size={13} />
        </span>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Backdrop className="zoom-shade" />
        <Dialog.Popup className="zoom-image qa-lightbox">
          <div className="zoom-title">
            <Dialog.Title>{label}</Dialog.Title>
            <Dialog.Close className="icon" aria-label="关闭大图">
              <X />
            </Dialog.Close>
          </div>
          <Dialog.Description>
            {caption}　
            <a href={src} target="_blank" rel="noreferrer">
              查看轻流原图 ↗
            </a>
          </Dialog.Description>
          <img
            src={src}
            alt={caption}
            referrerPolicy="no-referrer"
            onError={() => setFailed(true)}
          />
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
