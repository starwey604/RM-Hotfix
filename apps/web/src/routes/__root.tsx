import { AskProvider } from '@/ask/entry'
import { AnnouncementProvider } from '@/components/announcement'
import { HeadContent, Scripts, createRootRoute, Outlet } from '@tanstack/react-router'
import icon from '@/logo.svg?inline'
import css from '@/style.css?url'

export const Route = createRootRoute({
  head: () => ({
    meta: [
      { charSet: 'utf-8' },
      { name: 'viewport', content: 'width=device-width, initial-scale=1' },
    ],
    links: [
      { rel: 'icon', href: icon },
      {
        rel: 'alternate',
        type: 'application/rss+xml',
        title: 'RM Hotfix · 全部更新',
        href: '/rss.xml',
      },
      { rel: 'stylesheet', href: css },
    ],
  }),
  shellComponent: Document,
  component: () => (
    <AnnouncementProvider>
      <AskProvider>
        <Outlet />
      </AskProvider>
    </AnnouncementProvider>
  ),
  notFoundComponent: () => (
    <main className="m-auto p-12">
      未找到对应的手册或条款
      <a className="text-blue-700 underline" href="/">
        返回阅读器
      </a>
    </main>
  ),
})

function Document({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <head>
        <HeadContent />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  )
}
