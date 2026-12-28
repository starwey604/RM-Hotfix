import { checkPwa } from './check-pwa.mjs'
import { checkAnnouncement, suppressAnnouncement } from './check-announcement.mjs'
import { checkChangelog } from './check-changelog.mjs'
import { checkLoading } from './check-loading.mjs'
import { checkAsk } from './check-ask.mjs'
import { checkMcp } from './check-mcp.mjs'
import { checkPageTurn } from './check-page-turn.mjs'
import assert from 'node:assert/strict'
import { mkdirSync, readdirSync, readFileSync } from 'node:fs'
import { preview } from 'vite'
import { chromium } from 'playwright-core'
import { manuals } from './src/lib/catalog.ts'

const read = (path) => readFileSync('dist/client/' + path, 'utf8')
const index = JSON.parse(read('data/index.json'))
const rmulPosts = JSON.parse(read(index.books.RMULA.path)).pages.map((page) => page.post_id)
const assessmentNumber = rmulPosts.indexOf('1970940') + 1
assert(assessmentNumber > 0 && rmulPosts.length >= 2)
const updates = JSON.parse(read('data/updates.json'))
const stats = JSON.parse(read('data/stats.json'))
assert(read('conflicts.html').includes('发射机构还在工作台上时'))
assert(!read('2027/rmuc/rules/R45.html').includes('href="/conflicts#launcher-on-workbench"'))
assert(read('stats.html').includes('统计分析'))
for (const path of ['updates.html', 'stats.html']) assert(read(path).includes('收录说明'))
assert(!read('conflicts.html').includes('hangar-inspection'))
assert.equal(stats.views.all.pending_reviews, index.coverage.pending.length)
assert.deepEqual(
  stats.pending_reviews.map((x) => x.number).sort((a, b) => a - b),
  index.coverage.pending,
)
assert.equal(stats.views.all.doubts, stats.doubts.length)
assert.equal(stats.views.all.doubts - stats.views.all.mixed, index.coverage.doubtful.length)
assert.deepEqual(JSON.parse(read('_routes.json')).include, ['/qa-image/*', '/mcp'])
assert.deepEqual(read('.assetsignore').trim().split('\n'), ['_worker.js', '_routes.json'])
assert(read('llms.txt').includes('/mcp'))
assert(JSON.parse(read('data/mcp-corpus.json')).docs.length > 0)
// 长期缓存仅覆盖带版本的资源，避免把正文、答疑数据和订阅源一并缓存。
assert.deepEqual(
  read('_headers')
    .trim()
    .split(/\n+/)
    .map((line) => line.trim()),
  [
    '/assets/*',
    'Cache-Control: public, max-age=31536000, immutable',
    '/pages/*',
    'Cache-Control: public, max-age=2592000',
    '/sw.js',
    'Cache-Control: no-cache',
    '/manifest.webmanifest',
    'Cache-Control: no-cache',
  ],
)
for (const file of readdirSync('dist/client/assets')) assert.match(file, /-[\w-]{8}\.\w+$/)
for (const directory of readdirSync('dist/client/pages')) assert.match(directory, /^[a-f0-9]{32}$/)
assert(!read('_worker.js').includes('qingflow-expire-time='))
assert.equal(index.coverage.published, index.changes.length)
assert.equal(
  index.coverage.total,
  index.coverage.published +
    index.coverage.pending.length +
    index.coverage.skipped.length +
    index.coverage.doubtful.length +
    index.coverage.awaiting.length +
    index.coverage.unreviewed.length,
)
assert.equal(stats.views.all.totals.question, index.changes.length)
assert(read('updates.html').includes('更新动态'))
assert.equal(updates.feeds.length, Object.keys(manuals).length + 2)
for (const feed of updates.feeds) assert(read(feed.path.slice(1)).includes('<rss version="2.0">'))
assert(read('versions.html').includes('历史版本对比'))
const history = JSON.parse(read('versions/index.json')).pairs
for (const pair of history) {
  const archive = JSON.parse(read(pair.path))
  assert.equal(archive.id, pair.id)
  assert.equal(
    archive.cases.length,
    Object.values(pair.review).reduce((a, b) => a + b, 0),
  )
  for (const side of ['old', 'new']) {
    const edition = pair[side]
    for (let n = 1; n <= edition.length; n++)
      assert(readFileSync('dist/client/pages/' + edition.md5 + '/' + n + '.jpg').length > 500)
  }
}
const cover = '/' + JSON.parse(read(index.books.RMUC.path)).pages[0].image
assert(read('index.html').includes('src="' + cover + '"'))
const images = []
const pagePaths = []
let ruleCount = 0
for (const [code, file] of Object.entries(index.books)) {
  const book = JSON.parse(read(file.path))
  const base = index.season + '/' + manuals[code].slug
  for (const page of book.pages) {
    const path =
      base + (page.post_id ? '/posts/' + page.post_id : '/pages/' + (page.printed_page ?? 0))
    pagePaths.push('/' + path)
    const html = read(path + '.html')
    assert(html.includes('<article') && html.includes(book.code))
    if (!['cover', 'contents', 'back'].includes(page.blocks[0].type)) {
      for (const b of page.blocks) assert(html.includes('id="block-' + b.id + '"'), b.id)
    } else assert(html.includes(page.image))
    if (page.image) images.push('/' + page.image)
    else assert(page.url && html.includes(page.url))
  }
  for (const [id, rule] of Object.entries(book.rules)) {
    const html = read(base + '/rules/' + id + '.html')
    assert(html.includes('<title>' + id + ' '))
    const article = html.split('<article')[1].split('</article>')[0]
    for (const block of rule.blocks)
      assert(article.includes('id="block-' + block + '"'), code + ' ' + id + ' ' + block)
    ruleCount++
  }
}
console.log('静态正文已验证', images.length, '页，', ruleCount, '条')
const server = await preview({
  configFile: 'preview.config.ts',
  preview: { host: '127.0.0.1', port: 0 },
})
const url = server.resolvedUrls.local[0].replace(/\/$/, '')
const shots = '.cache/shots/'
mkdirSync(shots, { recursive: true })
let browser
try {
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM || '/usr/bin/chromium' })
  const errors = []
  const p = await browser.newPage({ viewport: { width: 1440, height: 930 } })
  await suppressAnnouncement(p)
  p.setDefaultTimeout(6000)
  await p.route('**/qa-image/*', (route) =>
    route.fulfill({
      contentType: 'image/svg+xml',
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50"/>',
    }),
  )
  p.on('pageerror', (e) => errors.push(e.message))
  p.on('response', (r) => {
    if (r.status() >= 400) errors.push([r.status(), r.url()])
  })
  p.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text().slice(0, 200))
  })
  const shot = async (name) => {
    await p.waitForLoadState('load')
    await p.screenshot({ path: shots + name + '.png' })
  }
  const open = async (path) => {
    assert.equal((await p.goto(url + path)).status(), 200)
    await p.waitForLoadState('networkidle')
  }
  const jump = async (n) => {
    const field = p.getByRole('spinbutton')
    await field.fill(String(n))
    await field.press('Enter')
    await p.waitForURL('**/pages/' + n)
  }
  await open('/')
  assert.equal(new URL(p.url()).pathname, '/')
  assert.equal(await p.getByRole('spinbutton').inputValue(), '0')
  assert.equal(await p.locator('article .original img').getAttribute('src'), cover)
  assert(await p.getByTitle('上一页').isDisabled())
  await shot('home')
  assert.equal(
    await p.locator('link[rel="alternate"][type="application/rss+xml"]').getAttribute('href'),
    '/rss.xml',
  )
  await p.getByRole('link', { name: '更新动态' }).click()
  await p.waitForURL('**/updates')
  await p.locator('.news-metrics').waitFor()
  assert.equal(await p.locator('.news-entry').count(), updates.items.length)
  assert.equal(await p.locator('.news-metrics dd').first().innerText(), index.changes.length + '条')
  await shot('updates')
  await checkChangelog(p, open, shot, updates.items.length)
  await p.getByRole('link', { name: '统计分析' }).click()
  await p.waitForURL('**/stats')
  await p.locator('.stat-bars').waitFor()
  await shot('stats')
  const coverage = p.locator('.qa-coverage')
  const checkCoverage = async () => {
    assert.equal(await coverage.locator('summary').count(), 0)
    assert.equal(
      (await coverage.textContent()).replace(/\s/g, ''),
      '官方公示' + index.coverage.total + '条，本站收录' + index.coverage.published + '条收录说明',
    )
    const guide = await coverage.getByRole('link', { name: '收录说明' }).getAttribute('href')
    assert.equal(
      decodeURI(guide),
      'https://github.com/starwey604/RM-Hotfix/blob/main/README.md#收录说明',
    )
  }
  await checkCoverage()
  await p.locator('.anomaly-metric').click()
  await p.waitForURL('**/conflicts')
  const reviews = p.locator('.review-list article')
  const selectGroup = async (name) => p.locator('.answer-nav').getByRole('link', { name }).click()
  assert.equal(await reviews.count(), index.coverage.pending.length)
  await p.locator('.review-invite').waitFor()
  assert.match(await p.locator('.review-invite a').getAttribute('href'), /CONTRIBUTING.md$/)
  if (stats.pending_reviews.length) {
    const item = stats.pending_reviews[0]
    const row = p.locator('#qa-' + item.number)
    await row.locator('summary').click()
    assert.equal(await row.locator('blockquote').textContent(), item.answer)
    const url = new URL(await row.locator('.review-actions > a').getAttribute('href'))
    assert.equal(url.host, 'github.com')
    assert.equal(
      url.searchParams.get('filename'),
      'contributions/' + index.season + '/qa-' + item.number + '.md',
    )
    await row.locator('summary').click()
  }
  await shot('pending')
  await p.setViewportSize({ width: 390, height: 844 })
  await p.locator('#tab-pending b').waitFor()
  await shot('pending-mobile')
  assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await p.setViewportSize({ width: 1440, height: 930 })
  await selectGroup(/冲突答复/)
  await p.waitForURL('**/conflicts#conflicts')
  await p.locator('.review-invite').waitFor({ state: 'hidden' })
  const issue = p.locator('#launcher-on-workbench')
  await issue.waitFor()
  assert.equal(await issue.locator('.comparison-answer').count(), 2)
  assert.match(await issue.innerText(), /5、不允许/)
  assert.match(await issue.innerText(), /不需要考虑装甲模块遮挡/)
  assert.match(await p.locator('#outer-edge .resolved-answer').innerText(), /矛盾，以/)
  await shot('conflicts')
  await issue.locator('summary').first().click()
  assert(await issue.locator('details p').first().isVisible())
  await issue.locator('summary').first().click()
  await p.setViewportSize({ width: 390, height: 844 })
  await shot('conflicts-mobile')
  assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await p.setViewportSize({ width: 1440, height: 930 })
  await selectGroup(/疑惑答复/)
  await p.waitForURL('**/conflicts#doubts')
  await issue.waitFor({ state: 'hidden' })
  assert.equal(await p.locator('.doubt-list article').count(), stats.views.all.doubts)
  assert.equal(await p.locator('#qa-634 blockquote').count(), 0)
  assert.match(await p.locator('#qa-634').innerText(), /正文为空/)
  await p.locator('#qa-209 summary').click()
  assert.match(await p.locator('#qa-209').innerText(), /不满足制作规范/)
  await shot('doubts')
  await p.route('**/qa-image/242-question-1', (route) =>
    route.fulfill({ contentType: 'image/png', body: 'invalid' }),
  )
  await open('/conflicts?scope=RMUC#qa-242')
  await p.locator('#qa-242 .qa-image-fallback').waitFor()
  await open('/2027/specs/rules/S145?qa=102')
  await p.locator('.reading-note .qa-thumbnail').filter({ hasText: '#102' }).first().click()
  await p.locator('.qa-lightbox').waitFor()
  assert.equal(await p.locator('.qa-lightbox a').getAttribute('href'), '/qa-image/102-answer-1')
  await p.keyboard.press('Escape')
  await p.locator('.qa-lightbox').waitFor({ state: 'hidden' })
  await open('/conflicts?scope=RMUL#doubts')
  assert.equal(await reviews.count(), stats.views.RMUL.pending_reviews)
  await p.locator('#tab-doubts[aria-current]').waitFor()
  assert.equal(await p.locator('.doubt-list article').count(), stats.views.RMUL.doubts)
  assert.equal(
    await p.locator('.comparison').count(),
    stats.views.RMUL.conflicts.total + stats.views.RMUL.conflicts.possible,
  )
  await p.getByRole('combobox', { name: '筛选赛项与手册' }).selectOption('RMUP')
  await p.waitForURL('**/conflicts?scope=RMUP#doubts')
  await p.locator('#tab-doubts[aria-current]').waitFor()
  await selectGroup(/本站待核实/)
  if (!stats.views.RMUP.pending_reviews) await p.locator('.review-empty').waitFor()
  const excerpt = stats.pending_reviews.find((d) => d.excerpt)
  if (excerpt) {
    const selector = '#qa-' + excerpt.number
    await open('/conflicts' + selector)
    await p.locator('#tab-pending[aria-current]').waitFor()
    await p.locator(selector + ' summary').click()
    assert.match(await p.locator(selector + ' .review-source').innerText(), /原问节选/)
    assert(!read('conflicts.html').includes('feishu.cn'))
  }
  await open('/2027/specs/rules/S130')
  await p.locator('[data-block="S130"] .conflict-link[href$="#launcher-on-workbench"]').click()
  await p.waitForURL('**/conflicts#launcher-on-workbench')
  await issue.locator('.comparison-answer > a').first().click()
  await p.waitForURL('**/rules/S130?qa=366')
  await open('/stats')
  const top = p.locator('.stat-pair .stat-rank').first().locator('details').first()
  const leader = stats.views.all.rankings.question[0]
  assert.equal(await top.locator('em').innerText(), String(leader.ids.length))
  await top.locator('summary').click()
  assert.equal(await top.locator('.stat-records > a').count(), leader.ids.length)
  assert.equal(await top.locator('a').last().getAttribute('href'), leader.href)
  await p.locator('.stat-bars button').last().click()
  await p.locator('.stat-picked').waitFor()
  await p.getByRole('button', { name: '日历', exact: true }).click()
  await p.locator('.stat-calendar button').first().click()
  await p.locator('.stat-picked').waitFor()
  await p.getByRole('button', { name: '章节与图表' }).click()
  await p
    .locator('.stat-pair summary')
    .filter({ hasText: stats.views.all.rankings.question_other[0].name })
    .first()
    .waitFor()
  const statsScope = p.getByRole('combobox', { name: '筛选赛项与手册' })
  await statsScope.selectOption('RMU')
  assert.equal(
    await p.locator('.stat-metrics strong').first().innerText(),
    stats.views.RMU.totals.question + '条',
  )
  await statsScope.selectOption('all')
  await p.setViewportSize({ width: 390, height: 844 })
  await shot('stats-mobile')
  assert(await p.evaluate(() => document.documentElement.scrollWidth <= 390))
  await p.setViewportSize({ width: 1440, height: 930 })
  await p.getByRole('link', { name: '历史版本对比' }).click()
  await p.waitForURL('**/versions')
  const detail = p.locator('.compare-detail')
  await detail.getByText('#464 · u1').waitFor()
  assert.deepEqual(await p.locator('.passage h3').allTextContents(), ['S137', 'S141'])
  await shot('versions')
  await p.getByRole('button', { name: '查看原页' }).click()
  await p.locator('.passage img').first().waitFor()
  await p
    .locator('.passage img')
    .evaluateAll((images) => Promise.all(images.map((img) => img.decode())))
  await p.getByRole('button', { name: '查看文字' }).click()
  await p.locator('.compare-list a').filter({ hasText: '#335' }).click()
  await detail.getByText('待核对').waitFor()
  await p.reload()
  await detail.getByText('#335 · u1').waitFor()
  const pickBook = async (code) =>
    p.getByLabel('历史手册').selectOption(history.find((h) => h.code === code).id)
  await pickBook('RMUC')
  await detail.locator('.remaining').waitFor()
  await p.setViewportSize({ width: 390, height: 844 })
  await shot('versions-mobile')
  assert(await p.evaluate(() => document.documentElement.scrollWidth <= 390))
  await p.getByRole('button', { name: /手册对比/ }).click()
  await p.getByLabel('内容类型').selectOption('rule')
  await p.getByLabel('搜索对比记录').fill('R28 → R29')
  await detail.getByText('R28 → R29').waitFor()
  await pickBook('RMUP')
  await detail.getByText('#377 · u1').waitFor()
  await pickBook('RMUL')
  await detail.getByText('#28 · u1').waitFor()
  await p.setViewportSize({ width: 1440, height: 930 })
  await open('/updates')
  await p.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  await p.getByRole('button', { name: '复制全部更新订阅地址' }).click()
  await p.getByText('已复制全部更新订阅地址').waitFor()
  assert.equal(await p.evaluate(() => navigator.clipboard.readText()), url + '/rss.xml')
  await p.getByRole('button', { name: '评估中', exact: true }).click()
  assert.equal(
    await p.locator('.news-entry').count(),
    updates.items.filter((i) => i.units.some((u) => u.kind === 'under_review')).length,
  )
  await p.getByRole('button', { name: '全部', exact: true }).click()
  const scope = p.getByRole('combobox', { name: '筛选赛项与手册' })
  await scope.selectOption('RMU')
  assert.equal(
    await p.locator('.news-entry').count(),
    updates.items.filter((i) => i.scopes.includes('RMU')).length,
  )
  await scope.selectOption('all')
  const newsSearch = p.getByRole('searchbox')
  for (const [group, status] of [
    ['pending', '本站待核实'],
    ['doubtful', '疑惑答复'],
    ['awaiting', '待官方明确'],
    ['skipped', '已跳过'],
    ['partial', '已收录部分问点'],
  ]) {
    const [n] = index.coverage[group]
    if (!n) continue
    await newsSearch.fill('#' + n)
    await p.locator('.qa-coverage-hint').filter({ hasText: status }).waitFor()
    if (['pending', 'doubtful'].includes(group)) {
      assert.equal(
        await p.locator('.qa-coverage-hint a').getAttribute('href'),
        '/conflicts#qa-' + n,
      )
    }
    assert.equal(await p.locator('.news-entry').count(), group === 'partial' ? 1 : 0)
  }
  await newsSearch.fill('#5')
  assert.equal(await p.locator('.news-entry').count(), 1)
  await p.locator('.news-links a').first().click()
  await p.waitForURL('**/specs/rules/S158?qa=5')
  await p.locator('.notes > details[data-qa="5"][open]').waitFor()
  await open('/updates')
  await newsSearch.fill('#580')
  await p.locator('.news-entry details summary').first().click()
  await p
    .getByText(/相关限制是否适用于联盟赛/)
    .first()
    .waitFor()
  await newsSearch.fill('外放音频')
  await p.locator('.news-entry h2').filter({ hasText: '外放音频' }).first().waitFor()
  await newsSearch.fill('#760')
  await p.locator('.news-links a').first().click()
  await p.waitForURL('**/rmuc/pages/28?block=p29.b10&qa=760')
  await open('/updates')
  await p.setViewportSize({ width: 390, height: 844 })
  await shot('updates-mobile')
  await checkCoverage()
  await shot('coverage-mobile')
  assert(await p.evaluate(() => document.documentElement.scrollWidth <= 390))
  await p.getByRole('link', { name: '订阅 RSS' }).click()
  await p.waitForURL('**/updates#subscriptions')
  await p.setViewportSize({ width: 1440, height: 930 })
  await open('/2027/rmuc/pages/30')
  await p.locator('button.picture').first().click()
  await p.getByRole('dialog').waitFor()
  await p.keyboard.press('Escape')
  await p.getByRole('dialog').waitFor({ state: 'hidden' })
  await p.locator('.thumb').first().click()
  await p.waitForURL('**/rmuc/pages/29?block=*')
  await p.keyboard.press('Control+k')
  const search = p.getByRole('textbox')
  await p.locator('input[aria-label="搜索全部手册"]:focus').waitFor()
  await search.fill('S153')
  await p.locator('.hit').first().click()
  await p.waitForURL('**/specs/rules/S153')
  await p.locator('.notes > details').nth(1).waitFor()
  await p.getByTitle('添加书签').click()
  await open('/2027/specs/rules/S153')
  await shot('specs')
  await p.getByText('书签', { exact: true }).click()
  await p.locator('.hit').first().waitFor()
  assert.equal(await p.locator('.hit').count(), 1)
  await search.fill('R31')
  await p.locator('.hit[href$="/rmul/rules/R31"]').waitFor()
  assert((await p.locator('.hit').count()) >= 2)
  await p.locator('.hit').first().click()
  await p.waitForURL('**/rmuc/rules/R31')
  await p.locator('#block-R31.target').waitFor()
  const qa580 = p.locator('.notes > details[data-qa="580"]')
  assert.equal(await qa580.locator('.qa-unit').count(), 5)
  await p.locator('[data-block="R31"] .footnote').click()
  if (!(await qa580.evaluate((d) => d.open))) await qa580.locator('> summary').click()
  await qa580.getByText('查看完整问答', { exact: true }).click()
  assert.match(await qa580.locator('.question').innerText(), /外放音频/)
  await p.getByTitle('下一页').click()
  await p.waitForURL('**/rmuc/pages/130')
  await p.goBack()
  await p.locator('#block-R31.target').waitFor()
  await p.locator('nav a').nth(1).click()
  await p.waitForURL('**/rmul/pages/9?block=*')
  await p.locator('article[aria-label^="RMUL "]').waitFor()
  await p.getByText('条款', { exact: true }).click()
  assert.equal(await p.locator('.hit').count(), 47)
  await p.locator('.hit[href$="/rules/R31"]').click()
  await p.locator('.from-page').waitFor()
  assert.match(await p.locator('article').innerText(), /违规判罚：当场判负/)
  await jump(0)
  await p.locator('.original img').waitFor()
  await p.keyboard.press('ArrowRight')
  await p.waitForURL('**/rmul/pages/1')
  for (const [key, page] of [
    ['Space', 2],
    ['Shift+Space', 1],
    ['PageDown', 2],
    ['PageUp', 1],
    ['ArrowLeft', 0],
  ]) {
    await p.keyboard.press(key)
    await p.waitForURL('**/rmul/pages/' + page)
  }
  await search.fill('R3')
  await search.press('Space')
  await search.press('ArrowRight')
  assert.equal(await search.inputValue(), 'R3 ')
  await p.keyboard.press('Escape')
  await p.getByTitle('添加书签').press('Space')
  await p.getByTitle('删除书签').waitFor()
  assert(p.url().endsWith('/rmul/pages/0'))
  await p.getByTitle('删除书签').click()
  await open('/2027/rmuc/pages/28?block=p29.b10')
  assert.match(await p.locator('[data-block="p29.b10"] .footnote').innerText(), /^原答 \d+ 条$/)
  await p.locator('[data-block="p29.b10"] .footnote').click()
  await p.locator('.notes > details[data-qa="760"]').waitFor()
  await shot('table')
  await open('/2027/rmuc/pages/27?block=p28.b5')
  const air = p.locator('[data-block="p28.b5"]')
  const takeoff = air.locator('[data-tone="condition"]').filter({ hasText: '#142' })
  assert.match(await takeoff.innerText(), /比赛开始后.*起飞/)
  await air.locator('[data-tone="info"]').filter({ hasText: '#60' }).waitFor()
  await shot('air')
  await takeoff.getByRole('button', { name: '查看答疑 #142', exact: true }).click()
  const answer = p.locator('.notes > details[open]').first()
  assert.equal(await answer.getAttribute('data-qa'), '142')
  assert.match(await answer.innerText(), /开始比赛后即可起飞/)
  await p.getByText('原页', { exact: true }).click()
  assert.equal(await p.locator('.reading-notes').count(), 0)
  await p.getByText('阅读版', { exact: true }).click()
  await p.setViewportSize({ width: 390, height: 844 })
  await shot('mobile-air')
  await air.getByRole('button', { name: '查看答疑 #53', exact: true }).click()
  await p.locator('aside.reveal [data-qa="53"][open]').waitFor()
  await p.keyboard.press('Escape')
  await p.setViewportSize({ width: 1440, height: 930 })
  await open('/2027/rmuc/rules/R61')
  await p.locator('#block-R61 + .penalty + [data-block="R61"] [data-tone="risk"]').first().waitFor()
  await shot('risk')
  await open('/2027/rmuc/rules/R31')
  await shot('r31')
  await p.getByText('原页', { exact: true }).click()
  await p.locator('.original .box').waitFor()
  await p.locator('.original img').evaluate((img) => img.decode())
  await p.getByRole('button', { name: '放大', exact: true }).click()
  await p.getByText('110%').waitFor()
  await p.getByTitle('重置缩放').click()
  await p.getByText('阅读版', { exact: true }).click()
  const prevPage = p.url()
  await p.getByRole('link', { name: '通信协议', exact: true }).click()
  await p.waitForURL('**/protocol/pages/3?block=*')
  await p.getByText('表格', { exact: true }).click()
  assert.equal(await p.locator('.hit').count(), 47)
  await search.fill('KeyboardMouseControl')
  await p.locator('.hit[href*="/protocol/pages/46?block=p47.b17"]').click()
  await p.locator('#block-p47\\.b17.target').waitFor()
  assert.match(await p.locator('article').innerText(), /75Hz/)
  await p.locator('.notes > details[data-qa="613"] .qa-unit').first().waitFor()
  await shot('protocol')
  await open('/2027/specs/rules/S68')
  await p.locator('[data-block="S68"] .footnote').click()
  const s68 = stats.views.RMU.rankings.question.find((r) => r.name === 'S68')
  assert.equal(
    await p.locator('[data-block="S68"] .footnote').innerText(),
    '原答 ' + s68.ids.length + ' 条',
  )
  assert.equal(await p.locator('.notes > details').count(), s68.ids.length)
  assert.equal(await p.locator('.notes > details[open]').count(), 1)
  await shot('s68')
  const folded = p.locator('[data-block="S68"] details')
  await folded.locator('summary').click()
  await folded.locator('.reading-note').first().waitFor()
  await folded.locator('summary').click()
  await p.locator('[data-block="p28.b1"] .footnote').click()
  assert.equal(
    await p.locator('.notes > details').count(),
    parseInt((await p.locator('[data-block="p28.b1"] .footnote').innerText()).split(' ')[1]),
  )
  await p.getByRole('button', { name: '本页全部' }).click()
  assert((await p.locator('.notes > details').count()) > s68.ids.length)
  await p.setViewportSize({ width: 390, height: 844 })
  await p.locator('[data-block="S68"] .footnote').click()
  const drawer = p.locator('aside.reveal')
  const allNotes = drawer.getByRole('button', { name: '本页全部' })
  const close = drawer.getByRole('button', { name: '关闭本页信息' })
  const linkBox = await allNotes.boundingBox()
  assert(linkBox.x + linkBox.width < (await close.boundingBox()).x)
  await shot('s68-mobile')
  await allNotes.click()
  await close.click()
  await drawer.waitFor({ state: 'hidden' })
  await open(prevPage.slice(url.length))
  await p.setViewportSize({ width: 390, height: 844 })
  await p.locator('[data-block="R31"] .footnote').click()
  await p.locator('aside.reveal .notes > details[open] .question summary').first().click()
  await p.locator('.question[open] p').nth(1).waitFor()
  await p.keyboard.press('Escape')
  await p.getByRole('button', { name: '打开目录' }).click()
  await search.fill('自定义终端')
  await p.locator('.hit').first().click()
  await p.locator('.sidebar').waitFor({ state: 'hidden' })
  assert(await p.evaluate(() => document.documentElement.scrollWidth <= 390))
  await open('/2027/rmuc/rules/R31')
  await shot('mobile')
  const rail = p.getByRole('navigation', { name: '手册' })
  assert.equal(await rail.getByRole('link').count(), 8)
  assert.equal(await rail.locator('select').count(), 0)
  assert(await rail.evaluate((el) => el.scrollWidth > el.clientWidth))
  const pos = await rail.boundingBox()
  const x = pos.x + pos.width - 30,
    y = pos.y + pos.height / 2
  await p.mouse.move(x, y)
  await p.mouse.down()
  await p.mouse.move(x - 240, y, { steps: 8 })
  await p.mouse.up()
  assert(await rail.evaluate((el) => el.scrollLeft > 100))
  assert(p.url().includes('/rmuc/rules/R31'))
  await rail.hover()
  await p.mouse.wheel(0, 350)
  await p.waitForFunction(() => document.querySelector('.manual-rail').scrollLeft > 300)
  await rail.getByRole('link', { name: 'RMUL 参赛手册' }).click()
  await p.waitForURL('**/rmul-participant/pages/1')
  await p.locator('article[aria-label^="RMULP "]').waitFor()
  await jump(13)
  await p.locator('[data-block="p13.b4"] .footnote').waitFor()
  await rail.getByRole('link', { name: 'RMUL 技术评审' }).click()
  await p.waitForURL('**/rmul-assessment/posts/' + rmulPosts[0])
  const postNumber = p.getByRole('spinbutton', { name: '帖子序号' })
  await postNumber.fill(String(assessmentNumber))
  await postNumber.press('Enter')
  await p.waitForURL('**/rmul-assessment/posts/1970940')
  assert.equal(await p.getByText('原页', { exact: true }).count(), 0)
  await p.locator('.bbs-paper td[rowspan]:not([rowspan="1"])').first().waitFor()
  await p.getByRole('button', { name: '查看答疑 #469', exact: true }).click()
  await p.locator('aside.reveal [data-qa="469"][open]').waitFor()
  await p.keyboard.press('Escape')
  await open('/2027/rmuc-participant/pages/7?block=p7.b5')
  await p.locator('[data-block="p7.b5"] .reading-note').first().waitFor()
  await open('/2027/rmuc-assessment/posts/1971755?block=p1971755.b31')
  await p.locator('[data-block="p1971755.b31"] .reading-note').first().waitFor()
  assert(
    await rail.evaluate((el) => {
      const active = el.querySelector('.current').getBoundingClientRect(),
        bounds = el.getBoundingClientRect()
      return active.left >= bounds.left && active.right <= bounds.right
    }),
  )
  await shot('assessment-mobile')
  await p.evaluate(async (sources) => {
    for (const src of sources) {
      const img = new Image()
      img.src = src
      await img.decode()
    }
  }, images)
  assert.deepEqual(errors, [])
  console.log('阅读器交互及全部页图已验证')
  await checkAnnouncement(browser, url, shots)
  await checkPwa(browser, url, shots)
  await checkLoading(browser, url, index)
  await checkPageTurn(browser, url, rmulPosts)
  await checkAsk(browser, url)
  await checkMcp(url)
  if (process.argv.includes('--layout')) await checkLayout(browser)
} finally {
  await browser?.close()
  await server.close()
}

async function checkLayout(browser) {
  for (const width of [1366, 390]) {
    const items = [...pagePaths]
    const bad = []
    await Promise.all(
      Array.from({ length: 5 }, async () => {
        const p = await browser.newPage({
          viewport: { width, height: 850 },
          javaScriptEnabled: false,
        })
        await p.route('**/qa-image/*', (r) => r.abort())
        await p.route('**/*.{jpg,webp,js}', (r) => r.abort())
        while (items.length) {
          const path = items.pop()
          await p.goto(url + path, { waitUntil: 'load' })
          const check = await p.evaluate(() => {
            const a = document.querySelector('article')
            return [
              a.scrollWidth - a.clientWidth,
              document.documentElement.scrollWidth - window.innerWidth,
              !!a.innerText.trim() || !!a.querySelector('img,.crop'),
            ]
          })
          if (check[0] > 5 || check[1] > 0 || !check[2]) bad.push([path, ...check])
        }
        await p.close()
      }),
    )
    assert.deepEqual(bad, [])
    console.log('静态排版已验证', width, 'px')
  }
}
