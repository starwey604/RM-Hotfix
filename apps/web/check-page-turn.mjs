import assert from 'node:assert/strict'

export async function checkPageTurn(browser, url) {
  const p = await browser.newPage({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  })
  p.setDefaultTimeout(5000)
  const errors = []
  p.on('pageerror', (error) => errors.push(error.message))
  const client = await p.context().newCDPSession(p)
  const touch = (type, touchPoints = []) =>
    client.send('Input.dispatchTouchEvent', { type, touchPoints })
  async function swipe(x, y, dx, dy = 0) {
    await touch('touchStart', [{ x, y }])
    for (let i = 1; i <= 6; i++)
      await touch('touchMove', [{ x: x + (dx * i) / 6, y: y + (dy * i) / 6 }])
    await touch('touchEnd')
  }
  const area = p.locator('.viewport')
  const page = (n) => url + '/2027/rmuc/pages/' + n
  const post = (id) => url + '/2027/rmul-assessment/posts/' + id
  async function turnFrom(selector, dx, expected) {
    const target = area.locator(selector).first()
    await target.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    const box = await target.boundingBox()
    await swipe(box.x + box.width / 2, box.y + box.height / 2, dx)
    await p.waitForURL(page(expected))
    assert.equal(await p.locator('[role="dialog"], aside.reveal').count(), 0)
  }
  try {
    await p.goto(page(27), { waitUntil: 'networkidle' })
    await swipe(280, 180, -170)
    await p.waitForURL(page(28))
    await swipe(100, 180, 170)
    await p.waitForURL(page(27))
    await swipe(280, 180, -35)
    await swipe(280, 180, -100, 90)
    assert.equal(p.url(), page(27))

    // 普通表格双向翻页。宽表格先滚到边缘，抬手再滑才翻页。
    await turnFrom('.tablewrap td', 120, 26)
    await p.goBack()
    await turnFrom('.tablewrap td:nth-child(2)', -120, 28)
    await p.goBack()
    const table = p.locator('.tablewrap').first()
    await table.locator('table').evaluate((el) => (el.style.minWidth = '400px'))
    await table.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    const box = await table.boundingBox()
    await swipe(260, box.y + 25, -140)
    await p.waitForFunction(() => {
      const el = document.querySelector('.tablewrap')
      return el?.scrollLeft > 0 && el.scrollLeft + el.clientWidth >= el.scrollWidth - 1
    })
    assert.equal(p.url(), page(27))
    await swipe(260, box.y + 25, -140)
    await p.waitForURL(page(28))
    await p.goBack()
    await area.evaluate((el) => (el.scrollTop = 0))

    await p.getByRole('button', { name: '放大', exact: true }).click()
    await p.locator('.viewport:not([data-swipe])').waitFor()
    const left = await area.evaluate((el) => el.scrollLeft)
    await swipe(280, 180, -170)
    assert((await area.evaluate((el) => el.scrollLeft)) > left)
    assert.equal(p.url(), page(27))
    await p.getByTitle('重置缩放').click()
    await p.getByText('原页', { exact: true }).click()
    await p.locator('.original img').waitFor()
    await swipe(280, 180, -170)
    await p.waitForURL(page(28))
    await p.getByText('阅读版', { exact: true }).click()
    await swipe(150, 400, 20, -200)
    await p.waitForFunction(() => document.querySelector('.viewport').scrollTop > 0)
    assert.equal(p.url(), page(28))

    await touch('touchStart', [{ x: 280, y: 180 }])
    await touch('touchMove', [{ x: 160, y: 180 }])
    await touch('touchCancel')
    await touch('touchStart', [
      { x: 280, y: 180 },
      { x: 280, y: 250 },
    ])
    await touch('touchMove', [
      { x: 140, y: 180 },
      { x: 140, y: 250 },
    ])
    await touch('touchEnd')
    await p.mouse.move(200, 180)
    await p.mouse.wheel(240, 0)
    assert.equal(p.url(), page(28))

    // 高亮区域内的编号和图片仍可轻点，横滑不应打开答疑或大图。
    await p.goto(page(27) + '?block=p28.b5', { waitUntil: 'networkidle' })
    const note = area.getByRole('button', { name: '查看答疑 #142', exact: true })
    await note.tap()
    await p.locator('aside.reveal [data-qa="142"][open]').waitFor()
    await p.keyboard.press('Escape')
    await turnFrom('[data-tone="condition"] button', -120, 28)
    await p.goBack()
    await turnFrom('[data-tone="info"]', -120, 28)
    await p.goto(page(19) + '?block=p20.b3', { waitUntil: 'networkidle' })
    await area.locator('.target .picture').tap()
    await p.getByRole('button', { name: '关闭大图' }).tap()
    await turnFrom('.target .crop', -120, 20)
    await p.goto(url + '/2027/rmuc/rules/R31', { waitUntil: 'networkidle' })
    await turnFrom('.target.rule .rid', 120, 128)
    await p.goBack()
    await p.getByText('原页', { exact: true }).click()
    await turnFrom('.original .box', 120, 128)

    // 右滑只能翻到上一篇，不能再回退到历史记录中的上一本手册。
    await p.goto(post(1970940), { waitUntil: 'networkidle' })
    await swipe(120, 170, 160)
    await p.waitForURL(post(2290105))
    await swipe(120, 170, 160)
    assert.equal(p.url(), post(2290105))
    await swipe(280, 170, -160)
    await p.waitForURL(post(1970940))
    await swipe(280, 170, -160)
    assert.equal(p.url(), post(1970940))
    assert.deepEqual(errors, [])
  } finally {
    await p.close()
  }
}
