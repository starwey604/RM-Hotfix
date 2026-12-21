import { imagePreview } from './image-preview.mjs'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import { tanstackStart } from '@tanstack/react-start/plugin/vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { codes, manuals } from './src/lib/catalog.ts'

const assets = resolve(import.meta.dirname, '../../data/assets')
const read = (path: string) => JSON.parse(readFileSync(resolve(assets, path), 'utf8'))
const index = read('data/index.json')
const pages = [
  { path: '/' },
  { path: '/updates' },
  { path: '/stats' },
  { path: '/conflicts' },
  { path: '/versions' },
]
for (const code of codes) {
  const book = read(index.books[code].path)
  if (book.id !== index.books[code].id || book.code !== code)
    throw Error('手册与发布索引不一致 ' + code)
  const base = '/' + index.season + '/' + manuals[code].slug
  for (const page of book.pages)
    pages.push({
      path: base + (page.post_id ? '/posts/' + page.post_id : '/pages/' + (page.printed_page ?? 0)),
    })
  for (const id of Object.keys(book.rules)) pages.push({ path: base + '/rules/' + id })
}

export default defineConfig({
  publicDir: assets,
  // 答疑更新时可复用按内容散列的手册文件。
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: codes.map((code) => ({
            name: 'manual-' + code,
            test: (id: string) => id.includes('/reader/' + code + '.json?raw'),
          })),
        },
      },
    },
  },
  resolve: { alias: { '@': resolve(import.meta.dirname, 'src') } },
  server: { fs: { allow: [import.meta.dirname, assets, resolve(assets, '../books/reader')] } },
  plugins: [
    imagePreview(resolve(assets, 'data/index.json')),
    tailwindcss(),
    tanstackStart({
      pages,
      prerender: {
        enabled: true,
        autoStaticPathsDiscovery: false,
        crawlLinks: false,
        autoSubfolderIndex: false,
        concurrency: 6,
        failOnError: true,
      },
    }),
    react(),
  ],
})
