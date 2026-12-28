import { createHash } from 'node:crypto'
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { build } from 'vite'
import { codes, manuals } from './src/lib/catalog.ts'
import { normalize } from './src/ask/corpus.ts'

const output = 'dist/client/'
const readerDir = resolve(import.meta.dirname, '../../data/books/reader')
const readJson = (path) => JSON.parse(readFileSync(path, 'utf8'))

const feed = readJson(resolve(readerDir, 'index.json'))
const season = String(feed.season)
const siteUrl = (process.env.RM_HOTFIX_SITE_URL || 'https://rmhotfix.tech').replace(/\/$/, '')

function sectionPath(book, id) {
  const result = []
  let cur = id
  while (cur) {
    const section = book.sections.find((s) => s.id === cur)
    if (!section) break
    result.unshift(section.title)
    cur = section.parent
  }
  return result.join(' / ')
}

function docPath(code, book, page, blockId, qaNumber) {
  const isRule = Object.hasOwn(book.rules, blockId)
  const kind = isRule ? 'rules' : page.post_id ? 'posts' : 'pages'
  const id = isRule ? blockId : (page.post_id ?? String(page.printed_page ?? 0))
  const params = new URLSearchParams()
  if (!isRule && blockId) params.set('block', blockId)
  if (qaNumber) params.set('qa', String(qaNumber))
  const qs = params.toString()
  return '/' + season + '/' + manuals[code].slug + '/' + kind + '/' + id + (qs ? '?' + qs : '')
}

function buildMcpCorpus() {
  const docs = new Map()
  const hitsByKey = new Map()
  const annotations = []
  const questions = { ...feed.questions }
  const manualList = []

  for (const code of codes) {
    const book = readJson(resolve(readerDir, code + '.json'))
    const notes = readJson(resolve(readerDir, 'notes-' + code + '.json'))
    Object.assign(questions, notes.questions)
    const meta = feed.books[code]
    const startKind = meta.start.post ? 'posts' : 'pages'
    const startId = meta.start.post ?? String(meta.start.page ?? 0)
    manualList.push({
      code,
      title: manuals[code].title,
      slug: manuals[code].slug,
      version: meta.version,
      kind: meta.source.kind === 'bbs' ? 'bbs' : 'pdf',
      date: meta.source.date,
      length: meta.length,
      path: '/' + season + '/' + manuals[code].slug + '/' + startKind + '/' + startId,
    })

    for (const page of book.pages) {
      for (const b of page.blocks) {
        hitsByKey.set(code + ':' + b.id, { book, page, block: b })
        if (['cover', 'back', 'contents', 'figure'].includes(b.type)) continue
        const rule = book.rules[b.id]
        const text = rule ? [rule.body, rule.penalty].filter(Boolean).join('\n') : b.text
        if (!text.trim()) continue
        const id = code + ':' + b.id
        const section = sectionPath(book, b.section)
        const label = b.label || b.rule || section.split(' / ').at(-1)
        const event = ['RMU', 'RMUP'].includes(code) ? undefined : code.slice(0, 4)
        docs.set(id, {
          id,
          title: [manuals[code].title, label, page.post_id ? '' : '第' + page.printed_page + '页']
            .filter(Boolean)
            .join(' · '),
          text,
          section,
          bookCode: code,
          blockId: b.id,
          sectionId: b.section,
          exactLabel: normalize(b.label ?? b.id),
          path: docPath(code, book, page, b.id),
          event,
          links: b.rule && b.rule !== b.id ? [code + ':' + b.rule] : [],
        })
      }
    }

    for (const note of notes.annotations) {
      annotations.push({ ...note, qa: notes.questions[note.qa] })
    }
  }

  annotations.sort((a, b) => b.qa.number - a.qa.number || a.order - b.order)

  for (const { qa, unit, event, book: code, block, related } of annotations) {
    const primary = docs.get(code + ':' + block)
    const hit = hitsByKey.get(code + ':' + block)
    if (!hit) continue
    const key = qa.number + '.' + unit.id
    const id = 'QA:' + key
    const links = [code + ':' + block, ...related.map((h) => h.book + ':' + h.block)]
    docs.set(id, {
      id,
      title: event + ' 答疑 #' + qa.number + ' · ' + (unit.focus || qa.question),
      text: [
        (qa.source_sha256 ? '提问摘录：' : '提问原文：') + qa.question,
        '本问点官方回复：' + unit.answer,
        unit.kind === 'under_review' ? '仍在评估，不能视为生效变更。' : '',
      ]
        .filter(Boolean)
        .join('\n'),
      section: primary?.section ?? '',
      bookCode: hit.book.code,
      blockId: hit.block.id,
      sectionId: hit.block.section,
      exactLabel: '#' + qa.number,
      path: docPath(hit.book.code, hit.book, hit.page, hit.block.id, qa.number),
      event,
      number: qa.number,
      pending: unit.kind === 'under_review' || undefined,
      links,
    })
    for (const link of links) docs.get(link)?.links.push(id)
  }

  const compactQuestions = {}
  for (const [num, qa] of Object.entries(questions)) {
    compactQuestions[num] = {
      number: qa.number,
      question: qa.question,
      answer: qa.answer,
      created_at: qa.created_at,
      ...(qa.source_sha256 ? { source_sha256: qa.source_sha256 } : {}),
    }
  }

  return {
    season,
    qaUrl: feed.qa_url,
    coverage: {
      day: feed.coverage.day,
      total: feed.coverage.total,
      last: feed.coverage.last,
      published: feed.coverage.published,
      pending: feed.coverage.pending.length,
      doubtful: feed.coverage.doubtful.length,
      awaiting: feed.coverage.awaiting.length,
      skipped: feed.coverage.skipped.length,
      partial: feed.coverage.partial.length,
      unreviewed: feed.coverage.unreviewed.length,
    },
    manuals: manualList,
    conflicts: feed.conflicts,
    questions: compactQuestions,
    docs: [...docs.values()],
  }
}

function buildLlmsTxt(corpus) {
  const lines = [
    '# RM Hotfix',
    '',
    `> RoboMaster ${corpus.season} 赛季规则手册、技术评审文章与官方答疑的非官方整理检索站（以组委会原文为准）。`,
    '',
    '## MCP 接入（推荐）',
    '',
    `- Streamable HTTP Endpoint: ${siteUrl}/mcp`,
    '- 公开只读、无需 API Key，支持工具：`get_overview`、`search_rules`、`search_qa`、`get_rule`、`get_qa`、`get_section`、`get_conflicts`。',
    `- Claude Code: \`claude mcp add --transport http rm-hotfix ${siteUrl}/mcp\``,
    `- Codex: \`codex mcp add rm-hotfix --url ${siteUrl}/mcp\``,
    '',
    `## ${corpus.season} 赛季资料（更新至 ${corpus.coverage.day}，已收录 ${corpus.coverage.published} / ${corpus.coverage.total} 条官方答疑）`,
    '',
    ...corpus.manuals.map(
      (m) =>
        `- [${m.title} (${m.version})](${siteUrl}${m.path}): ${m.kind === 'bbs' ? '技术评审文章' : '规则/规范手册'}（${m.date}）`,
    ),
    '',
    '## 专题页面',
    '',
    `- [更新动态与 RSS](${siteUrl}/updates): 规则修订、换版与每日答疑动态`,
    `- [冲突与异常答疑](${siteUrl}/conflicts): 已登记的冲突答复、疑惑答复与待核实清单`,
    `- [历史版本对比](${siteUrl}/versions): 手册换版逐条对照`,
    `- [统计分析](${siteUrl}/stats): 答疑分布与高频条款统计`,
    '',
  ]
  return lines.join('\n')
}

const corpus = buildMcpCorpus()
mkdirSync(output + 'data', { recursive: true })
writeFileSync(output + 'data/mcp-corpus.json', JSON.stringify(corpus))
writeFileSync(output + 'llms.txt', buildLlmsTxt(corpus))

const images = readJson(output + 'data/index.json').diagrams
await build({
  configFile: false,
  logLevel: 'warn',
  define: {
    __QA_DIAGRAMS__: JSON.stringify(images),
  },
  resolve: {
    conditions: ['workerd', 'worker', 'browser', 'import', 'default'],
  },
  build: {
    outDir: output,
    emptyOutDir: false,
    target: 'es2022',
    minify: true,
    lib: {
      entry: resolve(import.meta.dirname, 'src/worker/index.ts'),
      formats: ['es'],
      fileName: () => '_worker.js',
    },
    rolldownOptions: {
      output: {
        codeSplitting: false,
      },
    },
  },
})

writeFileSync(
  output + '_routes.json',
  JSON.stringify({ version: 1, include: ['/qa-image/*', '/mcp'], exclude: [] }),
)
// Workers 复用 Pages 入口，禁止将脚本和路由配置作为静态文件公开。
writeFileSync(output + '.assetsignore', '_worker.js\n_routes.json\n')
copyFileSync('_headers', output + '_headers')

const manifest = {
  id: '/',
  name: 'RM Hotfix · RoboMaster 规则阅读器',
  short_name: 'RM Hotfix',
  description: 'RoboMaster 规则手册与官方答疑速查阅读器',
  lang: 'zh-CN',
  start_url: '/',
  scope: '/',
  display: 'standalone',
  background_color: '#f1f4f8',
  theme_color: '#1662d1',
  icons: [
    { src: '/pwa-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
    { src: '/pwa-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
    { src: '/pwa-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
  ],
}
writeFileSync(output + 'manifest.webmanifest', JSON.stringify(manifest, null, 2))
const icons = [...manifest.icons.map(({ src }) => src.slice(1)), 'apple-touch-icon.png']
for (const file of icons) copyFileSync('src/pwa/' + file, output + file)

const worker = readFileSync('src/pwa/sw.js', 'utf8')
const version = createHash('sha1').update(worker)
for (const file of ['index.html', 'data/index.json', 'manifest.webmanifest', ...icons]) {
  version.update(readFileSync(output + file))
}
writeFileSync(output + 'sw.js', worker.replace('__VERSION__', version.digest('hex').slice(0, 12)))
