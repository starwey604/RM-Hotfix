import { createMcpHandler } from '@modelcontextprotocol/server'
import { compileCorpus, createRmHotfixMcpServer, type CompiledCorpus } from './server'
import type { McpCorpus } from './types'

const corsHeaders: Record<string, string> = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
  'Access-Control-Allow-Headers':
    'Content-Type, Accept, MCP-Protocol-Version, Mcp-Session-Id, Last-Event-ID',
  'Access-Control-Expose-Headers': 'MCP-Protocol-Version, Mcp-Session-Id',
  Vary: 'Accept',
}

function withCors(response: Response) {
  const headers = new Headers(response.headers)
  for (const [k, v] of Object.entries(corsHeaders)) headers.set(k, v)
  if (!headers.has('Cache-Control')) headers.set('Cache-Control', 'no-store')
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  })
}

export function createRmHotfixMcpHttpHandler(loadCorpus: () => Promise<McpCorpus>) {
  let cached: Promise<CompiledCorpus> | undefined
  function getCompiled() {
    if (!cached) {
      cached = loadCorpus()
        .then(compileCorpus)
        .catch((error) => {
          cached = undefined
          throw error
        })
    }
    return cached
  }

  const mcpHandler = createMcpHandler(
    async ({ requestInfo }) => {
      const origin = requestInfo ? new URL(requestInfo.url).origin : 'https://rmhotfix.tech'
      const compiled = await getCompiled()
      return createRmHotfixMcpServer(compiled, origin)
    },
    {
      legacy: 'stateless',
      maxRequestBodySize: 65536,
    },
  )

  return async function handleMcp(request: Request): Promise<Response> {
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: corsHeaders })
    }

    const accept = request.headers.get('accept') ?? ''
    if (
      request.method === 'GET' &&
      accept.includes('text/html') &&
      !accept.includes('text/event-stream')
    ) {
      const { corpus } = await getCompiled()
      const origin = new URL(request.url).origin
      return withCors(
        Response.json({
          name: 'rm-hotfix',
          description: 'RM-Hotfix RoboMaster 规则手册与官方答疑公开只读 MCP 服务',
          protocol: 'MCP Streamable HTTP (stateless)',
          endpoint: origin + '/mcp',
          llmsTxt: origin + '/llms.txt',
          season: corpus.season,
          updatedDay: corpus.coverage.day,
          tools: [
            'get_overview',
            'search_rules',
            'search_qa',
            'get_rule',
            'get_qa',
            'get_section',
            'get_conflicts',
          ],
        }),
      )
    }

    const response = await mcpHandler.fetch(request)
    return withCors(response)
  }
}
