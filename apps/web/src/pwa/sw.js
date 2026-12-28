const prefix = 'rm-hotfix-'
const runtime = prefix + 'runtime-__VERSION__'
const pages = prefix + 'pages'
const shell = ['/', '/manifest.webmanifest', '/pwa-192.png', '/apple-touch-icon.png']

self.addEventListener('install', (event) => {
  event.waitUntil(
    Promise.allSettled([
      self.skipWaiting(),
      ...shell.map(async (path) => {
        const cache = await caches.open(runtime)
        await cache.add(new Request(path, { cache: 'reload' }))
      }),
    ]),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys()
      await Promise.all(
        keys
          .filter((key) => key.startsWith(prefix) && key !== runtime && key !== pages)
          .map((key) => caches.delete(key)),
      )
      await self.clients.claim()
    })(),
  )
})

// Cache.put 把命中项移至末尾；串行更新，避免并发翻页时误删或超限。
let pageWrites = Promise.resolve()
async function save(bucket, request, response) {
  const cache = await caches.open(bucket)
  await cache.put(request, response)
  if (bucket === pages) {
    const keys = await cache.keys()
    for (const key of keys.slice(0, -50)) await cache.delete(key)
  }
}

function store(event, bucket, request, response) {
  if (!response.ok || response.status === 206) return
  const copy = response.clone()
  if (bucket === pages) {
    pageWrites = pageWrites.then(() => save(bucket, request, copy)).catch(() => {})
    event.waitUntil(pageWrites)
  } else {
    event.waitUntil(save(bucket, request, copy).catch(() => {}))
  }
}

function match(bucket, request) {
  // 同源哈希资源只按 URL 匹配：首访补存和模块加载的 Origin 请求头可能不同。
  const ignoreVary =
    bucket === pages ||
    new URL(request.url ?? request, self.location.origin).pathname.startsWith('/assets/')
  return caches.match(request, { cacheName: bucket, ignoreVary }).catch(() => undefined)
}

async function networkFirst(event) {
  const { request } = event
  try {
    const response = await fetch(request, { cache: 'no-cache' })
    store(event, runtime, request, response)
    return response
  } catch {
    const cached = await match(runtime, request)
    if (cached) return cached
    if (request.mode === 'navigate') return (await match(runtime, '/')) ?? Response.error()
    return Response.error()
  }
}

async function cacheFirst(event, request, bucket) {
  const cached = await match(bucket, request)
  if (cached && bucket !== pages) return cached
  const response = cached ?? (await fetch(request))
  store(event, bucket, request, response)
  return response
}

function bypass({ origin, pathname }) {
  return (
    origin !== self.location.origin ||
    pathname === '/mcp' ||
    pathname.startsWith('/qa-image/') ||
    pathname === '/sw.js' ||
    pathname === '/data/mcp-corpus.json'
  )
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = new URL(request.url)
  if (request.method !== 'GET' || bypass(url)) return
  const { pathname } = url

  if (request.mode === 'navigate' || pathname.startsWith('/data/')) {
    event.respondWith(networkFirst(event))
  } else if (pathname.startsWith('/pages/')) {
    event.respondWith(cacheFirst(event, request, pages))
  } else if (
    pathname.startsWith('/assets/') ||
    pathname === '/manifest.webmanifest' ||
    pathname === '/apple-touch-icon.png' ||
    /^\/pwa-[\w-]+\.png$/.test(pathname)
  ) {
    event.respondWith(cacheFirst(event, request, runtime))
  }
})

// 首次接管前的请求没有经过 fetch 事件。仅补存当前文档和实际加载过的资源。
self.addEventListener('message', (event) => {
  if (event.data?.type !== 'first-visit') return
  const documentUrl = event.source?.url
  if (!documentUrl || !Array.isArray(event.data.resources)) return
  const urls = new Set([documentUrl, ...event.data.resources])
  event.waitUntil(
    Promise.allSettled(
      [...urls].map(async (url) => {
        const target = new URL(url)
        if (bypass(target)) return
        const image = target.pathname.startsWith('/pages/')
        if (!image && !target.pathname.startsWith('/assets/') && url !== documentUrl) return
        await cacheFirst(event, new Request(url, { cache: 'force-cache' }), image ? pages : runtime)
      }),
    ),
  )
})
