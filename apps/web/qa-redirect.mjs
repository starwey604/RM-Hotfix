// Only reviewed public attachments are addressable. Never proxy the file or forward request headers.
const host = 'https://qingflow.com'
const fields = { question: 479990956, answer: 479990960 }
const sha = async (v) => {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(v))
  return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, '0')).join('')
}
async function api(path, headers, payload) {
  const response = await fetch(host + '/api/' + path, {
    headers: { Referer: host + '/', 'Content-Type': 'application/json', ...headers },
    method: payload ? 'POST' : 'GET',
    body: payload && JSON.stringify(payload),
    redirect: 'error',
    signal: AbortSignal.timeout(9000),
  })
  if (!response.ok) throw Error('qingflow')
  const result = await response.json()
  if (result.code !== 0) throw Error('qingflow')
  return result.data
}

export async function checkImage(row, image) {
  if (String(row.applyId) !== image.id || Number(row.applyNum) !== image.number) return
  const get = (id) => row.answers.find((f) => f.queId === id)?.values ?? []
  const text = (id) =>
    get(id)
      .map((v) => v.value)
      .filter(Boolean)
      .join('\n')
  if ((await sha(text(479990955) + '\n' + text(479990959))) !== image.qa_sha256) return
  const url = get(fields[image.side]).filter((v) => v.value)[image.position - 1]?.value
  if (!url) return
  const parsed = new URL(url)
  if (
    parsed.origin !== host ||
    parsed.username ||
    parsed.password ||
    !parsed.pathname.startsWith('/api/storage/file/') ||
    (await sha(parsed.pathname)) !== image.path_sha256
  )
    return
  const expiry = Number(parsed.searchParams.get('qingflow-expire-time')) * 1000
  if (!Number.isFinite(expiry) || expiry < Date.now() + 60000) return
  return { url, until: Math.min(expiry - 60000, Date.now() + 300000) }
}

export function resolver(images) {
  const cached = new Map(),
    pending = new Map()
  const allowed = Object.entries(images)
  async function refresh(page) {
    const ws = await api('ws/workspaceAndMemberInfo?type=FORM&key=g79clgn1kk02')
    const data = await api(
      'view/g79clh9dkk02/apply/filter',
      {
        wsId: String(ws.wsId),
        Cookie: 'qfVersion=' + ws.qfVersion + '; prodwsId=' + ws.wsId,
      },
      {
        filter: {
          pageSize: 50,
          pageNum: page,
          type: 8,
          sorts: [{ queId: 0, isAscend: true, queType: 8, customFieldSort: null }],
          queries: [],
        },
        queryConditionExact: false,
        queryConditionStatus: false,
      },
    )
    for (const [key, img] of allowed) {
      const row = data.list.find((r) => String(r.applyId) === img.id)
      if (!row) continue
      const link = await checkImage(row, img)
      if (link) cached.set(key, link)
    }
  }
  return async function redirect(request) {
    const path = new URL(request.url).pathname
    if (!path.startsWith('/qa-image/')) return new Response(null, { status: 404 })
    const key = path.slice('/qa-image/'.length)
    if (!['GET', 'HEAD'].includes(request.method) || !Object.hasOwn(images, key))
      return new Response(null, { status: 404 })
    const page = images[key].page
    try {
      if (!(cached.get(key)?.until > Date.now())) {
        if (!pending.has(page))
          pending.set(
            page,
            refresh(page).finally(() => pending.delete(page)),
          )
        await pending.get(page)
      }
      const entry = cached.get(key)
      if (entry?.until > Date.now())
        return new Response(null, {
          status: 302,
          headers: {
            Location: entry.url,
            'Cache-Control': 'private, max-age=60',
            'Referrer-Policy': 'no-referrer',
          },
        })
    } catch {
      /* No signed URLs in errors. */
    }
    return new Response(null, { status: 503, headers: { 'Cache-Control': 'no-store' } })
  }
}
