import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { Check, Copy, Download, Share, Smartphone } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { installPlatform, registerWorker } from '@/lib/pwa'
import logo from '@/logo.svg'

interface InstallPrompt extends Event {
  prompt(): Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

const InstallContext = createContext<(() => void) | null>(null)

export function PwaProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const [standalone, setStandalone] = useState(false)
  const [installed, setInstalled] = useState(false)
  const [prompt, setPrompt] = useState<InstallPrompt>()
  const [status, setStatus] = useState('')

  useEffect(() => {
    const mode = window.matchMedia('(display-mode: standalone)')
    const syncMode = () => {
      setStandalone(mode.matches || ('standalone' in navigator && navigator.standalone === true))
    }
    const capture = (event: Event) => {
      event.preventDefault()
      setPrompt(event as InstallPrompt)
    }
    const complete = () => {
      setPrompt(undefined)
      setInstalled(true)
    }
    syncMode()
    mode.addEventListener('change', syncMode)
    window.addEventListener('beforeinstallprompt', capture)
    window.addEventListener('appinstalled', complete)
    registerWorker().catch(() => {})
    return () => {
      mode.removeEventListener('change', syncMode)
      window.removeEventListener('beforeinstallprompt', capture)
      window.removeEventListener('appinstalled', complete)
    }
  }, [])

  async function install() {
    if (!prompt) return
    setPrompt(undefined)
    setStatus('等待确认…')
    try {
      await prompt.prompt()
      const { outcome } = await prompt.userChoice
      setStatus(outcome === 'accepted' ? '已确认安装，可从桌面打开 RM Hotfix' : '已取消安装')
    } catch {
      setStatus('无法打开安装窗口，可通过浏览器菜单安装')
    }
  }

  const show = () => {
    setStatus('')
    setOpen(true)
  }
  return (
    <InstallContext.Provider value={standalone || installed ? null : show}>
      {children}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent aria-label="安装到本地" className="max-w-md">
          <DialogHeader>
            <div className="flex items-center gap-2">
              <img src={logo} alt="" className="w-6" />
              <DialogTitle>安装到本地</DialogTitle>
              <Badge variant="muted">RM Hotfix</Badge>
            </div>
            <DialogDescription className="text-[13px]">
              从桌面一键打开，全屏阅读。弱网或离线时也能查看已缓存的内容和本地书签。
            </DialogDescription>
          </DialogHeader>
          <div className="overflow-y-auto px-5 py-4 text-sm leading-relaxed">
            {installed || status ? (
              <p role="status">{installed ? '安装完成，可从桌面打开 RM Hotfix' : status}</p>
            ) : prompt ? (
              <Button size="lg" className="w-full" onClick={install}>
                <Download />
                立即安装
              </Button>
            ) : open ? (
              <InstallGuide />
            ) : null}
          </div>
        </DialogContent>
      </Dialog>
    </InstallContext.Provider>
  )
}

function InstallGuide() {
  const platform = installPlatform(navigator.userAgent, navigator.maxTouchPoints)
  const [copy, setCopy] = useState<'ready' | 'done' | 'failed'>('ready')
  async function copyLink() {
    try {
      await navigator.clipboard.writeText(location.href)
      setCopy('done')
    } catch {
      setCopy('failed')
    }
  }

  if (platform === 'embedded') {
    return (
      <div className="space-y-3">
        <p>内置浏览器不支持直接安装。点右上角「…」，选择在 Safari 或系统浏览器中打开。</p>
        <Button size="lg" className="w-full" onClick={copyLink}>
          {copy === 'done' ? (
            <>
              <Check />
              已复制
            </>
          ) : (
            <>
              <Copy />
              复制当前链接
            </>
          )}
        </Button>
        {copy === 'failed' && (
          <p role="status" className="text-muted-foreground">
            长按链接手动复制：<span className="break-all select-all">{location.href}</span>
          </p>
        )}
      </div>
    )
  }
  if (platform === 'android') {
    return <p>打开浏览器右上角「⋮」菜单，选择「安装应用」或「添加到主屏幕」，然后确认安装。</p>
  }
  if (platform === 'desktop') {
    return (
      <p>在 Chrome 或 Edge 地址栏右侧点击安装图标，或在浏览器菜单中选择「安装此网站为应用」。</p>
    )
  }
  return (
    <div className="space-y-3">
      {platform === 'ios' && <p>推荐用 Safari 打开，也可以尝试当前浏览器的分享菜单。</p>}
      <ol className="space-y-3">
        {[
          <>
            点击底部工具栏的
            <Share className="mx-1 inline size-4 text-primary" />
            「分享」
          </>,
          '向下滚动，选择「添加到主屏幕」',
          '点击右上角「添加」',
        ].map((step, index) => (
          <li key={index} className="flex items-center gap-2.5">
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-muted text-xs font-semibold text-primary">
              {index + 1}
            </span>
            <span>{step}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}

export function InstallAppButton({ onOpen }: { onOpen: () => void }) {
  const show = useContext(InstallContext)
  if (!show) return null
  return (
    <Button
      variant="ghost"
      size="icon"
      className="icon"
      title="安装到本地"
      aria-label="安装到本地"
      aria-haspopup="dialog"
      onClick={() => {
        onOpen()
        show()
      }}
    >
      <Smartphone className="size-[18px]" />
    </Button>
  )
}
