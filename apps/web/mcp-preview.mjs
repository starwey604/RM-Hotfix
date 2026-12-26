import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

async function readBody(req) {
  if (req.method === 'GET' || req.method === 'HEAD' || req.method === 'OPTIONS') return undefined
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  return Buffer.concat(chunks)
}

export function mcpPreview(clientDir = 'dist/client') {
  let workerPromise
  function loadWorker() {
    if (!workerPromise) {
      const workerUrl = pathToFileURL(resolve(clientDir, '_worker.js')).href
      workerPromise = import(workerUrl).then((m) => m.default)
    }
    return workerPromise
  }

  const assets = {
    async fetch(input) {
      const url = new URL(typeof input === 'string' ? input : input.url)
      const filePath = resolve(clientDir, url.pathname.replace(/^\/+/, ''))
      if (!filePath.startsWith(resolve(clientDir))) {
        return new Response('Forbidden', { status: 403 })
      }
      try {
        const content = readFileSync(filePath)
        return new Response(content, {
          status: 200,
          headers: {
            'Content-Type': filePath.endsWith('.json')
              ? 'application/json; charset=utf-8'
              : 'application/octet-stream',
          },
        })
      } catch {
        return new Response('Not Found', { status: 404 })
      }
    },
  }

  function setup(server) {
    const handle = async (req, res, next) => {
      const rawUrl = req.url || ''
      const pathname = rawUrl.split('?')[0]
      if (pathname !== '/mcp' && pathname !== '/mcp/') return next()
      try {
        const worker = await loadWorker()
        const origin = 'http://' + (req.headers.host || '127.0.0.1')
        const body = await readBody(req)
        const headers = new Headers()
        for (const [k, v] of Object.entries(req.headers)) {
          if (Array.isArray(v)) headers.set(k, v.join(', '))
          else if (v !== undefined) headers.set(k, v)
        }
        const request = new Request(origin + rawUrl, {
          method: req.method,
          headers,
          body: body?.length ? body : undefined,
        })
        const response = await worker.fetch(request, { ASSETS: assets })
        res.statusCode = response.status
        for (const [k, v] of response.headers.entries()) res.setHeader(k, v)
        if (!response.body) {
          res.end()
          return
        }
        const buf = Buffer.from(await response.arrayBuffer())
        res.end(buf)
      } catch (error) {
        res.statusCode = 500
        res.setHeader('Content-Type', 'application/json')
        res.end(JSON.stringify({ error: String(error) }))
      }
    }
    server.middlewares.stack.unshift({ route: '', handle })
  }

  return { name: 'mcp-preview', configurePreviewServer: setup }
}
