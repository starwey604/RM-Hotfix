import assert from 'node:assert/strict'

function parseMcpBody(text, contentType) {
  if (contentType.includes('text/event-stream')) {
    for (const line of text.split(/\r?\n/)) {
      if (line.startsWith('data:')) {
        const payload = line.slice(5).trim()
        if (payload) return JSON.parse(payload)
      }
    }
    throw new Error('Missing data frame in SSE response')
  }
  return JSON.parse(text)
}

async function rpc(endpoint, method, params, id = 1) {
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json, text/event-stream',
    },
    body: JSON.stringify({ jsonrpc: '2.0', id, method, params }),
  })
  assert.equal(response.status, 200, method + ' expected 200, got ' + response.status)
  assert.equal(response.headers.get('access-control-allow-origin'), '*')
  return parseMcpBody(await response.text(), response.headers.get('content-type') ?? '')
}

export async function checkMcp(url) {
  const endpoint = url + '/mcp'

  // 1. CORS preflight
  const preflight = await fetch(endpoint, { method: 'OPTIONS' })
  assert.equal(preflight.status, 204)
  assert.equal(preflight.headers.get('access-control-allow-origin'), '*')

  // 2. Browser GET returns friendly JSON metadata
  const infoRes = await fetch(endpoint, { headers: { Accept: 'text/html' } })
  assert.equal(infoRes.status, 200)
  const info = await infoRes.json()
  assert.equal(info.name, 'rm-hotfix')
  assert.equal(info.endpoint, endpoint)
  assert.equal(info.tools.length, 7)

  // 3. Stateless SSE GET returns 405
  const sseRes = await fetch(endpoint, { headers: { Accept: 'text/event-stream' } })
  assert.equal(sseRes.status, 405)

  // 4. initialize
  const init = await rpc(endpoint, 'initialize', {
    protocolVersion: '2025-03-26',
    capabilities: {},
    clientInfo: { name: 'rm-hotfix-check', version: '1.0.0' },
  })
  assert.equal(init.result.serverInfo.name, 'rm-hotfix')
  assert(init.result.instructions.includes('RMUC'))

  // 5. tools/list
  const listed = await rpc(endpoint, 'tools/list', {}, 2)
  const names = listed.result.tools.map((t) => t.name)
  assert.deepEqual(names, [
    'get_overview',
    'search_rules',
    'search_qa',
    'get_rule',
    'get_qa',
    'get_section',
    'get_conflicts',
  ])
  for (const tool of listed.result.tools) {
    assert.equal(tool.annotations?.readOnlyHint, true, tool.name + ' should be readOnlyHint')
  }

  // 6. get_overview
  const overviewCall = await rpc(endpoint, 'tools/call', { name: 'get_overview', arguments: {} }, 3)
  const overview = JSON.parse(overviewCall.result.content[0].text)
  assert.equal(overview.season, '2027')
  assert.equal(overview.manuals.length, 8)
  assert(overview.coverage.published > 0)

  // 7. search_rules with scope filtering
  const rulesCall = await rpc(
    endpoint,
    'tools/call',
    { name: 'search_rules', arguments: { query: 'R31', scope: 'RMUC', limit: 5 } },
    4,
  )
  const rules = JSON.parse(rulesCall.result.content[0].text)
  assert(rules.results.some((r) => r.id === 'RMUC:R31'))
  assert(!rules.results.some((r) => r.id === 'RMUL:R31'))
  assert.equal(rules.results.find((r) => r.id === 'RMUC:R31').url, url + '/2027/rmuc/rules/R31')

  // 8. search_qa + get_qa
  const qaSearchCall = await rpc(
    endpoint,
    'tools/call',
    { name: 'search_qa', arguments: { query: '无人机什么时候能起飞', limit: 5 } },
    5,
  )
  const qaSearch = JSON.parse(qaSearchCall.result.content[0].text)
  assert(qaSearch.results.some((r) => r.id === 'QA:142.u1'))

  const qaCall = await rpc(
    endpoint,
    'tools/call',
    { name: 'get_qa', arguments: { number: 142 } },
    6,
  )
  const qa = JSON.parse(qaCall.result.content[0].text)
  assert.equal(qa.found, true)
  assert(qa.fullAnswer.includes('开始比赛后即可起飞'))
  assert.equal(qa.units[0].url, url + '/2027/rmuc/pages/27?block=p28.b5&qa=142')

  // 9. get_rule + get_section + get_conflicts
  const ruleCall = await rpc(
    endpoint,
    'tools/call',
    { name: 'get_rule', arguments: { id: 'RMU:S22' } },
    7,
  )
  const rule = JSON.parse(ruleCall.result.content[0].text)
  assert.equal(rule.found, true)
  assert.equal(rule.item.id, 'RMU:S22')

  const sectionCall = await rpc(
    endpoint,
    'tools/call',
    { name: 'get_section', arguments: { id: 'RMUC:R31' } },
    8,
  )
  const section = JSON.parse(sectionCall.result.content[0].text)
  assert(section.count > 0)

  const conflictsCall = await rpc(
    endpoint,
    'tools/call',
    { name: 'get_conflicts', arguments: {} },
    9,
  )
  const conflicts = JSON.parse(conflictsCall.result.content[0].text)
  assert(conflicts.count > 0)
  assert(conflicts.conflicts.some((c) => c.id === 'launcher-on-workbench'))

  // 10. Oversized request body rejected with 413
  const oversized = await fetch(endpoint, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json, text/event-stream',
    },
    body: 'x'.repeat(70000),
  })
  assert.equal(oversized.status, 413)

  // 11. Static llms.txt served cleanly
  const llmsRes = await fetch(url + '/llms.txt')
  assert.equal(llmsRes.status, 200)
  const llms = await llmsRes.text()
  assert(llms.includes('# RM Hotfix'))
  assert(llms.includes('/mcp'))

  console.log('MCP 端点与 llms.txt 已验证')
}
