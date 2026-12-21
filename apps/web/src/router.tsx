import { createRouter } from '@tanstack/react-router'
import { routeTree } from './routeTree.gen'
import { bookForPath, loadBook } from './lib/library'
export function getRouter() {
  return createRouter({
    routeTree,
    trailingSlash: 'never',
    defaultPreload: 'intent',
    // 预渲染的首屏会复用 loader 的页码，水合前只补齐当前手册。
    hydrate: async () => {
      const code = bookForPath(window.location.pathname)
      if (code) await loadBook(code)
    },
  })
}
declare module '@tanstack/react-router' {
  interface Register {
    router: ReturnType<typeof getRouter>
  }
}
