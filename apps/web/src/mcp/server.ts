import { McpServer } from '@modelcontextprotocol/server'
import { z } from 'zod'
import {
  conflictLabels,
  createSearchIndex,
  type ConflictItem,
  type Scope,
  type SearchDoc,
} from '../ask/corpus'
import type { McpCorpus } from './types'

const serverInstructions = `RM-Hotfix 是 RoboMaster 规则手册、技术评审文章与官方答疑的非官方整理检索服务（非官方整理，规则与判罚以组委会原文为准）。
资料编号说明：RMUC（超级对抗赛）与 RMUL（高校联盟赛）是赛项；RMU（制作规范）与 RMUP（通信协议）为两赛项共用手册；RMUCP/RMULP 为各自参赛手册；RMUCA/RMULA 为各自技术评审资料。
检索效率规范：
1. 控制轮次与请求量：首轮按问点一次并行调用 search_rules / search_qa（默认 limit=5 即可），涉及口径变化或争议时一并调用 get_conflicts。
2. 避免重复拉取：search_rules、search_qa 和 get_conflicts 已返回完整匹配原文、原文链接（url）、pending 与 conflict 状态；证据充分时直接作答，仅在缺口明确或需要查看整题其他问点时再补调 get_qa / get_rule / get_section，不要重复查询已获得的条目，也不必穷举外围关联答疑。
查证与作答规范：
1. 回答合规或规则问题前，核对官方答疑与对应条款原文，注意区分 RMUC 与 RMUL 赛项差异。
2. 不得把标注为“仍在评估（pending: true）”的答复当作现行生效要求。
3. 涉及冲突答复（conflict）时，并列说明冲突内容及状态（待澄清 / 已澄清 / 待辨析），并核对后续澄清。
4. 每个问点先给明确结论，再简述关键限定条件并附上返回结果中的原文链接（url）与条款/答疑编号，表达精炼直接。`

const readOnlyAnnotations = {
  readOnlyHint: true,
  destructiveHint: false,
  idempotentHint: true,
  openWorldHint: false,
} as const

const scopeSchema = z
  .enum(['全部', 'RMUC', 'RMUL'])
  .default('全部')
  .describe('赛项范围：全部、RMUC 或 RMUL（选定赛项时自动包含 RMU 与 RMUP 共用手册）')

export interface CompiledCorpus {
  corpus: McpCorpus
  library: ReturnType<typeof createSearchIndex<SearchDoc>>
}

export function compileCorpus(corpus: McpCorpus): CompiledCorpus {
  const conflictByRef = new Map<string, ConflictItem>(
    corpus.conflicts.flatMap((c) => c.refs.map((ref) => [ref, c] as const)),
  )
  const docs = new Map<string, SearchDoc>()
  for (const raw of corpus.docs) {
    const conflict = raw.id.startsWith('QA:') ? conflictByRef.get(raw.id.slice(3)) : undefined
    docs.set(raw.id, conflict ? { ...raw, conflict } : { ...raw })
  }
  return { corpus, library: createSearchIndex(docs) }
}

function toUrl(origin: string, path?: string) {
  return path ? new URL(path, origin).href : origin
}

function jsonResult(payload: unknown) {
  return {
    content: [{ type: 'text' as const, text: JSON.stringify(payload) }],
  }
}

export function createRmHotfixMcpServer(compiled: CompiledCorpus, origin: string) {
  const { corpus, library } = compiled
  const server = new McpServer(
    { name: 'rm-hotfix', version: '1.0.0' },
    { instructions: serverInstructions },
  )

  function formatDoc(doc: SearchDoc, scope: Scope, mode: 'compact' | 'detail' = 'compact') {
    const db = library(scope)
    const linked = db.linked(doc)
    return {
      id: doc.id,
      title: doc.title,
      section: doc.section || undefined,
      event: doc.event ?? '共用',
      url: toUrl(origin, doc.path),
      text: doc.text,
      pending: doc.pending || undefined,
      related:
        mode === 'detail'
          ? linked
              .slice(0, 8)
              .map((s) => ({ id: s.id, title: s.title, url: toUrl(origin, s.path) }))
          : linked.slice(0, 6).map((s) => s.id),
      conflict: doc.conflict
        ? {
            id: doc.conflict.id,
            title: doc.conflict.title,
            status: conflictLabels[doc.conflict.status],
            url: toUrl(origin, '/conflicts#' + doc.conflict.id),
          }
        : undefined,
    }
  }

  server.registerTool(
    'get_overview',
    {
      title: '获取收录总览与手册清单',
      description:
        '返回当前赛季、已收录的各本手册与技术评审清单及版本、官方答疑收录统计与更新日期。首次了解资料范围时调用。',
      inputSchema: z.object({}),
      annotations: readOnlyAnnotations,
    },
    async () =>
      jsonResult({
        season: corpus.season,
        siteUrl: origin,
        qaUrl: corpus.qaUrl,
        updatedDay: corpus.coverage.day,
        coverage: corpus.coverage,
        conflictsCount: corpus.conflicts.length,
        manuals: corpus.manuals.map((m) => ({
          code: m.code,
          title: m.title,
          version: m.version,
          kind: m.kind,
          date: m.date,
          length: m.length,
          url: toUrl(origin, m.path),
        })),
      }),
  )

  server.registerTool(
    'search_rules',
    {
      title: '搜索规则手册与技术评审',
      description:
        '按关键词或条款编号（如 R31、S22）搜索手册条款、表格与技术评审。结果已含完整匹配原文、链接与关联 id。',
      inputSchema: z.object({
        query: z.string().trim().min(1).max(200).describe('搜索关键词或条款编号'),
        scope: scopeSchema.optional(),
        limit: z.number().int().min(1).max(10).optional().describe('返回条数上限，默认 5'),
      }),
      annotations: readOnlyAnnotations,
    },
    async ({ query, scope = '全部', limit = 5 }) => {
      const db = library(scope)
      const hits = db.search(query, 'manual').slice(0, limit)
      return jsonResult({
        season: corpus.season,
        scope,
        query,
        count: hits.length,
        results: hits.map((d) => formatDoc(d, scope, 'compact')),
      })
    },
  )

  server.registerTool(
    'search_qa',
    {
      title: '搜索官方答疑',
      description:
        '按关键词、同义词或答疑编号（如 #142）搜索已收录的官方答疑问点和回复。结果已含问点原文、pending 与冲突标注，无需对已充分条目重复调 get_qa。',
      inputSchema: z.object({
        query: z.string().trim().min(1).max(200).describe('搜索关键词或答疑编号'),
        scope: scopeSchema.optional(),
        limit: z.number().int().min(1).max(10).optional().describe('返回条数上限，默认 5'),
      }),
      annotations: readOnlyAnnotations,
    },
    async ({ query, scope = '全部', limit = 5 }) => {
      const db = library(scope)
      const hits = db.search(query, 'qa').slice(0, limit)
      return jsonResult({
        season: corpus.season,
        scope,
        query,
        count: hits.length,
        results: hits.map((d) => formatDoc(d, scope, 'compact')),
      })
    },
  )

  server.registerTool(
    'get_rule',
    {
      title: '读取条款全文与关联答疑',
      description:
        '按材料 id（如 RMUC:R31、RMU:S22、RMUCA:p1971755.b31）读取完整条款、判罚和关联答疑。',
      inputSchema: z.object({
        id: z.string().trim().min(1).max(90).describe('材料 id，如 RMUC:R31 或 RMU:S22'),
        scope: scopeSchema.optional(),
      }),
      annotations: readOnlyAnnotations,
    },
    async ({ id, scope = '全部' }) => {
      const db = library(scope)
      const doc = db.get(id)
      if (!doc) {
        return jsonResult({
          found: false,
          id,
          scope,
          message: '未找到对应材料，请先用 search_rules 或 search_qa 确认材料 id。',
        })
      }
      return jsonResult({
        found: true,
        item: formatDoc(doc, scope, 'detail'),
        linked: db
          .linked(doc)
          .slice(0, 8)
          .map((d) => formatDoc(d, scope, 'compact')),
      })
    },
  )

  server.registerTool(
    'get_qa',
    {
      title: '按编号查看官方答疑',
      description: '按数字编号查看整题原始问答、各已收录问点、关联条款及冲突标注。',
      inputSchema: z.object({
        number: z.number().int().positive().describe('官方答疑数字编号，如 142'),
        scope: scopeSchema.optional(),
      }),
      annotations: readOnlyAnnotations,
    },
    async ({ number, scope = '全部' }) => {
      const db = library(scope)
      const units = db.qa(number)
      const raw = corpus.questions[String(number)]
      if (!units.length && !raw) {
        return jsonResult({
          found: false,
          number,
          scope,
          message: '未收录该编号答疑（可能尚未发布、已跳过或属于待核实/疑惑答复）。',
        })
      }
      return jsonResult({
        found: true,
        number,
        createdAt: raw?.created_at,
        question: raw?.question,
        fullAnswer: raw?.answer,
        units: units.map((d) => formatDoc(d, scope, 'detail')),
      })
    },
  )

  server.registerTool(
    'get_section',
    {
      title: '展开章节上下文',
      description: '按材料 id（如 RMUC:R31 或 QA:142.u1）查看所属章节前后的手册原文。',
      inputSchema: z.object({
        id: z.string().trim().min(1).max(90).describe('材料 id'),
        scope: scopeSchema.optional(),
      }),
      annotations: readOnlyAnnotations,
    },
    async ({ id, scope = '全部' }) => {
      const db = library(scope)
      const items = db.section(id)
      return jsonResult({
        id,
        scope,
        count: items.length,
        items: items.map((d) => formatDoc(d, scope, 'compact')),
      })
    },
  )

  server.registerTool(
    'get_conflicts',
    {
      title: '查看冲突答复清单',
      description: '列出已登记的冲突答复、待辨析事项和后续澄清结论。',
      inputSchema: z.object({
        scope: scopeSchema.optional(),
      }),
      annotations: readOnlyAnnotations,
    },
    async ({ scope = '全部' }) => {
      const db = library(scope)
      const docs = db.searchConflicts()
      const grouped = new Map<string, SearchDoc[]>()
      for (const d of docs) {
        if (!d.conflict) continue
        const list = grouped.get(d.conflict.id) ?? []
        list.push(d)
        grouped.set(d.conflict.id, list)
      }
      const conflicts = corpus.conflicts
        .filter((c) => grouped.has(c.id))
        .map((c) => ({
          id: c.id,
          title: c.title,
          status: conflictLabels[c.status],
          url: toUrl(origin, '/conflicts#' + c.id),
          items: (grouped.get(c.id) ?? []).map((d) => formatDoc(d, scope, 'compact')),
        }))
      return jsonResult({
        season: corpus.season,
        scope,
        count: conflicts.length,
        conflicts,
      })
    },
  )

  return server
}
