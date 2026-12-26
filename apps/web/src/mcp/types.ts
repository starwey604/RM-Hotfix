import type { ConflictItem, SearchDoc } from '../ask/corpus'

export interface McpManualInfo {
  code: string
  title: string
  slug: string
  version: string
  kind: 'pdf' | 'bbs'
  date: string
  length: number
  path: string
}

export interface McpQuestion {
  number: number
  question: string
  answer: string
  created_at: string
  source_sha256?: string
}

export interface McpCoverage {
  day: string
  total: number
  last: number
  published: number
  pending: number
  doubtful: number
  awaiting: number
  skipped: number
  partial: number
  unreviewed: number
}

export interface McpCorpus {
  season: string
  qaUrl: string
  coverage: McpCoverage
  manuals: McpManualInfo[]
  conflicts: ConflictItem[]
  questions: Record<string, McpQuestion>
  docs: Omit<SearchDoc, 'conflict'>[]
}
