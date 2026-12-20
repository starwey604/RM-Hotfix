import { strict as assert } from 'node:assert'
import { createHash } from 'node:crypto'
import { test } from 'node:test'
import { checkImage, resolver } from './qa-redirect.mjs'

const hash = (s) => createHash('sha256').update(s).digest('hex')
const path = '/api/storage/file/reviewed.png'
const url = 'https://qingflow.com' + path + '?qingflow-expire-time=' + (Date.now() / 1000 + 3600)
const image = {
  id: '12',
  number: 5,
  page: 1,
  side: 'answer',
  position: 1,
  path_sha256: hash(path),
  qa_sha256: hash('问题\n见图'),
}
const field = (queId, value) => ({ queId, values: [{ value }] })
const sample = (href) => ({
  applyId: 12,
  applyNum: '5',
  answers: [field(479990955, '问题'), field(479990959, '见图'), field(479990960, href)],
})
test('只解析同版本、同位置、未过期的轻流原图', async () => {
  assert.equal((await checkImage(sample(url), image)).url, url)
  for (const href of [
    url.replace('qingflow.com', 'other.example'),
    url.replace('reviewed', 'other'),
    url.split('?')[0],
    url.split('=')[0] + '=1',
  ]) {
    assert.equal(await checkImage(sample(href), image), undefined)
  }
  for (const edit of [
    { number: 4 },
    { id: '13' },
    { qa_sha256: hash('问题\n已修改') },
    { position: 2 },
    { side: 'question' },
  ]) {
    assert.equal(await checkImage(sample(url), { ...image, ...edit }), undefined)
  }
})
test('未知编号不联网，匹配时只跳转，复用同页查询，不请求图片', async (t) => {
  const run = resolver({ '5-answer-1': image })
  const req = new Request('https://example.org/qa-image/5-answer-1')
  const mock = t.mock.method(globalThis, 'fetch', async (endpoint) => {
    const data = endpoint.includes('/ws/') ? { wsId: 1, qfVersion: 'v' } : { list: [sample(url)] }
    return Response.json({ code: 0, data })
  })
  assert.equal((await run(new Request(req.url + '-extra'))).status, 404)
  assert.equal(mock.mock.callCount(), 0)
  const replies = await Promise.all([run(req), run(req)])
  for (const res of [...replies, await run(req)]) {
    assert.equal(res.headers.get('location'), url)
    assert.equal(res.status, 302)
    assert.equal(res.body, null)
  }
  assert.equal(mock.mock.callCount(), 2)
  assert(mock.mock.calls.every((c) => !c.arguments[0].includes('storage')))
})
