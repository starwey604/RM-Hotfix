import { imagePreview } from './image-preview.mjs'
import { mcpPreview } from './mcp-preview.mjs'
import { defineConfig } from 'vite'

// 只提供构建好的文件，确保深链接不依赖 Start 的 SSR 服务器。
export default defineConfig({
  appType: 'mpa',
  plugins: [imagePreview('dist/client/data/index.json'), mcpPreview('dist/client')],
  build: { outDir: 'dist/client' },
})
