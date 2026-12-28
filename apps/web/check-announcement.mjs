import assert from 'node:assert/strict'

const storageKey = 'rm-hotfix:announcement'
const sessionKey = 'rm-hotfix:announcement:seen'
const weekMs = 7 * 24 * 60 * 60 * 1000

export async function suppressAnnouncement(page) {
  await page.addInitScript(
    ({ key, duration }) => {
      try {
        if (!localStorage.getItem(key)) {
          localStorage.setItem(key, JSON.stringify({ dismissedUntil: Date.now() + duration }))
        }
      } catch {
        // 忽略受限存储环境。
      }
    },
    { key: storageKey, duration: weekMs },
  )
}

export async function checkAnnouncement(browser, url, shots) {
  const p = await browser.newPage({ viewport: { width: 1440, height: 930 } })
  p.setDefaultTimeout(6000)
  const errors = []
  p.on('pageerror', (e) => errors.push(e.message))
  p.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text().slice(0, 200))
  })
  const dialog = p.locator('[role="dialog"][aria-label="站点公告"]')
  try {
    // 任意子页作为首访入口时自动弹出公告。
    await p.goto(url + '/updates', { waitUntil: 'networkidle' })
    await dialog.waitFor()
    const text = await dialog.innerText()
    assert(text.includes('站点公告'))
    assert.equal(await dialog.getByText('2026-12-28', { exact: true }).count(), 1)
    const recent = dialog.locator('section').filter({ hasText: '近期更新' })
    assert.equal(await recent.getByRole('listitem').count(), 2)
    assert.deepEqual(await recent.locator('li > div').allTextContents(), [
      '支持安装到本地应用（PWA）',
      '支持接入本地 AI Agent（MCP）',
    ])
    const changelog = recent.getByRole('link', { name: '功能更新记录' })
    assert.equal(await changelog.getAttribute('href'), '/updates?view=site')
    assert.equal(
      await recent.getByRole('link', { name: '更新动态' }).getAttribute('href'),
      '/updates',
    )
    assert(text.includes('支持项目'))
    assert(text.includes('指出疏漏'))
    assert(text.includes('一周内不再弹出'))
    assert.equal(
      await dialog.getByRole('link', { name: 'GitHub Star' }).getAttribute('href'),
      'https://github.com/starwey604/RM-Hotfix',
    )
    assert.match(
      await dialog.getByRole('link', { name: '贡献指南' }).getAttribute('href'),
      /CONTRIBUTING\.md$/,
    )

    // 点击「我知道了」（未勾选 7 天）：同会话内切到首页或其他页面不再重复弹出。
    await dialog.getByRole('button', { name: '我知道了' }).click()
    await dialog.waitFor({ state: 'hidden' })
    assert.equal(await p.evaluate((k) => localStorage.getItem(k), storageKey), null)
    assert.equal(await p.evaluate((k) => sessionStorage.getItem(k), sessionKey), '1')
    for (const path of ['/', '/updates', '/stats', '/conflicts', '/versions']) {
      await p.goto(url + path, { waitUntil: 'networkidle' })
      assert.equal(await dialog.count(), 0, '同会话跳转到 ' + path + ' 不应重复弹出')
    }

    // 侧栏手动打开时，未勾选 7 天的状态应保持未勾选。
    await p.goto(url + '/', { waitUntil: 'networkidle' })
    const disclaimer = p.locator('.disclaimer')
    const infoBtn = disclaimer.getByRole('button', { name: '站点公告' })
    await infoBtn.click()
    await dialog.waitFor()
    assert.equal(await dialog.getByRole('checkbox').getAttribute('aria-checked'), 'false')
    await changelog.click()
    await dialog.waitFor({ state: 'hidden' })
    await p.waitForURL('**/updates?view=site')
    await p.getByRole('heading', { name: '站点更新概览' }).waitFor()
    assert.equal(await p.locator('.news-entry').count(), 7)

    // 新会话首次进入首页后，再跳转到 /updates 不应再次弹出。
    await p.evaluate((k) => sessionStorage.removeItem(k), sessionKey)
    await p.goto(url + '/', { waitUntil: 'networkidle' })
    await dialog.waitFor()
    await dialog.getByRole('button', { name: '我知道了' }).click()
    await dialog.waitFor({ state: 'hidden' })
    await p.getByRole('link', { name: '更新动态' }).click()
    await p.waitForURL('**/updates')
    assert.equal(await dialog.count(), 0)
    await p.goto(url + '/updates', { waitUntil: 'networkidle' })
    assert.equal(await dialog.count(), 0)

    // 新会话在首页弹出并截图，勾选一周内不再弹出并关闭。
    await p.evaluate((k) => sessionStorage.removeItem(k), sessionKey)
    await p.goto(url + '/', { waitUntil: 'networkidle' })
    await dialog.waitFor()
    await p.waitForFunction(() => {
      const el = document.querySelector('[role="dialog"][aria-label="站点公告"]')
      return el && !el.hasAttribute('data-starting-style') && getComputedStyle(el).opacity === '1'
    })
    if (shots) await p.screenshot({ path: shots + 'announcement-desktop.png' })

    const before = Date.now()
    await dialog.getByRole('checkbox', { name: '一周内不再弹出' }).click()
    await dialog.getByRole('button', { name: '我知道了' }).click()
    await dialog.waitFor({ state: 'hidden' })

    const saved = await p.evaluate((k) => JSON.parse(localStorage.getItem(k) ?? 'null'), storageKey)
    assert(saved && typeof saved.dismissedUntil === 'number')
    assert(saved.dismissedUntil >= before + weekMs - 5000)
    assert(saved.dismissedUntil <= Date.now() + weekMs + 5000)

    // 7 天内即使进入新会话（清空 sessionStorage）也不再自动弹出。
    await p.evaluate((k) => sessionStorage.removeItem(k), sessionKey)
    await p.reload({ waitUntil: 'networkidle' })
    assert.equal(await dialog.count(), 0)
    await p.goto(url + '/stats', { waitUntil: 'networkidle' })
    assert.equal(await dialog.count(), 0)

    // 返回阅读器，从侧栏底部 GitHub 图标旁的 Info 图标手动打开。
    await p.goto(url + '/', { waitUntil: 'networkidle' })
    assert(
      await disclaimer.evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
      '侧栏底部出现横向溢出',
    )
    const ghLink = disclaimer.getByRole('link', { name: 'GitHub 项目仓库' })
    assert.equal(await infoBtn.count(), 1)
    assert.equal(await ghLink.count(), 1)
    await infoBtn.click()
    await dialog.waitFor()
    assert.equal(await dialog.getByRole('checkbox').getAttribute('aria-checked'), 'true')
    await p.keyboard.press('Escape')
    await dialog.waitFor({ state: 'hidden' })

    // 确认手动打开再关闭未误改原有 7 天到期时间。
    const afterManual = await p.evaluate(
      (k) => JSON.parse(localStorage.getItem(k) ?? 'null'),
      storageKey,
    )
    assert.equal(afterManual.dismissedUntil, saved.dismissedUntil)

    // 移动端抽屉内验证 Info 图标入口与弹窗适配。
    await p.setViewportSize({ width: 390, height: 844 })
    await p.getByRole('button', { name: '打开目录' }).click()
    await p.locator('.sidebar.reveal').waitFor()
    assert(
      await disclaimer.evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
      '移动端侧栏底部出现横向溢出',
    )
    await infoBtn.click()
    await dialog.waitFor()
    assert.equal(await p.locator('.sidebar.reveal').count(), 0)
    assert(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1))
    await p.waitForFunction(() => {
      const el = document.querySelector('[role="dialog"][aria-label="站点公告"]')
      return el && !el.hasAttribute('data-starting-style') && getComputedStyle(el).opacity === '1'
    })
    if (shots) await p.screenshot({ path: shots + 'announcement-mobile.png' })
    await dialog.getByRole('button', { name: '我知道了' }).click()
    await dialog.waitFor({ state: 'hidden' })

    // 超过 7 天到期后，新会话重新自动弹出。
    await p.evaluate(
      ({ lsKey, ssKey }) => {
        localStorage.setItem(lsKey, JSON.stringify({ dismissedUntil: Date.now() - 1000 }))
        sessionStorage.removeItem(ssKey)
      },
      { lsKey: storageKey, ssKey: sessionKey },
    )
    await p.reload({ waitUntil: 'networkidle' })
    await dialog.waitFor()

    assert.deepEqual(errors, [])
    console.log('站点公告交互与 7 天免弹出已验证')
  } finally {
    await p.close()
  }
}
