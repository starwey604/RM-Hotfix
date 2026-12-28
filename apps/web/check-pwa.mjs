import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { suppressAnnouncement } from './check-announcement.mjs'
import { installPlatform } from './src/lib/pwa.ts'

const read = (path) => readFileSync('dist/client/' + path)
const icons = [
  ['pwa-192.png', 192, 'any'],
  ['pwa-512.png', 512, 'any'],
  ['pwa-maskable-512.png', 512, 'maskable'],
  ['apple-touch-icon.png', 180],
]

async function checkBuild() {
  assert.deepEqual(JSON.parse(read('manifest.webmanifest')), {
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
    icons: icons.slice(0, 3).map(([file, size, purpose]) => ({
      src: '/' + file,
      sizes: size + 'x' + size,
      type: 'image/png',
      purpose,
    })),
  })
  for (const [file, size] of icons) {
    const png = read(file)
    assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a')
    assert.equal(png.toString('ascii', 12, 16), 'IHDR')
    assert.equal(png.readUInt32BE(16), size)
    assert.equal(png.readUInt32BE(20), size)
  }

  const worker = read('sw.js').toString()
  assert(!worker.includes('__VERSION__'))
  const origin = 'https://example.org'
  const listeners = {}
  const images = new Map()
  const cache = {
    async put(request, response) {
      // 与 Cache.put 一致，覆盖已有条目时按新写入顺序排列。
      images.delete(request.url)
      images.set(request.url, response)
    },
    keys: async () => [...images.keys()],
    delete: async (url) => images.delete(url),
  }
  let downloads = 0
  const shell = runInNewContext(worker + '\nshell', {
    URL,
    caches: {
      open: async () => cache,
      match: async (request) => images.get(request.url),
    },
    fetch: async () => {
      downloads++
      return new Response('image')
    },
    self: { location: { origin }, addEventListener: (name, fn) => (listeners[name] = fn) },
  })
  assert.deepEqual(
    [...shell],
    ['/', '/manifest.webmanifest', '/pwa-192.png', '/apple-touch-icon.png'],
  )
  const bytes = shell.reduce(
    (sum, path) => sum + read(path === '/' ? 'index.html' : path.slice(1)).length,
    0,
  )
  assert(bytes < 100_000, '安装预缓存超过 100 KB')
  listeners.message({ data: { type: 'first-visit', resources: [] }, source: null })
  listeners.message({ data: { type: 'first-visit', resources: {} }, source: { url: origin } })
  // 用导航请求确保即使路径会命中 Network First，也必须完全放行。
  for (const path of [
    '/mcp',
    '/qa-image/123',
    '/sw.js',
    '/data/mcp-corpus.json',
    'https://other.test/assets/a.js',
  ]) {
    listeners.fetch({
      request: { url: new URL(path, origin).href, method: 'GET', mode: 'navigate' },
      respondWith: () => assert.fail('SW 不应拦截 ' + path),
    })
  }

  // 通过实际 fetch 路由触发 cacheFirst 和 save，等后台写入结束再断言。
  const imageUrl = (n) => origin + '/pages/book/' + n + '.jpg'
  async function visit(n) {
    const writes = []
    let response
    listeners.fetch({
      request: new Request(imageUrl(n)),
      respondWith: (promise) => (response = promise),
      waitUntil: (promise) => writes.push(promise),
    })
    assert((await response).ok)
    await Promise.all(writes)
  }
  for (let i = 1; i <= 51; i++) await visit(i)
  assert.equal(images.size, 50)
  assert(!images.has(imageUrl(1)))
  await visit(2)
  assert.equal(downloads, 51, '重读已缓存页图不应再次下载')
  await visit(52)
  assert.equal(images.size, 50)
  assert(images.has(imageUrl(2)), '刚重读的第 2 张页图应保留')
  assert(!images.has(imageUrl(3)), '应淘汰最久未访问的第 3 张页图')
  assert(images.has(imageUrl(52)))
}

async function checkReader(browser, url, mobile, shots) {
  const context = await browser.newContext({
    viewport: mobile ? { width: 390, height: 844 } : { width: 1440, height: 930 },
    isMobile: mobile,
    hasTouch: mobile,
  })
  const page = await context.newPage()
  page.setDefaultTimeout(8000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text() + ' ' + m.location().url)
  })
  await suppressAnnouncement(page)
  await page.addInitScript((mobile) => {
    // 原生安装提示由浏览器按参与度触发，测试中改用可控事件。
    window.addEventListener('beforeinstallprompt', (event) => {
      if (event.isTrusted) {
        event.preventDefault()
        event.stopImmediatePropagation()
      }
    })
    if (mobile)
      Object.defineProperty(navigator, 'userAgent', {
        value: 'iPhone Version/18.0 Mobile Safari/604.1',
        configurable: true,
      })
  }, mobile)
  const button = page.locator('.disclaimer-actions button[aria-label="安装到本地"]')
  const dialog = page.getByRole('dialog', { name: '安装到本地' })
  const directory = page.getByRole('button', { name: '打开目录' })
  const rule = '/2027/rmuc/rules/R2'
  try {
    await page.goto(url + (mobile ? '/' : rule), { waitUntil: 'networkidle' })
    await page.waitForFunction(() => navigator.serviceWorker.controller?.state === 'activated')
    assert.equal(
      await page.evaluate(() => navigator.serviceWorker.controller.scriptURL),
      url + '/sw.js',
    )
    assert.equal(
      await page.locator('link[rel="manifest"]').getAttribute('href'),
      '/manifest.webmanifest',
    )
    assert.equal(
      await page.locator('link[rel="apple-touch-icon"][sizes="180x180"]').getAttribute('href'),
      '/apple-touch-icon.png',
    )
    if (mobile) {
      await directory.click()
      await page.locator('.sidebar.reveal').waitFor()
      if (shots) await page.screenshot({ path: shots + 'pwa-directory.png' })
    } else {
      await page.evaluate(async (files) => {
        for (const [file] of files) {
          const image = new Image()
          image.src = '/' + file
          await image.decode()
        }
      }, icons)
    }
    await button.click()
    await dialog.waitFor()
    assert.equal(await page.locator('.sidebar.reveal').count(), 0)
    assert.match(await dialog.innerText(), mobile ? /添加到主屏幕/ : /Chrome 或 Edge/)
    assert(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1))
    if (shots) {
      await page.waitForFunction(
        () => getComputedStyle(document.querySelector('[role="dialog"]')).opacity === '1',
      )
      await page.screenshot({ path: shots + (mobile ? 'pwa-ios.png' : 'pwa-desktop.png') })
    }
    await page.keyboard.press('Escape')
    await dialog.waitFor({ state: 'hidden' })

    // 桌面验证首次直接访问深链接，手机验证已接管后的导航。
    if (mobile) {
      const response = await page.goto(url + rule, { waitUntil: 'networkidle' })
      assert(response.fromServiceWorker())
    }
    const block = page.locator('article #block-R2')
    const text = await block.innerText()
    assert(text.length > 10)
    await page.waitForFunction(async () => !!(await caches.match(location.href)))
    await context.setOffline(true)
    try {
      const response = await page.reload({ waitUntil: 'networkidle' })
      assert(response.fromServiceWorker())
      assert.equal(await block.innerText(), text)
      // 还要能操作水合后的界面，不能只显示静态 HTML。
      if (mobile) await directory.click()
      await button.click()
      await dialog.waitFor()
    } finally {
      await context.setOffline(false)
    }

    if (mobile) {
      await page.keyboard.press('Escape')
      await dialog.waitFor({ state: 'hidden' })
      await page.evaluate(() => {
        Object.defineProperty(navigator, 'userAgent', { value: 'iPhone MicroMessenger/8' })
        Object.defineProperty(navigator, 'clipboard', {
          value: {
            writeText: async (text) => {
              window.copied = text
            },
          },
        })
      })
      await directory.click()
      await button.click()
      await dialog.getByRole('button', { name: '复制当前链接' }).click()
      await dialog.getByText('已复制').waitFor()
      assert.equal(await page.evaluate(() => window.copied), page.url())
    }
    for (const outcome of ['dismissed', 'accepted']) {
      assert(
        await page.evaluate((outcome) => {
          const event = new Event('beforeinstallprompt', { cancelable: true })
          event.prompt = () => {
            event.userChoice = Promise.resolve({ outcome })
          }
          return !window.dispatchEvent(event)
        }, outcome),
      )
      await dialog.getByRole('button', { name: '立即安装' }).click()
      await dialog.getByText(outcome === 'accepted' ? /已确认安装/ : '已取消安装').waitFor()
      if (outcome === 'dismissed') {
        await page.keyboard.press('Escape')
        await dialog.waitFor({ state: 'hidden' })
        if (mobile) await directory.click()
        await button.click()
      }
    }
    await page.evaluate(() => window.dispatchEvent(new Event('appinstalled')))
    await button.waitFor({ state: 'detached' })
    await page.addInitScript(() => Object.defineProperty(navigator, 'standalone', { value: true }))
    await page.reload({ waitUntil: 'networkidle' })
    assert.equal(await button.count(), 0)
    assert.deepEqual(errors, [])
  } finally {
    await context.close()
  }
}

export async function checkPwa(browser, url, shots) {
  await checkBuild()
  for (const app of [
    'MicroMessenger/8',
    'QQ/9',
    'Feishu',
    'Lark',
    'DingTalk',
    'Weibo',
    'AlipayClient',
    'BytedanceWebview',
    'BiliApp',
  ]) {
    assert.equal(installPlatform('iPhone ' + app, 5), 'embedded')
  }
  assert.equal(installPlatform('Macintosh Version/18.0 Mobile Safari/604.1', 5), 'safari')
  assert.equal(installPlatform('iPhone CriOS/123 Mobile Safari/604.1', 5), 'ios')
  assert.equal(installPlatform('Android', 5), 'android')
  await checkReader(browser, url, false, shots)
  await checkReader(browser, url, true, shots)
  console.log('PWA 安装入口、平台引导与离线阅读已验证')
}
