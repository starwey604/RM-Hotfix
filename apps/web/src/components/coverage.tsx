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
        <span className="qa-status">{pending.includes(number) ? '本站待核实' : '疑惑答复'}</span>{' '}
        <a href={'/conflicts#qa-' + number}>查看异常答疑 ↗</a>
      </p>
    )
  const message = awaiting.includes(number)
    ? '待官方明确'
    : skipped.includes(number)
      ? '已跳过'
      : partial.includes(number)
        ? '已收录部分问点'
        : unreviewed.includes(number)
          ? '待复核'
          : null
  return (
    message && (
      <p className="qa-coverage-hint" role="status">
        <b>#{number}</b>　<span className="qa-status">{message}</span>{' '}
        <a href={sourceQA}>查看官方公示</a>
      </p>
    )
  )
}
