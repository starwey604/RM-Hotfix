import assert from 'node:assert/strict'
import { suppressAnnouncement } from './check-announcement.mjs'

// Exercise the production bundle, with no API credentials or external requests.
export async function checkAsk(browser, url) {
  const page = await browser.newPage({ viewport: { width: 1366, height: 840 } })
  await suppressAnnouncement(page)
  page.setDefaultTimeout(8000)
  const calls = []
  const errors = []
  const reply = Promise.withResolvers()
  const disclaimer = page.locator('.ask-disclaimer')
  async function checkDisclaimer() {
    assert.equal(
      await disclaimer.innerText(),
      'AI 生成内容可能有误，规则与判罚以 RoboMaster 组委会官方发布为准',
    )
    assert(
      await disclaimer.evaluate((el) => {
        const rect = el.getBoundingClientRect()
        const panel = el.closest('.ask-panel').getBoundingClientRect()
        return (
          rect.height > 0 &&
          rect.top >= panel.top &&
          rect.bottom <= Math.min(panel.bottom, innerHeight)
        )
      }),
    )
  }
  page.on('pageerror', (e) => errors.push(e.message))
  await page.route('**/*', async (route) => {
    const req = route.request()
    if (req.url().startsWith(url + '/')) return route.continue()
    if (req.url() !== 'https://api.deepseek.com/chat/completions') return route.abort()
    const body = req.postDataJSON()
    calls.push(body)
    if (calls.length === 2) await reply.promise
    const chunk = (delta, finish_reason = null) =>
      'data: ' + JSON.stringify({ choices: [{ index: 0, delta, finish_reason }] }) + '\n\n'
    const parts =
      calls.length === 1
        ? [
            chunk({ role: 'assistant', reasoning_content: 'internal' }),
            chunk({
              tool_calls: [
                {
                  index: 0,
                  id: 'call_1',
                  type: 'function',
                  function: { name: 'get_qa', arguments: '{"number":142}' },
                },
              ],
            }),
            chunk({}, 'tool_calls'),
          ]
        : [
            chunk({ role: 'assistant', content: '开始比赛后即可起飞' }),
            chunk({ content: '[QA:142.u1] [9999]' }),
            chunk({}, 'stop'),
          ]
    await route.fulfill({
      contentType: 'text/event-stream',
      headers: { 'access-control-allow-origin': '*' },
      body: parts.join('') + 'data: [DONE]\n\n',
    })
  })
  try {
    await page.goto(url + '/2027/rmul/rules/R31', { waitUntil: 'networkidle' })
    const q = '无人机什么时候能起飞'
    await page.getByLabel('搜索全部手册').fill(q)
    await page.getByLabel('用 AI 搜索全站').click()
    const field = page.getByLabel('向 AI 提问')
    assert.equal(await field.inputValue(), q)
    await checkDisclaimer()
    await page.locator('.ask-hints a[href*="qa=142"]').first().waitFor()
    await page.click('.ask-send')
    assert.equal(calls.length, 0)
    await page.locator('#ask-secret').fill('test-only-key')
    await page.getByText('完成', { exact: true }).click()
    await page.click('.ask-send')
    await page.getByText('关闭面板将停止生成').waitFor()
    await checkDisclaimer()
    reply.resolve()
    await page.locator('.ask-trace summary:has-text("查阅了")').waitFor()
    assert.equal(calls.length, 2)
    for (const call of calls) {
      assert.equal(call.thinking.type, 'enabled')
      assert.equal(call.reasoning_effort, 'high')
      assert.equal(call.model, 'deepseek-flash')
      assert(call.stream)
      assert.equal(call.tools.length, 6)
      assert(!JSON.stringify(call).includes('test-only-key'))
    }
    assert.equal(JSON.parse(calls[0].messages.at(-1).content).scope, '全部')
    assert.equal(calls[1].messages.at(-1).role, 'tool')
    assert(calls[1].messages.at(-1).content.includes('开始比赛后即可起飞'))
    assert(!(await page.locator('.ask-body').getByText('internal').count()))
    assert.equal(await page.locator('.ask-ref').count(), 1)
    await checkDisclaimer()
    assert.equal(
      await page.locator('.ask-answer + .ask-attribution').innerText(),
      'AI 生成，仅供参考',
    )
    await page.getByText('[出处无效]').waitFor()
    assert((await page.locator('.ask-cites blockquote').innerText()).includes('开始比赛后即可起飞'))
    assert.equal(
      await page.evaluate(() => localStorage.getItem('rm-hotfix:ask-key')),
      'test-only-key',
    )
    await page.click('.ask-ref')
    await page.waitForURL('**/rmuc/pages/27?block=p28.b5&qa=142')
    await page.setViewportSize({ width: 320, height: 770 })
    await page.click('header .ask-entry')
    await page.locator('.ask-answer').waitFor()
    await checkDisclaimer()
    assert(await page.locator('.ask-panel').evaluate((el) => el.scrollWidth <= el.clientWidth))
    assert.equal(await page.locator('.ask-cites b').first().innerText(), '[1]')
    assert(
      await page
        .locator('.ask-source b')
        .first()
        .evaluate((el) => el.offsetHeight <= parseFloat(getComputedStyle(el).lineHeight) + 1),
    )
    await page.setViewportSize({ width: 740, height: 320 })
    await field.fill('再确认一次起飞时间')
    await page.click('.ask-send')
    await page.locator('.ask-trace summary:has-text("查阅了")').nth(1).waitFor()
    assert.equal(await page.locator('.ask-answer + .ask-attribution').count(), 2)
    assert.equal(await page.locator('.ask-question .ask-attribution').count(), 0)
    await checkDisclaimer()
    await page.reload({ waitUntil: 'networkidle' })
    await page.click('header .ask-entry')
    await page.click('.ask-key')
    await checkDisclaimer()
    assert.equal(await page.locator('#ask-secret').inputValue(), 'test-only-key')
    await page.getByText('清除密钥').click()
    assert.equal(await page.locator('#ask-secret').inputValue(), '')
    assert.equal(await page.evaluate(() => localStorage.getItem('rm-hotfix:ask-key')), null)
    await page.click('.ask-mcp-btn')
    await page.locator('.ask-mcp').waitFor()
    await checkDisclaimer()
    assert(
      await page
        .locator('.ask-mcp-prompt')
        .innerText()
        .then((t) => t.includes(url + '/mcp')),
    )
    await page.getByRole('tab', { name: 'Claude Code' }).click()
    assert(
      await page
        .locator('.ask-mcp-card pre')
        .innerText()
        .then((t) => t.includes('claude mcp add --transport http rm-hotfix ' + url + '/mcp')),
    )
    await page.getByRole('tab', { name: 'Cursor' }).click()
    assert(
      (await page.locator('.ask-mcp-install').getAttribute('href'))?.startsWith(
        'cursor://anysphere.cursor-deeplink/mcp/install?name=rm-hotfix&config=',
      ),
    )
    await page.getByRole('button', { name: '测试连接' }).click()
    await page.locator('.ask-mcp-status').getByText('已连接 rm-hotfix MCP 服务').waitFor()
    await page.getByRole('button', { name: '返回对话' }).click()
    await page.locator('.ask-mcp').waitFor({ state: 'hidden' })
    await page.keyboard.press('Escape')
    await page.locator('.ask-panel').waitFor({ state: 'hidden' })
    assert.deepEqual(errors, [])
  } finally {
    reply.resolve()
    await page.close()
  }
}
