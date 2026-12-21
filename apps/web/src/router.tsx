import { createRouter } from '@tanstack/react-router'
import { routeTree } from './routeTree.gen'
import { loadBook, manualCode, season } from './lib/library'
export function getRouter() {
  return createRouter({
    routeTree,
    trailingSlash: 'never',
    defaultPreload: 'intent',
    // 预渲染的首屏会复用 loader 的页码，水合前只补齐当前手册。
    hydrate: async () => {
      const [, year, slug] = window.location.pathname.split('/')
      const code = !year || year === season ? manualCode(slug) : undefined
      if (code) await loadBook(code)
    },
  })
}
declare module '@tanstack/react-router' {
  interface Register {
    router: ReturnType<typeof getRouter>
  }
}
