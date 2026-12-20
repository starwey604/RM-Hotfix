import { coverage, sourceQA } from '@/lib/library'
import { coverageGuide } from '@/lib/repository'

const { total, published, pending, skipped, partial, unreviewed, doubtful, awaiting } = coverage

export function Coverage() {
  return (
    <p className="qa-coverage">
      <span>
        官方公示 <b>{total}</b> 条，本站收录 <b>{published}</b> 条
      </span>
      <a href={coverageGuide} target="_blank" rel="noreferrer">
        收录说明
      </a>
    </p>
  )
}

export function CoverageHint({ number }: { number: number }) {
  if (doubtful.includes(number) || pending.includes(number))
    return (
      <p className="qa-coverage-hint" role="status">
        <b>#{number}</b>　
        {pending.includes(number) ? '本站待核实，暂未收录到手册。' : '疑惑答复，整题尚无判定。'}{' '}
        <a href={'/conflicts#qa-' + number}>查看异常答疑 ↗</a>
      </p>
    )
  const message = awaiting.includes(number)
    ? '待官方明确，暂未收录到手册。'
    : skipped.includes(number)
      ? '复核后已跳过，未纳入手册或评审细则。'
      : partial.includes(number)
        ? '已收录部分问点，其他问点仍待补证。'
        : unreviewed.includes(number)
          ? '已采集，等待复核。'
          : null
  return (
    message && (
      <p className="qa-coverage-hint" role="status">
        <b>#{number}</b>　{message} <a href={sourceQA}>查看官方公示</a>
      </p>
    )
  )
}
