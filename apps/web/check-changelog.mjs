import assert from 'node:assert/strict'

export async function checkChangelog(p, open, shot, ruleCount) {
  const button = (name) => p.getByRole('button', { name, exact: true })
  const entries = p.locator('.news-entry')
  const search = p.getByRole('searchbox', { name: '搜索网站功能' })
  async function checkSite() {
    await p.waitForURL('**/updates?view=site')
    await search.waitFor()
    assert.equal(await button('网站功能').getAttribute('aria-pressed'), 'true')
    assert.equal(await p.locator('.news-metrics, .qa-coverage, .news-heading select').count(), 0)
    assert.deepEqual(await p.locator('.site-overview dd').allTextContents(), [
      '2026-12-20',
      '7条',
      '2026-12-28',
    ])
    assert.equal(await entries.count(), 7)
    assert.deepEqual(
      await p
        .locator('.news-day')
        .evaluateAll((days) =>
          days.map((day) => [
            day.querySelector('time').dateTime,
            [...day.querySelectorAll('.news-entry')].map((entry) => entry.id),
          ]),
        ),
      [
        ['2026-12-28', ['pwa']],
        ['2026-12-26', ['mcp']],
        ['2026-12-24', ['api-key-storage']],
        ['2026-12-22', ['announcement']],
        ['2026-12-21', ['review-sync', 'page-turn']],
        ['2026-12-20', ['launch']],
      ],
    )
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  }

  // 从默认视图切入，再直接访问同一地址，覆盖静态预渲染页面的水合。
  const historyLength = await p.evaluate(() => history.length)
  await button('网站功能').click()
  await checkSite()
  assert.equal(await p.evaluate(() => history.length), historyLength)
  await shot('updates-site')
  await open('/updates?view=site')
  await checkSite()
  for (const [kind, count] of [
    ['新功能', 4],
    ['体验优化', 2],
    ['里程碑', 1],
  ]) {
    await button(kind).click()
    assert.deepEqual(
      await entries.locator('.news-meta span').allTextContents(),
      Array(count).fill(kind),
    )
  }
  await button('全部').click()
  await search.fill('pwa')
  assert.equal(await entries.locator('h2').innerText(), '支持安装到本地应用（PWA）')
  await search.fill('Streamable HTTP')
  assert.equal(await entries.locator('h2').innerText(), '支持接入本地 AI Agent（MCP）')
  await button('体验优化').click()
  assert.equal(await entries.count(), 0)
  await button('清除筛选').click()
  assert.equal(await search.inputValue(), '')
  await checkSite()
  await button('返回规则与答疑').click()
  await p.waitForURL('**/updates')
  await p.locator('.news-metrics').waitFor()
  assert.equal(await entries.count(), ruleCount)

  await p.setViewportSize({ width: 390, height: 844 })
  await open('/updates?view=site')
  await checkSite()
  await shot('updates-site-mobile')
  await button('体验优化').click()
  await search.fill('滑动')
  assert.equal(await entries.locator('h2').innerText(), '移动端滑动翻页与按需加载加速')
  await search.fill('MCP')
  await button('清除筛选').click()
  await checkSite()
  await button('规则与答疑').click()
  await p.waitForURL('**/updates')
  await button('网站功能').click()
  await checkSite()
  await p.getByRole('link', { name: '订阅 RSS' }).click()
  await p.waitForURL('**/updates#subscriptions')
  await p.waitForFunction(() => {
    const rect = document.querySelector('#subscriptions')?.getBoundingClientRect()
    return rect && rect.top >= 0 && rect.top < innerHeight
  })
  await p.setViewportSize({ width: 1440, height: 930 })
  console.log('网站功能时间轴、搜索筛选与 RSS 定位已验证')
}
