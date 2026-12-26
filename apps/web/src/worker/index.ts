import { resolver } from '../../qa-redirect.mjs'
import { createRmHotfixMcpHttpHandler } from '../mcp/http'
import type { McpCorpus } from '../mcp/types'

declare const __QA_DIAGRAMS__: Record<string, unknown>

interface AssetsBinding {
  fetch(input: Request | string): Promise<Response>
}

interface Env {
  ASSETS: AssetsBinding
}

const redirect = resolver(__QA_DIAGRAMS__)

let assetsRef: AssetsBinding | undefined
const handleMcp = createRmHotfixMcpHttpHandler(async () => {
  if (!assetsRef) throw new Error('Missing ASSETS binding')
  const response = await assetsRef.fetch(new Request('https://assets.local/data/mcp-corpus.json'))
  if (!response.ok) throw new Error('Failed to load MCP corpus: ' + response.status)
  return (await response.json()) as McpCorpus
})

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const pathname = new URL(request.url).pathname
    if (pathname.startsWith('/qa-image/')) return redirect(request)
    if (pathname === '/mcp' || pathname === '/mcp/') {
      assetsRef = env.ASSETS
      return handleMcp(request)
    }
    return env.ASSETS.fetch(request)
  },
}
