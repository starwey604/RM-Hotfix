import { defineConfig } from 'vite'

// 只提供构建好的文件，确保深链接不依赖 Start 的 SSR 服务器。
export default defineConfig({ appType: 'mpa', build: { outDir: 'dist/client' } })
