// Opt-in only. Omit a whole public Q&A and its links, then compare against the official answer offline.
import { createServer } from 'vite'
import { mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'

const server = await createServer({
  configFile: false,
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  optimizeDeps: { noDiscovery: true },
})
try {
  const { library } = await server.ssrLoadModule('/src/ask/search.ts')
  const { askTransport, references, normalizeCitations } =
    await server.ssrLoadModule('/src/ask/agent.ts')
  const { allAnnotations, diagrams, loadAll } = await server.ssrLoadModule('/src/lib/library.ts')
  await loadAll()
  const annotations = allAnnotations()
  // 每个发布问点都要保留原文、顺序和跨手册引用。
  const published = JSON.parse(readFileSync('../../data/assets/data/index.json', 'utf8'))
  let cursor = 0
  for (const { qa, units } of published.changes) {
    for (const unit of units) {
      const note = annotations[cursor++]
      assert.deepEqual(note.qa, qa)
      assert.equal(note.unit.id, unit.id)
      assert.equal(note.unit.answer, unit.answer)
      const key = (t) => t.book + ':' + t.block
      assert.equal(key(note), key(unit.primary_target))
      assert.deepEqual(note.related.map(key), unit.related_targets.map(key))
    }
  }
  assert.equal(cursor, annotations.length)
  const shared = library('全部')
  const visible = (scope, q) =>
    library(scope)
      .initial(q)
      .map((d) => d.id)
  assert(visible('全部', '无人机什么时候能起飞').includes('QA:142.u1'))
  assert(visible('RMUC', 'R31').includes('RMUC:R31'))
  assert(!visible('RMUC', 'R31').includes('RMUL:R31'))
  assert(visible('RMUL', 'R31').includes('RMUL:R31'))
  assert(visible('全部', 'S22').includes('RMU:S22'))
  assert(visible('全部', '#469').some((id) => id.startsWith('RMULA:')))
  assert(shared.searchConflicts().some((d) => d.id === 'QA:366.u6'))
  assert.deepEqual(references('文字[2][5][2]'), [2, 5])
  assert.equal(normalizeCitations('[QA:142.u2][QA:142.u1][1, 2]', ['QA:142.u1']), '[0][1][1][2]')
  const seen = new Set(Object.values(diagrams).map((d) => d.number))
  let samples = []
  const hash = (n) =>
    createHash('sha256')
      .update('sample-' + n)
      .digest('hex')
  for (const [book, count] of Object.entries({
    RMU: 23,
    RMUC: 12,
    RMUL: 5,
    RMUP: 3,
    RMULA: 3,
    RMUCA: 1,
    RMULP: 2,
    RMUCP: 1,
  })) {
    const candidates = annotations
      .filter(
        ({ unit, qa, book: b }) =>
          book === b &&
          !seen.has(qa.number) &&
          unit.kind === 'clarification' &&
          shared.qa(qa.number).length === 1 &&
          qa.question.length <= 180 &&
          !/如图|见图|附件|如下图|图片/.test(qa.question),
      )
      .sort((a, b) => hash(a.qa.number).localeCompare(hash(b.qa.number)))
    samples.push(...candidates.slice(0, count))
  }
  const only = process.argv
    .find((s) => s.startsWith('--cases='))
    ?.slice(8)
    .split(',')
    .map(Number)
  if (only) {
    samples = samples.filter((s) => only.includes(s.qa.number))
    assert.equal(samples.length, new Set(only).size, 'Unknown evaluation case')
  }
  let hits = 0
  for (const { event, qa } of samples) {
    const hidden = library(event, qa.number)
    const initial = hidden.initial(qa.question)
    assert.equal(hidden.qa(qa.number).length, 0)
    assert(
      !initial.some(
        (d) => d.number === qa.number || hidden.linked(d).some((s) => s.number === qa.number),
      ),
    )
    if (
      library(event)
        .initial(qa.question)
        .some((d) => d.number === qa.number)
    )
      hits++
  }
  console.log('Original question recall (visible)', hits, '/', samples.length)
  if (process.argv.includes('--live')) {
    const key = process.env.DEEPSEEK_API_KEY
    if (!key) throw Error('Missing DEEPSEEK_API_KEY')
    const visibleRun = process.argv.includes('--visible')
    const fingerprint = createHash('sha256')
    for (const file of [
      'src/ask/agent.ts',
      'src/ask/search.ts',
      'eval-ask.mjs',
      '../../data/assets/data/index.json',
    ])
      fingerprint.update(readFileSync(file))
    const output =
      '.cache/ask-' +
      (visibleRun ? 'visible' : 'hidden') +
      '-' +
      fingerprint.digest('hex').slice(0, 12)
    console.log('Evaluation cache', output)
    mkdirSync(output, { recursive: true })
    const queue = [...samples]
    async function run() {
      while (queue.length) {
        const { qa, event, book, block } = queue.shift()
        const path = output + '/' + qa.number + '.json'
        if (existsSync(path) && JSON.parse(readFileSync(path)).done) continue
        const start = Date.now()
        const result = {
          number: qa.number,
          event,
          book,
          block,
          question: qa.question,
          expected: qa.answer,
          text: '',
        }
        const reply = await askTransport(() => ({
          key,
          scope: event,
          hidden: visibleRun ? undefined : qa.number,
        })).sendMessages({
          messages: [{ role: 'user', parts: [{ type: 'text', text: qa.question }] }],
        })
        for await (const part of reply) {
          if (part.type === 'text-delta') result.text += part.delta
          if (part.type === 'data-evidence') Object.assign(result, part.data)
          if (part.type === 'error') result.error = part.errorText
        }
        result.ms = Date.now() - start
        result.cites = references(normalizeCitations(result.text, result.ids)).map(
          (n) => result.ids[n - 1] ?? null,
        )
        if (!visibleRun) assert(!result.ids.some((id) => id.startsWith('QA:' + qa.number + '.')))
        console.log(result.number, result.tokens ?? result.error, result.ms)
        writeFileSync(path, JSON.stringify(result, null, 2))
      }
    }
    await Promise.all(Array.from({ length: 4 }, run))
    const rows = samples.map((s) => JSON.parse(readFileSync(output + '/' + s.qa.number + '.json')))
    console.log(
      'Completed',
      rows.filter((r) => r.done).length,
      '/',
      rows.length,
      'valid references',
      rows.filter((r) => r.cites.length && !r.cites.includes(null)).length,
      'cited original QA',
      rows.filter((r) => r.cites.some((id) => id?.startsWith('QA:' + r.number + '.'))).length,
    )
    console.log(
      'Total tokens',
      rows.reduce((n, r) => n + (r.tokens ?? 0), 0),
    )
  }
} finally {
  await server.close()
}
