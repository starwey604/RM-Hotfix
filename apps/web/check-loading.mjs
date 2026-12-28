import assert from 'node:assert/strict'
import { suppressAnnouncement } from './check-announcement.mjs'

// The first page must not silently preload the entire library again.
export async function checkLoading(browser, url, index) {
  // 让 page.route 能确定性地延迟或中断真实请求，缓存路径由 check-pwa 覆盖。
  const p = await browser.newPage({
    serviceWorkers: 'block',
    viewport: { width: 390, height: 844 },
    isMobile: true,
  })
  await suppressAnnouncement(p)
  p.setDefaultTimeout(8000)
  const requests = []
  p.on('request', (req) => requests.push(new URL(req.url()).pathname))
  const bundles = (name) =>
    requests
      .flatMap((path) => path.match(new RegExp('^/assets/' + name + '-(RM[A-Z]+)-'))?.[1] ?? [])
      .sort()
  const gate = Promise.withResolvers()
  const switching = Promise.withResolvers()
  try {
    await p.goto(url, { waitUntil: 'networkidle' })
    assert.deepEqual(bundles('manual'), ['RMUC'])
    assert.deepEqual(bundles('notes'), ['RMUC'])
    assert(!requests.some((s) => s.endsWith('.jpg')))
    const cover = p.locator('.original img')
    await cover.evaluate((img) => img.decode())
    assert.equal(await cover.evaluate((img) => img.naturalWidth), 840)
    await p.getByRole('button', { name: '放大', exact: true }).click()
    await p.waitForFunction(() =>
      document.querySelector('.original img').currentSrc.endsWith('.jpg'),
    )
    await cover.evaluate((img) => img.decode())
    assert((await cover.evaluate((img) => img.naturalWidth)) > 840)

    // 目录结束后是正文。仅在切到原页模式时才需要预取这张整页预览图。
    await p.goto(url + '/2027/rmuc/pages/11', { waitUntil: 'networkidle' })
    await p.locator('.original[data-status="ready"]').waitFor()
    assert(!requests.some((s) => s.endsWith('/webp-v1/13.webp')))
    await Promise.all([
      p.waitForRequest('**/webp-v1/13.webp'),
      p.getByText('原页', { exact: true }).click(),
    ])

    await p.evaluate(
      (id) => localStorage.setItem('rm-hotfix:bookmarks', JSON.stringify([id + ':2'])),
      index.books.RMUL.id,
    )
    // 先离开原页，避免切到桌面宽度时第 11 页的 picture 请求 JPG，混入第 30 页的统计。
    await p.goto('about:blank')
    await p.setViewportSize({ width: 1440, height: 900 })
    requests.length = 0
    await p.goto(url + '/2027/rmuc/pages/30', { waitUntil: 'networkidle' })
    assert(!requests.some((s) => s.endsWith('.jpg')))
    for (const selector of ['.picture img.crop', '.mini img.crop']) {
      await p
        .locator(selector)
        .first()
        .evaluate((img) => img.decode())
    }
    await p.getByText('书签', { exact: true }).click()
    await p.locator('.hit[href*="/rmul/"]').waitFor()
    assert.deepEqual(bundles('manual'), ['RMUC', 'RMUL'])
    assert.deepEqual(bundles('notes'), ['RMUC'])

    // Delay a search dependency until after Enter. The first hit must still open.
    await p.route('**/assets/manual-RMU-*.js', async (route) => {
      await gate.promise
      await route.continue()
    })
    const input = p.getByRole('textbox')
    await input.fill('S153')
    await input.press('Enter')
    await p.getByText('正在加载手册', { exact: false }).waitFor()
    gate.resolve()
    await p.waitForURL('**/specs/rules/S153')
    await p.locator('#block-S153.target').waitFor()
    assert.deepEqual(bundles('manual'), Object.keys(index.books).sort())
    assert.deepEqual(bundles('notes'), ['RMU', 'RMUC'])

    requests.length = 0
    await p.goto(url + '/2027/rmuc/rules/R2', { waitUntil: 'networkidle' })
    const reference = p.locator('.qa-related a[href$="/specs/rules/S23"]').first()
    assert.equal(await reference.count(), 1)
    assert.deepEqual(bundles('manual'), ['RMUC'])
    await p.route('**/assets/notes-RMU-*.js', async (route) => {
      await switching.promise
      await route.continue()
    })
    await reference.evaluate((link) => link.click())
    await p.getByRole('spinbutton', { disabled: true }).waitFor()
    await p.keyboard.press('ArrowRight')
    switching.resolve()
    await p.locator('#block-S23.target').waitFor()
    assert(await p.getByRole('spinbutton').isEnabled())
    assert.deepEqual(bundles('manual'), ['RMU', 'RMUC'])
  } finally {
    gate.resolve()
    switching.resolve()
    await p.close()
  }
}
