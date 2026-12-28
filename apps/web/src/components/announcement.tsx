import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { GitPullRequest, Info, Star } from 'lucide-react'
import {
  announcement,
  clearAnnouncementDismissal,
  isAnnouncementDismissedForWeek,
  markAnnouncementSeenInSession,
  saveAnnouncementDismissal,
  shouldAutoOpenAnnouncement,
} from '@/lib/announcement'
import { contributionGuide, repository } from '@/lib/repository'
import { Badge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Separator } from '@/components/ui/separator'

const AnnouncementContext = createContext<() => void>(() => {})

export function AnnouncementProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const [suppressWeek, setSuppressWeek] = useState(false)
  const [hadDismissal, setHadDismissal] = useState(false)

  useEffect(() => {
    if (shouldAutoOpenAnnouncement()) {
      setHadDismissal(false)
      setSuppressWeek(false)
      setOpen(true)
    }
  }, [])

  const openAnnouncement = useCallback(() => {
    const dismissed = isAnnouncementDismissedForWeek()
    setHadDismissal(dismissed)
    setSuppressWeek(dismissed)
    setOpen(true)
  }, [])

  const handleOpenChange = useCallback(
    (next: boolean) => {
      if (!next) {
        markAnnouncementSeenInSession()
        if (suppressWeek && !hadDismissal) saveAnnouncementDismissal()
        else if (!suppressWeek && hadDismissal) clearAnnouncementDismissal()
      }
      setOpen(next)
    },
    [suppressWeek, hadDismissal],
  )

  return (
    <AnnouncementContext.Provider value={openAnnouncement}>
      {children}
      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent aria-label="站点公告">
          <DialogHeader>
            <div className="flex items-center gap-2">
              <DialogTitle>站点公告</DialogTitle>
              <Badge variant="muted">{announcement.date}</Badge>
            </div>
            <DialogDescription>RM Hotfix 更新信息与使用说明</DialogDescription>
          </DialogHeader>

          <div className="space-y-4 overflow-y-auto px-5 py-4 text-[13.5px] leading-relaxed">
            <section className="space-y-2.5">
              <div className="text-xs font-semibold tracking-wide text-muted-foreground">
                近期更新
              </div>
              <ul className="space-y-2">
                {announcement.updates.map((item) => (
                  <li
                    key={item.title}
                    className="rounded-lg border border-border bg-secondary/45 px-3.5 py-2.5"
                  >
                    <div className="font-semibold text-foreground">{item.title}</div>
                    <p className="mt-0.5 text-[13px] text-muted-foreground">{item.detail}</p>
                  </li>
                ))}
              </ul>
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-muted-foreground">
                <span>
                  查看全部功能更新 →
                  <Link
                    to="/updates"
                    search={{ view: 'site' }}
                    onClick={() => handleOpenChange(false)}
                    className="ml-1 font-medium text-primary underline-offset-4 hover:underline"
                  >
                    功能更新记录
                  </Link>
                </span>
                <span>
                  查看规则与答疑变动 →
                  <Link
                    to="/updates"
                    search={{}}
                    onClick={() => handleOpenChange(false)}
                    className="ml-1 font-medium text-primary underline-offset-4 hover:underline"
                  >
                    更新动态
                  </Link>
                </span>
              </div>
            </section>

            <Separator />

            <section className="space-y-3">
              <div className="flex items-start gap-2.5">
                <span className="mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-md bg-muted text-primary">
                  <Star className="size-4" />
                </span>
                <div className="min-w-0 space-y-1">
                  <div className="font-semibold text-foreground">支持项目</div>
                  <p className="text-[13px] text-muted-foreground">
                    如果这个工具帮到了你或你的战队，欢迎前往 GitHub 点个 Star 支持项目开发。
                  </p>
                </div>
              </div>

              <div className="flex items-start gap-2.5">
                <span className="mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-md bg-secondary text-foreground">
                  <GitPullRequest className="size-4" />
                </span>
                <div className="min-w-0 space-y-1">
                  <div className="font-semibold text-foreground">指出疏漏</div>
                  <p className="text-[13px] text-muted-foreground">
                    站点由个人维护、属非官方整理，手册解析与答疑收录可能存在疏漏或滞后，规则与判罚以
                    RoboMaster 组委会官方原文为准。如发现错漏，或愿意协助核实
                    <Link
                      to="/conflicts"
                      search={{ scope: undefined }}
                      onClick={() => handleOpenChange(false)}
                      className="mx-1 font-medium text-primary underline-offset-4 hover:underline"
                    >
                      待核实答疑
                    </Link>
                    ，欢迎提 Issue 或按
                    <a
                      href={contributionGuide}
                      target="_blank"
                      rel="noopener"
                      className="mx-1 font-medium text-primary underline-offset-4 hover:underline"
                    >
                      贡献指南
                    </a>
                    提交 PR。
                  </p>
                </div>
              </div>
            </section>
          </div>

          <DialogFooter>
            <label
              htmlFor="announcement-suppress-week"
              className="inline-flex cursor-pointer items-center gap-2 text-[13px] text-muted-foreground select-none hover:text-foreground"
            >
              <Checkbox
                id="announcement-suppress-week"
                checked={suppressWeek}
                onCheckedChange={(checked) => setSuppressWeek(checked === true)}
              />
              <span>一周内不再弹出</span>
            </label>
            <div className="flex items-center justify-end gap-2">
              <a
                href={repository}
                target="_blank"
                rel="noopener"
                className={buttonVariants({ variant: 'outline', size: 'sm' })}
              >
                <Star className="size-3.5" />
                GitHub Star
              </a>
              <Button size="sm" onClick={() => handleOpenChange(false)}>
                我知道了
              </Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </AnnouncementContext.Provider>
  )
}

export function AnnouncementButton({ onOpen }: { onOpen?: () => void }) {
  const openAnnouncement = useContext(AnnouncementContext)
  return (
    <Button
      variant="ghost"
      size="icon"
      className="icon"
      title="站点公告"
      aria-label="站点公告"
      aria-haspopup="dialog"
      onClick={() => {
        onOpen?.()
        openAnnouncement()
      }}
    >
      <Info className="size-[18px]" />
    </Button>
  )
}
